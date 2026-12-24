import os
import logging
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Locate root directory and load .env file
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
env_file = ROOT_DIR / ".env"

if env_file.is_file():
    load_dotenv(dotenv_path=env_file, override=False)
else:
    load_dotenv(override=False)


def get_gemini_api_key() -> Optional[str]:
    """
    Retrieves the Multimodal Gemini Vision API Key.
    Checks GEMINI_API_KEY, falling back to VISION_LLM_API_KEY or MULTIMODAL_API_KEY.
    """
    key = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("VISION_LLM_API_KEY")
        or os.getenv("MULTIMODAL_API_KEY")
    )
    if key and key.strip():
        return key.strip()
    return None


GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:3000")
ENABLE_LOCAL_CV = os.getenv("ENABLE_LOCAL_CV", "false").strip().lower() == "true"


def is_local_cv_enabled() -> bool:
    """Dynamically checks whether local PyTorch/YOLOv8/EasyOCR CV models are enabled."""
    return os.getenv("ENABLE_LOCAL_CV", "false").strip().lower() == "true"
