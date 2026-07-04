import { NvlOptions } from '@neo4j-nvl/base';
import { GraphType, OptionType, PatternOption } from '../types';
import { getDateTime, getDescriptionForChatMode } from './Utils';
import chatbotmessages from '../assets/ChatbotMessages.json';
import schemaExamples from '../assets/newSchema.json';
export const APP_SOURCES =
  import.meta.env.VITE_REACT_APP_SOURCES && import.meta.env.VITE_REACT_APP_SOURCES !== ''
    ? (import.meta.env.VITE_REACT_APP_SOURCES?.split(',') as string[])
    : ['s3', 'local', 'wiki', 'youtube', 'web'];

export const llms = import.meta.env?.VITE_LLM_MODELS?.trim()
  ? (import.meta.env.VITE_LLM_MODELS.split(',') as string[])
  : [
      'gemini_3.5_flash',
      'openai_gpt_5.5',
      'openai_gpt_5.4_mini',
      'gemini_3.1_pro_preview',
      'diffbot',
      'groq_llama3.1_8b',
      'anthropic_claude_4.7_opus',
      'anthropic_claude_4.5_haiku',
      'llama4_maverick',
      'bedrock_nova_pro_v1',
      'fireworks_deepseek_v4_flash',
      'fireworks_qwen3_6',
      'fireworks_gpt_oss',
      'fireworks_kimi_k2p6',
      'fireworks_glm_5.1',
    ];

export const prodllms = import.meta.env.VITE_LLM_MODELS_PROD?.trim()
  ? (import.meta.env.VITE_LLM_MODELS_PROD.split(',') as string[])
  : ['gemini_3.5_flash', 'openai_gpt_5.4_mini', 'diffbot', 'anthropic_claude_4.5_haiku'];

export const chatModeLables = {
  vector: 'vector',
  graph: 'graph',
  'graph+vector': 'graph_vector',
  fulltext: 'fulltext',
  'graph+vector+fulltext': 'graph_vector_fulltext',
  'entity search+vector': 'entity_vector',
  unavailableChatMode: '选择文件时聊天模式不可用',
  selected: '已选择',
  'global search+vector+fulltext': 'global_vector',
};
export const chatModeReadableLables: Record<string, string> = {
  vector: '向量',
  graph: '图谱',
  graph_vector: '图谱+向量',
  fulltext: '全文',
  graph_vector_fulltext: '图谱+向量+全文',
  entity_vector: '实体搜索+向量',
  unavailableChatMode: '选择文件时聊天模式不可用',
  selected: '已选择',
  global_vector: '全局搜索+向量+全文',
};
export const chatModes = import.meta.env?.VITE_CHAT_MODES?.trim()
  ? import.meta.env.VITE_CHAT_MODES?.split(',').map((mode: string) => ({
      mode: mode.trim(),
      description: getDescriptionForChatMode(mode.trim()),
    }))
  : [
      {
        mode: chatModeLables.vector,
        description: '使用向量索引对文本块进行语义相似性搜索。',
      },
      {
        mode: chatModeLables.graph,
        description: '将文本转换为 Cypher 查询，从图数据库中精确检索数据。',
      },
      {
        mode: chatModeLables['graph+vector'],
        description: '结合向量索引和图连接，进行上下文增强的语义搜索。',
      },
      {
        mode: chatModeLables.fulltext,
        description: '使用全文索引对文本块进行快速关键词搜索。',
      },
      {
        mode: chatModeLables['graph+vector+fulltext'],
        description: '整合向量、图谱和全文索引，提供全面的搜索结果。',
      },
      {
        mode: chatModeLables['entity search+vector'],
        description: '使用向量索引对实体节点进行高度相关的实体搜索。',
      },
      {
        mode: chatModeLables['global search+vector+fulltext'],
        description: '使用向量和全文索引对社区节点进行准确、上下文感知的全局搜索。',
      },
    ];

export const chunkSize = import.meta.env.VITE_CHUNK_SIZE ? Number(import.meta.env.VITE_CHUNK_SIZE) : 1 * 1024 * 1024;
export const tokenchunkSize = import.meta.env.VITE_TOKENS_PER_CHUNK
  ? Number(import.meta.env.VITE_TOKENS_PER_CHUNK)
  : 100;
export const chunkOverlap = import.meta.env.VITE_CHUNK_OVERLAP ? Number(import.meta.env.VITE_CHUNK_OVERLAP) : 20;
export const chunksToCombine = import.meta.env.VITE_CHUNK_TO_COMBINE
  ? Number(import.meta.env.VITE_CHUNK_TO_COMBINE)
  : 1;
export const defaultTokenChunkSizeOptions = [50, 100, 200, 400, 1000];
export const defaultChunkOverlapOptions = [10, 20, 30, 40, 50];
export const defaultChunksToCombineOptions = [1];

export interface EmbeddingModelOption {
  provider: string;
  model: string;
  dimension: number;
  label: string;
  value: string;
}

export const embeddingModels: EmbeddingModelOption[] = [
  {
    provider: 'openai',
    model: 'text-embedding-3-large',
    dimension: 3072,
    label: 'OpenAI text-embedding-3-large',
    value: 'openai-text-embedding-3-large',
  },
  {
    provider: 'openai',
    model: 'text-embedding-3-small',
    dimension: 1536,
    label: 'OpenAI text-embedding-3-small',
    value: 'openai-text-embedding-3-small',
  },
  {
    provider: 'openai',
    model: 'text-embedding-ada-002',
    dimension: 1536,
    label: 'OpenAI text-embedding-ada-002',
    value: 'openai-text-embedding-ada-002',
  },
  {
    provider: 'gemini',
    model: 'gemini-embedding-001',
    dimension: 3072,
    label: 'Gemini gemini-embedding-001',
    value: 'gemini-gemini-embedding-001',
  },
  {
    provider: 'gemini',
    model: 'text-embedding-005',
    dimension: 768,
    label: 'Gemini text-embedding-005',
    value: 'gemini-text-embedding-005',
  },
  {
    provider: 'titan',
    model: 'amazon.titan-embed-text-v2:0',
    dimension: 1024,
    label: 'Titan amazon.titan-embed-text-v2:0',
    value: 'titan-amazon.titan-embed-text-v2:0',
  },
  {
    provider: 'titan',
    model: 'amazon.titan-embed-text-v1',
    dimension: 1536,
    label: 'Titan amazon.titan-embed-text-v1',
    value: 'titan-amazon.titan-embed-text-v1',
  },
  {
    provider: 'sentence-transformer',
    model: 'all-MiniLM-L6-v2',
    dimension: 384,
    label: 'Sentence Transformer all-MiniLM-L6-v2',
    value: 'sentence-transformer-all-MiniLM-L6-v2',
  },
];
export const DEFAULT_EMBEDDING_MODEL: EmbeddingModelOption = {
  provider: 'sentence-transformer',
  model: 'all-MiniLM-L6-v2',
  dimension: 384,
  label: 'Sentence Transformer all-MiniLM-L6-v2',
  value: 'sentence-transformer-all-MiniLM-L6-v2',
};

export const timeperpage = import.meta.env.VITE_TIME_PER_PAGE ? Number(import.meta.env.VITE_TIME_PER_PAGE) : 50;
export const timePerByte = 0.2;
export const largeFileSize = import.meta.env.VITE_LARGE_FILE_SIZE
  ? Number(import.meta.env.VITE_LARGE_FILE_SIZE)
  : 5 * 1024 * 1024;

export const tooltips = {
  generateGraph: '从选中的文件生成图谱',
  deleteFile: '选择一个或多个文件以删除',
  showGraph: '预览生成的图谱',
  bloomGraph: '在 Bloom 中可视化图谱',
  deleteSelectedFiles: '要删除的文件',
  previewGraphSelectedFiles: '要预览图谱的文件',
  documentation: '文档',
  github: 'GitHub 问题反馈',
  theme: '浅色/深色模式',
  settings: '实体图谱提取设置',
  chat: '开始对话',
  sources: '上传文件',
  deleteChat: '删除',
  maximise: '最大化',
  copy: '复制到剪贴板',
  copied: '已复制',
  stopSpeaking: '停止朗读',
  textTospeech: '文本转语音',
  createSchema: '从文本定义模式',
  useExistingSchema: '从数据库获取模式',
  clearChat: '清空对话历史',
  continue: '继续',
  clearGraphSettings: '清除已配置的图谱模式',
  applySettings: '应用图谱模式',
  openChatPopout: '聊天',
  downloadChat: '下载对话',
  visualizeGraph: '可视化图谱模式',
  additionalInstructions: '分析模式提取指令',
  predinedSchema: '预定义模式',
  dataImporterJson: '数据导入器 JSON',
};
export const PRODMODELS = ['gemini_3.5_flash', 'openai_gpt_5.4_mini', 'diffbot', 'anthropic_claude_4.5_haiku'];
export const modelTooltipMap: Record<string, string> = {
  'gemini_3.5_flash': 'gemini-3.5-flash',
};
export const buttonCaptions = {
  exploreGraphWithBloom: '查看图谱',
  showPreviewGraph: '预览图谱',
  deleteFiles: '删除文件',
  generateGraph: '生成图谱',
  dropzoneSpan: '文档、图片、非结构化文本',
  youtube: 'Youtube',
  gcs: 'GCS',
  amazon: 'Amazon S3',
  noLables: '数据库中未找到标签',
  dropYourCreds: '将 Neo4j 凭证文件拖放到此处',
  analyze: '分析文本以提取图谱模式',
  connect: '连接',
  disconnect: '断开连接',
  submit: '提交',
  connectToNeo4j: '连接到 Neo4j',
  cancel: '取消',
  details: '详情',
  continueSettings: '继续',
  clearSettings: '清除模式',
  ask: '提问',
  applyGraphSchema: '应用',
  provideAdditionalInstructions: '为实体提取提供处理配置',
  analyzeInstructions: '分析指令',
  helpInstructions: '提供具体的实体提取指令，例如聚焦关键主题。',
  importDropzoneSpan: 'JSON 文档',
};

export const POST_PROCESSING_JOBS: { title: string; description: string }[] = [
  {
    title: 'materialize_text_chunk_similarities',
    description: `此选项优化知识图谱中不同信息片段（文本块）之间的连接。通过利用 k-近邻算法和相似度阈值（KNN_MIN_SCORE 为 0.8），该流程识别并链接具有高度语义相似性的文本块，从而实现更互联、更具洞察力的知识表示，提供更准确和相关的搜索结果。`,
  },
  {
    title: 'enable_hybrid_search_and_fulltext_search_in_bloom',
    description: `此选项优化知识图谱中的搜索能力。它会在数据库标签上重建全文索引，确保更快、更高效地检索信息。这对于大型知识图谱特别有益，因为它能显著加快基于关键词的搜索并提升整体查询性能。`,
  },
  {
    title: 'materialize_entity_similarities',
    description: `通过生成捕捉语义含义的数值表示（嵌入向量）来增强实体分析。这有助于聚类相似实体、识别重复项以及执行基于相似性的搜索等任务。`,
  },
  {
    title: 'enable_communities',
    description: '在实体之间启用社区创建，以使用 GraphRAG 功能进行本地和全局搜索。',
  },
  {
    title: 'graph_schema_consolidation',
    description: '此选项使用 LLM 对大型图谱模式进行整合，将大量节点标签和关系类型合并为更少、更相关的类别，并将其应用于已提取和现有的图谱。',
  },
];
export const RETRY_OPIONS = [
  'start_from_beginning',
  'delete_entities_and_start_from_beginning',
  'start_from_last_processed_position',
];
export const batchSize: number = Number(import.meta.env.VITE_BATCH_SIZE ?? '2');

// Graph Constants
export const document = `+ [docs]`;

export const chunks = `+ collect { MATCH p=(c)-[:NEXT_CHUNK]-() RETURN p } // chunk-chain
+ collect { MATCH p=(c)-[:SIMILAR]-() RETURN p } // similar-chunks`;

export const entities = `+ collect { OPTIONAL MATCH (c:Chunk)-[:HAS_ENTITY]->(e), p=(e)-[*0..1]-(:!Chunk) RETURN p}`;

export const docEntities = `+ [docs] 
+ collect { MATCH (c:Chunk)-[:HAS_ENTITY]->(e), p=(e)--(:!Chunk) RETURN p }`;

export const docChunks = `+[chunks]
+collect {MATCH p=(c)-[:FIRST_CHUNK]-() RETURN p} //first chunk
+ collect { MATCH p=(c)-[:NEXT_CHUNK]-() RETURN p } // chunk-chain
+ collect { MATCH p=(c)-[:SIMILAR]-() RETURN p } // similar-chunk`;

export const chunksEntities = `+ collect { MATCH p=(c)-[:NEXT_CHUNK]-() RETURN p } // chunk-chain

+ collect { MATCH p=(c)-[:SIMILAR]-() RETURN p } // similar-chunks
//chunks with entities
+ collect { OPTIONAL MATCH p=(c:Chunk)-[:HAS_ENTITY]->(e)-[*0..1]-(:!Chunk) RETURN p }`;

export const docChunkEntities = `+[chunks]
+collect {MATCH p=(c)-[:FIRST_CHUNK]-() RETURN p} //first chunk
+ collect { MATCH p=(c)-[:NEXT_CHUNK]-() RETURN p } // chunk-chain
+ collect { MATCH p=(c)-[:SIMILAR]-() RETURN p } // similar-chunks
//chunks with entities
+ collect { OPTIONAL MATCH p=(c:Chunk)-[:HAS_ENTITY]->(e)-[*0..1]-(:!Chunk) RETURN p }`;

export const nvlOptions: NvlOptions = {
  allowDynamicMinZoom: true,
  disableWebGL: true,
  maxZoom: 3,
  minZoom: 0.05,
  relationshipThreshold: 0.55,
  useWebGL: false,
  instanceId: 'graph-preview',
  initialZoom: 1,
};

export const queryMap: {
  Document: string;
  Chunks: string;
  Entities: string;
  DocEntities: string;
  DocChunks: string;
  ChunksEntities: string;
  DocChunkEntities: string;
} = {
  Document: 'document',
  Chunks: 'chunks',
  Entities: 'entities',
  DocEntities: 'docEntities',
  DocChunks: 'docChunks',
  ChunksEntities: 'chunksEntities',
  DocChunkEntities: 'docChunkEntities',
};

// export const graphQuery: string = queryMap.DocChunkEntities;
export const graphView: OptionType[] = [
  { label: '词汇图谱', value: queryMap.DocChunks },
  { label: '实体图谱', value: queryMap.Entities },
  { label: '知识图谱', value: queryMap.DocChunkEntities },
];

export const intitalGraphType = (isGDSActive: boolean): GraphType[] => {
  return isGDSActive
    ? ['DocumentChunk', 'Entities', 'Communities'] // GDS is active, include communities
    : ['DocumentChunk', 'Entities']; // GDS is inactive, exclude communities
};

export const graphLabels = {
  showGraphView: 'showGraphView',
  chatInfoView: 'chatInfoView',
  generateGraph: '已生成的图谱',
  inspectGeneratedGraphFrom: '查看图谱来源',
  document: '文档',
  chunk: '文本块',
  documentChunk: '文档文本块',
  entities: '实体',
  resultOverview: '结果概览',
  totalNodes: '节点总数',
  noEntities: '未找到实体',
  selectCheckbox: '请至少选择一个复选框以查看图谱',
  totalRelationships: '关系总数',
  nodeSize: 30,
  docChunk: '文档 & 文本块',
  community: '社区',
  noNodesRels: '无节点和关系',
  neighborView: 'neighborView',
  chunksInfo: '每次可视化 50 个文本块',
  showSchemaView: 'showSchemaView',
  renderSchemaGraph: '数据库模式的图谱',
  generatedGraphFromUserSchema: '用户自定义模式生成的图谱',
};

export const RESULT_STEP_SIZE = 25;

export const connectionLabels = {
  notConnected: '未连接',
  graphDataScience: '图数据科学',
  graphDatabase: '图数据库',
  greenStroke: 'green',
  redStroke: 'red',
};

export const getDefaultMessage = () => {
  return [{ ...chatbotmessages.listMessages[0], datetime: getDateTime() }];
};

export const appLabels = {
  ownSchema: '或自定义模式',
  predefinedSchema: '选择预定义模式',
  chunkingConfiguration: '选择分块配置',
  graphPatternTuple: '图谱模式',
  selectedPatterns: '已选择的模式',
  dataImporterSchema: '来自数据导入器的模式',
};

export const LLMDropdownLabel = {
  disabledModels: '已禁用的模型在开发版本中可用。在以下环境获取更多模型：',
  devEnv: '开发环境',
};
export const getDefaultSchemaExamples = () => {
  return schemaExamples.map((example) => ({
    label: example.schema,
    value: JSON.stringify(example.triplet),
  }));
};

export function mergeNestedObjects(objects: Record<string, Record<string, number>>[]) {
  return objects.reduce((merged, obj) => {
    for (const key in obj) {
      if (!merged[key]) {
        merged[key] = {};
      }
      for (const innerKey in obj[key]) {
        merged[key][innerKey] = obj[key][innerKey];
      }
    }
    return merged;
  }, {});
}
export function getStoredSchema() {
  const storedSchemas = localStorage.getItem('selectedSchemas');
  if (storedSchemas) {
    const parsedSchemas = JSON.parse(storedSchemas);
    return parsedSchemas.selectedOptions;
  }
  return [];
}
export const metricsinfo: Record<string, string> = {
  faithfulness: '评估答案准确反映所提供信息的程度',
  answer_relevancy: "评估答案与用户问题的相关程度",
  rouge_score: '评估生成答案与参考答案逐字匹配的程度',
  semantic_score: '评估生成答案对参考答案含义的理解程度',
  context_entity_recall: '评估生成答案与检索上下文中共同出现的实体召回率',
};
export const EXPIRATION_DAYS = 3;
export const SKIP_AUTH = (import.meta.env.VITE_SKIP_AUTH ?? 'true') == 'true';

export const sourceOptions: PatternOption[] = [{ label: 'Person', value: 'Person' }];
export const typeOptions: PatternOption[] = [{ label: 'WORKS_FOR', value: 'WORKS_FOR' }];
export const targetOptions: PatternOption[] = [{ label: 'Company', value: 'Company' }];

export const LOCAL_KEYS = {
  source: 'customSourceOptions',
  type: 'customTypeOptions',
  target: 'customTargetOptions',
};
