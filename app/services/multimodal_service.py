"""
Phase 2: Hybrid Multimodal Vision-LLM Reasoning Engine
Location: app/services/multimodal_service.py
"""
import os
import re
import json
import time
import logging
from typing import List, Dict, Any, Optional, Tuple
import cv2
import numpy as np
import httpx
from app.core.config import get_gemini_api_key, GEMINI_MODEL, is_local_cv_enabled

logger = logging.getLogger(__name__)

GEMINI_CONFIG_ERROR_MSG = "GEMINI_API_KEY is missing or invalid. Please configure your .env file."


def _redact_api_key(text: str, api_key: Optional[str] = None) -> str:
    """Scrubs Gemini API key patterns and the active key value from error text."""
    cleaned = text or ""
    if api_key and len(api_key) >= 4:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    cleaned = re.sub(r"AIza[0-9A-Za-z_\-]{10,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"(?i)(key=)[^&\s\"']+", r"\1[REDACTED]", cleaned)
    return cleaned


def _extract_gemini_error_snippet(body: str, api_key: Optional[str] = None, max_len: int = 180) -> str:
    """Extracts a concise, key-redacted error reason snippet from a Gemini REST error body."""
    reason = ""
    if body:
        try:
            parsed = json.loads(body)
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                err_obj = parsed["error"]
                msg = str(err_obj.get("message") or "").strip()
                err_status = str(err_obj.get("status") or "").strip()
                if msg and err_status:
                    reason = f"{err_status}: {msg}"
                else:
                    reason = msg or err_status
        except Exception:
            pass
        if not reason:
            reason = re.sub(r"\s+", " ", body).strip()

    reason = _redact_api_key(reason, api_key)
    if len(reason) > max_len:
        return reason[: max_len - 3].rstrip() + "..."
    return reason


class GeminiConfigurationError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing, empty, or rejected by the Gemini API."""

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

VALID_THEMES = ("modern_dark", "clean_light", "vibrant_brand")

THEME_DIRECTIVES = {
    "modern_dark": (
        "Theme 'modern_dark' (STRICTLY USE THESE HIGH-CONTRAST DARK CLASSES, NEVER bg-white or light backgrounds):\n"
        "- Page Background: `min-h-screen bg-[#0b0f19] bg-gradient-to-br from-slate-950 via-[#0d1323] to-indigo-950/60 flex items-center justify-center p-4`\n"
        "- Card Surface: `bg-[#111827]/95 border border-white/10 shadow-2xl backdrop-blur-xl text-slate-100`\n"
        "- Headings: `text-white`\n"
        "- Labels / Subtitles: `text-slate-200` / `text-slate-300`\n"
        "- Inputs: `bg-slate-900/90 border border-slate-600 text-white placeholder-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 focus-visible:border-cyan-400`\n"
        "- Input Icons & Eye Toggle: `text-slate-300 hover:text-cyan-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400`\n"
        "- Brand Badge: `bg-gradient-to-br from-cyan-600 to-blue-700` border/ring with dark inner icon tile `bg-[#0b0f19] text-cyan-300`, wordmark `text-slate-300`\n"
        "- Primary Button: `bg-gradient-to-r from-cyan-700 to-blue-700 hover:from-cyan-600 hover:to-blue-600 text-white font-semibold py-3 rounded-lg w-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#111827]`\n"
        "- Links & Accents: `text-cyan-300 font-medium hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400`, checkbox `accent-cyan-400`"
    ),
    "clean_light": (
        "Theme 'clean_light' (STRICTLY USE THESE HIGH-CONTRAST LIGHT CLASSES):\n"
        "- Page Background: `min-h-screen bg-gradient-to-br from-slate-50 via-blue-50/40 to-indigo-50/50 flex items-center justify-center p-4`\n"
        "- Card Surface: `bg-white border border-slate-200 shadow-xl text-slate-900`\n"
        "- Headings: `text-slate-900`\n"
        "- Labels / Subtitles: `text-slate-800` / `text-slate-600`\n"
        "- Inputs: `bg-white border border-slate-300 text-slate-900 placeholder-slate-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:border-blue-600`\n"
        "- Input Icons & Eye Toggle: `text-slate-600 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600`\n"
        "- Brand Badge: `bg-gradient-to-br from-blue-600 to-indigo-700` border/ring with `bg-white text-blue-700` inner tile, wordmark `text-slate-600`\n"
        "- Primary Button: `bg-blue-700 hover:bg-blue-800 text-white font-semibold py-3 rounded-lg w-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 focus-visible:ring-offset-white`\n"
        "- Links & Accents: `text-blue-700 font-medium hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600`, checkbox `accent-blue-700`"
    ),
    "vibrant_brand": (
        "Theme 'vibrant_brand' (STRICTLY USE THESE HIGH-CONTRAST VIBRANT GRADIENT GLASS CLASSES, NEVER bg-white solid card or pale low-contrast orange/white text):\n"
        "- Page Background: `min-h-screen bg-gradient-to-br from-violet-900 via-fuchsia-800 to-rose-700 flex items-center justify-center p-4`\n"
        "- Card Surface: `bg-slate-950/40 backdrop-blur-2xl border border-white/25 shadow-2xl text-white`\n"
        "- Headings: `text-white`\n"
        "- Labels / Subtitles: `text-white` / `text-white/90`\n"
        "- Inputs: `bg-slate-950/35 border border-white/30 text-white placeholder-white/75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 focus-visible:border-amber-200`\n"
        "- Input Icons & Eye Toggle: `text-white/90 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300`\n"
        "- Brand Badge: `bg-gradient-to-br from-fuchsia-600 to-violet-700` border/ring with `bg-slate-950/40 text-white` inner tile, wordmark `text-white/90`\n"
        "- Primary Button: `bg-gradient-to-r from-fuchsia-700 via-pink-700 to-purple-800 hover:from-fuchsia-600 hover:via-pink-600 hover:to-purple-700 text-white font-semibold py-3 rounded-lg w-full shadow-lg transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 focus-visible:ring-offset-2 focus-visible:ring-offset-purple-950`\n"
        "- Links & Accents: `text-amber-200 font-medium hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300`, checkbox `accent-amber-300`"
    ),
}


def normalize_theme(theme: Optional[str]) -> str:
    """Normalizes requested theme name to one of modern_dark, clean_light, or vibrant_brand."""
    t = (theme or "modern_dark").strip().lower().replace("-", "_").replace(" ", "_")
    if t in VALID_THEMES:
        return t
    if "light" in t:
        return "clean_light"
    if "vibrant" in t or "brand" in t or "purple" in t:
        return "vibrant_brand"
    return "modern_dark"


SYSTEM_INSTRUCTION = (
    "You are a Senior UI/UX Designer & Staff Frontend Engineer. Analyze this hand-drawn UI wireframe and "
    "reconstruct it with high 2D spatial fidelity into both a hierarchical layout AST AND complete, interactive, "
    "responsive React + Tailwind CSS code (`production_jsx`)—never flat or generic wireframe skeletons.\n"
    "Follow these strict zero-placeholder, layout-craft, interactivity, and theme rules:\n"
    "1. ZERO GENERIC PLACEHOLDERS: Strictly ban generic strings including \"Button 1\", \"Button 2\", "
    "\"Action Button\", \"Container\", \"Image Asset\", \"TextBox\", \"user@example.com\", and \"you@example.com\". "
    "Infer realistic, domain-specific SaaS copy (e.g., \"alex@company.com\", \"Welcome Back\", \"SIGN IN\", "
    "\"Get Started\", \"Save Changes\", \"Workspace Overview\").\n"
    "2. INTERACTIVE REACT HOOKS & PURE INLINE SVG ICONS: In `production_jsx`, always import `useState` when inputs or "
    "toggles exist (`import React, { useState } from \"react\";`), wire controlled `useState` bindings for form inputs, "
    "and use ONLY pure inline `<svg className=\"w-4 h-4\" aria-hidden=\"true\" ...>` icons (never import `lucide-react` or external icon packages). "
    "Include an inline mail SVG icon on the left inside email inputs, a lock icon on the left inside password inputs, "
    "and a working `showPassword` eye/eye-off toggle `<button type=\"button\" aria-label={showPassword ? \"Hide password\" : \"Show password\"} aria-pressed={showPassword}>` on the right inside any password input.\n"
    "3. WCAG ACCESSIBILITY (MANDATORY):\n"
    "   - Add explicit descriptive `aria-label` attributes to EVERY icon-only button (especially password show/hide toggle) and `aria-hidden=\"true\"` on decorative SVGs.\n"
    "   - Bind EVERY form control (`<input>`, `<select>`, `<textarea>`, checkbox, radio) to an explicit `<label htmlFor=\"unique-id\">` with a matching `id=\"unique-id\"`.\n"
    "   - Include descriptive `alt=\"...\"` text on EVERY `<img>` element and `role=\"img\" aria-label=\"...\"` on inline SVG brand emblems/logos and hero media containers.\n"
    "   - Use real `<button type=\"button\">` / `<button type=\"submit\">` elements (never clickable `<div>`s) with visible keyboard focus rings (`focus-visible:outline-none focus-visible:ring-2`).\n"
    "   - Strictly maintain WCAG AA high-contrast text colors (>= 4.5:1) from the active theme directive.\n"
    "4. AUTH / LOGIN / SIGNUP CARD STRUCTURE (`page_intent: \"login\" | \"signup\"`):\n"
    "   - Wrap the form in a clean centered card (`max-w-md w-full rounded-2xl p-8 space-y-6`) centered inside a "
    "full-height page wrapper (`min-h-screen flex items-center justify-center p-4`), applying ALL colors, backgrounds, "
    "borders, text colors, inputs, and buttons strictly from the requested `THEME_DIRECTIVES` (`modern_dark` | `clean_light` | `vibrant_brand`).\n"
    "   - Convert any top logo/mountain/image box into a compact `rounded-xl` gradient-bordered SVG brand emblem paired with a short uppercase brand wordmark below it (never a large gray \"Featured Visual\" card).\n"
    "   - Pair a bold `\"Welcome Back\"` (or sketch heading) with a crisp muted subtitle.\n"
    "   - Include an inline mail SVG icon on the left inside the email input and a working `showPassword` eye/eye-off toggle button on the right inside the password input.\n"
    "   - Place `\"Remember Me\"` (checkbox) and `\"Forgot Password?\"` (link) on the same horizontal flex row (`flex items-center justify-between`).\n"
    "   - Use the exact button text from the sketch (e.g., `\"SIGN IN\"`) with a full-width primary button (`font-semibold py-3 rounded-lg w-full transition-colors`) styled per the active theme.\n"
    "   - Center `\"Don't have an account? Sign Up\"` below the button with `\"Sign Up\"` styled using the active theme's accent link color.\n"
    "5. THEME ENFORCEMENT (SINGLE SOURCE OF TRUTH): Every page intent (`login`, `signup`, `dashboard`, `landing`, `form`) "
    "MUST strictly follow the high-contrast color palette specified in `REQUIRED ACTIVE THEME` for page background, card surface, "
    "borders, headings, labels, subtitles, inputs, icons, links, and primary buttons.\n"
    "6. Detect overall layout intent: set \"page_intent\" to one of \"login\", \"signup\", \"dashboard\", \"landing\", or \"form\".\n"
    "7. Preserve 2D spatial relationships strictly:\n"
    "   - Elements aligned horizontally on the same visual line (e.g., Remember Me checkbox on left + Forgot Password link on right, "
    "First Name + Last Name inputs, navbar brand + navigation links, or paired action buttons) MUST be grouped into a \"row\" container "
    "(never stacked vertically).\n"
    "   - Multi-column cards, KPI metrics, or feature blocks MUST be grouped into a \"grid\" container with \"columns\" (2, 3, or 4).\n"
    "   - Distinct panels/cards/navbars should use \"card\", \"navbar\", or \"section\" containers with nested \"elements\".\n"
    "8. Sketch symbol translation:\n"
    "   - [X] or mountain/image box at the top of an auth card/form -> {\"type\": \"BrandHeader\", \"context\": \"auth_logo\", \"brand_name\": \"ACME CLOUD\"}.\n"
    "   - Wide [X] / mountain media block on landing/dashboard -> {\"type\": \"HeroImage\", \"context\": \"banner\", \"caption\": \"Workspace Preview\"}.\n"
    "   - Masked dots / '***' inside an input box -> input_type=\"password\".\n"
    "   - Downward chevron 'v' inside a box -> {\"type\": \"select\", \"label\": \"...\", \"options\": [...]}.\n"
    "9. Handwritten labels above inputs MUST bind cleanly as explicit \"label\" attributes on the input object with realistic \"placeholder\" and \"input_type\".\n"
    "10. Pair primary headings with a concise \"subtitle\" when appropriate, and extract bottom account prompts as \"footer_link\".\n"
    "11. Output strictly valid JSON conforming to the schema. Never wrap the outer JSON in markdown code fences."
)

JSON_PROMPT = """Analyze this hand-drawn UI wireframe image as a Senior UI/UX Designer & Staff Frontend Engineer.
Reconstruct its exact 2D layout hierarchy AND generate complete interactive React + Tailwind JSX (`production_jsx`).
Strictly avoid generic strings ("Button 1", "Button 2", "Action Button", "Container", "Image Asset", "TextBox", "user@example.com").
Use realistic domain-specific copy, pure inline w-4 h-4 SVG icons with aria-hidden="true" (no external icon library imports), controlled useState hooks, and a functional showPassword eye/eye-off toggle with aria-label={showPassword ? "Hide password" : "Show password"} and aria-pressed={showPassword} for any password input.
Enforce WCAG accessibility: bind every <label htmlFor="..."> to its input/select/checkbox id, include alt="..." on all <img> tags (and role="img" aria-label="..." on brand logo/hero SVG containers), use real <button> elements with focus-visible:outline-none focus-visible:ring-2, and keep high-contrast text classes from the active theme.

For auth/login/signup sketches (`page_intent`: "login" | "signup"):
- Wrap the form in a clean centered card (`max-w-md w-full rounded-2xl p-8 space-y-6`) centered inside a full-height page wrapper (`min-h-screen flex items-center justify-center p-4`).
- Style ALL backgrounds, card surfaces, borders, text, inputs, icons, buttons, and links strictly according to the REQUIRED ACTIVE THEME below.
- Convert any top logo/mountain/image box into a compact `rounded-xl` gradient-bordered SVG brand emblem paired with a short uppercase brand wordmark below it (never a large gray "Featured Visual" card).
- Include an inline mail SVG icon on the left inside the email input and a working `showPassword` eye/eye-off toggle button on the right inside the password input.
- Place "Remember Me" (checkbox) and "Forgot Password?" (link) on the same horizontal flex row (`flex items-center justify-between`).
- Use the exact button text from the sketch (e.g., "SIGN IN") with a full-width primary button (`font-semibold py-3 rounded-lg w-full transition-colors`) styled per the active theme.
- Center "Don't have an account? Sign Up" below the button with "Sign Up" styled using the active theme's link accent.

You must output ONLY valid, parseable JSON matching this schema:
{
  "page_intent": "login | signup | dashboard | landing | form",
  "screen_type": "Authentication | Dashboard | Form | Landing Page",
  "theme": "modern_dark | clean_light | vibrant_brand",
  "screen_meta": {
    "title": "Welcome Back",
    "page_intent": "login",
    "screen_type": "Authentication",
    "theme": "modern_dark"
  },
  "components": [
    {
      "type": "BrandHeader",
      "context": "auth_logo",
      "brand_name": "ACME CLOUD"
    },
    {
      "type": "heading",
      "text": "Welcome Back",
      "subtitle": "Sign in to continue to your workspace",
      "level": 1
    },
    {
      "type": "text_input",
      "label": "Email Address",
      "placeholder": "alex@company.com",
      "input_type": "email"
    },
    {
      "type": "text_input",
      "label": "Password",
      "placeholder": "••••••••",
      "input_type": "password"
    },
    {
      "type": "row",
      "elements": [
        {
          "type": "checkbox",
          "label": "Remember Me",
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
  ],
  "production_jsx": "import React, { useState } from \"react\";\n\nexport default function GeneratedScreen() {\n  const [email, setEmail] = useState(\"\");\n  const [password, setPassword] = useState(\"\");\n  const [rememberMe, setRememberMe] = useState(false);\n  const [showPassword, setShowPassword] = useState(false);\n  return (\n    <div className=\"min-h-screen <ACTIVE_THEME_PAGE_BG> flex items-center justify-center p-4\">\n      <div className=\"max-w-md w-full <ACTIVE_THEME_CARD> rounded-2xl p-8 space-y-6\">\n        ...\n      </div>\n    </div>\n  );\n}"
}
For multi-column sections use {"type": "grid", "columns": 2, "elements": [...]}. For wide hero visuals (landing/dashboard only) use {"type": "HeroImage", "context": "banner", "caption": "Product Overview"}.
Output purely the JSON object without markdown fences."""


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
        self.model = model or os.getenv("GEMINI_MODEL") or GEMINI_MODEL or "gemini-3.5-flash-lite"
        self._client = client
        self.last_metrics: Optional[Dict[str, Any]] = None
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
            logger.info(f"[INFO] Multimodal Vision Engine Active ({self.model})")
            return True
        if is_local_cv_enabled():
            logger.warning("[WARNING] No Gemini API Key found. Falling back to demo_fallback (local YOLO+OCR).")
        else:
            logger.warning("[WARNING] GEMINI_API_KEY is missing and ENABLE_LOCAL_CV=false.")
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

    def enhance_sketch_for_vlm(self, image_bytes: bytes) -> Tuple[bytes, str, bool]:
        """
        Pre-VLM lightweight contrast normalization and edge sharpening for low-contrast
        pencil/paper sketches, preserving original aspect ratio and readable handwritten text.
        Returns: (bytes_to_send, mime_type, was_enhanced)
        """
        orig_mime = self._detect_mime_type(image_bytes)
        try:
            nparr = np.frombuffer(image_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is None or img.size == 0:
                return image_bytes, orig_mime, False

            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            std_dev = float(np.std(gray))
            p5, p95 = np.percentile(gray, [5, 95])
            dynamic_range = float(p95 - p5)

            # Skip heavy manipulation if already high-contrast digital/clean ink wireframe
            if std_dev >= 55.0 and dynamic_range >= 160.0:
                return image_bytes, orig_mime, False

            # Apply gentle CLAHE on Luminance channel in LAB space + mild unsharp sharpening
            lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
            l_chan, a_chan, b_chan = cv2.split(lab)
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            l_eq = clahe.apply(l_chan)

            blurred = cv2.GaussianBlur(l_eq, (0, 0), sigmaX=1.2)
            l_sharp = cv2.addWeighted(l_eq, 1.35, blurred, -0.35, 0)

            enhanced_lab = cv2.merge((l_sharp, a_chan, b_chan))
            enhanced_bgr = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)

            ok, encoded = cv2.imencode(".png", enhanced_bgr)
            if not ok:
                return image_bytes, orig_mime, False
            return encoded.tobytes(), "image/png", True
        except Exception as exc:
            logger.debug(f"Pre-VLM image enhancement skipped ({type(exc).__name__}): {exc}")
            return image_bytes, orig_mime, False

    def _build_json_prompt(self, theme: str = "modern_dark") -> str:
        """Builds the VLM analysis prompt with explicit theme palette directives."""
        active_theme = normalize_theme(theme)
        theme_guide = THEME_DIRECTIVES[active_theme]
        return (
            f"{JSON_PROMPT}\n\n"
            f"REQUIRED ACTIVE THEME: \"{active_theme}\"\n"
            f"{theme_guide}\n"
            f"Set both top-level \"theme\" and \"screen_meta.theme\" to \"{active_theme}\" and style every "
            f"element in \"production_jsx\" strictly using this theme palette."
        )

    def analyze_sketch(self, image_bytes: bytes, theme: str = "modern_dark") -> Dict[str, Any]:
        """
        Multimodal Vision Analysis:
        Applies lightweight contrast enhancement when needed, sends sketch to Gemini Vision
        with deterministic config (temperature=0.1, JSON mode) to parse 2D hierarchy + production_jsx.
        """
        active_theme = normalize_theme(theme)
        prompt_text = self._build_json_prompt(active_theme)
        current_key = (
            self.api_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("VISION_LLM_API_KEY")
            or os.getenv("MULTIMODAL_API_KEY")
        )
        if not current_key or not str(current_key).strip():
            raise GeminiConfigurationError(GEMINI_CONFIG_ERROR_MSG)

        if self._client is None:
            self.api_key = current_key
            self._init_client()

        prepared_bytes, mime_type, was_enhanced = self.enhance_sketch_for_vlm(image_bytes)
        if was_enhanced:
            logger.info("[VLM Preprocess] Applied low-contrast CLAHE + sharpening normalization.")

        start_ts = time.perf_counter()

        # 1. Primary path: Google GenAI SDK
        if self._client is not None:
            try:
                from google.genai import types
                part = types.Part.from_bytes(data=prepared_bytes, mime_type=mime_type)
                config = types.GenerateContentConfig(
                    response_mime_type="application/json",
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.1
                )
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=[part, prompt_text],
                    config=config
                )
                latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 1)
                usage = getattr(response, "usage_metadata", None)
                prompt_tokens = getattr(usage, "prompt_token_count", None) if usage else None
                output_tokens = getattr(usage, "candidates_token_count", None) if usage else None
                total_tokens = getattr(usage, "total_token_count", None) if usage else None
                self.last_metrics = {
                    "model": self.model,
                    "path": "sdk",
                    "theme": active_theme,
                    "latency_ms": latency_ms,
                    "prompt_tokens": prompt_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": total_tokens,
                    "image_enhanced": was_enhanced,
                }
                logger.info(
                    f"[VLM Metrics] model={self.model} path=sdk theme={active_theme} latency_ms={latency_ms} "
                    f"prompt_tokens={prompt_tokens} output_tokens={output_tokens} "
                    f"total_tokens={total_tokens} enhanced={was_enhanced}"
                )
                raw_text = response.text or ""
                return self._parse_and_validate_ast(raw_text, theme=active_theme)
            except Exception as e:
                latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 1)
                logger.warning(
                    f"[VLM SDK Error] model={self.model} latency_ms={latency_ms} "
                    f"type={type(e).__name__} detail={_redact_api_key(str(e), current_key)}. Trying REST API fallback."
                )

        # 2. Secondary path: Direct Gemini REST HTTP API
        return self._rest_api_call(
            current_key,
            prepared_bytes,
            mime_type,
            was_enhanced=was_enhanced,
            theme=active_theme,
        )

    def _rest_api_call(
        self,
        api_key: str,
        image_bytes: bytes,
        mime_type: str,
        was_enhanced: bool = False,
        theme: str = "modern_dark"
    ) -> Dict[str, Any]:
        """Direct REST fallback to Google Generative Language API via httpx."""
        import base64
        active_theme = normalize_theme(theme)
        prompt_text = self._build_json_prompt(active_theme)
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
                        {"text": prompt_text}
                    ]
                }
            ],
            "generationConfig": {
                "response_mime_type": "application/json",
                "temperature": 0.1
            }
        }

        start_ts = time.perf_counter()
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json=payload)
            latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 1)
            if resp.status_code != 200:
                snippet = _extract_gemini_error_snippet(resp.text, api_key=api_key)
                logger.error(
                    f"[VLM REST Error] model={self.model} status={resp.status_code} "
                    f"latency_ms={latency_ms} reason={snippet}"
                )
                body_lower = resp.text.lower()
                if resp.status_code in (401, 403) or (
                    resp.status_code == 400 and ("api key" in body_lower or "api_key" in body_lower)
                ):
                    detail = f"{GEMINI_CONFIG_ERROR_MSG} ({snippet})" if snippet else GEMINI_CONFIG_ERROR_MSG
                    raise GeminiConfigurationError(detail)
                raise RuntimeError(f"Gemini API returned HTTP {resp.status_code}: {snippet}")
            data = resp.json()
            usage = data.get("usageMetadata", {})
            self.last_metrics = {
                "model": self.model,
                "path": "rest",
                "theme": active_theme,
                "latency_ms": latency_ms,
                "prompt_tokens": usage.get("promptTokenCount"),
                "output_tokens": usage.get("candidatesTokenCount"),
                "total_tokens": usage.get("totalTokenCount"),
                "image_enhanced": was_enhanced,
            }
            logger.info(
                f"[VLM Metrics] model={self.model} path=rest theme={active_theme} latency_ms={latency_ms} "
                f"prompt_tokens={usage.get('promptTokenCount')} "
                f"output_tokens={usage.get('candidatesTokenCount')} "
                f"total_tokens={usage.get('totalTokenCount')} enhanced={was_enhanced}"
            )
            try:
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError) as err:
                raise RuntimeError(f"Malformed Gemini response payload: {data}") from err

            return self._parse_and_validate_ast(raw_text, theme=active_theme)

    def refine_ui_code(
        self,
        current_jsx: str,
        instruction: str,
        theme: str = "modern_dark"
    ) -> str:
        """
        Iteratively refines generated React + Tailwind JSX via natural language instructions
        while preserving zero-placeholder copy, inline SVG icons, React useState hooks,
        and the requested theme palette.
        """
        if not current_jsx or not str(current_jsx).strip():
            raise ValueError("current_jsx cannot be empty.")
        if not instruction or not str(instruction).strip():
            raise ValueError("instruction cannot be empty.")

        current_key = (
            self.api_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("VISION_LLM_API_KEY")
            or os.getenv("MULTIMODAL_API_KEY")
        )
        if not current_key or not str(current_key).strip():
            raise GeminiConfigurationError(GEMINI_CONFIG_ERROR_MSG)

        if self._client is None:
            self.api_key = current_key
            self._init_client()

        active_theme = normalize_theme(theme)
        theme_guide = THEME_DIRECTIVES[active_theme]

        refine_system = (
            "You are a Senior UI/UX Designer & Staff Frontend Engineer. Modify the provided React + Tailwind CSS "
            "component according to the user's instruction.\n"
            "Strict requirements:\n"
            "1. Strictly ban generic placeholders: \"Button 1\", \"Button 2\", \"Action Button\", \"Container\", "
            "\"Image Asset\", \"TextBox\", \"user@example.com\", \"you@example.com\".\n"
            "2. Keep or add controlled React `useState` hooks for inputs (`import React, { useState } from \"react\";`), "
            "a functional `showPassword` eye toggle with `aria-label={showPassword ? \"Hide password\" : \"Show password\"}` and `aria-pressed={showPassword}` whenever a password input is present, and crisp pure inline `w-4 h-4` "
            "`aria-hidden=\"true\"` SVG icons inside inputs and primary buttons (never import external icon libraries).\n"
            "3. Enforce WCAG accessibility: bind every `<label htmlFor=\"...\">` to a matching input/select/checkbox/radio `id`, add `aria-label` to every icon-only button, add `alt=\"...\"` on every `<img>` (and `role=\"img\" aria-label=\"...\"` on brand emblem/hero SVG containers), use real `<button>` elements with `focus-visible:outline-none focus-visible:ring-2`, and maintain high-contrast text classes.\n"
            f"4. STRICTLY OVERRIDE AND APPLY HIGH-CONTRAST THEME \"{active_theme}\":\n{theme_guide}\n"
            "   Replace ALL previous page background, card surface, border, heading, label, subtitle, input, icon, "
            "link, and primary button Tailwind color classes so the entire component matches the target theme.\n"
            "5. Output ONLY valid JSON: {\"jsx_code\": \"<complete React component JSX string>\"} without markdown fences."
        )

        refine_prompt = (
            f"ACTIVE THEME: {active_theme}\n"
            f"USER INSTRUCTION: {instruction.strip()}\n\n"
            f"CURRENT JSX CODE:\n```jsx\n{current_jsx.strip()}\n```\n\n"
            "Return JSON with a single key \"jsx_code\" containing the complete, updated, self-contained React component."
        )

        start_ts = time.perf_counter()

        # 1. Primary path: Google GenAI SDK
        if self._client is not None:
            try:
                from google.genai import types
                config = types.GenerateContentConfig(
                    response_mime_type="application/json",
                    system_instruction=refine_system,
                    temperature=0.2,
                )
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=[refine_prompt],
                    config=config,
                )
                latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 1)
                logger.info(f"[VLM Refine] model={self.model} path=sdk theme={active_theme} latency_ms={latency_ms}")
                return self._clean_refined_jsx(response.text or "")
            except Exception as e:
                latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 1)
                logger.warning(
                    f"[VLM Refine SDK Error] model={self.model} latency_ms={latency_ms} "
                    f"type={type(e).__name__} detail={_redact_api_key(str(e), current_key)}. Trying REST API fallback."
                )

        # 2. Secondary path: Direct Gemini REST HTTP API
        return self._rest_refine_call(current_key, refine_system, refine_prompt, active_theme)

    def _rest_refine_call(
        self,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
        theme: str
    ) -> str:
        """Direct REST fallback for UI refinement via httpx."""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={api_key}"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "response_mime_type": "application/json",
                "temperature": 0.2,
            },
        }
        start_ts = time.perf_counter()
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json=payload)
            latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 1)
            if resp.status_code != 200:
                snippet = _extract_gemini_error_snippet(resp.text, api_key=api_key)
                logger.error(
                    f"[VLM Refine REST Error] model={self.model} status={resp.status_code} "
                    f"latency_ms={latency_ms} reason={snippet}"
                )
                body_lower = resp.text.lower()
                if resp.status_code in (401, 403) or (
                    resp.status_code == 400 and ("api key" in body_lower or "api_key" in body_lower)
                ):
                    detail = f"{GEMINI_CONFIG_ERROR_MSG} ({snippet})" if snippet else GEMINI_CONFIG_ERROR_MSG
                    raise GeminiConfigurationError(detail)
                raise RuntimeError(f"Gemini API returned HTTP {resp.status_code}: {snippet}")
            data = resp.json()
            logger.info(f"[VLM Refine] model={self.model} path=rest theme={theme} latency_ms={latency_ms}")
            try:
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError) as err:
                raise RuntimeError(f"Malformed Gemini refine response payload: {data}") from err
            return self._clean_refined_jsx(raw_text)

    def _clean_refined_jsx(self, raw_text: str) -> str:
        """Parses JSON {'jsx_code': ...} or raw JSX string and strips markdown fences."""
        text = (raw_text or "").strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines).strip()

        jsx_out = text
        if text.startswith("{"):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict) and isinstance(parsed.get("jsx_code"), str):
                    jsx_out = parsed["jsx_code"].strip()
            except Exception:
                pass

        if jsx_out.startswith("```"):
            lines = jsx_out.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            jsx_out = "\n".join(lines).strip()

        if not jsx_out:
            raise ValueError("Refinement returned empty JSX code.")

        if "import React" not in jsx_out:
            hook_import = "import React, { useState } from \"react\";" if "useState" in jsx_out else "import React from \"react\";"
            jsx_out = f"{hook_import}\n\n{jsx_out}"

        return jsx_out

    def _parse_and_validate_ast(self, raw_text: str, theme: str = "modern_dark") -> Dict[str, Any]:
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

        active_theme = normalize_theme(theme or parsed.get("theme"))
        if "screen_meta" not in parsed:
            parsed["screen_meta"] = {
                "title": parsed.get("screen_type", "Synthesized Wireframe"),
                "page_intent": parsed.get("page_intent", "login"),
                "screen_type": parsed.get("screen_type", "Authentication"),
                "theme": active_theme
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

        if "theme" not in parsed or parsed.get("theme") == "dark_glassmorphic":
            parsed["theme"] = active_theme

        if "production_jsx" in parsed and isinstance(parsed["production_jsx"], str):
            jsx_clean = parsed["production_jsx"].strip()
            if jsx_clean.startswith("```"):
                jsx_lines = jsx_clean.splitlines()
                if jsx_lines and jsx_lines[0].startswith("```"):
                    jsx_lines = jsx_lines[1:]
                if jsx_lines and jsx_lines[-1].startswith("```"):
                    jsx_lines = jsx_lines[:-1]
                jsx_clean = "\n".join(jsx_lines).strip()
            parsed["production_jsx"] = jsx_clean or None

        return parsed

    def ast_to_detected_elements(self, ast_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Converts hierarchical AST components (rows, grids, cards, navbars, sections, leaves)
        into canonical Sketch2UI DetectedElement schema contracts while preserving row_id grouping.
        """
        components = ast_data.get("components", [])
        elements: List[Dict[str, Any]] = []

        current_y = 40
        card_x = 40
        card_w = 360
        row_counter = 0

        def _append_node(comp: Dict[str, Any], y_pos: int, x_pos: int, w_val: int, row_id: Optional[str] = None) -> int:
            nonlocal row_counter
            c_type = (comp.get("type") or "textbox").lower()
            children = comp.get("elements") or comp.get("children") or []

            # Container nodes: row, grid, navbar, card, section
            if c_type in ["row", "row_cluster", "grid", "navbar"] and children:
                row_counter += 1
                group_id = f"row_{row_counter}"
                num_children = max(1, len(children))
                cols = int(comp.get("columns") or num_children) if c_type == "grid" else num_children
                cols = max(1, cols)
                col_w = max(50, (w_val - (cols - 1) * 16) // cols)
                max_row_h = 45

                for c_idx, child in enumerate(children):
                    child_type = (child.get("type") or "textbox").lower()
                    child_children = child.get("elements") or child.get("children") or []
                    col_idx = c_idx % cols
                    row_offset = (c_idx // cols) * 60
                    child_x = x_pos + col_idx * (col_w + 16)
                    child_y = y_pos + row_offset

                    if child_children:
                        _append_node(child, child_y, child_x, col_w, row_id=group_id)
                        max_row_h = max(max_row_h, row_offset + 60)
                        continue

                    canonical_name = self._map_canonical_name(child_type)
                    child_h = 35 if child_type in ["checkbox", "link"] else 45
                    max_row_h = max(max_row_h, row_offset + child_h)

                    el_dict = {
                        "name": canonical_name,
                        "class_name": canonical_name,
                        "conf": "99%",
                        "box": [child_y, child_x, child_y + child_h, child_x + col_w],
                        "x1": child_x,
                        "y1": child_y,
                        "x2": child_x + col_w,
                        "y2": child_y + child_h,
                        "w": col_w,
                        "h": child_h,
                        "color": COLOR_MAP.get(canonical_name.lower(), "bg-cyan-500"),
                        "text": child.get("text") or child.get("label") or child.get("caption") or child.get("brand_name"),
                        "label_above": child.get("label") if child_type in ["text_input", "textbox", "input", "select"] else None,
                        "placeholder": child.get("placeholder") or (child.get("text") if child_type in ["text_input", "textbox", "input"] else None),
                        "type": child.get("input_type") or child.get("type"),
                        "variant": child.get("variant", "primary" if child_type == "button" else None),
                        "row_id": group_id,
                    }
                    elements.append(el_dict)

                return y_pos + max_row_h + 16

            if c_type in ["card", "section", "container"] and children:
                next_y = y_pos
                for child in children:
                    next_y = _append_node(child, next_y, x_pos, w_val, row_id=row_id)
                return next_y + 8

            # Leaf node
            canonical_name = self._map_canonical_name(c_type)
            if canonical_name == "BrandHeader":
                el_h, el_w, el_x = 72, 72, x_pos + (w_val - 72) // 2
            elif canonical_name == "HeroImage":
                el_h, el_w, el_x = 160, w_val, x_pos
            else:
                el_h = 40 if c_type in ["heading", "checkbox", "link", "footer_link", "footerlink"] else 50
                el_w, el_x = w_val, x_pos

            el_dict = {
                "name": canonical_name,
                "class_name": canonical_name,
                "conf": "99%",
                "box": [y_pos, el_x, y_pos + el_h, el_x + el_w],
                "x1": el_x,
                "y1": y_pos,
                "x2": el_x + el_w,
                "y2": y_pos + el_h,
                "w": el_w,
                "h": el_h,
                "color": COLOR_MAP.get(canonical_name.lower(), "bg-cyan-500"),
                "text": comp.get("text") or comp.get("label") or comp.get("caption") or comp.get("brand_name"),
                "label_above": comp.get("label") if c_type in ["text_input", "textbox", "input", "select"] else None,
                "placeholder": comp.get("placeholder") or (comp.get("text") if c_type in ["text_input", "textbox", "input"] else None),
                "type": comp.get("input_type") or comp.get("type"),
                "variant": comp.get("variant", "primary" if c_type == "button" else None),
                "subtitle": comp.get("subtitle"),
                "context": comp.get("context"),
                "brand_name": comp.get("brand_name"),
                "highlight_text": comp.get("highlight_text"),
                "href": comp.get("href"),
                **({"row_id": row_id} if row_id else {}),
            }
            elements.append(el_dict)
            return y_pos + el_h + 16

        for comp in components:
            current_y = _append_node(comp, current_y, card_x, card_w)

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
