import os
import re
import uuid
import zipfile
import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Optional


class FallbackTextSplitter:
    """Lightweight fast character text splitter matching LangChain behavior."""
    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 150):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split_text(self, text: str) -> List[str]:
        if not text:
            return []
        chunks = []
        start = 0
        text_len = len(text)

        while start < text_len:
            end = start + self.chunk_size
            if end >= text_len:
                chunks.append(text[start:])
                break
            
            break_point = text.rfind("\n\n", start, end)
            if break_point == -1 or break_point <= start:
                break_point = text.rfind(". ", start, end)
            if break_point == -1 or break_point <= start:
                break_point = text.rfind(" ", start, end)
            if break_point == -1 or break_point <= start:
                break_point = end

            chunks.append(text[start:break_point].strip())
            start = max(start + 1, break_point - self.chunk_overlap)

        return [c for c in chunks if c]


class DocumentProcessor:
    """
    Handles file ingestion (PDF, DOCX, TXT, MD), text extraction,
    text chunking via LangChain or FallbackTextSplitter,
    and vector database indexing for RAG retrieval.
    """

    def __init__(self, upload_dir: str = "uploads", vector_db_dir: str = "vector_db"):
        self.upload_dir = upload_dir
        self.vector_db_dir = vector_db_dir
        os.makedirs(self.upload_dir, exist_ok=True)
        os.makedirs(self.vector_db_dir, exist_ok=True)

        self.processed_documents: Dict[str, Dict[str, Any]] = {}

    def extract_text(self, file_path: str) -> str:
        """Extracts plain text from PDF, DOCX, TXT, or MD files."""
        ext = os.path.splitext(file_path)[1].lower()

        if ext in [".txt", ".md"]:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()

        elif ext == ".pdf":
            try:
                import pypdf
                reader = pypdf.PdfReader(file_path)
                text_parts = []
                for page in reader.pages:
                    extracted = page.extract_text()
                    if extracted:
                        text_parts.append(extracted)
                if text_parts:
                    return "\n\n".join(text_parts)
            except Exception:
                pass
            
            # Fallback PDF stream regex extractor
            with open(file_path, "rb") as f:
                content = f.read().decode("latin1", errors="ignore")
                text_matches = re.findall(r"\((.*?)\)", content)
                return " ".join(text_matches)

        elif ext == ".docx":
            # Attempt 1: python-docx
            try:
                import docx
                doc = docx.Document(file_path)
                text = "\n\n".join([p.text for p in doc.paragraphs if p.text.strip()])
                if text:
                    return text
            except Exception:
                pass

            # Attempt 2: Built-in Zip & XML Parser (Zero dependencies)
            try:
                with zipfile.ZipFile(file_path) as z:
                    xml_content = z.read('word/document.xml')
                    tree = ET.fromstring(xml_content)
                    paragraphs = []
                    for p in tree.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p'):
                        texts = [node.text for node in p.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t') if node.text]
                        if texts:
                            paragraphs.append("".join(texts))
                    return "\n\n".join(paragraphs)
            except Exception as e:
                raise ValueError(f"Unable to extract text from DOCX file: {e}")

        else:
            raise ValueError(f"Unsupported file format: {ext}")

    def process_file(self, file_path: str, original_filename: str) -> Dict[str, Any]:
        """
        Ingests a document file, extracts text, chunks it using LangChain or FallbackTextSplitter,
        and prepares context retriever structures.
        """
        file_id = str(uuid.uuid4())[:8]
        raw_text = self.extract_text(file_path)

        if not raw_text or not raw_text.strip():
            raise ValueError("The uploaded document contains no extractable text.")

        chunks = None
        try:
            from langchain_text_splitters import RecursiveCharacterTextSplitter
            from langchain_core.documents import Document
            
            langchain_doc = Document(
                page_content=raw_text,
                metadata={"source": original_filename, "file_id": file_id}
            )
            text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=1000,
                chunk_overlap=150,
                separators=["\n\n", "\n", ". ", " ", ""]
            )
            chunks_objs = text_splitter.split_documents([langchain_doc])
            chunks = [c.page_content for c in chunks_objs]
        except Exception:
            pass

        if not chunks:
            splitter = FallbackTextSplitter(chunk_size=1000, chunk_overlap=150)
            chunks = splitter.split_text(raw_text)

        doc_data = {
            "file_id": file_id,
            "filename": original_filename,
            "file_path": file_path,
            "raw_text": raw_text,
            "char_count": len(raw_text),
            "word_count": len(raw_text.split()),
            "chunk_count": len(chunks),
            "chunks": chunks
        }

        self.processed_documents[file_id] = doc_data
        return doc_data

    def get_relevant_chunks(self, file_id: str, query: str = "", top_k: int = 5) -> List[str]:
        """
        Retrieves top relevant text chunks for RAG quiz generation.
        """
        if file_id not in self.processed_documents:
            raise ValueError(f"Document ID {file_id} not found.")

        doc_data = self.processed_documents[file_id]
        chunks = doc_data["chunks"]

        if not chunks:
            return []

        if not query or not query.strip():
            if len(chunks) <= top_k:
                return chunks
            step = len(chunks) / top_k
            return [chunks[int(i * step)] for i in range(top_k)]

        query_words = set(query.lower().split())
        scored_chunks = []

        for idx, chunk in enumerate(chunks):
            chunk_lower = chunk.lower()
            score = sum(chunk_lower.count(word) for word in query_words)
            scored_chunks.append((score, idx, chunk))

        scored_chunks.sort(key=lambda x: x[0], reverse=True)
        top_chunks = [c[2] for c in scored_chunks[:top_k]]

        if scored_chunks[0][0] == 0:
            step = len(chunks) / top_k
            return [chunks[int(i * step)] for i in range(min(top_k, len(chunks)))]

        return top_chunks

    def get_document(self, file_id: str) -> Optional[Dict[str, Any]]:
        return self.processed_documents.get(file_id)
