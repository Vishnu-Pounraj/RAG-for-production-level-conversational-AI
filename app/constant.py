
VALID_FILES = (".pdf", ".docx", ".ppt", ".pptx", ".xlsx", ".txt")

# Chat status & fallback constants
SUCCESS_CODE = 200
ERROR_CODE = 500
THROTTLE_ERROR_CODE = 503
ERROR_MESSAGE = "An error occurred while processing your request. Please try again later."
THROTTLE_ERROR_MESSAGE = "The service is currently busy. Please try again in a moment."
EMPTY_PROMPT = "Ask validated question..."
MONGO_DB_NAME = "gateway_rag"
CHAT_HISTORY_COLLECTION = "StudentData"
AI_CONVERSATIONS_COLLECTION = "ai_conversations"
ASSESSMENTS_COLLECTION = "assessments"
USER_PROFILES_COLLECTION = "user_profiles"
ROADMAPS_COLLECTION = "roadmaps"
ROADMAP_PROGRESS_COLLECTION = "roadmap_progress"
COURSE_CATALOG_COLLECTION = "course_catalog"
LOCAL_STORE_PATH = "./data/learning_store.json"
ROADMAPS_DIR = "./data/roadmaps"

# Guardrail & language constants
ALLOWED_LANGUAGES = {"english"}
SUPPORTED_LANGUAGES_TEXT = "English"
UNIDENTIFIED_LANGUAGES = {"gibberish", "unknown", "unidentified"}
MAX_QUERY_CHARS = 5000
GIBBERISH_BLOCK_MESSAGE = "I couldn't understand your message. Please rephrase your question clearly."
BLOCKED_LANGUAGE_MESSAGE = "Sorry, I am currently unable to assist in"
TOKEN_LIMIT_MESSAGE = "Your message is too long. Please shorten your question and try again."

# Chroma DB
CHROMA_DIRS = "./chroma_db"
CHROMA_TENANT = "my_rag_tenant"
CHROMA_DB = "my_rag_db"
CHROMA_COLLECTIONS = "vk_collection_v0"


# web scrapping 

TITLE_TAGS = ["title", "h1", "h2", "h3"]
MAIN_CONTENT = ["main", "article","body","section","p", "div", "ul", "ol", "li"]
LINK_TAGS=["a"]
DECOMPOSE_TAGS=["script","style","nav","footer","header","aside","noscript","iframe"]