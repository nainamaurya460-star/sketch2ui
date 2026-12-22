import re
from pydantic import BaseModel, Field, field_validator
from typing import List, Literal, Optional

class BoundingBox(BaseModel):
    x: int
    y: int
    width: int
    height: int

class ContourDetectionResponse(BaseModel):
    status: str
    total_shapes: int
    bounding_boxes: List[BoundingBox]

class ElementPrediction(BaseModel):
    label: str
    confidence: float
    box: BoundingBox

class SketchProcessResponse(BaseModel):
    status: str
    detected_elements: List[ElementPrediction]

# Priority 3 API Contract Schemas
class DetectedElement(BaseModel):
    name: str
    conf: str
    box: List[int]
    color: Optional[str] = None
    text: Optional[str] = None
    label_above: Optional[str] = None
    placeholder: Optional[str] = None
    class_name: Optional[str] = None
    variant: Optional[str] = None
    type: Optional[str] = None
    row_id: Optional[str] = None
    subtitle: Optional[str] = None
    context: Optional[str] = None
    brand_name: Optional[str] = None
    highlight_text: Optional[str] = None
    href: Optional[str] = None

class GeneratedCode(BaseModel):
    framework: str = "React + Tailwind"
    jsx: str
    tailwind: str
    json_data: str = Field(alias="json", serialization_alias="json")
    production_jsx: Optional[str] = None

    model_config = {
        "populate_by_name": True
    }

class SketchPredictResponse(BaseModel):
    status: str = "success"
    project_name: str = "Synthesized Wireframe"
    theme: Optional[str] = "modern_dark"
    elements_count: int
    detected_elements: List[DetectedElement]
    generated_code: GeneratedCode
    engine_used: Optional[str] = "local_cv_fallback"
    fallback_reason: Optional[str] = None

    model_config = {
        "populate_by_name": True
    }


CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")


class RefineUiRequest(BaseModel):
    current_jsx: str = Field(..., max_length=100000)
    instruction: str = Field(..., min_length=2, max_length=500)
    theme: Literal["modern_dark", "clean_light", "vibrant_brand"] = "modern_dark"

    @field_validator("instruction", mode="before")
    @classmethod
    def sanitize_instruction(cls, value: object) -> object:
        if isinstance(value, str):
            return CONTROL_CHAR_RE.sub("", value).strip()
        return value


class RefineUiResponse(BaseModel):
    jsx_code: str

class ExportZipRequest(BaseModel):
    project_name: Optional[str] = "Synthesized Wireframe"
    jsx_code: str


class JobCreateResponse(BaseModel):
    job_id: str
    status: str = "queued"
    message: Optional[str] = "Job queued for processing"


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    progress: int = 0
    step: Optional[str] = ""
    estimated_remaining_seconds: Optional[float] = 0.0
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    result: Optional[SketchPredictResponse] = None
    error: Optional[str] = None
    error_id: Optional[str] = None