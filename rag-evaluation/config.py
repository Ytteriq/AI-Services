"""
Configuration module for RAG Evaluation and Guardrails Experiment.

All sensitive API keys and secrets should be loaded from environment variables
or a local .env file. Never commit real credentials to source control.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Base paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"

# Load local .env if available
load_dotenv(BASE_DIR / ".env")

# ==========================================
# 1. LLM Provider Configuration
# ==========================================
# Supported providers: "groq", "openai", "google", "anthropic"
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "").strip().lower()
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()

# Optional separate LLM Judge configuration (leaves blank to inherit generation settings)
JUDGE_PROVIDER = os.getenv("JUDGE_PROVIDER", "").strip().lower()
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "").strip()
JUDGE_API_KEY = os.getenv("JUDGE_API_KEY", "").strip()

# ==========================================
# 2. Embedding & Vector Index Configuration
# ==========================================
# Local embedding model (runs completely offline via SentenceTransformers)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
FAISS_INDEX_PATH = BASE_DIR / "faiss_index"

# Retrieval parameters
TOP_K = int(os.getenv("TOP_K", "4"))
# Minimum cosine similarity score threshold (0.0 to 1.0) for context sufficiency filtering
RETRIEVAL_SIMILARITY_THRESHOLD = float(os.getenv("RETRIEVAL_SIMILARITY_THRESHOLD", "0.35"))

# ==========================================
# 3. LangSmith Tracing Configuration
# ==========================================
LANGSMITH_TRACING = os.getenv("LANGSMITH_TRACING", "false").lower() in ("true", "1", "yes")
LANGSMITH_API_KEY = os.getenv("LANGSMITH_API_KEY", "").strip()
LANGSMITH_PROJECT = os.getenv("LANGSMITH_PROJECT", "rag-evaluation-guardrails")
LANGSMITH_ENDPOINT = os.getenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")

if LANGSMITH_TRACING and LANGSMITH_API_KEY:
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = LANGSMITH_API_KEY
    os.environ["LANGCHAIN_PROJECT"] = LANGSMITH_PROJECT
    os.environ["LANGCHAIN_ENDPOINT"] = LANGSMITH_ENDPOINT

# ==========================================
# 4. Guardrails & Validation Configuration
# ==========================================
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "2"))
MIN_CONTEXT_CHARS = int(os.getenv("MIN_CONTEXT_CHARS", "100"))
MAX_QUESTION_LENGTH = int(os.getenv("MAX_QUESTION_LENGTH", "1000"))
MIN_QUESTION_LENGTH = int(os.getenv("MIN_QUESTION_LENGTH", "3"))

# Calibrated minimum judge grounding score required to pass (0.0 to 1.0)
MIN_GROUNDING_SCORE = float(os.getenv("MIN_GROUNDING_SCORE", "0.8"))

# Fallback message when context is insufficient or retries fail
SAFE_FALLBACK_ANSWER = (
    "I could not find enough information in the available company policy documents "
    "to answer this question reliably. Please contact the appropriate company representative "
    "for clarification."
)
