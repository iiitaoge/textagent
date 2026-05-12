"""Utility functions for PDF processing, text splitting, and vector store management."""

import logging
import os
import shutil
import tempfile
from typing import Optional

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from config import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    EMBEDDING_DEVICE,
    EMBEDDING_MODEL,
    SEPARATORS,
    VECTORSTORE_DIR,
)

logger = logging.getLogger(__name__)

_embeddings_instance: Optional[HuggingFaceEmbeddings] = None


def get_embeddings() -> HuggingFaceEmbeddings:
    """Load the embedding model (cached as module-level singleton)."""
    global _embeddings_instance
    if _embeddings_instance is None:
        _embeddings_instance = HuggingFaceEmbeddings(
            model_name=EMBEDDING_MODEL,
            model_kwargs={"device": EMBEDDING_DEVICE},
        )
    return _embeddings_instance


def extract_text_from_pdf(pdf_bytes: bytes) -> Optional[list[dict]]:
    """Extract text from raw PDF bytes.

    Returns a list of dicts with 'page' (1-indexed) and 'text' keys,
    or None if extraction fails.
    """
    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(pdf_bytes)
            tmp_path = tmp.name

        reader = PdfReader(tmp_path)
        pages = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if text and text.strip():
                pages.append({"page": i + 1, "text": text})

        return pages if pages else None
    except (ValueError, RuntimeError, OSError) as e:
        logger.error("PDF 读取失败：%s", e)
        return None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def split_text_with_metadata(pages: list[dict], filename: str) -> list[Document]:
    """Split extracted pages into LangChain Documents with source metadata."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        length_function=len,
        separators=SEPARATORS,
    )
    documents: list[Document] = []
    for page_info in pages:
        chunks = splitter.split_text(page_info["text"])
        for chunk in chunks:
            documents.append(
                Document(
                    page_content=chunk,
                    metadata={"source": filename, "page": page_info["page"]},
                )
            )
    return documents


def load_vectorstore(embeddings: HuggingFaceEmbeddings) -> Optional[FAISS]:
    """Load an existing FAISS vector store from disk."""
    index_path = os.path.join(VECTORSTORE_DIR, "index.faiss")
    pkl_path = os.path.join(VECTORSTORE_DIR, "index.pkl")

    if not (os.path.exists(index_path) and os.path.exists(pkl_path)):
        return None

    try:
        return FAISS.load_local(
            VECTORSTORE_DIR,
            embeddings,
            allow_dangerous_deserialization=True,
        )
    except (ValueError, RuntimeError, FileNotFoundError) as e:
        logger.warning("向量库加载失败，将重新创建：%s", e)
        return None


def create_or_update_vectorstore(
    documents: list[Document],
    embeddings: HuggingFaceEmbeddings,
    existing: Optional[FAISS] = None,
) -> FAISS:
    """Create a new FAISS vector store or add documents to an existing one."""
    os.makedirs(VECTORSTORE_DIR, exist_ok=True)

    if existing is None:
        existing = load_vectorstore(embeddings)

    if existing is None:
        vectorstore = FAISS.from_documents(documents, embeddings)
    else:
        existing.add_documents(documents)
        vectorstore = existing

    vectorstore.save_local(VECTORSTORE_DIR)
    return vectorstore


def rebuild_vectorstore(
    file_documents: dict[str, list[Document]],
    embeddings: HuggingFaceEmbeddings,
) -> Optional[FAISS]:
    """Rebuild the entire vectorstore from per-file document lists."""
    all_docs = [doc for docs in file_documents.values() for doc in docs]
    if not all_docs:
        clear_vectorstore()
        return None
    os.makedirs(VECTORSTORE_DIR, exist_ok=True)
    vs = FAISS.from_documents(all_docs, embeddings)
    vs.save_local(VECTORSTORE_DIR)
    return vs


def clear_vectorstore() -> None:
    """Delete the persisted vector store from disk."""
    if os.path.exists(VECTORSTORE_DIR):
        shutil.rmtree(VECTORSTORE_DIR)
