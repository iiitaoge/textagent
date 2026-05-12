"""Vector search tools exposed to agents via OpenAI function calling."""

from typing import Optional

from langchain_community.vectorstores import FAISS

from config import (
    DEDUP_OVERLAP_THRESHOLD,
    MAX_TOOL_RESULT_LENGTH,
    MMR_FETCH_K_MULTIPLIER,
    MMR_LAMBDA_MULT,
)

# ---------------------------------------------------------------------------
# Tool schema definitions (passed to OpenAI's `tools` parameter)
# ---------------------------------------------------------------------------

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_documents",
            "description": (
                "在已上传的学术文献向量库中进行语义搜索，"
                "返回与查询最相关的文本段落及来源信息（文件名、页码）。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索查询文本",
                    },
                    "k": {
                        "type": "integer",
                        "description": "返回的文本块数量（默认 3）",
                        "default": 3,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_by_topic",
            "description": (
                "按主题在文献库中搜索，使用 MMR 算法确保结果多样性，"
                "适合宽泛的主题探索。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "要搜索的主题关键词",
                    },
                    "k": {
                        "type": "integer",
                        "description": "返回的文本块数量（默认 5）",
                        "default": 5,
                    },
                },
                "required": ["topic"],
            },
        },
    },
]

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

SHINGLE_SIZE = 3


def _char_shingles(text: str, n: int = SHINGLE_SIZE) -> set[str]:
    """Character n-grams — works for Chinese (no spaces) and English alike."""
    text = text.strip()
    if len(text) < n:
        return {text} if text else set()
    return {text[i : i + n] for i in range(len(text) - n + 1)}


def _deduplicate(results: list) -> list:
    """Remove near-duplicate results using character-level shingle overlap."""
    unique: list = []
    unique_shingles: list[set[str]] = []
    for doc in results:
        shingles = _char_shingles(doc.page_content)
        is_dup = False
        for u_sh in unique_shingles:
            overlap = len(shingles & u_sh)
            total = min(len(shingles), len(u_sh))
            if total > 0 and overlap / total > DEDUP_OVERLAP_THRESHOLD:
                is_dup = True
                break
        if not is_dup:
            unique.append(doc)
            unique_shingles.append(shingles)
    return unique


def _format_results(results: list) -> str:
    """Format search results with source metadata for agent consumption."""
    if not results:
        return "未找到相关内容。"
    parts: list[str] = []
    for i, doc in enumerate(results, 1):
        source = doc.metadata.get("source", "未知来源")
        page = doc.metadata.get("page", "?")
        parts.append(
            f"[结果 {i}] 来源：{source}，第 {page} 页\n{doc.page_content}"
        )
    text = "\n\n---\n\n".join(parts)
    if len(text) > MAX_TOOL_RESULT_LENGTH:
        text = text[:MAX_TOOL_RESULT_LENGTH] + "\n\n[结果过长，已截断]"
    return text


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------


def search_documents(
    vectorstore: Optional[FAISS], query: str, k: int = 3
) -> str:
    if vectorstore is None:
        return "错误：向量库未初始化，请先上传文献。"
    results = vectorstore.similarity_search(query, k=k)
    return _format_results(_deduplicate(results))


def search_by_topic(
    vectorstore: Optional[FAISS], topic: str, k: int = 5
) -> str:
    if vectorstore is None:
        return "错误：向量库未初始化，请先上传文献。"
    results = vectorstore.max_marginal_relevance_search(
        topic,
        k=k,
        fetch_k=k * MMR_FETCH_K_MULTIPLIER,
        lambda_mult=MMR_LAMBDA_MULT,
    )
    return _format_results(_deduplicate(results))


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------


def execute_tool(
    tool_name: str, arguments: dict, vectorstore: Optional[FAISS]
) -> str:
    """Route a function-call tool invocation to its implementation."""
    dispatch = {
        "search_documents": lambda args: search_documents(vectorstore, **args),
        "search_by_topic": lambda args: search_by_topic(vectorstore, **args),
    }
    handler = dispatch.get(tool_name)
    if handler is None:
        return f"未知工具：{tool_name}"
    try:
        return handler(arguments)
    except Exception as e:
        return f"工具执行出错：{e}"
