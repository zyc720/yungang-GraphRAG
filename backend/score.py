import asyncio
import base64
import gc
import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import List

import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi_health import health
from google.oauth2.credentials import Credentials
from langchain_neo4j import Neo4jGraph
from sse_starlette.sse import EventSourceResponse
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"), override=False)

from src.QA_integration import QA_RAG, clear_chat_history
from src.api_response import create_api_response
from src.chunkid_entities import get_entities_from_chunkids
from src.communities import create_communities
from src.entities.source_extract_params import SourceScanExtractParams, get_source_scan_extract_params
from src.entities.source_node import sourceNode
from src.entities.user_credential import Neo4jCredentials, get_neo4j_credentials
from src.graphDB_dataAccess import graphDBdataAccess
from src.graph_query import get_chunktext_results, get_graph_results, visualize_schema
from src.logger import CustomLogger
from src.main import (
    connection_check_and_get_vector_dimensions, create_source_node_graph_url_gcs, create_source_node_graph_url_s3,
    create_source_node_graph_url_youtube,create_source_node_graph_web_url,
    create_graph_database_connection, create_source_node_graph_url_wikipedia,
    extract_graph_from_file_Wikipedia, extract_graph_from_file_gcs,
    extract_graph_from_file_local_file, extract_graph_from_file_s3, extract_graph_from_file_youtube,
    extract_graph_from_web_page, failed_file_process, get_labels_and_relationtypes, get_source_list_from_graph,
    manually_cancelled_job, populate_graph_schema_from_text, set_status_retry, update_graph, upload_file
)
from src.neighbours import get_neighbour_nodes
from src.post_processing import create_entity_embedding, create_vector_fulltext_indexes, graph_schema_consolidation
from src.ragas_eval import get_additional_metrics, get_ragas_metrics
from src.shared.common_fn import formatted_time, get_value_from_env, get_remaining_token_limits, get_user_embedding_model, change_user_embedding_model
from src.shared.llm_graph_builder_exception import LLMGraphBuilderException
from yungang.graph_cleanup import cleanup_yungang_schema_drift
from yungang.presets import get_extraction_preset
from yungang.rag_quality_eval import run_yungang_rag_quality_eval
from Secweb.XContentTypeOptions import XContentTypeOptions
from Secweb.XFrameOptions import XFrame

logger = CustomLogger()
CHUNK_DIR = os.path.join(os.path.dirname(__file__), "chunks")
MERGED_DIR = os.path.join(os.path.dirname(__file__), "merged_files")
PROJECT_FILES_DIR = os.path.join(os.path.dirname(__file__), "local_files")
PROJECT_FILE_SOURCE = "project file"
YUNGANG_RAG_EVAL_JOBS = {}
YUNGANG_RAG_EVAL_STATE = {"current_task_id": None}


def sanitize_filename(filename: str) -> str:
    """Sanitize a filename to prevent directory traversal."""
    filename = os.path.basename(filename)
    filename = os.path.normpath(filename)
    return filename


def validate_file_path(directory: str, filename: str) -> str:
    """Validate that the file path is within the given directory."""
    file_path = os.path.join(directory, filename)
    abs_directory = os.path.abspath(directory)
    abs_file_path = os.path.abspath(file_path)
    if not abs_file_path.startswith(abs_directory):
        raise ValueError("Invalid file path")
    return abs_file_path


def healthy_condition() -> dict:
    """Return a healthy status for health check."""
    return {"healthy": True}


def healthy() -> bool:
    """Return True for health check."""
    return True


def sick() -> bool:
    """Return False for health check."""
    return False


class CustomGZipMiddleware:
    """Custom GZip middleware to compress responses for specific paths."""

    def __init__(self, app: ASGIApp, paths: List[str], minimum_size: int = 1000, compresslevel: int = 5):
        self.app = app
        self.paths = paths
        self.minimum_size = minimum_size
        self.compresslevel = compresslevel

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        should_compress = any(path.startswith(gzip_path) for gzip_path in self.paths)
        if not should_compress:
            return await self.app(scope, receive, send)
        gzip_middleware = GZipMiddleware(
            app=self.app,
            minimum_size=self.minimum_size,
            compresslevel=self.compresslevel
        )
        await gzip_middleware(scope, receive, send)


app = FastAPI()
BACKEND_ROOT = os.path.dirname(__file__)
for route_path, directory_name in (("/images", "images"), ("/crops", "crops")):
    static_dir = os.path.join(BACKEND_ROOT, directory_name)
    if os.path.isdir(static_dir):
        app.mount(route_path, StaticFiles(directory=static_dir), name=f"yungang_{directory_name}")
app.add_middleware(XContentTypeOptions)
app.add_middleware(XFrame, Option={'X-Frame-Options': 'DENY'})
app.add_middleware(
    CustomGZipMiddleware,
    minimum_size=1000,
    compresslevel=5,
    paths=[
        "/sources_list", "/url/scan", "/extract", "/chat_bot", "/chunk_entities", "/get_neighbours", "/graph_query",
        "/schema", "/populate_graph_schema", "/get_unconnected_nodes_list", "/get_duplicate_nodes", "/fetch_chunktext",
        "/schema_visualization"
    ]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SessionMiddleware, secret_key=os.urandom(24))
app.add_api_route("/health", health([healthy_condition, healthy]))


@app.post("/url/scan")
async def create_source_knowledge_graph_url(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    params: SourceScanExtractParams = Depends(get_source_scan_extract_params)
):
    """Create a source node in the knowledge graph from a given URL or bucket."""
    try:
        start = time.time()
        source = params.source_url if params.source_url is not None else params.wiki_query
        graph = create_graph_database_connection(credentials)
        if params.source_type == 's3 bucket' and params.aws_access_key_id and params.aws_secret_access_key:
            lst_file_name, success_count, failed_count = await asyncio.to_thread(create_source_node_graph_url_s3, graph, params)
        elif params.source_type == 'gcs bucket':
            lst_file_name, success_count, failed_count = create_source_node_graph_url_gcs(
                graph, params, Credentials(params.access_token)
            )
        elif params.source_type == 'web-url':
            lst_file_name, success_count, failed_count = await asyncio.to_thread(
                create_source_node_graph_web_url, graph, params)
        elif params.source_type == 'youtube':
            lst_file_name, success_count, failed_count = await asyncio.to_thread(
                create_source_node_graph_url_youtube, graph, params)
        elif params.source_type == 'Wikipedia':
            lst_file_name, success_count, failed_count = await asyncio.to_thread(
                create_source_node_graph_url_wikipedia, graph, params)
        else:
            return create_api_response('Failed', message='source_type is other than accepted source')

        message = f"Source Node created successfully for source type: {params.source_type} and source: {source}"
        end = time.time()
        elapsed_time = end - start
        json_obj = {
            'api_name': 'url_scan',
            'db_url': credentials.uri,
            'url_scanned_file': lst_file_name,
            'source_url': params.source_url,
            'wiki_query': params.wiki_query,
            'logging_time': formatted_time(datetime.now(timezone.utc)),
            'elapsed_api_time': f'{elapsed_time:.2f}',
            'userName': credentials.userName,
            'database': credentials.database,
            'aws_access_key_id': params.aws_access_key_id,
            'model': params.model,
            'gcs_bucket_name': params.gcs_bucket_name,
            'gcs_bucket_folder': params.gcs_bucket_folder,
            'source_type': params.source_type,
            'gcs_project_id': params.gcs_project_id,
            'email': credentials.email
        }
        logger.log_struct(json_obj, "INFO")
        result = {'elapsed_api_time': f'{elapsed_time:.2f}'}
        return create_api_response("Success", message=message, success_count=success_count, failed_count=failed_count, file_name=lst_file_name, data=result)
    except LLMGraphBuilderException as e:
        error_message = str(e)
        message = f" Unable to create source node for source type: {params.source_type} and source: {source}"
        # Set the status "Success" becuase we are treating these error already handled by application as like custom errors.
        json_obj = {'error_message':error_message, 'status':'Success','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database,'success_count':1, 'source_type': params.source_type, 'source_url':params.source_url, 'wiki_query':params.wiki_query, 'logging_time': formatted_time(datetime.now(timezone.utc)),'email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        logging.exception(f'File Failed in upload: {e}')
        return create_api_response('Failed',message=message + error_message[:80],error=error_message,file_source=params.source_type)
    except Exception as e:
        error_message = str(e)
        message = f" Unable to create source node for source type: {params.source_type} and source: {source}"
        json_obj = {'error_message':error_message, 'status':'Failed','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database,'failed_count':1, 'source_type': params.source_type, 'source_url':params.source_url, 'wiki_query':params.wiki_query, 'logging_time': formatted_time(datetime.now(timezone.utc)),'email':credentials.email}
        logger.log_struct(json_obj, "ERROR")
        logging.exception(f'Exception Stack trace upload:{e}')
        return create_api_response('Failed',message=message + error_message[:80],error=error_message,file_source=params.source_type)
    finally:
        gc.collect()

@app.post("/extract")
async def extract_knowledge_graph_from_file(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    params: SourceScanExtractParams = Depends(get_source_scan_extract_params)
):
    """Extract a knowledge graph from a file or URL source."""
    try:
        start_time = time.time()
        extraction_model = get_value_from_env("GRAPH_EXTRACTION_MODEL", "", str)
        if extraction_model:
            logging.info(
                "Using graph extraction model override: %s (requested model: %s)",
                extraction_model,
                params.model,
            )
            params.model = extraction_model
        graph = create_graph_database_connection(credentials)
        graphDb_data_Access = graphDBdataAccess(graph)
        if (not params.preset or params.preset == "default") and params.file_name and "第38窟" in params.file_name:
            params.preset = "yungang38"
            logging.info("Auto-applied yungang38 extraction preset for file: %s", params.file_name)
        extraction_preset = get_extraction_preset(params.preset)
        if extraction_preset.name != "default":
            params.allowedNodes = ",".join(extraction_preset.allowed_nodes)
            params.allowedRelationship = ",".join(extraction_preset.allowed_relationships)
            preset_prompt = extraction_preset.extraction_prompt
            if params.additional_instructions:
                params.additional_instructions = f"{preset_prompt}\n\n用户补充指令：\n{params.additional_instructions}"
            else:
                params.additional_instructions = preset_prompt

        if params.source_type in ['local file', PROJECT_FILE_SOURCE]:
            file_name = sanitize_filename(params.file_name)
            params.file_name = file_name
            source_directory = PROJECT_FILES_DIR if params.source_type == PROJECT_FILE_SOURCE else MERGED_DIR
            merged_file_path = validate_file_path(source_directory, file_name)
        
        auth_required = get_value_from_env("AUTHENTICATION_REQUIRED", False, bool)
        if auth_required:
            if not getattr(credentials, "email", None) or not getattr(credentials, "uri", None):
                error_message = "Authentication required: Your session is missing required credentials. Please log in again to continue."
                raise LLMGraphBuilderException(error_message)
            
        if params.source_type in ['local file', PROJECT_FILE_SOURCE]:
            uri_latency, result = await extract_graph_from_file_local_file(credentials, params, merged_file_path)
        elif params.source_type == 's3 bucket' and params.source_url:
            uri_latency, result = await extract_graph_from_file_s3(credentials, params)
        elif params.source_type == 'web-url':
            uri_latency, result = await extract_graph_from_web_page(credentials, params)
        elif params.source_type == 'youtube' and params.source_url:
            uri_latency, result = await extract_graph_from_file_youtube(credentials, params)
        elif params.source_type == 'Wikipedia' and params.wiki_query:
            uri_latency, result = await extract_graph_from_file_Wikipedia(credentials, params)
        elif params.source_type == 'gcs bucket' and params.gcs_bucket_name:
            uri_latency, result = await extract_graph_from_file_gcs(credentials, params)
        else:
            return create_api_response('Failed', message='source_type is other than accepted source')
        extract_api_time = time.time() - start_time
        json_obj = result.copy()
        if result is not None:
            logging.info("Going for counting nodes and relationships in extract")
            count_node_time = time.time()
            graph = create_graph_database_connection(credentials)   
            graphDb_data_Access = graphDBdataAccess(graph)
            count_response = graphDb_data_Access.update_node_relationship_count(params.file_name)
            logging.info("Nodes and Relationship Counts updated")
            if count_response :
                result['chunkNodeCount'] = count_response[params.file_name].get('chunkNodeCount',"0")
                result['chunkRelCount'] =  count_response[params.file_name].get('chunkRelCount',"0")
                result['entityNodeCount']=  count_response[params.file_name].get('entityNodeCount',"0")
                result['entityEntityRelCount']=  count_response[params.file_name].get('entityEntityRelCount',"0")
                result['communityNodeCount']=  count_response[params.file_name].get('communityNodeCount',"0")
                result['communityRelCount']= count_response[params.file_name].get('communityRelCount',"0")
                result['nodeCount'] = count_response[params.file_name].get('nodeCount',"0")
                result['relationshipCount']  = count_response[params.file_name].get('relationshipCount',"0")
                logging.info(f"counting completed in {(time.time()-count_node_time):.2f}")

            json_obj['db_url'] = credentials.uri
            json_obj['api_name'] = 'extract'
            json_obj['source_url'] = params.source_url
            json_obj['wiki_query'] = params.wiki_query
            json_obj['source_type'] = params.source_type
            json_obj['logging_time'] = formatted_time(datetime.now(timezone.utc))
            json_obj['elapsed_api_time'] = f'{extract_api_time:.2f}'
            json_obj['userName'] = credentials.userName
            json_obj['database'] = credentials.database
            json_obj['email'] = credentials.email
            json_obj['model'] = params.model
        logger.log_struct(json_obj, "INFO")
        result.update(uri_latency)
        logging.info(f"extraction completed in {extract_api_time:.2f} seconds for file name {params.file_name}")
        return create_api_response('Success', data=result, file_source= params.source_type)
    except LLMGraphBuilderException as e:
        error_message = str(e)
        graph = create_graph_database_connection(credentials)   
        graphDb_data_Access = graphDBdataAccess(graph)
        graphDb_data_Access.update_exception_db(params.file_name,error_message, params.retry_condition)
        if params.source_type in ['local file', PROJECT_FILE_SOURCE]:
            failed_file_process(credentials.uri,params.file_name, merged_file_path)
        node_detail = graphDb_data_Access.get_current_status_document_node(params.file_name)
        # Set the status "Completed" in logging becuase we are treating these error already handled by application as like custom errors.
        json_obj = {'api_name':'extract','message':error_message,'file_created_at':formatted_time(node_detail[0]['created_time']),'error_message':error_message, 'filename': params.file_name,'status':'Completed',
                    'db_url':credentials.uri,'model': params.model, 'userName':credentials.userName, 'database':credentials.database,'failed_count':1, 'source_type': params.source_type, 'source_url':params.source_url, 'wiki_query':params.wiki_query, 'logging_time': formatted_time(datetime.now(timezone.utc)),'email':credentials.email}
        if "Token usage limit exceeded" in error_message:
            logger.log_struct(json_obj, "WARNING")
        else:
            logger.log_struct(json_obj, "ERROR")
        logging.exception(f'File Failed in extraction: {e}')
        return create_api_response("Failed", message = error_message, error=error_message, file_name=params.file_name)
    except Exception as e:
        message=f"Failed To Process File:{params.file_name} or LLM Unable To Parse Content "
        error_message = str(e)
        graph = create_graph_database_connection(credentials)   
        graphDb_data_Access = graphDBdataAccess(graph)
        graphDb_data_Access.update_exception_db(params.file_name,error_message, params.retry_condition)
        if params.source_type in ['local file', PROJECT_FILE_SOURCE]:
            failed_file_process(credentials.uri,params.file_name, merged_file_path)
        node_detail = graphDb_data_Access.get_current_status_document_node(params.file_name)
        
        json_obj = {'api_name':'extract','message':message,'file_created_at':formatted_time(node_detail[0]['created_time']),'error_message':error_message, 'filename': params.file_name,'status':'Failed',
                    'db_url':credentials.uri,'model': params.model, 'userName':credentials.userName, 'database':credentials.database,'failed_count':1, 'source_type': params.source_type, 'source_url':params.source_url, 'wiki_query':params.wiki_query, 'logging_time': formatted_time(datetime.now(timezone.utc)),'email':credentials.email}
        logger.log_struct(json_obj, "ERROR")
        logging.exception(f'File Failed in extraction: {e}')
        return create_api_response('Failed', message=message + error_message[:100], error=error_message, file_name = params.file_name)
    finally:
        gc.collect()
            
@app.post("/sources_list")
async def get_source_list(credentials: Neo4jCredentials = Depends(get_neo4j_credentials)):
    """Get the list of sources already present in the database."""
    try:
        start = time.time()
        result = await asyncio.to_thread(get_source_list_from_graph,credentials)
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'sources_list','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response("Success",data=result, message=f"Total elapsed API time {elapsed_time:.2f}")
    except Exception as e:
        job_status = "Failed"
        message="Unable to fetch source list"
        error_message = str(e)
        logging.exception(f'Exception:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)

@app.post("/local_files/register")
async def register_local_project_files(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    model=Form(None)
):
    """Register files already present in backend/local_files as project source nodes."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        graph_db_data_access = graphDBdataAccess(graph)
        allowed_extensions = {
            ".txt", ".md", ".pdf", ".docx", ".html", ".htm", ".pptx", ".xls", ".xlsx"
        }
        local_files = []
        os.makedirs(PROJECT_FILES_DIR, exist_ok=True)
        for file_name in sorted(os.listdir(PROJECT_FILES_DIR)):
            file_path = validate_file_path(PROJECT_FILES_DIR, file_name)
            if not os.path.isfile(file_path):
                continue
            _, ext = os.path.splitext(file_name)
            if ext.lower() not in allowed_extensions:
                continue
            obj_source_node = sourceNode()
            obj_source_node.file_name = file_name
            obj_source_node.file_size = os.path.getsize(file_path)
            obj_source_node.file_type = ext.lstrip(".").lower() or "text"
            obj_source_node.file_source = PROJECT_FILE_SOURCE
            obj_source_node.model = model
            obj_source_node.url = ""
            obj_source_node.created_at = datetime.now()
            obj_source_node.chunkNodeCount = 0
            obj_source_node.chunkRelCount = 0
            obj_source_node.entityNodeCount = 0
            obj_source_node.entityEntityRelCount = 0
            obj_source_node.communityNodeCount = 0
            obj_source_node.communityRelCount = 0
            graph_db_data_access.create_source_node(obj_source_node)
            local_files.append({
                "fileName": obj_source_node.file_name,
                "fileSize": obj_source_node.file_size,
                "fileType": obj_source_node.file_type,
                "status": "New",
                "fileSource": PROJECT_FILE_SOURCE,
            })
        elapsed_time = time.time() - start
        json_obj = {
            "api_name": "local_files_register",
            "db_url": credentials.uri,
            "userName": credentials.userName,
            "database": credentials.database,
            "count": len(local_files),
            "logging_time": formatted_time(datetime.now(timezone.utc)),
            "elapsed_api_time": f"{elapsed_time:.2f}",
            "email": credentials.email,
        }
        logger.log_struct(json_obj, "INFO")
        return create_api_response(
            "Success",
            data=local_files,
            success_count=len(local_files),
            message=f"Registered {len(local_files)} local project file(s)",
        )
    except Exception as e:
        job_status = "Failed"
        message = "Unable to register local project files"
        error_message = str(e)
        logging.exception("Exception in local project file registration: %s", error_message)
        return create_api_response(job_status, message=message, error=error_message)

@app.post("/post_processing")
async def post_processing(credentials: Neo4jCredentials = Depends(get_neo4j_credentials), tasks=Form(None), embedding_provider=Form(None), embedding_model=Form(None)):
    """Run post-processing tasks on the graph database."""
    try:
        graph = create_graph_database_connection(credentials)
        auth_required = get_value_from_env("AUTHENTICATION_REQUIRED", False, bool)
        if auth_required:
            if not getattr(credentials, "email", None) or not getattr(credentials, "uri", None):
                error_message = "Authentication required: Your session is missing required credentials. Please log in again to continue."
                raise Exception(error_message)
        tasks = set(map(str.strip, json.loads(tasks)))
        api_name = 'post_processing'
        count_response = []
        start = time.time()
        if "materialize_text_chunk_similarities" in tasks:
            await asyncio.to_thread(update_graph, graph, embedding_provider, embedding_model)
            api_name = 'post_processing/update_similarity_graph'
            logging.info('Updated KNN Graph')

        if "enable_hybrid_search_and_fulltext_search_in_bloom" in tasks:
            await asyncio.to_thread(create_vector_fulltext_indexes, credentials, embedding_provider, embedding_model)
            api_name = 'post_processing/enable_hybrid_search_and_fulltext_search_in_bloom'
            logging.info('Full Text index created')

        if get_value_from_env("ENTITY_EMBEDDING","False","bool") and "materialize_entity_similarities" in tasks:
            await asyncio.to_thread(create_entity_embedding, graph, embedding_provider, embedding_model)
            api_name = 'post_processing/create_entity_embedding'
            logging.info('Entity Embeddings created')

        if "graph_schema_consolidation" in tasks :
            await asyncio.to_thread(graph_schema_consolidation, graph)
            api_name = 'post_processing/graph_schema_consolidation'
            logging.info('Updated nodes and relationship labels')
            
        if "enable_communities" in tasks:
            api_name = 'create_communities'
            await asyncio.to_thread(create_communities, credentials.uri, credentials.userName, credentials.password, credentials.database, credentials.email, embedding_provider, embedding_model)
            logging.info('created communities') 

        graphDb_data_Access = graphDBdataAccess(graph)
        document_name = ""
        count_response = graphDb_data_Access.update_node_relationship_count(document_name)
        if count_response:
            count_response = [{"filename": filename, **counts} for filename, counts in count_response.items()]
            logging.info('Updated source node with community related counts')
        
        end = time.time()
        elapsed_time = end - start
        for task in tasks:
            api_name = "post_processing/" + task
            json_obj = {
                'api_name': api_name,
                'db_url': credentials.uri,
                'userName': credentials.userName,
                'database': credentials.database,
                'logging_time': formatted_time(datetime.now(timezone.utc)),
                'elapsed_api_time': f'{elapsed_time:.2f}',
                'email': credentials.email
            }
            logger.log_struct(json_obj)
        return create_api_response('Success', data=count_response, message='All tasks completed successfully')
    
    except Exception as e:
        job_status = "Failed"
        error_message = str(e)
        message = "Unable to complete tasks"
        logging.exception(f'Exception in post_processing tasks: {error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    
    finally:
        gc.collect()
                
@app.post("/chat_bot")
async def chat_bot(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    model=Form(None),
    question=Form(None),
    document_names=Form(None),
    session_id=Form(None),
    mode=Form(None),
    embedding_provider=Form(None),
    embedding_model=Form(None)
):
    """Run QA chat bot on the graph database."""
    logging.info(f"QA_RAG called at {datetime.now()}")
    qa_rag_start_time = time.time()
    try:
        if mode == "graph":
            graph = Neo4jGraph(url=credentials.uri, username=credentials.userName, password=credentials.password, database=credentials.database, sanitize=True, refresh_schema=True)
        else:
            graph = create_graph_database_connection(credentials)
        
        graphDb_data_Access = graphDBdataAccess(graph)
        write_access = graphDb_data_Access.check_account_access(database=credentials.database)
        result = await asyncio.to_thread(QA_RAG, graph=graph, model=model, question=question, document_names=document_names, session_id=session_id, mode=mode, write_access=write_access, email=credentials.email, uri=credentials.uri, embedding_provider=embedding_provider, embedding_model=embedding_model)

        total_call_time = time.time() - qa_rag_start_time
        logging.info(f"Total Response time is  {total_call_time:.2f} seconds")
        result["info"]["response_time"] = round(total_call_time, 2)
        
        json_obj = {'api_name':'chat_bot','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'question':question,'document_names':document_names,
                             'session_id':session_id, 'mode':mode, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{total_call_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        
        return create_api_response('Success',data=result)
    except Exception as e:
        job_status = "Failed"
        message="Unable to get chat response"
        error_message = str(e)
        logging.exception(f'Exception in chat bot:{error_message}')
        return create_api_response(job_status, message=message, error=error_message,data=mode)
    finally:
        gc.collect()

@app.post("/yungang/rag_quality_eval")
async def yungang_rag_quality_eval(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    model=Form(None),
    mode=Form("graph+vector+fulltext"),
    embedding_provider=Form(None),
    embedding_model=Form(None),
    max_items=Form(None),
):
    """Start a background batch evaluation for the Yungang GraphRAG chat flow."""
    try:
        current_task_id = YUNGANG_RAG_EVAL_STATE.get("current_task_id")
        if current_task_id and current_task_id in YUNGANG_RAG_EVAL_JOBS:
            existing_job = YUNGANG_RAG_EVAL_JOBS[current_task_id]
            return create_api_response(
                "Success",
                data=existing_job,
                message="Existing Yungang RAG evaluation task returned. Restart backend to run a new evaluation.",
            )

        task_id = f"yungang-rag-eval-{int(time.time())}-{len(YUNGANG_RAG_EVAL_JOBS) + 1}"
        parsed_max_items = int(max_items) if str(max_items or "").strip() else None
        YUNGANG_RAG_EVAL_JOBS[task_id] = {
            "task_id": task_id,
            "status": "running",
            "phase": "queued",
            "cancel_requested": False,
            "completed": 0,
            "total": 0,
            "current_qa_id": "",
            "started_at": formatted_time(datetime.now(timezone.utc)),
            "elapsed_seconds": 0,
            "result": None,
            "error": "",
        }
        YUNGANG_RAG_EVAL_STATE["current_task_id"] = task_id
        asyncio.create_task(
            _run_yungang_rag_quality_eval_task(
                task_id=task_id,
                credentials=credentials,
                model=model,
                mode=mode,
                embedding_provider=embedding_provider,
                embedding_model=embedding_model,
                max_items=parsed_max_items,
            )
        )
        json_obj = {
            "api_name": "yungang_rag_quality_eval",
            "db_url": credentials.uri,
            "userName": credentials.userName,
            "database": credentials.database,
            "model": model,
            "mode": mode,
            "task_id": task_id,
            "logging_time": formatted_time(datetime.now(timezone.utc)),
            "email": credentials.email,
        }
        logger.log_struct(json_obj, "INFO")
        return create_api_response("Success", data=YUNGANG_RAG_EVAL_JOBS[task_id])
    except Exception as e:
        logging.exception(f"Exception in Yungang RAG quality evaluation: {e}")
        return create_api_response(
            "Failed",
            message="Unable to run Yungang RAG quality evaluation",
            error=str(e),
        )
    finally:
        gc.collect()

@app.get("/yungang/rag_quality_eval/{task_id}")
async def get_yungang_rag_quality_eval_task(task_id: str):
    """Get progress or final result for a Yungang GraphRAG evaluation task."""
    job = YUNGANG_RAG_EVAL_JOBS.get(task_id)
    if not job:
        return create_api_response("Failed", message="Evaluation task not found", error=f"Unknown task_id: {task_id}")
    return create_api_response("Success", data=job)

@app.post("/yungang/rag_quality_eval/{task_id}/cancel")
async def cancel_yungang_rag_quality_eval_task(task_id: str):
    """Request cancellation for a running Yungang GraphRAG evaluation task."""
    job = YUNGANG_RAG_EVAL_JOBS.get(task_id)
    if not job:
        return create_api_response("Failed", message="Evaluation task not found", error=f"Unknown task_id: {task_id}")
    if job.get("status") in {"completed", "failed", "canceled"}:
        return create_api_response("Success", data=job)

    job["cancel_requested"] = True
    job["status"] = "cancel_requested"
    job["phase"] = "cancel_requested"
    job["error"] = ""
    return create_api_response("Success", data=job, message="Cancellation requested.")

@app.post("/yungang/schema/cleanup")
async def cleanup_yungang_schema(credentials: Neo4jCredentials = Depends(get_neo4j_credentials)):
    """Normalize Yungang graph labels and relationship types back to the active whitelist."""
    try:
        graph = create_graph_database_connection(credentials)
        result = await asyncio.to_thread(cleanup_yungang_schema_drift, graph)
        return create_api_response("Success", data=result)
    except Exception as e:
        logging.exception(f"Exception in Yungang schema cleanup: {e}")
        return create_api_response(
            "Failed",
            message="Unable to cleanup Yungang graph schema",
            error=str(e),
        )

async def _run_yungang_rag_quality_eval_task(
    task_id,
    credentials,
    model,
    mode,
    embedding_provider,
    embedding_model,
    max_items,
):
    start = time.time()

    def update_progress(progress):
        job = YUNGANG_RAG_EVAL_JOBS.get(task_id, {})
        if job.get("cancel_requested"):
            return
        job.update(progress)
        job["elapsed_seconds"] = round(time.time() - start, 2)

    try:
        graph = create_graph_database_connection(credentials)
        def cancel_checker():
            return bool(YUNGANG_RAG_EVAL_JOBS.get(task_id, {}).get("cancel_requested"))

        result = await asyncio.to_thread(
            run_yungang_rag_quality_eval,
            graph=graph,
            model=model,
            mode=mode,
            embedding_provider=embedding_provider,
            embedding_model=embedding_model,
            email=credentials.email,
            uri=credentials.uri,
            max_items=max_items,
            progress_callback=update_progress,
            cancel_checker=cancel_checker,
        )
        job = YUNGANG_RAG_EVAL_JOBS[task_id]
        if job.get("cancel_requested") or result.get("canceled"):
            job.update(
                {
                    "status": "canceled",
                    "phase": "canceled",
                    "elapsed_seconds": round(time.time() - start, 2),
                    "result": result,
                    "error": "",
                    "cancel_requested": True,
                }
            )
            if YUNGANG_RAG_EVAL_STATE.get("current_task_id") == task_id:
                YUNGANG_RAG_EVAL_STATE["current_task_id"] = None
            return
        job.update(
            {
                "status": "completed",
                "phase": "completed",
                "completed": result.get("total_questions", job.get("completed", 0)),
                "total": result.get("total_questions", job.get("total", 0)),
                "elapsed_seconds": round(time.time() - start, 2),
                "result": result,
                "error": "",
            }
        )
    except Exception as e:
        logging.exception(f"Exception in Yungang RAG quality evaluation task {task_id}: {e}")
        job = YUNGANG_RAG_EVAL_JOBS.get(task_id, {})
        if job.get("cancel_requested"):
            job.update(
                {
                    "status": "canceled",
                    "phase": "canceled",
                    "elapsed_seconds": round(time.time() - start, 2),
                    "error": "",
                    "cancel_requested": True,
                }
            )
            if YUNGANG_RAG_EVAL_STATE.get("current_task_id") == task_id:
                YUNGANG_RAG_EVAL_STATE["current_task_id"] = None
            return
        job.update(
            {
                "status": "failed",
                "phase": "failed",
                "elapsed_seconds": round(time.time() - start, 2),
                "error": str(e),
            }
        )

@app.post("/chunk_entities")
async def chunk_entities(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    nodedetails=Form(None),
    entities=Form(),
    mode=Form()
):
    """Extract entities from chunk IDs."""
    try:
        start = time.time()
        result = await asyncio.to_thread(get_entities_from_chunkids,credentials, nodedetails, entities, mode)
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'chunk_entities','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'nodedetails':nodedetails,'entities':entities,
                            'mode':mode, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',data=result,message=f"Total elapsed API time {elapsed_time:.2f}")
    except Exception as e:
        job_status = "Failed"
        message="Unable to extract entities from chunk ids"
        error_message = str(e)
        logging.exception(f'Exception in chat bot:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()

@app.post("/get_neighbours")
async def get_neighbours(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    elementId=Form(None)
):
    """Get neighbour nodes for a given element ID."""
    try:
        start = time.time()
        result = await asyncio.to_thread(get_neighbour_nodes, credentials, element_id=elementId)
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'get_neighbours', 'userName':credentials.userName, 'database':credentials.database,'db_url':credentials.uri, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',data=result,message=f"Total elapsed API time {elapsed_time:.2f}")
    except Exception as e:
        job_status = "Failed"
        message="Unable to extract neighbour nodes for given element ID"
        error_message = str(e)
        logging.exception(f'Exception in get neighbours :{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()

@app.post("/graph_query")
async def graph_query(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    document_names: str = Form(None)
):
    """Query the graph for results based on document names."""
    try:
        start = time.time()
        result = await asyncio.to_thread(
            get_graph_results,
            credentials,
            document_names=document_names
        )
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'graph_query','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'document_names':document_names, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success', data=result,message=f"Total elapsed API time {elapsed_time:.2f}")
    except Exception as e:
        job_status = "Failed"
        message = "Unable to get graph query response"
        error_message = str(e)
        logging.exception(f'Exception in graph query: {error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()
    

@app.post("/clear_chat_bot")
async def clear_chat_bot(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    session_id=Form(None)
):
    """Clear chat history for a given session."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        result = await asyncio.to_thread(clear_chat_history,graph=graph,session_id=session_id)
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'clear_chat_bot', 'db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'session_id':session_id, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',data=result)
    except Exception as e:
        job_status = "Failed"
        message="Unable to clear chat History"
        error_message = str(e)
        logging.exception(f'Exception in chat bot:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()
            
@app.post("/connect")
async def connect(credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
                  embedding_provider=Form(None), embedding_model=Form(None)):
    """Connect to the Neo4j database and check vector dimensions."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        auth_required = get_value_from_env("AUTHENTICATION_REQUIRED", False, bool)
        if auth_required:
            if not getattr(credentials, "email", None) or not getattr(credentials, "uri", None):
                error_message = "Authentication required: Your session is missing required credentials. Please log in to the application."
                raise Exception(error_message)
        result = await asyncio.to_thread(connection_check_and_get_vector_dimensions, graph, credentials.database, credentials.email, credentials.uri)
        gcs_cache = get_value_from_env("GCS_FILE_CACHE","False","bool")
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'connect','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'count':1, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        result['elapsed_api_time'] = f'{elapsed_time:.2f}'
        result['gcs_file_cache'] = gcs_cache
        return create_api_response('Success',data=result)
    except Exception as e:
        job_status = "Failed"
        message="Connection failed to connect Neo4j database"
        error_message = str(e)
        logging.exception(f'Connection failed to connect Neo4j database:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)

@app.post("/upload")
async def upload_large_file_into_chunks(
    file: UploadFile = File(...),
    chunkNumber=Form(None),
    totalChunks=Form(None),
    originalname=Form(None),
    model=Form(None),
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials)
):
    """Upload a large file in chunks and create a source node."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        result = await asyncio.to_thread(upload_file, graph, model, file, chunkNumber, totalChunks, originalname, credentials.uri, CHUNK_DIR, MERGED_DIR)
        end = time.time()
        elapsed_time = end - start
        if int(chunkNumber) == int(totalChunks):
            json_obj = {'api_name':'upload','db_url':credentials.uri,'userName':credentials.userName, 'database':credentials.database, 'chunkNumber':chunkNumber,'totalChunks':totalChunks,
                                'filename':originalname,'model':model, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
            logger.log_struct(json_obj, "INFO")
            print("upload log obj",json_obj)
        if int(chunkNumber) == int(totalChunks):
            return create_api_response('Success',data=result, message='Source Node Created Successfully')
        else:
            return create_api_response('Success', message=result)
    except Exception as e:
        message="Unable to upload file in chunks"
        error_message = str(e)
        graph = create_graph_database_connection(credentials)   
        graphDb_data_Access = graphDBdataAccess(graph)
        graphDb_data_Access.update_exception_db(originalname,error_message)
        logging.info(message)
        logging.exception(f'Exception:{error_message}')
        return create_api_response('Failed', message=message + error_message[:100], error=error_message, file_name = originalname)
    finally:
        gc.collect()
            
@app.post("/schema")
async def get_structured_schema(credentials: Neo4jCredentials = Depends(get_neo4j_credentials)):
    """Get the structured schema (labels and relation types) from Neo4j."""
    try:
        start = time.time()
        result = await asyncio.to_thread(get_labels_and_relationtypes, credentials)
        end = time.time()
        elapsed_time = end - start
        logging.info(f'Schema result from DB: {result}')
        json_obj = {'api_name':'schema','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success', data=result,message=f"Total elapsed API time {elapsed_time:.2f}")
    except Exception as e:
        message="Unable to get the labels and relationtypes from neo4j database"
        error_message = str(e)
        logging.info(message)
        logging.exception(f'Exception:{error_message}')
        return create_api_response("Failed", message=message, error=error_message)
    finally:
        gc.collect()
            
def decode_password(pwd):
    return base64.b64decode(pwd).decode("utf-8")

def encode_password(pwd):
    return base64.b64encode(pwd.encode('ascii'))

@app.get("/update_extract_status/{file_name}")
async def update_extract_status(
    request: Request,
    file_name: str,
    uri: str = None,
    userName: str = None,
    password: str = None,
    database: str = None
):
    """Stream updates on extract status for a given file name."""
    async def generate():
        status = ''
        
        if password is not None and password != "null":
            decoded_password = decode_password(password)
        else:
            decoded_password = None

        url = uri
        if url and " " in url:
            url= url.replace(" ","+")
        credentials= Neo4jCredentials(uri=url, userName=userName, password=decoded_password, database=database)
        graph = create_graph_database_connection(credentials)
        graphDb_data_Access = graphDBdataAccess(graph)
        while True:
            try:
                if await request.is_disconnected():
                    logging.info(" SSE Client disconnected")
                    break
                # get the current status of document node
                
                else:
                    result = graphDb_data_Access.get_current_status_document_node(file_name)
                    if len(result) > 0:
                        status = json.dumps({'fileName':file_name, 
                        'status':result[0]['Status'],
                        'processingTime':result[0]['processingTime'],
                        'nodeCount':result[0]['nodeCount'],
                        'relationshipCount':result[0]['relationshipCount'],
                        'model':result[0]['model'],
                        'total_chunks':result[0]['total_chunks'],
                        'fileSize':result[0]['fileSize'],
                        'processed_chunk':result[0]['processed_chunk'],
                        'fileSource':result[0]['fileSource'],
                        'chunkNodeCount' : result[0]['chunkNodeCount'],
                        'chunkRelCount' : result[0]['chunkRelCount'],
                        'entityNodeCount' : result[0]['entityNodeCount'],
                        'entityEntityRelCount' : result[0]['entityEntityRelCount'],
                        'communityNodeCount' : result[0]['communityNodeCount'],
                        'communityRelCount' : result[0]['communityRelCount'],
                        'token_usage' : result[0]['token_usage'],
                        'embedding_model' : result[0]['embedding_model']
                        })
                    yield status
            except asyncio.CancelledError:
                logging.info("SSE Connection cancelled")
    
    return EventSourceResponse(generate(),ping=60)

@app.post("/delete_document_and_entities")
async def delete_document_and_entities(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    filenames=Form(),
    source_types=Form(),
    deleteEntities=Form()
):
    """Delete documents and their entities from the graph database."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        graphDb_data_Access = graphDBdataAccess(graph)
        files_list_size = await asyncio.to_thread(graphDb_data_Access.delete_file_from_graph, filenames, source_types, deleteEntities, MERGED_DIR, credentials.uri)
        message = f"Deleted {files_list_size} documents with entities from database"
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'delete_document_and_entities','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'filenames':filenames,'deleteEntities':deleteEntities,
                            'source_types':source_types, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',message=message)
    except Exception as e:
        job_status = "Failed"
        message=f"Unable to delete document {filenames}"
        error_message = str(e)
        logging.exception(f'{message}:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()

@app.get('/document_status/{file_name}')
async def get_document_status(file_name, url, userName, password, database):
    """Get the status of a document in the graph database."""
    decoded_password = decode_password(password)
   
    try:
        credentials= Neo4jCredentials(uri=url, userName=userName, password=decoded_password, database=database)
        graph = create_graph_database_connection(credentials)
        graphDb_data_Access = graphDBdataAccess(graph)
        result = graphDb_data_Access.get_current_status_document_node(file_name)
        if len(result) > 0:
            status = {'fileName':file_name, 
                'status':result[0]['Status'],
                'processingTime':result[0]['processingTime'],
                'nodeCount':result[0]['nodeCount'],
                'relationshipCount':result[0]['relationshipCount'],
                'model':result[0]['model'],
                'total_chunks':result[0]['total_chunks'],
                'fileSize':result[0]['fileSize'],
                'processed_chunk':result[0]['processed_chunk'],
                'fileSource':result[0]['fileSource'],
                'chunkNodeCount' : result[0]['chunkNodeCount'],
                'chunkRelCount' : result[0]['chunkRelCount'],
                'entityNodeCount' : result[0]['entityNodeCount'],
                'entityEntityRelCount' : result[0]['entityEntityRelCount'],
                'communityNodeCount' : result[0]['communityNodeCount'],
                'communityRelCount' : result[0]['communityRelCount'],
                'token_usage' : result[0]['token_usage'],
                'embedding_model' : result[0]['embedding_model']
                }
        else:
            status = {'fileName':file_name, 'status':'Failed'}
        logging.info(f'Result of document status in refresh : {result}')
        return create_api_response('Success',message="",file_name=status)
    except Exception as e:
        message="Unable to get the document status"
        error_message = str(e)
        logging.exception(f'{message}:{error_message}')
        return create_api_response('Failed',message=message)
    
@app.post("/cancelled_job")
async def cancelled_job(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    filenames=Form(None),
    source_types=Form(None)
):
    """Cancel a running job for the given filenames and source types."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        result = manually_cancelled_job(graph, filenames, source_types, MERGED_DIR, credentials.uri)
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'cancelled_job','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'filenames':filenames,
                            'source_types':source_types, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',message=result)
    except Exception as e:
        job_status = "Failed"
        message="Unable to cancelled the running job"
        error_message = str(e)
        logging.exception(f'Exception in cancelling the running job:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()

@app.post("/populate_graph_schema")
async def populate_graph_schema(
    input_text=Form(None),
    model=Form(None),
    is_schema_description_checked=Form(None),
    is_local_storage=Form(None),
    email=Form(None)
):
    """Populate the graph schema from input text."""
    try:
        start = time.time()
        result = populate_graph_schema_from_text(input_text, model, is_schema_description_checked, is_local_storage)
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'populate_graph_schema', 'model':model, 'is_schema_description_checked':is_schema_description_checked, 'input_text':input_text, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',data=result)
    except Exception as e:
        job_status = "Failed"
        message="Unable to get the schema from text"
        error_message = str(e)
        logging.exception(f'Exception in getting the schema from text:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()
        
@app.post("/get_unconnected_nodes_list")
async def get_unconnected_nodes_list(credentials: Neo4jCredentials = Depends(get_neo4j_credentials)):
    """Get the list of unconnected nodes in the graph database."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        graphDb_data_Access = graphDBdataAccess(graph)
        nodes_list, total_nodes = graphDb_data_Access.list_unconnected_nodes()
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'get_unconnected_nodes_list','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',data=nodes_list,message=total_nodes)
    except Exception as e:
        job_status = "Failed"
        message="Unable to get the list of unconnected nodes"
        error_message = str(e)
        logging.exception(f'Exception in getting list of unconnected nodes:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()
        
@app.post("/delete_unconnected_nodes")
async def delete_orphan_nodes(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    unconnected_entities_list=Form()
):
    """Delete unconnected (orphan) nodes from the graph database."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        graphDb_data_Access = graphDBdataAccess(graph)
        result = graphDb_data_Access.delete_unconnected_nodes(unconnected_entities_list)
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'delete_unconnected_nodes','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database,'unconnected_entities_list':unconnected_entities_list, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',data=result,message="Unconnected entities delete successfully")
    except Exception as e:
        job_status = "Failed"
        message="Unable to delete the unconnected nodes"
        error_message = str(e)
        logging.exception(f'Exception in delete the unconnected nodes:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()
        
@app.post("/get_duplicate_nodes")
async def get_duplicate_nodes(credentials: Neo4jCredentials = Depends(get_neo4j_credentials)):
    """Get the list of duplicate nodes in the graph database."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        graphDb_data_Access = graphDBdataAccess(graph)
        nodes_list, total_nodes = graphDb_data_Access.get_duplicate_nodes_list()
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'get_duplicate_nodes','db_url':credentials.uri,'userName':credentials.userName, 'database':credentials.database, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',data=nodes_list, message=total_nodes)
    except Exception as e:
        job_status = "Failed"
        message="Unable to get the list of duplicate nodes"
        error_message = str(e)
        logging.exception(f'Exception in getting list of duplicate nodes:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()
        
@app.post("/merge_duplicate_nodes")
async def merge_duplicate_nodes(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    duplicate_nodes_list=Form()
):
    """Merge duplicate nodes in the graph database."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        graphDb_data_Access = graphDBdataAccess(graph)
        result = graphDb_data_Access.merge_duplicate_nodes(duplicate_nodes_list)
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'merge_duplicate_nodes','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database,
                            'duplicate_nodes_list':duplicate_nodes_list, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',data=result,message="Duplicate entities merged successfully")
    except Exception as e:
        job_status = "Failed"
        message="Unable to merge the duplicate nodes"
        error_message = str(e)
        logging.exception(f'Exception in merge the duplicate nodes:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()
        
@app.post("/drop_create_vector_index")
async def drop_create_vector_index(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    isVectorIndexExist=Form(None),
    embedding_provider=Form(None),
    embedding_model=Form(None)
):
    """Drop and re-create the vector index in the graph database."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        graphDb_data_Access = graphDBdataAccess(graph)
        result = graphDb_data_Access.drop_create_vector_index(isVectorIndexExist, embedding_provider, embedding_model)
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'drop_create_vector_index', 'db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database,
                            'isVectorIndexExist':isVectorIndexExist, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',message=result)
    except Exception as e:
        job_status = "Failed"
        message="Unable to drop and re-create vector index with correct dimesion as per application configuration"
        error_message = str(e)
        logging.exception(f'Exception into drop and re-create vector index with correct dimesion as per application configuration:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()
        
@app.post("/retry_processing")
async def retry_processing(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    file_name=Form(),
    retry_condition=Form()
):
    """Set status to retry for a given file name and condition."""
    try:
        start = time.time()
        graph = create_graph_database_connection(credentials)
        # chunks = execute_graph_query(graph,QUERY_TO_GET_CHUNKS,params={"filename":file_name})
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'retry_processing', 'db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'filename':file_name,'retry_condition':retry_condition,
                            'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        await asyncio.to_thread(set_status_retry, graph,file_name,retry_condition)
        return create_api_response('Success',message=f"Status set to Ready to Reprocess for filename : {file_name}")
    except Exception as e:
        job_status = "Failed"
        message="Unable to set status to Retry"
        error_message = str(e)
        logging.exception(f'{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect()    

@app.post('/metric')
async def calculate_metric(
    question: str = Form(),
    context: str = Form(),
    answer: str = Form(),
    model: str = Form(),
    mode: str = Form(),
    embedding_provider: str = Form(None),
    embedding_model: str = Form(None)
):
    """Calculate RAGAS metrics for a given question, context, and answer."""
    try:
        start = time.time()
        context_list = [str(item).strip() for item in json.loads(context)] if context else []
        answer_list = [str(item).strip() for item in json.loads(answer)] if answer else []
        mode_list = [str(item).strip() for item in json.loads(mode)] if mode else []

        result = await asyncio.to_thread(
            get_ragas_metrics, question, context_list, answer_list, model, embedding_provider, embedding_model
        )
        if result is None or "error" in result:
            return create_api_response(
                'Failed',
                message='Failed to calculate evaluation metrics.',
                error=result.get("error", "Ragas evaluation returned null")
            )
        data = {mode: {metric: result[metric][i] for metric in result} for i, mode in enumerate(mode_list)}
        end = time.time()
        elapsed_time = end - start
        json_obj = {'api_name':'metric', 'question':question, 'context':context, 'answer':answer, 'model':model,'mode':mode,
                            'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}'}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success', data=data)
    except Exception as e:
        logging.exception(f"Error while calculating evaluation metrics: {e}")
        return create_api_response(
            'Failed',
            message="Error while calculating evaluation metrics",
            error=str(e)
        )
    finally:
        gc.collect()
       

@app.post('/additional_metrics')
async def calculate_additional_metrics(question: str = Form(),
                                        context: str = Form(),
                                        answer: str = Form(),
                                        reference: str = Form(),
                                        model: str = Form(),
                                        mode: str = Form(),
                                        embedding_provider: str = Form(None),
                                        embedding_model: str = Form(None)
):
   try:
       context_list = [str(item).strip() for item in json.loads(context)] if context else []
       answer_list = [str(item).strip() for item in json.loads(answer)] if answer else []
       mode_list = [str(item).strip() for item in json.loads(mode)] if mode else []
       result = await get_additional_metrics(question, context_list,answer_list, reference, model, embedding_provider, embedding_model)
       if result is None or "error" in result:
           return create_api_response(
               'Failed',
               message='Failed to calculate evaluation metrics.',
               error=result.get("error", "Ragas evaluation returned null")
           )
       data = {mode: {metric: result[i][metric] for metric in result[i]} for i, mode in enumerate(mode_list)}
       return create_api_response('Success', data=data)
   except Exception as e:
       logging.exception(f"Error while calculating evaluation metrics: {e}")
       return create_api_response(
           'Failed',
           message="Error while calculating evaluation metrics",
           error=str(e)
       )
   finally:
       gc.collect()

@app.post("/fetch_chunktext")
async def fetch_chunktext(
   credentials: Neo4jCredentials = Depends(get_neo4j_credentials),document_name: str = Form(),page_no: int = Form(1)
):
   try:
       start = time.time()
       result = await asyncio.to_thread(
           get_chunktext_results,
           credentials,
           document_name=document_name,
           page_no=page_no
       )
       end = time.time()
       elapsed_time = end - start
       json_obj = {
           'api_name': 'fetch_chunktext',
           'db_url': credentials.uri,
           'userName': credentials.userName,
           'database': credentials.database,
           'document_name': document_name,
           'page_no': page_no,
           'logging_time': formatted_time(datetime.now(timezone.utc)),
           'elapsed_api_time': f'{elapsed_time:.2f}',
           'email': credentials.email
       }
       logger.log_struct(json_obj, "INFO")
       return create_api_response('Success', data=result, message=f"Total elapsed API time {elapsed_time:.2f}")
   except Exception as e:
       job_status = "Failed"
       message = "Unable to get chunk text response"
       error_message = str(e)
       logging.exception(f'Exception in fetch_chunktext: {error_message}')
       return create_api_response(job_status, message=message, error=error_message)
   finally:
       gc.collect()


@app.post("/backend_connection_configuration")
async def backend_connection_configuration():
    try:
        start = time.time()
        uri = get_value_from_env("NEO4J_URI")
        username= get_value_from_env("NEO4J_USERNAME")
        database= get_value_from_env("NEO4J_DATABASE")
        password= get_value_from_env("NEO4J_PASSWORD")
        gcs_cache = get_value_from_env("GCS_FILE_CACHE","False","bool")
        if all([uri, username, database, password]):
            graph = Neo4jGraph()
            logging.info(f'login connection status of object: {graph}')
            if graph is not None:
                graph_connection = True        
                result = await asyncio.to_thread(connection_check_and_get_vector_dimensions, graph, database, None, uri)
                result['gcs_file_cache'] = gcs_cache
                result['uri'] = uri
                result['database'] = database
                end = time.time()
                elapsed_time = end - start
                result['api_name'] = 'backend_connection_configuration'
                result['elapsed_api_time'] = f'{elapsed_time:.2f}'
                result['graph_connection'] = f'{graph_connection}',
                result['connection_from'] = 'backendAPI'
                logger.log_struct(result, "INFO")
                return create_api_response('Success',message="Backend connection successful",data=result)
        else:
            graph_connection = False
            return create_api_response('Success',message="Backend connection is not successful",data=graph_connection)
    except Exception as e:
        graph_connection = False
        job_status = "Failed"
        message="Unable to connect backend DB"
        error_message = str(e)
        logging.exception(f'{error_message}')
        return create_api_response(job_status, message=message, error=error_message.rstrip('.') + ', or fill from the login dialog.', data=graph_connection)
    finally:
        gc.collect()
    
@app.post("/schema_visualization")
async def get_schema_visualization(credentials: Neo4jCredentials = Depends(get_neo4j_credentials)):
    try:
        start = time.time()
        result = await asyncio.to_thread(visualize_schema,credentials)
        if result:
            logging.info("Graph schema visualization query successful")
        end = time.time()
        elapsed_time = end - start
        logging.info(f'Schema result from DB: {result}')
        json_obj = {'api_name':'schema_visualization','db_url':credentials.uri, 'userName':credentials.userName, 'database':credentials.database, 'logging_time': formatted_time(datetime.now(timezone.utc)), 'elapsed_api_time':f'{elapsed_time:.2f}','email':credentials.email}
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success', data=result,message=f"Total elapsed API time {elapsed_time:.2f}")
    except Exception as e:
        message="Unable to get schema visualization from neo4j database"
        error_message = str(e)
        logging.info(message)
        logging.exception(f'Exception:{error_message}')
        return create_api_response("Failed", message=message, error=error_message)
    finally:
        gc.collect()



@app.post("/get_token_limits")
async def get_token_limits(credentials: Neo4jCredentials = Depends(get_neo4j_credentials)):
    """
    Returns the remaining daily and monthly token limits for a user, given email and/or uri.
    Only enabled if TRACK_USER_USAGE env variable is set to 'true'.
    """
    job_status = "Success"
    message = "Token limits fetched successfully"
    try:
        if os.environ.get("TRACK_USER_USAGE", "false").strip().lower() != "true":
            message = "Token tracking is not enabled."
            return create_api_response(job_status, data=None, message=message)
        start = time.time()
        limits = get_remaining_token_limits(credentials.email, credentials.uri)
        end = time.time()
        elapsed_time = end - start
        json_obj = {
            'api_name': 'get_token_limits',
            'db_url': credentials.uri,
            'email': credentials.email,
            'logging_time': formatted_time(datetime.now(timezone.utc)),
            'elapsed_api_time': f'{elapsed_time:.2f}'
        }
        logger.log_struct(json_obj, "INFO")
        return create_api_response(job_status, data=limits, message=message)
    except Exception as e:
        job_status = "Failed"
        error_message = str(e)
        message = "Unable to fetch token limits"
        logger.log_struct({'api_name': 'get_token_limits', 'db_url': credentials.uri, 'email': credentials.email, 'error_message': error_message, 'logging_time': formatted_time(datetime.now(timezone.utc))}, "ERROR")
        logging.exception(f'Exception in get_token_limits: {error_message}')
        return create_api_response(job_status, message=message, error=error_message)

@app.post("/fetch_embedding_model")
async def fetch_embedding_model(credentials: Neo4jCredentials = Depends(get_neo4j_credentials)):
    """Fetch available embedding models for a given provider."""
    try:
        start = time.time()
        result = await asyncio.to_thread(get_user_embedding_model, credentials.email, credentials.uri)
        end = time.time()
        elapsed_time = end - start
        json_obj = {
            'api_name':'fetch_embedding_model',
            'db_url': credentials.uri,
            'email': credentials.email,
            'logging_time': formatted_time(datetime.now(timezone.utc)),
            'elapsed_api_time':f'{elapsed_time:.2f}'
            }
        logger.log_struct(json_obj, "INFO")
        return create_api_response('Success',data=result)
    except Exception as e:
        job_status = "Failed"
        message="Unable to fetch embedding models"
        error_message = str(e)
        logging.exception(f'Exception in fetch_embedding_model:{error_message}')
        return create_api_response(job_status, message=message, error=error_message)
    finally:
        gc.collect() 

@app.post("/change_embedding_model")
async def change_embedding_model(
    credentials: Neo4jCredentials = Depends(get_neo4j_credentials),
    embedding_provider=Form(None),
    embedding_model=Form(None)
):
    """Change the embedding model for a user."""
    try:
        start_time = time.time()
        result = await asyncio.to_thread(change_user_embedding_model, credentials.email, credentials.uri, embedding_provider, embedding_model)
        if result.get("status") == "Failed":
            return create_api_response(
                status="Failed",
                message=result.get("message", "Failed to change embedding model."),
                error=result.get("message", "Failed to change embedding model.")
            )
        message = "Embedding model changed successfully."
        change_index = result.get("change_index")
        if change_index:
            create_vector_fulltext_indexes(credentials, embedding_provider, embedding_model)
            message += " Vector index was dropped and recreated."
            
        elapsed_time = time.time() - start_time
        json_obj = {
            'api_name':'change_embedding_model',
            'db_url': credentials.uri,
            'email': credentials.email,
            'embedding_provider': embedding_provider,
            'embedding_model': embedding_model,
            'logging_time': formatted_time(datetime.now(timezone.utc)),
            'elapsed_api_time':f'{elapsed_time:.2f}'
            }
        logger.log_struct(json_obj, "INFO")
        return create_api_response(
            status="Success",
            message=message,
            data={"embedding_provider": result.get("new_embedding_provider"),
                  "embedding_model": result.get("new_embedding_model"),
                  "embedding_dimension": result.get("new_dimension"),
                  "change_index": change_index}
        )
    except Exception as e:
        logging.exception(f'Exception in change_embedding_model:{e}')
        return create_api_response("Failed", message=f"An unexpected error occurred: {str(e)}", error=str(e))
    finally:
        gc.collect()

if __name__ == "__main__":
    uvicorn.run(app,timeout_keep_alive=150)
