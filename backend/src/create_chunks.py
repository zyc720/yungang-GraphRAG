import logging
import re
from langchain_core.documents import Document
from langchain_neo4j import Neo4jGraph
from langchain_text_splitters import TokenTextSplitter

from src.document_sources.youtube import get_calculated_timestamps, get_chunks_with_timestamps

logging.basicConfig(format="%(asctime)s - %(message)s", level="INFO")


class CreateChunksofDocument:
    """
    Class to handle splitting a list of documents (pages) into smaller chunks.
    """

    def __init__(self, pages: list[Document], graph: Neo4jGraph):
        """
        Initialize the chunk creator.

        Args:
            pages (list[Document]): List of langchain Document objects representing pages.
            graph (Neo4jGraph): Neo4j graph connection object.
        """
        self.pages = pages
        self.graph = graph
        self.skipped_reference_paragraphs = 0
        self.in_reference_section = False

    def _split_text_into_paragraphs(self, text: str) -> list[str]:
        normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")
        blocks = re.split(r"\n\s*\n+", normalized_text)
        paragraphs = []
        for block in blocks:
            lines = [re.sub(r"[ \t]+", " ", line).strip() for line in block.split("\n")]
            lines = [line for line in lines if line]
            current_paragraph = []
            for line in lines:
                current_paragraph.append(line)
                if self._is_paragraph_boundary(line):
                    paragraphs.append(" ".join(current_paragraph).strip())
                    current_paragraph = []
            if current_paragraph:
                paragraphs.append(" ".join(current_paragraph).strip())
        return [paragraph for paragraph in paragraphs if paragraph]

    def _is_paragraph_boundary(self, line: str) -> bool:
        if re.search(r"[。！？!?；;]([”’』」）\)])?$", line):
            return True
        if len(line) <= 30 and not re.search(r"[，,、]$", line):
            return True
        return False

    def _is_reference_or_note_paragraph(self, paragraph: str) -> bool:
        normalized = paragraph.strip()
        if not normalized:
            return True
        if re.match(r"^[①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳]\s*", normalized):
            return True
        if re.match(r"^(\[\d{1,3}\]|\(\d{1,3}\)|（\d{1,3}）)\s*", normalized):
            return True
        return False

    def _is_reference_section_heading(self, paragraph: str) -> bool:
        normalized = paragraph.strip()
        return bool(re.match(r"^(参考文献|注释|附注|脚注|Notes?|References?)\s*[:：]?$", normalized, re.IGNORECASE))

    def _is_late_document_page(self, metadata: dict | None) -> bool:
        if not metadata:
            return False
        page_number = metadata.get("page_number")
        total_pages = metadata.get("total_pages")
        if page_number is None or total_pages is None:
            return False
        return page_number >= max(1, total_pages - 1)

    def _match_top_level_heading(self, text: str) -> str | None:
        normalized = text.strip()
        match = re.match(r"^([一二三四五六七八九十百]+[、.．]\s*[^。！？!?；;\n]{1,40})", normalized)
        if not match:
            return None
        return match.group(1).strip()

    def _match_second_level_heading(self, text: str) -> str | None:
        normalized = text.strip()
        match = re.match(r"^(\d{1,2}[、.．]\s*[^。！？!?；;\n]{1,40})", normalized)
        if not match:
            return None
        return match.group(1).strip()

    def _strip_heading_prefix(self, text: str, heading: str | None) -> str:
        normalized = text.strip()
        if heading and normalized.startswith(heading):
            return normalized[len(heading):].strip()
        return normalized

    def _collect_paragraph_records(self, text_splitter: TokenTextSplitter, max_paragraph_chars: int) -> list[dict]:
        paragraph_records = []
        first_metadata = self.pages[0].metadata

        if 'page' in first_metadata:
            total_pages = len(self.pages)
            page_documents = [
                (document, {'page_number': index + 1, 'total_pages': total_pages})
                for index, document in enumerate(self.pages)
            ]
        else:
            page_documents = [(document, document.metadata) for document in self.pages]

        for document, metadata in page_documents:
            is_late_page = self._is_late_document_page(metadata)
            for paragraph in self._split_text_into_paragraphs(document.page_content):
                if is_late_page and self._is_reference_section_heading(paragraph):
                    self.in_reference_section = True
                    self.skipped_reference_paragraphs += 1
                    continue
                if self.in_reference_section or (is_late_page and self._is_reference_or_note_paragraph(paragraph)):
                    self.skipped_reference_paragraphs += 1
                    continue
                paragraph_doc = Document(page_content=paragraph, metadata=metadata or {})
                if len(paragraph) > max_paragraph_chars:
                    split_docs = text_splitter.split_documents([paragraph_doc])
                    paragraph_records.extend(
                        {'text': split_doc.page_content, 'metadata': split_doc.metadata}
                        for split_doc in split_docs
                    )
                else:
                    paragraph_records.append({'text': paragraph, 'metadata': metadata or {}})

        return paragraph_records

    def _metadata_for_outline_chunk(
        self,
        records: list[dict],
        title: str,
        level: str,
    ) -> dict:
        metadata = dict(records[0].get('metadata') or {}) if records else {}
        page_numbers = [
            record.get('metadata', {}).get('page_number')
            for record in records
            if record.get('metadata', {}).get('page_number') is not None
        ]
        if page_numbers:
            metadata['page_number'] = min(page_numbers)
            metadata['page_start'] = min(page_numbers)
            metadata['page_end'] = max(page_numbers)
        metadata['chunk_strategy'] = 'outline'
        metadata['outline_title'] = title
        metadata['outline_level'] = level
        return metadata

    def _make_outline_documents(
        self,
        text: str,
        metadata: dict,
        text_splitter: TokenTextSplitter,
        max_outline_chars: int,
    ) -> list[Document]:
        normalized_text = text.strip()
        if not normalized_text:
            return []
        document = Document(page_content=normalized_text, metadata=metadata)
        if len(normalized_text) <= max_outline_chars:
            return [document]
        split_documents = text_splitter.split_documents([document])
        for split_index, split_document in enumerate(split_documents, start=1):
            split_document.metadata = {
                **split_document.metadata,
                'chunk_strategy': 'outline',
                'outline_split_index': split_index,
                'outline_split_total': len(split_documents),
            }
        return split_documents

    def _records_to_text(self, records: list[dict], skip_heading: str | None = None) -> str:
        paragraphs = []
        for index, record in enumerate(records):
            text = record.get('text', '').strip()
            if index == 0 and skip_heading:
                text = self._strip_heading_prefix(text, skip_heading)
            if text:
                paragraphs.append(text)
        return "\n\n".join(paragraphs)

    def _split_documents_by_outline(
        self,
        text_splitter: TokenTextSplitter,
        max_paragraph_chars: int,
        max_outline_chars: int,
    ) -> list[Document]:
        paragraph_records = self._collect_paragraph_records(text_splitter, max_paragraph_chars)
        if not paragraph_records:
            return []

        top_sections = []
        preface_records = []
        current_top = None
        current_sub = None

        for record in paragraph_records:
            text = record['text'].strip()
            top_heading = self._match_top_level_heading(text)
            if top_heading:
                current_top = {'title': top_heading, 'records': [record], 'subsections': []}
                top_sections.append(current_top)
                current_sub = None
                continue

            if current_top is None:
                preface_records.append(record)
                continue

            second_heading = self._match_second_level_heading(text)
            if second_heading:
                current_sub = {'title': second_heading, 'records': [record]}
                current_top['subsections'].append(current_sub)
                continue

            if current_sub is not None:
                current_sub['records'].append(record)
            else:
                current_top['records'].append(record)

        if len(top_sections) < 2:
            return []

        outline_chunks = []
        attached_preface = False
        for top_section in top_sections:
            title = top_section['title']
            parent_intro_text = self._records_to_text(top_section['records'], skip_heading=title)
            parent_intro_records = top_section['records']

            if top_section['subsections']:
                for subsection_index, subsection in enumerate(top_section['subsections']):
                    chunk_records = []
                    text_parts = [title]
                    if preface_records and not attached_preface:
                        chunk_records.extend(preface_records)
                        text_parts.append(self._records_to_text(preface_records))
                        attached_preface = True
                    if subsection_index == 0 and parent_intro_text:
                        chunk_records.extend(parent_intro_records)
                        text_parts.append(parent_intro_text)
                    chunk_records.extend(subsection['records'])
                    text_parts.append(self._records_to_text(subsection['records']))
                    chunk_text = "\n\n".join(part for part in text_parts if part)
                    metadata = self._metadata_for_outline_chunk(
                        chunk_records or subsection['records'],
                        f"{title} -> {subsection['title']}",
                        'subsection',
                    )
                    outline_chunks.extend(
                        self._make_outline_documents(chunk_text, metadata, text_splitter, max_outline_chars)
                    )
                continue

            chunk_records = []
            text_parts = []
            if preface_records and not attached_preface:
                chunk_records.extend(preface_records)
                text_parts.append(self._records_to_text(preface_records))
                attached_preface = True
            chunk_records.extend(top_section['records'])
            text_parts.append(self._records_to_text(top_section['records']))
            metadata = self._metadata_for_outline_chunk(chunk_records, title, 'section')
            chunk_text = "\n\n".join(part for part in text_parts if part)
            outline_chunks.extend(
                self._make_outline_documents(chunk_text, metadata, text_splitter, max_outline_chars)
            )

        return outline_chunks

    def _split_document_by_paragraph(
        self,
        document: Document,
        text_splitter: TokenTextSplitter,
        max_paragraph_chars: int,
        metadata: dict | None = None,
    ) -> list[Document]:
        paragraph_documents = []
        is_late_page = self._is_late_document_page(metadata)
        for paragraph in self._split_text_into_paragraphs(document.page_content):
            if is_late_page and self._is_reference_section_heading(paragraph):
                self.in_reference_section = True
                self.skipped_reference_paragraphs += 1
                continue
            if self.in_reference_section or (is_late_page and self._is_reference_or_note_paragraph(paragraph)):
                self.skipped_reference_paragraphs += 1
                continue
            paragraph_doc = Document(page_content=paragraph, metadata=metadata or {})
            if len(paragraph) > max_paragraph_chars:
                paragraph_documents.extend(text_splitter.split_documents([paragraph_doc]))
            else:
                paragraph_documents.append(paragraph_doc)
        return paragraph_documents

    def split_file_into_chunks(self, token_chunk_size: int, chunk_overlap: int, email: str):
        """
        Split a list of documents (pages) into outline-aware chunks.

        Args:
            token_chunk_size (int): Number of tokens per chunk.
            chunk_overlap (int): Number of tokens to overlap between chunks.
            email (str): User email for tracking context. Local extraction does not limit chunk count.

        Returns:
            list[Document]: List of langchain Document chunks.
        """
        logging.info("Split file into smaller chunks")
        self.skipped_reference_paragraphs = 0
        self.in_reference_section = False
        text_splitter = TokenTextSplitter(chunk_size=token_chunk_size, chunk_overlap=chunk_overlap)
        max_paragraph_chars = max(token_chunk_size * 20, 2000)
        max_outline_chars = max(token_chunk_size * 80, 4000)
        chunks = []
        first_metadata = self.pages[0].metadata

        if 'page' in first_metadata:
            # PDF or paginated document
            chunks = self._split_documents_by_outline(text_splitter, max_paragraph_chars, max_outline_chars)
            if chunks:
                logging.info('Using outline-based chunking; total outline chunks: %d', len(chunks))
            else:
                total_pages = len(self.pages)
                for i, document in enumerate(self.pages):
                    page_number = i + 1
                    chunks.extend(
                        self._split_document_by_paragraph(
                            document,
                            text_splitter,
                            max_paragraph_chars,
                            metadata={'page_number': page_number, 'total_pages': total_pages},
                        )
                    )
        elif 'length' in first_metadata:
            # YouTube transcript or similar
            if len(self.pages) == 1 or (len(self.pages) > 1 and self.pages[1].page_content.strip() == ''):
                match = re.search(r'(?:v=)([0-9A-Za-z_-]{11})\s*', self.pages[0].metadata.get('source', ''))
                youtube_id = match.group(1) if match else None
                chunks_without_time_range = text_splitter.split_documents([self.pages[0]])
                if youtube_id:
                    chunks = get_calculated_timestamps(chunks_without_time_range, youtube_id)
                else:
                    chunks = chunks_without_time_range
            else:
                chunks_without_time_range = text_splitter.split_documents(self.pages)
                chunks = get_chunks_with_timestamps(chunks_without_time_range)
        else:
            chunks = self._split_documents_by_outline(text_splitter, max_paragraph_chars, max_outline_chars)
            if chunks:
                logging.info('Using outline-based chunking; total outline chunks: %d', len(chunks))
            else:
                logging.info("No outline headings found for pages, proceeding with paragraph-aware chunking")
                for document in self.pages:
                    chunks.extend(
                        self._split_document_by_paragraph(
                            document,
                            text_splitter,
                            max_paragraph_chars,
                            metadata=document.metadata,
                        )
                    )

        if self.skipped_reference_paragraphs:
            logging.info('Filtered reference/note paragraphs: %d', self.skipped_reference_paragraphs)
        logging.info('Total chunks created: %d', len(chunks))

        return chunks
