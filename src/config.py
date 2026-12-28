import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]
GROQ_API_KEY = os.environ["GROQ_API_KEY"]
LLM_BASE_URL = os.environ["LLM_BASE_URL"]
LLM_MODEL    = os.environ["LLM_MODEL"]
EMBED_MODEL  = os.environ["EMBED_MODEL"]
EMBED_DIM    = int(os.environ["EMBED_DIM"])

CHUNK_TOKENS   = 250
CHUNK_OVERLAP  = 50
TOP_K_RETRIEVE = 50
TOP_K_CONTEXT  = 5
RRF_K          = 60
REFUSE_SCORE = 1.8   # Step 11-3: refuse if the best reranker score (MiniLM logit) is below this
SQL_DATABASE_URL = os.environ["SQL_DATABASE_URL"]   # Step 13: read-only user for LLM-written SQL