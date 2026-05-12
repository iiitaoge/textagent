"""Configuration constants for the academic literature review system."""

# Text splitting
CHUNK_SIZE = 1500
CHUNK_OVERLAP = 50
SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", " ", ""]

# Embedding model — Chinese-optimized
EMBEDDING_MODEL = "BAAI/bge-base-zh-v1.5"
EMBEDDING_DEVICE = "cpu"

# Vector search
VECTORSTORE_DIR = "./faiss_db"
MMR_FETCH_K_MULTIPLIER = 3
MMR_LAMBDA_MULT = 0.5
DEDUP_OVERLAP_THRESHOLD = 0.7
MAX_TOOL_RESULT_LENGTH = 8000

# Agent
MAX_AGENT_ITERATIONS = 16
SOFT_LIMIT_TOOL_CALLS = 6
MAX_FEEDBACK_ROUNDS = 2
LLM_TEMPERATURE = 0.7

# Multi-turn context
MAX_CONTEXT_TURNS = 3
MAX_CONTEXT_CHARS = 2000

# PDF
MAX_PDF_SIZE_MB = 50
