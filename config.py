
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Supabase configuration
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")

# AI configuration
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")

# Crawler configuration
MAX_CRAWL_PAGES = int(os.getenv("MAX_CRAWL_PAGES", "50"))
CRAWL_DELAY_SECONDS = float(
    os.getenv("CRAWL_DELAY_SECONDS", "1.0")
)
USER_AGENT = os.getenv(
    "USER_AGENT", "InternalLinkBot/1.0"
)

# Matching configuration
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "384"))
SIMILARITY_THRESHOLD = float(
    os.getenv("SIMILARITY_THRESHOLD", "0.72")
)
TOP_K_CANDIDATES = int(
    os.getenv("TOP_K_CANDIDATES", "5")
)
