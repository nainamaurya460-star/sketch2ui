"""
Phase 2: Hybrid Multimodal Vision-LLM Reasoning Engine
Location: app/services/multimodal_service.py
"""
import os
import json
import logging
from typing import List, Dict, Any, Optional
import httpx
from app.core.config import get_gemini_api_key, GEMINI_MODEL

logger = logging.getLogger(__name__)

COLOR_MAP = {
    "button": "bg-rose-500",
    "checkbox": "bg-amber-500",
    "heading": "bg-purple-500",
    "image": "bg-emerald-500",
    "image_placeholder": "bg-emerald-500",
    "brandheader": "bg-emerald-500",
    "heroimage": "bg-emerald-500",
    "label": "bg-indigo-500",
    "link": "bg-pink-500",
    "footerlink": "bg-pink-500",
    "paragraph": "bg-blue-500",
    "radiobutton": "bg-orange-500",
    "select": "bg-teal-500",
    "textbox": "bg-cyan-500",
    "input_field": "bg-cyan-500",
    "card": "bg-amber-500",
    "container": "bg-slate-500",
}

SYSTEM_INSTRUCTION = (
    "You are a Senior UI/UX Designer & Frontend Engineer. Analyze this hand-drawn UI wireframe and "
    "transform it into a cohesive, realistic, production-ready SaaS interface AST—never raw wireframe skeletons.\n"
    "Follow these design rules:\n"
    "1. Detect overall layout intent: set \"page_intent\" to one of \"login\", \"signup\", \"dashboard\", or \"landing\".\n"
    "2. Semantic image/logo classification: When a sketch contains an \"IMAGE\" box, mountain icon, or emblem at the top "
    "of a card or form, classify it as {\"type\": \"BrandHeader\", \"context\": \"auth_logo\", \"brand_name\": \"...\"}. "
    "When a sketch contains a wide image/media block, classify it as {\"type\": \"HeroImage\", \"context\": \"banner\", \"caption\": \"...\"}. "
    "Never emit raw empty placeholder boxes.\n"
    "3. Realistic microcopy inference: Pair primary headings with a concise, helpful \"subtitle\" when missing "
    "(e.g., for \"Welcome Back\", add \"subtitle\": \"Sign in to continue to your account\").\n"
    "4. Inputs & Labels: Extract every input field with an explicit human-readable \"label\", appropriate \"input_type\" "
    "(email, password, text, tel, number, search), and realistic \"placeholder\" (never merged OCR text).\n"
    "5. Side-by-side grouping: Group horizontal elements (such as Remember Me checkbox + Forgot Password link, or "
    "First Name + Last Name) into a \"row\" object.\n"
    "6. Footer prompts: Extract bottom account/navigation prompts (e.g., \"Don't have an account? Sign Up\") as "
    "{\"type\": \"footer_link\", \"text\": \"Don't have an account?\", \"highlight_text\": \"Sign Up\", \"href\": \"#signup\"}.\n"
    "7. Output strictly valid JSON conforming to the AST Schema. Never invent unrelated placeholder dummy buttons."
)

JSON_PROMPT = """Analyze this hand-drawn UI wireframe image as a Senior UI/UX Designer & Frontend Engineer and produce a realistic, production-ready SaaS UI Abstract Syntax Tree (AST).
You must output ONLY valid, parseable JSON matching the following schema:
{
  "page_intent": "login | signup | dashboard | landing",
  "screen_type": "Authentication | Dashboard | Form | Landing Page",
  "theme": "dark_glassmorphic",
  "screen_meta": {
    "title": "Title of the screen",
    "page_intent": "login",
    "screen_type": "Authentication",
    "theme": "dark_glassmorphic"
  },
  "components": [
    {
      "type": "BrandHeader",
      "context": "auth_logo",
      "brand_name": "Acme Cloud"
    },
    {
      "type": "heading",
      "text": "Welcome Back",
      "subtitle": "Sign in to continue to your account",
      "level": 1
    },
    {
      "type": "text_input",
      "label": "Email Address",
      "placeholder": "you@example.com",
      "input_type": "email"
    },
    {
      "type": "row",
      "elements": [
        {
          "type": "checkbox",
          "label": "Remember me",
          "checked": false
        },
        {
          "type": "link",
          "text": "Forgot Password?",
          "href": "#forgot"
        }
      ]
    },
    {
      "type": "button",
      "text": "SIGN IN",
      "variant": "primary"
    },
    {
      "type": "footer_link",
      "text": "Don't have an account?",
      "highlight_text": "Sign Up",
      "href": "#signup"
    }
  ]
}
For wide banner or hero visuals, use {"type": "HeroImage", "context": "banner", "caption": "Product Overview"}.
Do NOT wrap the output in markdown code blocks. Output purely the JSON object."""


class MultimodalVisionService:
    _instance: Optional["MultimodalVisionService"] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(MultimodalVisionService, cls).__new__(cls)
        return cls._instance

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        client: Optional[Any] = None
    ):
        self._explicit_api_key = api_key
        self.model = model or os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
        self._client = client
        if self._client is None and self.api_key:
            self._init_client()

    @property
    def api_key(self) -> Optional[str]:
        if self._explicit_api_key is not None:
            return self._explicit_api_key
        return get_gemini_api_key()

    @api_key.setter
    def api_key(self, value: Optional[str]):
        self._explicit_api_key = value

    def _init_client(self):
        """Initializes Google GenAI client if available."""
        if not self.api_key:
            return
        try:
            from google import genai
            self._client = genai.Client(api_key=self.api_key)
            logger.info("MultimodalVisionService initialized with Google GenAI client.")
        except Exception as e:
            logger.warning(f"Could not initialize Google GenAI SDK client: {e}. Will use REST HTTP fallback.")
            self._client = None

    def is_available(self) -> bool:
        """Returns True if an API key is configured."""
        key = self.api_key
        if key and str(key).strip():
            logger.info("[INFO] Multimodal Vision Engine Active (Gemini 2.5 Flash)")
            return True
        logger.warning("[WARNING] No Gemini API Key found. Falling back to local YOLO+OCR")
        return False

    def _detect_mime_type(self, image_bytes: bytes) -> str:
        """Determines image MIME type from magic headers."""
        if image_bytes.startswith(b"\x89PNG"):
            return "image/png"
        elif image_bytes.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        elif image_bytes.startswith(b"RIFF") and b"WEBP" in image_bytes[:16]:
            return "image/webp"
        return "image/png"

    def analyze_sketch(self, image_bytes: bytes) -> Dict[str, Any]:
        """
        Multimodal Vision Analysis:
        Sends hand-drawn sketch to Gemini 2.5 Flash / Claude Vision to parse true UI hierarchy.
        Returns strict AST JSON dict containing 'components' and 'screen_meta'.
        Raises ValueError or RuntimeError on configuration/network failure to trigger graceful fallback.
        """
        # Dynamically refresh API key from environment if changed
        current_key = (
            self.api_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("VISION_LLM_API_KEY")
            or os.getenv("MULTIMODAL_API_KEY")
        )
        if not current_key or not str(current_key).strip():
            raise ValueError("No Gemini / Multimodal Vision API key configured in environment.")

        if self._client is None:
            self.api_key = current_key
            self._init_client()

        mime_type = self._detect_mime_type(image_bytes)

        # 1. Primary path: Google GenAI SDK
        if self._client is not None:
            try:
                from google.genai import types
                part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
                config = types.GenerateContentConfig(
                    response_mime_type="application/json",
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.1
                )
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=[part, JSON_PROMPT],
                    config=config
                )
                raw_text = response.text or ""
                return self._parse_and_validate_ast(raw_text)
            except Exception as e:
                logger.warning(f"Google GenAI SDK call failed: {e}. Trying REST API fallback.")

        # 2. Secondary path: Direct Gemini REST HTTP API
        return self._rest_api_call(current_key, image_bytes, mime_type)

    def _rest_api_call(self, api_key: str, image_bytes: bytes, mime_type: str) -> Dict[str, Any]:
        """Direct REST fallback to Google Generative Language API via httpx."""
        import base64
        b64_data = base64.b64encode(image_bytes).decode("utf-8")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={api_key}"

        payload = {
            "system_instruction": {
                "parts": [{"text": SYSTEM_INSTRUCTION}]
            },
            "contents": [
                {
                    "parts": [
                        {
                            "inline_data": {
                                "mime_type": mime_type,
                                "data": b64_data
                            }
                        },
                        {"text": JSON_PROMPT}
                    ]
                }
            ],
            "generationConfig": {
                "response_mime_type": "application/json",
                "temperature": 0.1
            }
        }

        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code != 200:
                raise RuntimeError(f"Gemini API returned HTTP {resp.status_code}: {resp.text}")
            data = resp.json()
            try:
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError) as err:
                raise RuntimeError(f"Malformed Gemini response payload: {data}") from err

            return self._parse_and_validate_ast(raw_text)

    def _parse_and_validate_ast(self, raw_text: str) -> Dict[str, Any]:
        """Cleans potential markdown fences and verifies AST schema compliance."""
        text = (raw_text or "").strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines).strip()

        # Fallback extraction if text contains surrounding explanation or markdown
        if not text.startswith("{"):
            brace_start = text.find("{")
            brace_end = text.rfind("}")
            if brace_start != -1 and brace_end != -1 and brace_end > brace_start:
                text = text[brace_start:brace_end + 1]

        try:
            parsed = json.loads(text)
        except Exception as err:
            logger.warning(f"Failed to parse VLM AST JSON: {err}. Raw response preview: {text[:200]}")
            raise ValueError(f"Malformed VLM JSON response: {err}") from err

        if not isinstance(parsed, dict):
            raise ValueError(f"Expected JSON object AST, got: {type(parsed)}")

        # Ensure required keys exist
        if "components" not in parsed or not isinstance(parsed["components"], list):
            parsed["components"] = []

        if "screen_meta" not in parsed:
            parsed["screen_meta"] = {
                "title": parsed.get("screen_type", "Synthesized Wireframe"),
                "page_intent": parsed.get("page_intent", "login"),
                "screen_type": parsed.get("screen_type", "Authentication"),
                "theme": parsed.get("theme", "dark_glassmorphic")
            }

        if "screen_type" not in parsed:
            parsed["screen_type"] = parsed["screen_meta"].get("screen_type", "Form")

        if "page_intent" not in parsed:
            st = str(parsed.get("screen_type", "")).lower()
            if "dash" in st:
                parsed["page_intent"] = "dashboard"
            elif "land" in st:
                parsed["page_intent"] = "landing"
            elif "sign up" in st or "register" in st:
                parsed["page_intent"] = "signup"
            else:
                parsed["page_intent"] = parsed["screen_meta"].get("page_intent", "login")

        if "theme" not in parsed:
            parsed["theme"] = "dark_glassmorphic"

        return parsed

    def ast_to_detected_elements(self, ast_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Converts semantic AST components into backend DetectedElement schema contracts
        for response consistency across StudioResultView and ComponentInspector.
        """
        components = ast_data.get("components", [])
        elements: List[Dict[str, Any]] = []

        current_y = 40
        card_x = 40
        card_w = 360

        for comp in components:
            c_type = (comp.get("type") or "textbox").lower()

            # Row cluster with side-by-side elements
            if c_type in ["row", "row_cluster"] or comp.get("elements"):
                children = comp.get("elements", [])
                num_children = max(1, len(children))
                col_w = max(50, (card_w - (num_children - 1) * 16) // num_children)

                for c_idx, child in enumerate(children):
                    child_type = (child.get("type") or "textbox").lower()
                    canonical_name = self._map_canonical_name(child_type)
                    child_x = card_x + c_idx * (col_w + 16)
                    child_h = 35 if child_type in ["checkbox", "link"] else 45

                    el_dict = {
                        "name": canonical_name,
                        "class_name": canonical_name,
                        "conf": "99%",
                        "box": [current_y, child_x, current_y + child_h, child_x + col_w],
                        "x1": child_x,
                        "y1": current_y,
                        "x2": child_x + col_w,
                        "y2": current_y + child_h,
                        "w": col_w,
                        "h": child_h,
                        "color": COLOR_MAP.get(canonical_name.lower(), "bg-cyan-500"),
                        "text": child.get("text") or child.get("label"),
                        "label_above": child.get("label") if child_type in ["text_input", "textbox", "input"] else None,
                        "placeholder": child.get("placeholder") or (child.get("text") if child_type in ["text_input", "textbox", "input"] else None),
                        "type": child.get("input_type") or child.get("type"),
                        "variant": child.get("variant", "primary" if child_type == "button" else None)
                    }
                    elements.append(el_dict)

                current_y += 55

            else:
                canonical_name = self._map_canonical_name(c_type)
                if canonical_name == "BrandHeader":
                    el_h, el_w, el_x = 72, 72, card_x + (card_w - 72) // 2
                elif canonical_name == "HeroImage":
                    el_h, el_w, el_x = 160, card_w, card_x
                else:
                    el_h = 40 if c_type in ["heading", "checkbox", "link", "footer_link", "footerlink"] else 50
                    el_w, el_x = card_w, card_x

                el_dict = {
                    "name": canonical_name,
                    "class_name": canonical_name,
                    "conf": "99%",
                    "box": [current_y, el_x, current_y + el_h, el_x + el_w],
                    "x1": el_x,
                    "y1": current_y,
                    "x2": el_x + el_w,
                    "y2": current_y + el_h,
                    "w": el_w,
                    "h": el_h,
                    "color": COLOR_MAP.get(canonical_name.lower(), "bg-cyan-500"),
                    "text": comp.get("text") or comp.get("label") or comp.get("caption") or comp.get("brand_name"),
                    "label_above": comp.get("label") if c_type in ["text_input", "textbox", "input"] else None,
                    "placeholder": comp.get("placeholder") or (comp.get("text") if c_type in ["text_input", "textbox", "input"] else None),
                    "type": comp.get("input_type") or comp.get("type"),
                    "variant": comp.get("variant", "primary" if c_type == "button" else None),
                    "subtitle": comp.get("subtitle"),
                    "context": comp.get("context"),
                    "brand_name": comp.get("brand_name"),
                    "highlight_text": comp.get("highlight_text"),
                    "href": comp.get("href"),
                }
                elements.append(el_dict)
                current_y += el_h + 16

        # Strictly sort elements by top-to-bottom bounding box position: [ymin, xmin, ymax, xmax]
        elements.sort(key=lambda elem: (elem['box'][0], elem['box'][1]))
        return elements

    def _map_canonical_name(self, comp_type: str) -> str:
        """Maps diverse VLM type strings to canonical Sketch2UI component names."""
        ct = comp_type.lower()
        if "brand" in ct:
            return "BrandHeader"
        elif "hero" in ct:
            return "HeroImage"
        elif "footer" in ct:
            return "FooterLink"
        elif "head" in ct or "title" in ct:
            return "Heading"
        elif "button" in ct or "btn" in ct or "submit" in ct:
            return "Button"
        elif "check" in ct:
            return "CheckBox"
        elif "link" in ct or "anchor" in ct:
            return "Link"
        elif "radio" in ct:
            return "RadioButton"
        elif "select" in ct or "drop" in ct:
            return "Select"
        elif "img" in ct or "image" in ct or "photo" in ct:
            return "Image"
        elif "desc" in ct or "para" in ct:
            return "Paragraph"
        else:
            return "TextBox"


_GLOBAL_MULTIMODAL_SERVICE = None


def get_multimodal_service() -> MultimodalVisionService:
    """Returns singleton MultimodalVisionService instance."""
    global _GLOBAL_MULTIMODAL_SERVICE
    if _GLOBAL_MULTIMODAL_SERVICE is None:
        _GLOBAL_MULTIMODAL_SERVICE = MultimodalVisionService()
    return _GLOBAL_MULTIMODAL_SERVICE
