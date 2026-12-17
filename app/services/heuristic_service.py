"""
Phase 2 & Priority 3: Heuristic Rules Engine & Semantic Layout-to-Code Synthesizer
Location: app/services/heuristic_service.py
"""
import json
import re
from typing import List, Dict, Any, Tuple, Optional
import cv2
import numpy as np


def normalize_bounding_box(box):
    """
    Normalizes a bounding box into (x, y, w, h) ints regardless of input format.
    Supports:
      - dict: {'x': ..., 'y': ..., 'width': ..., 'height': ...} or {'x': ..., 'y': ..., 'w': ..., 'h': ...}
      - list/tuple: [x, y, w, h] or [ymin, xmin, ymax, xmax]
    Returns (x, y, w, h) as tuple of ints, or None if invalid.
    """
    if isinstance(box, dict):
        x = box.get("x", 0)
        y = box.get("y", 0)
        w = box.get("width", box.get("w", 0))
        h = box.get("height", box.get("h", 0))
        return int(x), int(y), int(w), int(h)
    elif isinstance(box, (list, tuple)) and len(box) == 4:
        try:
            return int(box[0]), int(box[1]), int(box[2]), int(box[3])
        except (ValueError, TypeError):
            return None
    return None


def extract_geometry_features(x: int, y: int, w: int, h: int) -> dict:
    """Extracts extended geometric properties from bounding box."""
    area = w * h
    perimeter = 2 * (w + h)
    aspect_ratio = float(w) / h if h > 0 else 0.0
    center_x = x + (w // 2)
    center_y = y + (h // 2)

    return {
        "box": [x, y, w, h],
        "area": area,
        "perimeter": perimeter,
        "aspect_ratio": round(aspect_ratio, 2),
        "center": (center_x, center_y)
    }


def classify_component(w: int, h: int) -> str:
    """
    Day 3 Advanced Heuristic Rules:
    Categorizes contours into UI elements based on shape & aspect ratio thresholds.
    """
    area = w * h
    aspect_ratio = float(w) / h if h > 0 else 0.0

    # Filter noise
    if area < 100 or w < 5 or h < 5:
        return "noise"

    # Shape Rules
    if aspect_ratio > 4.0 and h < 45:
        return "text"
    elif 0.6 <= aspect_ratio <= 1.4 and area >= 10000:
        return "card"
    elif 1.5 <= aspect_ratio <= 5.0 and 1000 <= area < 10000:
        return "button"
    else:
        return "container"


def predict_ui_element(boxes: list) -> list:
    """
    Batch processes bounding boxes and returns classified predictions.
    Accepts both coordinate lists [x, y, w, h] and dictionaries {'x', 'y', 'width', 'height'}.
    """
    predictions = []
    for box in boxes:
        coords = normalize_bounding_box(box)
        if coords is not None:
            x, y, w, h = coords
            features = extract_geometry_features(x, y, w, h)
            label = classify_component(w, h)
            
            if label and str(label).lower() != "noise":
                predictions.append({
                    "label": label,
                    "confidence": 0.88,
                    "box": [x, y, w, h],
                    "features": features
                })
    return predictions


def process_ui_pipeline(bounding_boxes: list) -> dict:
    """
    Day 4 & Day 5 Integration:
    Processes raw boxes (dicts or lists), extracts geometry, applies heuristic rules,
    and returns a clean, structured JSON format for Day 6 API/Frontend.
    """
    elements = []
    
    for idx, box in enumerate(bounding_boxes, 1):
        coords = normalize_bounding_box(box)
        if coords is not None:
            x, y, w, h = coords
            features = extract_geometry_features(x, y, w, h)
            label = classify_component(w, h)
            
            # Noise Filtering
            if label and str(label).lower() != "noise":
                elements.append({
                    "id": f"elem_{idx}",
                    "label": label,
                    "confidence": 0.92,
                    "box": {"x": x, "y": y, "width": w, "height": h},
                    "features": features
                })

    return {
        "status": "success",
        "total_elements": len(elements),
        "predictions": elements
    }


# ==============================================================================
# PRIORITY 3: SPATIAL HIERARCHY & LAYOUT-TO-CODE SYNTHESIZER
# ==============================================================================

def _parse_confidence(conf_val: Any) -> float:
    """Parses confidence into a float between 0.0 and 1.0."""
    if isinstance(conf_val, (int, float)):
        val = float(conf_val)
        return val / 100.0 if val > 1.0 else val
    if isinstance(conf_val, str):
        cleaned = conf_val.strip().rstrip("%")
        try:
            val = float(cleaned)
            return val / 100.0 if val > 1.0 else val
        except ValueError:
            return 0.5
    return 0.5


def _normalize_detected_element(raw_elem: Dict[str, Any], idx: int) -> Dict[str, Any]:
    """Normalizes an element into a consistent spatial node format."""
    name = raw_elem.get("class_name") or raw_elem.get("name") or raw_elem.get("label", "TextBox")
    conf = raw_elem.get("conf") or f"{int(round(raw_elem.get('confidence', 0.9) * 100))}%"
    conf_score = _parse_confidence(raw_elem.get("confidence") or raw_elem.get("conf") or 0.88)
    
    # Extract coordinates
    if "box" in raw_elem and isinstance(raw_elem["box"], (list, tuple)) and len(raw_elem["box"]) == 4:
        # [ymin, xmin, ymax, xmax] format from prediction contract or [x, y, w, h]
        b = raw_elem["box"]
        if "x1" in raw_elem and "y1" in raw_elem:
            x1, y1, x2, y2 = raw_elem["x1"], raw_elem["y1"], raw_elem["x2"], raw_elem["y2"]
        else:
            # Assume [ymin, xmin, ymax, xmax]
            y1, x1, y2, x2 = int(b[0]), int(b[1]), int(b[2]), int(b[3])
    elif "bounding_box" in raw_elem:
        bb = raw_elem["bounding_box"]
        x1 = bb.get("x", 0)
        y1 = bb.get("y", 0)
        x2 = x1 + bb.get("w", bb.get("width", 50))
        y2 = y1 + bb.get("h", bb.get("height", 30))
    else:
        x1 = raw_elem.get("x1", raw_elem.get("x", 0))
        y1 = raw_elem.get("y1", raw_elem.get("y", 0))
        x2 = raw_elem.get("x2", x1 + raw_elem.get("w", raw_elem.get("width", 100)))
        y2 = raw_elem.get("y2", y1 + raw_elem.get("h", raw_elem.get("height", 40)))

    w = max(1, x2 - x1)
    h = max(1, y2 - y1)
    area = w * h

    return {
        "id": raw_elem.get("id", f"node_{idx}"),
        "name": name,
        "class_name": raw_elem.get("class_name", name),
        "label": name,
        "conf": conf,
        "conf_score": conf_score,
        "x1": int(x1),
        "y1": int(y1),
        "x2": int(x2),
        "y2": int(y2),
        "w": int(w),
        "h": int(h),
        "area": int(area),
        "color": raw_elem.get("color", "bg-cyan-500"),
        "text": raw_elem.get("text"),
        "label_above": raw_elem.get("label_above"),
        "placeholder": raw_elem.get("placeholder"),
        "type": raw_elem.get("type"),
        "variant": raw_elem.get("variant"),
        "subtitle": raw_elem.get("subtitle"),
        "context": raw_elem.get("context"),
        "brand_name": raw_elem.get("brand_name"),
        "highlight_text": raw_elem.get("highlight_text"),
        "href": raw_elem.get("href"),
        "checked": raw_elem.get("checked"),
        "level": raw_elem.get("level"),
        "children": []
    }


def sanitize_redundant_boxes(elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Task 3: Non-Maximum Suppression (NMS) Sanitizer.
    Before clustering, filter out nested duplicate bounding boxes:
    If a low-confidence bounding box is >= 75% contained inside another bounding box
    of the same or conflicting type (e.g., duplicate TextBox inside Button), prune the redundant child box.
    """
    if not elements or len(elements) <= 1:
        return elements

    container_types = {"card", "container"}
    pruned_ids = set()

    for i, a in enumerate(elements):
        if a["id"] in pruned_ids:
            continue
        a_name = a["name"].lower()
        if a_name in container_types:
            continue

        for j, b in enumerate(elements):
            if i == j or b["id"] in pruned_ids:
                continue
            b_name = b["name"].lower()
            if b_name in container_types:
                continue

            # Compute intersection area
            ix1 = max(a["x1"], b["x1"])
            iy1 = max(a["y1"], b["y1"])
            ix2 = min(a["x2"], b["x2"])
            iy2 = min(a["y2"], b["y2"])
            iw = max(0, ix2 - ix1)
            ih = max(0, iy2 - iy1)
            inter_area = iw * ih

            if inter_area <= 0:
                continue

            area_a = max(1, a["area"])
            area_b = max(1, b["area"])
            containment_b_in_a = inter_area / area_b
            containment_a_in_b = inter_area / area_a

            conf_a = a.get("conf_score", 0.5)
            conf_b = b.get("conf_score", 0.5)

            # Case 1: B is >= 75% contained inside A
            if containment_b_in_a >= 0.75:
                if conf_b < conf_a or (conf_b == conf_a and area_b <= area_a):
                    pruned_ids.add(b["id"])
                elif conf_a < conf_b and containment_a_in_b >= 0.75:
                    pruned_ids.add(a["id"])
                    break

            # Case 2: A is >= 75% contained inside B
            elif containment_a_in_b >= 0.75:
                if conf_a < conf_b or (conf_a == conf_b and area_a <= area_b):
                    pruned_ids.add(a["id"])
                    break
                elif conf_b < conf_a and containment_b_in_a >= 0.75:
                    pruned_ids.add(b["id"])

    return [el for el in elements if el["id"] not in pruned_ids]


def compute_vertical_overlap(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    """
    Computes vertical intersection ratio between bounding boxes A and B:
    Overlap_y = (min(y2_A, y2_B) - max(y1_A, y1_B)) / min(h_A, h_B)
    """
    y1_a, y2_a, h_a = a["y1"], a["y2"], a["h"]
    y1_b, y2_b, h_b = b["y1"], b["y2"], b["h"]

    inter_y = min(y2_a, y2_b) - max(y1_a, y1_b)
    if inter_y <= 0:
        return 0.0

    min_h = min(h_a, h_b)
    if min_h <= 0:
        return 0.0

    return inter_y / float(min_h)


def are_horizontally_aligned_peers(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """
    Checks if elements A and B can form a horizontal RowCluster:
      1. Neither is a standalone type (Heading, Image) or a container with enclosed children.
      2. Overlap_y >= 0.5 (50% or more vertical overlap).
      3. Height ratio is balanced (min_h / max_h >= 0.35).
      4. They are not overlapping on the X axis (inter_x <= tolerance).
    """
    standalone_types = {"heading", "header", "title", "image", "img", "image_placeholder", "photo"}
    if a["name"].lower() in standalone_types or b["name"].lower() in standalone_types:
        return False

    if a.get("children") or b.get("children"):
        return False

    overlap_y = compute_vertical_overlap(a, b)
    if overlap_y < 0.5:
        return False

    min_h = min(a["h"], b["h"])
    max_h = max(a["h"], b["h"])
    if max_h > 0 and (min_h / float(max_h)) < 0.35:
        return False

    ix1 = max(a["x1"], b["x1"])
    ix2 = min(a["x2"], b["x2"])
    inter_x = ix2 - ix1
    min_w = min(a["w"], b["w"])
    x_tolerance = max(15, int(0.15 * min_w))
    if inter_x > x_tolerance:
        return False

    return True


def cluster_elements_into_rows(elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Task 1: Spatial Clustering Algorithm.
    Groups horizontally aligned elements into a single horizontal row (RowCluster).
    Sorts elements within RowCluster from left to right by their x1 coordinate.
    If elements do not share vertical overlap with peers, keeps them as independent block items.
    """
    if not elements:
        return []
    if len(elements) == 1:
        return elements

    items = list(elements)
    n = len(items)

    adj = {i: [] for i in range(n)}
    for i in range(n):
        for j in range(i + 1, n):
            if are_horizontally_aligned_peers(items[i], items[j]):
                adj[i].append(j)
                adj[j].append(i)

    visited = set()
    clusters = []

    for i in range(n):
        if i in visited:
            continue

        comp = []
        queue = [i]
        visited.add(i)

        while queue:
            curr = queue.pop(0)
            comp.append(curr)
            for neighbor in adj[curr]:
                if neighbor not in visited:
                    # Consistency check: neighbor must not overlap on X with any node in comp
                    neigh_el = items[neighbor]
                    has_x_conflict = False
                    for existing_idx in comp:
                        ex_el = items[existing_idx]
                        ix1 = max(neigh_el["x1"], ex_el["x1"])
                        ix2 = min(neigh_el["x2"], ex_el["x2"])
                        inter_x = ix2 - ix1
                        min_w = min(neigh_el["w"], ex_el["w"])
                        if inter_x > max(15, int(0.15 * min_w)):
                            has_x_conflict = True
                            break
                    if not has_x_conflict:
                        visited.add(neighbor)
                        queue.append(neighbor)

        cluster_elements = [items[idx] for idx in comp]
        cluster_elements.sort(key=lambda el: el["x1"])

        if len(cluster_elements) >= 2:
            is_all_buttons = all(el["name"].lower() in ["button", "btn", "submit"] for el in cluster_elements)
            row_y1 = min(el["y1"] for el in cluster_elements)
            row_x1 = min(el["x1"] for el in cluster_elements)
            row_y2 = max(el["y2"] for el in cluster_elements)
            row_x2 = max(el["x2"] for el in cluster_elements)

            clusters.append({
                "type": "row_cluster",
                "is_row": True,
                "is_buttons": is_all_buttons,
                "elements": cluster_elements,
                "y1": row_y1,
                "x1": row_x1,
                "y2": row_y2,
                "x2": row_x2,
                "w": max(1, row_x2 - row_x1),
                "h": max(1, row_y2 - row_y1),
                "area": max(1, (row_x2 - row_x1) * (row_y2 - row_y1)),
                "name": "RowCluster",
                "conf": "100%",
                "children": []
            })
        else:
            clusters.append(cluster_elements[0])

    clusters.sort(key=lambda c: (c["y1"], c["x1"]))
    return clusters


def _is_enclosed(parent: Dict[str, Any], child: Dict[str, Any], margin: int = 15) -> bool:
    """Returns True if child lies inside parent with margin tolerance and parent is larger."""
    if parent["id"] == child["id"]:
        return False
    if parent["area"] <= child["area"] * 1.25:
        return False
    
    return (
        parent["x1"] - margin <= child["x1"] and
        parent["y1"] - margin <= child["y1"] and
        child["x2"] <= parent["x2"] + margin and
        child["y2"] <= parent["y2"] + margin
    )


TEXTBOX_INPUT_KEYWORDS = [
    "email", "password", "username", "phone", "name", "address", "search", "@", "user@"
]

ACTION_VERB_KEYWORDS = [
    "sign in", "login", "submit", "sign up", "register", "continue", "next", "save", "delete"
]

STANDALONE_TITLE_KEYWORDS = [
    "welcome back", "case details", "dashboard"
]


def apply_semantic_reclassification(
    elements: List[Dict[str, Any]],
    image: Optional[np.ndarray] = None,
    sort_reading_order: bool = False
) -> List[Dict[str, Any]]:
    """
    Task 2: Geometric & Contextual Guardrails Engine
    Inspects bounding box geometry, aspect ratios, image fill, and extracted OCR text/labels:
    1. Contextual Keyword Rule Engine:
       - If element['text'] or element.get('label_above') matches:
         ["email", "password", "username", "phone", "name", "address", "search", "@", "user@"]:
           -> Set element['class_name'] = 'TextBox'
           -> Set element['placeholder'] = matched_text
       - If text matches short action verbs:
         ["sign in", "login", "submit", "sign up", "register", "continue", "next", "save", "delete"]
         inside a bounded rectangle:
           -> Set element['class_name'] = 'Button'
           -> Set element['variant'] = 'primary'
       - If text matches standalone title text ("welcome back", "case details", "dashboard")
         without a bounding container:
           -> Set element['class_name'] = 'Heading'
    2. Aspect Ratio & Dimension Guardrails:
       - For any Button candidate:
         - If height 30px <= h <= 65px and elongated width (w >= 150px or aspect_ratio >= 2.5) without action text:
           reclassify as TextBox.
         - If height > 75px and width > 120px without action text:
           reclassify as container.
    3. Micro-Checkbox & Noise Suppression:
       - Set minimum area threshold for CheckBox detection (width >= 15px, height >= 15px, aspect ratio between 0.75 and 1.3).
       - Any pencil noise or shading smaller than 15x15 is discarded, not classified as CheckBox or RadioButton.
    """
    if not elements:
        return []

    # 1. Normalize dimensions and coordinates, and filter micro noise
    valid_elements = []
    for elem in elements:
        name = elem.get("class_name") or elem.get("name") or elem.get("label", "")
        name_lower = name.lower()

        w = elem.get("w", 0)
        h = elem.get("h", 0)
        y1 = elem.get("y1", 0)
        x1 = elem.get("x1", 0)
        if (w == 0 or h == 0) and "box" in elem and len(elem["box"]) == 4:
            b = elem["box"]
            y1 = int(b[0])
            x1 = int(b[1])
            y2 = int(b[2])
            x2 = int(b[3])
            w = max(1, x2 - x1)
            h = max(1, y2 - y1)
            elem["x1"] = x1
            elem["y1"] = y1
            elem["x2"] = x2
            elem["y2"] = y2
            elem["w"] = w
            elem["h"] = h
        elif "x1" in elem and "y1" in elem:
            y1 = elem["y1"]
            x1 = elem["x1"]
            x2 = elem.get("x2", x1 + elem.get("w", elem.get("width", 100)))
            y2 = elem.get("y2", y1 + elem.get("h", elem.get("height", 40)))
            w = max(1, x2 - x1)
            h = max(1, y2 - y1)
            elem["x1"] = x1
            elem["y1"] = y1
            elem["x2"] = x2
            elem["y2"] = y2
            elem["w"] = w
            elem["h"] = h

        # Ensure box is in [ymin, xmin, ymax, xmax] contract
        if "box" not in elem or not isinstance(elem["box"], (list, tuple)) or len(elem["box"]) != 4:
            elem["box"] = [y1, x1, y1 + h, x1 + w]

        aspect_ratio = float(w) / float(h) if h > 0 else 0.0

        # Suppress micro-checkbox hallucination and pencil noise:
        is_check_or_radio = name_lower in ["checkbox", "check_box", "radiobutton", "radio_button", "radio"]
        if is_check_or_radio and (w < 15 or h < 15):
            continue

        if name_lower in ["checkbox", "check_box"]:
            if not (0.75 <= aspect_ratio <= 1.3):
                continue

        valid_elements.append(elem)

    elements = valid_elements
    if not elements:
        return []

    # Find sketch vertical bounds to know what is at the top of the canvas
    all_y1 = [int(el["box"][0]) for el in elements]
    min_y = min(all_y1) if all_y1 else 0
    max_y = max(all_y1) if all_y1 else 500
    y_range = max(1, max_y - min_y)

    for elem in elements:
        name = elem.get("class_name") or elem.get("name") or elem.get("label", "")
        name_lower = name.lower()
        raw_text = (elem.get("text") or "").strip()
        text_lower = raw_text.lower()
        label_above = (elem.get("label_above") or "").strip()
        label_lower = label_above.lower()
        conf_val = elem.get("confidence") or elem.get("conf") or 0.5
        conf_score = _parse_confidence(conf_val)

        w = elem.get("w", 0)
        h = elem.get("h", 0)
        y1 = elem.get("y1", 0)
        x1 = elem.get("x1", 0)
        aspect_ratio = float(w) / float(h) if h > 0 else 0.0

        # --- Rule 0: Link / Anchor Preservation ---
        if name_lower in ["link", "anchor"] or (raw_text and raw_text.endswith("?")):
            elem["class_name"] = "Link"
            elem["name"] = "Link"
            elem["label"] = "Link"
            elem["color"] = "bg-pink-500"
            elem["text"] = raw_text
            continue

        # --- Rule 1: Contextual Keyword Rule Engine - Input Keywords -> TextBox ---
        matched_input_text = None
        # 1. Check text inside the box first
        for kw in TEXTBOX_INPUT_KEYWORDS:
            if kw in text_lower:
                matched_input_text = raw_text
                break
        # 2. Check label immediately above if inside text didn't match
        if not matched_input_text:
            for kw in TEXTBOX_INPUT_KEYWORDS:
                if kw in label_lower:
                    matched_input_text = label_above
                    break

        if matched_input_text:
            elem["class_name"] = "TextBox"
            elem["name"] = "TextBox"
            elem["label"] = "TextBox"
            elem["color"] = "bg-cyan-500"
            elem["placeholder"] = matched_input_text
            if not elem.get("text"):
                elem["text"] = matched_input_text
            continue

        # --- Rule 2: Short Action Verbs inside bounded rectangle -> Button ---
        is_action_verb = any(v in text_lower for v in ACTION_VERB_KEYWORDS)
        if is_action_verb and w >= 10 and h >= 10:
            elem["class_name"] = "Button"
            elem["name"] = "Button"
            elem["label"] = "Button"
            elem["variant"] = "primary"
            elem["color"] = "bg-rose-500"
            elem["text"] = raw_text
            continue

        # --- Rule 3: Standalone Title Text without bounding container -> Heading ---
        is_standalone_title = any(t in text_lower for t in STANDALONE_TITLE_KEYWORDS)
        if is_standalone_title:
            elem["class_name"] = "Heading"
            elem["name"] = "Heading"
            elem["label"] = "Heading"
            elem["color"] = "bg-purple-500"
            elem["text"] = raw_text
            continue

        # --- Rule 4: Aspect Ratio & Dimension Guardrails for Button candidates ---
        if name_lower in ["button", "btn", "submit"]:
            if 30 <= h <= 65:
                # Elongated empty or non-action box -> TextBox (unless high confidence filled button)
                if (not raw_text or not is_action_verb) and (w >= 150 or aspect_ratio >= 2.5):
                    is_solid_filled = False
                    if image is not None and image.size > 0:
                        try:
                            ih, iw = image.shape[:2]
                            cy1 = max(0, min(ih - 1, y1 + int(0.15 * h)))
                            cy2 = max(0, min(ih, y1 + int(0.85 * h)))
                            cx1 = max(0, min(iw - 1, x1 + int(0.15 * w)))
                            cx2 = max(0, min(iw, x1 + int(0.85 * w)))
                            if cy2 > cy1 and cx2 > cx1:
                                crop = image[cy1:cy2, cx1:cx2]
                                gray_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if len(crop.shape) == 3 else crop
                                if np.mean(gray_crop) < 110:
                                    is_solid_filled = True
                        except Exception:
                            is_solid_filled = False

                    if not is_solid_filled and conf_score < 0.85:
                        elem["class_name"] = "TextBox"
                        elem["name"] = "TextBox"
                        elem["label"] = "TextBox"
                        elem["color"] = "bg-cyan-500"
                        if not elem.get("placeholder"):
                            elem["placeholder"] = raw_text if raw_text else "Enter text..."
                        continue
            elif h > 75 and w > 120 and not is_action_verb:
                # Too tall for a standard button, reclassify as container
                elem["class_name"] = "container"
                elem["name"] = "container"
                elem["label"] = "container"
                elem["color"] = "bg-slate-500"
                continue

        # Ensure consistent class_name / name / label
        if not elem.get("class_name"):
            elem["class_name"] = elem.get("name") or elem.get("label", "TextBox")

    if sort_reading_order:
        elements.sort(key=lambda elem: (elem['box'][0], elem['box'][1]))

    return elements


def build_spatial_hierarchy(elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    1. Normalizes elements into spatial nodes.
    2. NMS Sanitizer: Prunes nested duplicate bounding boxes before clustering.
    3. Spatial Sort: Sorts components primarily by vertical coordinate (y1), then horizontal (x1).
    4. Container Grouping: Groups child elements that lie inside card/container bounding boxes.
       Prevents top headings from being pushed to the bottom.
    """
    elements = apply_semantic_reclassification(elements, sort_reading_order=True)
    normalized = [_normalize_detected_element(el, i + 1) for i, el in enumerate(elements)]
    if not normalized:
        return []

    # Apply Task 3 NMS Sanitizer
    sanitized = sanitize_redundant_boxes(normalized)

    # Sort all by y1, then x1
    sanitized.sort(key=lambda item: (item["y1"], item["x1"]))

    # Identify container candidates (explicit card/container or large bounding boxes)
    container_types = {"card", "container"}
    non_container_types = {
        "heading", "header", "title", "label", "paragraph", "desc",
        "button", "btn", "submit", "textbox", "input", "input_field", "textfield",
        "checkbox", "radiobutton", "radio", "link", "footerlink", "footer_link",
        "brandheader", "brand_header", "heroimage", "hero_image", "image", "img", "photo"
    }
    
    # Check parent-child enclosure
    child_ids = set()
    for parent in sanitized:
        p_name = parent["name"].lower()
        is_container_candidate = (p_name in container_types) or (
            p_name not in non_container_types and parent["area"] > 25000 and parent["w"] > 180 and parent["h"] > 120
        )
        
        if is_container_candidate:
            for child in sanitized:
                c_name = child["name"].lower()
                # Prevent headings detected at the top of the sketch from being swallowed or pushed to the bottom
                if c_name in {"heading", "header", "title"} and child["y1"] <= parent["y1"] + 25:
                    continue
                if child["id"] not in child_ids and _is_enclosed(parent, child):
                    parent["children"].append(child)
                    child_ids.add(child["id"])

    # Root elements are those not enclosed as children of another container
    root_elements = [el for el in sanitized if el["id"] not in child_ids]
    
    # Sort children of each container spatially as well
    for el in root_elements:
        if el["children"]:
            el["children"].sort(key=lambda c: (c["y1"], c["x1"]))

    root_elements.sort(key=lambda r: (r["y1"], r["x1"]))
    return root_elements


_RAW_PLACEHOLDER_NOISE = {
    "image", "img", "image asset", "image placeholder", "logo", "photo",
    "textbox", "input", "input_field", "text_box", "textfield",
    "action button", "button", "button 1", "button 2", "container", "card"
}

THEME_PALETTES: Dict[str, Dict[str, str]] = {
    "modern_dark": {
        "page_bg": "min-h-screen bg-[#0b0f19] bg-gradient-to-br from-slate-950 via-[#0d1323] to-indigo-950/60 flex items-center justify-center p-4",
        "card": "rounded-2xl bg-[#111827]/90 border border-white/10 backdrop-blur-xl shadow-2xl text-slate-100",
        "nested_card": "rounded-2xl bg-white/[0.03] border border-white/10 shadow-lg",
        "heading": "text-2xl font-bold tracking-tight text-white",
        "subtitle": "text-sm text-slate-400 mt-1",
        "label": "block text-xs font-medium text-zinc-300",
        "input": "bg-slate-900/80 border border-slate-700 text-white text-xs placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-cyan-500/40 focus:border-cyan-400 transition-all",
        "input_icon": "text-slate-400",
        "eye_btn": "text-slate-400 hover:text-cyan-300",
        "primary_btn": "bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-semibold text-xs shadow-lg shadow-cyan-500/20 transition-all cursor-pointer",
        "secondary_btn": "border border-white/10 hover:bg-white/5 text-slate-300 font-semibold text-xs transition-all cursor-pointer",
        "checkbox": "w-4 h-4 rounded bg-slate-900/80 border-slate-700 accent-cyan-500 text-cyan-500 focus:ring-2 focus:ring-cyan-500/40 cursor-pointer",
        "checkbox_label": "flex items-center gap-2.5 text-xs text-slate-300 cursor-pointer",
        "link": "text-xs text-cyan-400 hover:text-cyan-300 hover:underline underline-offset-2 transition-colors",
        "footer_text": "text-xs text-slate-400 mt-4 text-center",
        "footer_link": "text-cyan-400 font-medium hover:underline",
        "paragraph": "text-xs text-slate-400 leading-relaxed",
        "select": "bg-slate-900/80 border border-slate-700 text-white text-xs focus:outline-none focus:ring-2 focus:ring-cyan-500/40 focus:border-cyan-400 cursor-pointer",
        "option": "bg-[#0b0f19] text-white",
        "brand_bg": "bg-gradient-to-br from-cyan-500 to-blue-600 shadow-lg shadow-cyan-500/25 ring-1 ring-white/20",
        "brand_icon": "text-white",
        "brand_text": "text-xs font-semibold tracking-wide text-slate-300",
        "hero_bg": "bg-gradient-to-br from-slate-900 via-cyan-950/50 to-indigo-950/70 border border-white/10",
        "hero_icon": "text-cyan-400",
        "hero_text": "text-xs font-medium text-slate-300",
        "nav_border": "border-b border-white/10",
        "fallback_box": "bg-slate-900/60 border border-white/10 text-slate-300",
    },
    "clean_light": {
        "page_bg": "min-h-screen bg-gradient-to-br from-slate-50 via-blue-50/40 to-indigo-50/50 flex items-center justify-center p-4",
        "card": "rounded-2xl bg-white border border-slate-100 shadow-xl text-slate-900",
        "nested_card": "rounded-2xl bg-slate-50 border border-slate-200 shadow-sm",
        "heading": "text-2xl font-bold tracking-tight text-slate-900",
        "subtitle": "text-sm text-slate-500 mt-1",
        "label": "block text-xs font-medium text-slate-700",
        "input": "bg-white border border-slate-200 text-slate-900 text-xs placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500 transition-all",
        "input_icon": "text-slate-400",
        "eye_btn": "text-slate-400 hover:text-blue-600",
        "primary_btn": "bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs shadow-md shadow-blue-500/20 transition-all cursor-pointer",
        "secondary_btn": "border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs transition-all cursor-pointer",
        "checkbox": "w-4 h-4 rounded bg-white border-slate-300 accent-blue-600 text-blue-600 focus:ring-2 focus:ring-blue-500/30 cursor-pointer",
        "checkbox_label": "flex items-center gap-2.5 text-xs text-slate-600 cursor-pointer",
        "link": "text-xs text-blue-600 hover:text-blue-700 hover:underline underline-offset-2 transition-colors",
        "footer_text": "text-xs text-slate-500 mt-4 text-center",
        "footer_link": "text-blue-600 font-medium hover:underline",
        "paragraph": "text-xs text-slate-600 leading-relaxed",
        "select": "bg-white border border-slate-200 text-slate-900 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500 cursor-pointer",
        "option": "bg-white text-slate-900",
        "brand_bg": "bg-gradient-to-br from-blue-500 to-indigo-600 shadow-lg shadow-blue-500/25 ring-1 ring-blue-500/20",
        "brand_icon": "text-white",
        "brand_text": "text-xs font-semibold tracking-wide text-slate-600",
        "hero_bg": "bg-gradient-to-br from-slate-100 via-blue-50 to-indigo-50 border border-slate-200",
        "hero_icon": "text-blue-600",
        "hero_text": "text-xs font-medium text-slate-600",
        "nav_border": "border-b border-slate-200",
        "fallback_box": "bg-slate-50 border border-slate-200 text-slate-700",
    },
    "vibrant_brand": {
        "page_bg": "min-h-screen bg-gradient-to-br from-violet-600 via-fuchsia-500 to-orange-400 flex items-center justify-center p-4",
        "card": "rounded-2xl bg-white/15 backdrop-blur-2xl border border-white/25 shadow-2xl text-white",
        "nested_card": "rounded-2xl bg-white/10 border border-white/20 shadow-lg",
        "heading": "text-2xl font-bold tracking-tight text-white",
        "subtitle": "text-sm text-white/75 mt-1",
        "label": "block text-xs font-medium text-white/90",
        "input": "bg-white/15 border border-white/25 text-white text-xs placeholder-white/60 focus:outline-none focus:ring-2 focus:ring-amber-300/50 focus:border-white/60 transition-all",
        "input_icon": "text-white/75",
        "eye_btn": "text-white/75 hover:text-white",
        "primary_btn": "bg-gradient-to-r from-amber-400 via-pink-500 to-purple-600 hover:opacity-95 text-white font-semibold text-xs shadow-lg transition-all cursor-pointer",
        "secondary_btn": "border border-white/25 hover:bg-white/10 text-white font-semibold text-xs transition-all cursor-pointer",
        "checkbox": "w-4 h-4 rounded bg-white/15 border-white/30 accent-amber-400 text-amber-400 focus:ring-2 focus:ring-amber-300/50 cursor-pointer",
        "checkbox_label": "flex items-center gap-2.5 text-xs text-white/90 cursor-pointer",
        "link": "text-xs text-amber-200 hover:text-white hover:underline underline-offset-2 transition-colors",
        "footer_text": "text-xs text-white/75 mt-4 text-center",
        "footer_link": "text-amber-200 font-medium hover:underline",
        "paragraph": "text-xs text-white/80 leading-relaxed",
        "select": "bg-white/15 border border-white/25 text-white text-xs focus:outline-none focus:ring-2 focus:ring-amber-300/50 focus:border-white/60 cursor-pointer",
        "option": "bg-violet-900 text-white",
        "brand_bg": "bg-gradient-to-br from-amber-300 to-pink-500 shadow-lg shadow-pink-500/30 ring-1 ring-white/30",
        "brand_icon": "text-white",
        "brand_text": "text-xs font-semibold tracking-wide text-white/85",
        "hero_bg": "bg-gradient-to-br from-violet-700/70 via-fuchsia-600/50 to-orange-400/50 border border-white/25",
        "hero_icon": "text-amber-200",
        "hero_text": "text-xs font-medium text-white/90",
        "nav_border": "border-b border-white/20",
        "fallback_box": "bg-white/10 border border-white/20 text-white",
    },
}


def _normalize_theme_name(theme: Optional[str]) -> str:
    t = (theme or "modern_dark").strip().lower().replace("-", "_").replace(" ", "_")
    if t in THEME_PALETTES:
        return t
    if "light" in t:
        return "clean_light"
    if "vibrant" in t or "brand" in t or "purple" in t:
        return "vibrant_brand"
    return "modern_dark"


def _get_palette(theme: Optional[str]) -> Dict[str, str]:
    return THEME_PALETTES[_normalize_theme_name(theme)]


def _make_state_var(label_text: str, input_type: str, used_vars: set) -> Tuple[str, str]:
    """Derives a clean, unique React camelCase state variable and setter from an input label."""
    if input_type == "email" and "email" not in used_vars:
        base = "email"
    elif input_type == "password" and "password" not in used_vars:
        base = "password"
    else:
        words = re.findall(r"[a-zA-Z0-9]+", label_text or "")
        if words:
            base = words[0].lower() + "".join(w.capitalize() for w in words[1:])
        else:
            base = "fieldValue"
        if base and base[0].isdigit():
            base = f"field{base}"
        if base in {"const", "let", "var", "function", "return", "class", "showPassword"}:
            base = f"{base}Value"

    candidate = base
    suffix = 2
    while candidate in used_vars:
        candidate = f"{base}{suffix}"
        suffix += 1
    used_vars.add(candidate)
    setter = f"set{candidate[0].upper()}{candidate[1:]}"
    return candidate, setter


def _svg_input_icon(attr: str, input_type: str, icon_cls: str) -> str:
    """Returns a crisp 16x16 inline SVG icon for the input prefix."""
    base_props = f'{attr}="w-4 h-4 {icon_cls} shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"'
    if input_type == "email":
        inner = '<rect x="2" y="4" width="20" height="16" rx="2" /><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" />'
    elif input_type == "password":
        inner = '<rect x="3" y="11" width="18" height="11" rx="2" ry="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" />'
    elif input_type == "search":
        inner = '<circle cx="11" cy="11" r="8" /><path d="m21 21-4.3-4.3" />'
    elif input_type == "tel":
        inner = '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" />'
    else:
        inner = '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" />'
    return f"<svg {base_props}>{inner}</svg>"


def _svg_button_icon(attr: str, text: str) -> str:
    """Returns a crisp 16x16 inline SVG icon matching button intent."""
    low = (text or "").lower()
    base_props = f'{attr}="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"'
    if any(k in low for k in ["generate", "create", "ai", "sparkle", "magic"]):
        inner = '<path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z" />'
    elif any(k in low for k in ["save", "update"]):
        inner = '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" /><polyline points="17 21 17 13 7 13 7 21" /><polyline points="7 3 7 8 15 8" />'
    else:
        inner = '<path d="M5 12h14" /><path d="m12 5 7 7-7 7" />'
    return f"<svg {base_props}>{inner}</svg>"


def _infer_context_button_label(
    extracted_text: Optional[str],
    is_secondary: bool,
    in_row: bool,
    count: int,
    has_password: bool = False,
    has_email: bool = False
) -> str:
    """Infers realistic SaaS button labels, never emitting generic 'Action Button' or 'Button N'."""
    if extracted_text:
        low = extracted_text.strip().lower()
        if not re.match(r"^(button|btn)\s*\d+$", low) and low not in _RAW_PLACEHOLDER_NOISE:
            return extracted_text
    if is_secondary:
        sec_texts = ["Cancel", "Reset", "Back", "Dismiss"]
        return sec_texts[(count - 1) % len(sec_texts)]
    if has_password and has_email:
        return "Sign In"
    if has_password:
        return "Continue"
    if in_row:
        btn_texts = ["Save Changes", "Submit", "Continue", "Confirm"]
        return btn_texts[(count - 1) % len(btn_texts)]
    btn_texts = ["Continue", "Sign In", "Save Changes", "Submit", "Get Started"]
    return btn_texts[(count - 1) % len(btn_texts)]


def _clean_ocr_text_value(raw: Any) -> Optional[str]:
    """Sanitizes noisy OCR artifacts while preserving valid labels, emails, and passwords."""
    if raw is None:
        return None
    text = re.sub(r"\s+", " ", str(raw)).strip()
    if not text:
        return None
    # Strip stray leading/trailing wireframe punctuation while keeping @, ?, !, *, •
    text = text.strip(" ._-|~`'\":;,[](){}\\/")
    if not text:
        return None
    # Reject merged multi-field OCR garbage or heavy symbol noise
    non_alnum = sum(1 for ch in text if not (ch.isalnum() or ch in " .@_-?!'•*"))
    if len(text) > 50 or (len(text) > 4 and non_alnum / len(text) > 0.35):
        return None
    if text.lower() in _RAW_PLACEHOLDER_NOISE:
        return None
    return text


def _infer_heading_subtitle(
    heading_text: str,
    explicit_subtitle: Optional[str] = None,
    page_intent: Optional[str] = None
) -> Optional[str]:
    """Provides realistic SaaS microcopy subtitles when absent on key page headings."""
    if explicit_subtitle and str(explicit_subtitle).strip():
        return str(explicit_subtitle).strip()
    h_low = (heading_text or "").lower()
    if any(k in h_low for k in ["welcome back", "sign in", "log in", "login"]):
        return "Sign in to continue to your account"
    if any(k in h_low for k in ["create account", "sign up", "get started", "register"]):
        return "Get started with your free workspace"
    if any(k in h_low for k in ["dashboard", "analytics", "overview"]):
        return "Real-time metrics and workspace activity"
    if page_intent == "login":
        return "Sign in to continue to your account"
    if page_intent == "signup":
        return "Create your account to get started"
    return None


def _render_brand_or_hero_image(
    attr: str,
    context: Optional[str] = None,
    caption: Optional[str] = None,
    brand_name: Optional[str] = None,
    w: Optional[int] = None,
    h: Optional[int] = None,
    c_type: str = "image",
    theme: str = "modern_dark"
) -> str:
    """
    Renders either a sleek Brand Emblem / Logo Mark (for auth_logo / small square top boxes)
    or a styled Gradient Mesh Hero Visual (for wide banner / hero images).
    Never emits raw 'Image Asset' or 'Image Placeholder' boxes.
    """
    pal = _get_palette(theme)
    ct = (c_type or "image").lower()
    ctx = (context or "").lower()
    is_small_square = bool(
        w and h and h > 0 and (0.55 <= (float(w) / float(h)) <= 1.75) and w <= 180 and h <= 160
    )
    is_logo = ("brand" in ct) or (ctx == "auth_logo") or (is_small_square and "hero" not in ct and ctx != "banner")

    clean_brand = _clean_ocr_text_value(brand_name) or _clean_ocr_text_value(caption)

    if is_logo:
        brand_line = (
            f'\n  <span {attr}="{pal["brand_text"]}">{clean_brand}</span>'
            if clean_brand else ""
        )
        return (
            f'<div {attr}="flex flex-col items-center text-center space-y-2 pb-1">\n'
            f'  <div {attr}="w-12 h-12 rounded-2xl {pal["brand_bg"]} flex items-center justify-center">\n'
            f'    <svg {attr}="w-6 h-6 {pal["brand_icon"]}" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">\n'
            f'      <path d="M12 2L2 7l10 5 10-5-10-5z" />\n'
            f'      <path d="M2 17l10 5 10-5" />\n'
            f'      <path d="M2 12l10 5 10-5" />\n'
            f'    </svg>\n'
            f'  </div>{brand_line}\n'
            f'</div>'
        )

    hero_caption = clean_brand or "Workspace Preview"
    return (
        f'<div {attr}="relative w-full aspect-video rounded-2xl overflow-hidden {pal["hero_bg"]} shadow-inner flex items-center justify-center p-6">\n'
        f'  <div {attr}="absolute -top-10 -left-10 w-36 h-36 rounded-full bg-cyan-500/20 blur-2xl" />\n'
        f'  <div {attr}="absolute -bottom-10 -right-10 w-40 h-40 rounded-full bg-blue-600/20 blur-2xl" />\n'
        f'  <div {attr}="relative z-10 flex flex-col items-center text-center gap-2">\n'
        f'    <div {attr}="w-10 h-10 rounded-xl bg-white/10 border border-white/15 backdrop-blur-md flex items-center justify-center">\n'
        f'      <svg {attr}="w-5 h-5 {pal["hero_icon"]}" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">\n'
        f'        <rect x="3" y="3" width="18" height="18" rx="3" />\n'
        f'        <circle cx="8.5" cy="8.5" r="1.5" />\n'
        f'        <path d="M21 15l-5-5L5 21" />\n'
        f'      </svg>\n'
        f'    </div>\n'
        f'    <span {attr}="{pal["hero_text"]}">{hero_caption}</span>\n'
        f'  </div>\n'
        f'</div>'
    )


def _render_heading_markup(
    attr: str,
    text: str,
    subtitle: Optional[str] = None,
    tag: str = "h1",
    centered: bool = False,
    theme: str = "modern_dark"
) -> str:
    """Renders crisp SaaS typography with optional muted subtitle."""
    pal = _get_palette(theme)
    h_tag = f'<{tag} {attr}="{pal["heading"]}">{text}</{tag}>'
    if subtitle:
        align_cls = "space-y-1 text-center" if centered else "space-y-1"
        return (
            f'<div {attr}="{align_cls}">\n'
            f'  {h_tag}\n'
            f'  <p {attr}="{pal["subtitle"]}">{subtitle}</p>\n'
            f'</div>'
        )
    return h_tag


def _resolve_input_fields(
    raw_label: Optional[str],
    raw_text: Optional[str],
    raw_placeholder: Optional[str],
    explicit_type: Optional[str],
    count: int,
    placeholder_override: Optional[str] = None
) -> Tuple[str, str, str]:
    """
    Resolves clean explicit <label>, HTML5 input type, and realistic placeholder
    while sanitizing merged OCR garbage.
    Returns: (label_text, input_type, placeholder)
    """
    clean_label = _clean_ocr_text_value(raw_label)
    clean_placeholder = _clean_ocr_text_value(raw_placeholder)
    clean_text = _clean_ocr_text_value(raw_text)

    if clean_label and clean_label.lower() in _RAW_PLACEHOLDER_NOISE:
        clean_label = None

    candidate_ph = placeholder_override or clean_placeholder or clean_text or ""
    in_type = _infer_input_type(explicit_type, candidate_ph, clean_label)

    # Always resolve a crisp explicit label
    if clean_label:
        label_text = clean_label
    elif in_type == "email":
        label_text = "Email Address"
    elif in_type == "password":
        label_text = "Password"
    elif in_type == "tel":
        label_text = "Phone Number"
    elif in_type == "search":
        label_text = "Search"
    elif placeholder_override and "first" in placeholder_override.lower():
        label_text = "First Name"
    elif placeholder_override and "last" in placeholder_override.lower():
        label_text = "Last Name"
    elif clean_text and len(clean_text.split()) <= 3 and "@" not in clean_text:
        label_text = clean_text.title()
    else:
        default_pairs = [
            ("Email Address", "email", "alex@company.com"),
            ("Password", "password", "••••••••"),
            ("Full Name", "text", "Alex Morgan"),
            ("Workspace Name", "text", "Acme Studio"),
        ]
        label_text, in_type, fallback_ph = default_pairs[(count - 1) % len(default_pairs)]
        if not candidate_ph:
            candidate_ph = fallback_ph

    # Resolve realistic placeholder
    if placeholder_override:
        placeholder = placeholder_override
    elif clean_placeholder:
        placeholder = clean_placeholder
    elif clean_text and clean_text.lower() != label_text.lower():
        placeholder = clean_text
    elif in_type == "email":
        placeholder = "alex@company.com"
    elif in_type == "password":
        placeholder = "••••••••"
    elif in_type == "tel":
        placeholder = "+1 (555) 234-5678"
    elif in_type == "search":
        placeholder = "Search workspace..."
    else:
        placeholder = f"Enter {label_text.lower()}..."

    return label_text, in_type, placeholder


def _render_textbox_markup(
    attr: str,
    label_text: str,
    input_type: str,
    placeholder: str,
    in_row: bool = False,
    theme: str = "modern_dark",
    state_tracker: Optional[Dict[str, Any]] = None
) -> str:
    """Always renders an explicit <label> above an icon-enhanced <input> with controlled useState and password toggle."""
    pal = _get_palette(theme)
    container_w = "flex-1 w-full" if in_row else "w-full"
    icon_svg = _svg_input_icon(attr, input_type, pal["input_icon"])
    is_jsx = (attr == "className")

    if is_jsx and state_tracker is not None:
        used_vars = state_tracker.setdefault("used_vars", set())
        inputs_list = state_tracker.setdefault("inputs", [])
        var_name, setter_name = _make_state_var(label_text, input_type, used_vars)
        inputs_list.append((var_name, setter_name))

        if input_type == "password":
            state_tracker["has_password"] = True
            return (
                f'<div className="{container_w} space-y-1.5">\n'
                f'  <label className="{pal["label"]}">{label_text}</label>\n'
                f'  <div className="relative flex items-center">\n'
                f'    <span className="absolute left-3.5 pointer-events-none flex items-center">{icon_svg}</span>\n'
                f'    <input type={{showPassword ? "text" : "password"}} value={{{var_name}}} onChange={{(e) => {setter_name}(e.target.value)}} placeholder="{placeholder}" className="w-full pl-10 pr-10 py-2.5 rounded-xl {pal["input"]}" />\n'
                f'    <button type="button" onClick={{() => setShowPassword((prev) => !prev)}} aria-label={{showPassword ? "Hide password" : "Show password"}} className="absolute right-3 flex items-center justify-center {pal["eye_btn"]} transition-colors cursor-pointer">\n'
                f'      {{showPassword ? (\n'
                f'        <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" /><line x1="1" y1="1" x2="23" y2="23" /></svg>\n'
                f'      ) : (\n'
                f'        <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" /><circle cx="12" cy="12" r="3" /></svg>\n'
                f'      )}}\n'
                f'    </button>\n'
                f'  </div>\n'
                f'</div>'
            )

        return (
            f'<div className="{container_w} space-y-1.5">\n'
            f'  <label className="{pal["label"]}">{label_text}</label>\n'
            f'  <div className="relative flex items-center">\n'
            f'    <span className="absolute left-3.5 pointer-events-none flex items-center">{icon_svg}</span>\n'
            f'    <input type="{input_type}" value={{{var_name}}} onChange={{(e) => {setter_name}(e.target.value)}} placeholder="{placeholder}" className="w-full pl-10 pr-3.5 py-2.5 rounded-xl {pal["input"]}" />\n'
            f'  </div>\n'
            f'</div>'
        )

    return (
        f'<div {attr}="{container_w} space-y-1.5">\n'
        f'  <label {attr}="{pal["label"]}">{label_text}</label>\n'
        f'  <div {attr}="relative flex items-center">\n'
        f'    <span {attr}="absolute left-3.5 pointer-events-none flex items-center">{icon_svg}</span>\n'
        f'    <input type="{input_type}" placeholder="{placeholder}" {attr}="w-full pl-10 pr-3.5 py-2.5 rounded-xl {pal["input"]}" />\n'
        f'  </div>\n'
        f'</div>'
    )


def _render_checkbox_markup(attr: str, label: str, checked: bool = False, theme: str = "modern_dark") -> str:
    """Renders a styled custom-accent checkbox."""
    pal = _get_palette(theme)
    checked_str = "defaultChecked " if (checked and attr == "className") else ("checked " if checked else "")
    return (
        f'<label {attr}="{pal["checkbox_label"]}">\n'
        f'  <input type="checkbox" {checked_str}{attr}="{pal["checkbox"]}" />\n'
        f'  <span>{label}</span>\n'
        f'</label>'
    )


def _render_link_markup(attr: str, text: str, href: str = "#details", theme: str = "modern_dark") -> str:
    """Renders an interactive styled link."""
    pal = _get_palette(theme)
    return f'<a href="{href}" {attr}="{pal["link"]}">{text}</a>'


def _render_footer_link_markup(
    attr: str,
    text: str,
    highlight_text: Optional[str] = None,
    href: str = "#signup",
    theme: str = "modern_dark"
) -> str:
    """Renders centered account/footer prompt with highlighted CTA link."""
    pal = _get_palette(theme)
    raw = (text or "Don't have an account?").strip()
    hi = (highlight_text or "").strip()
    if not hi and "?" in raw:
        parts = raw.split("?", 1)
        prefix = parts[0].strip() + "?"
        hi = parts[1].strip() or "Sign Up"
    elif not hi:
        lower_raw = raw.lower()
        matched_cta = None
        for cta in ["Sign Up", "Sign In", "Log In", "Register", "Create one"]:
            if cta.lower() in lower_raw:
                idx = lower_raw.rfind(cta.lower())
                prefix = raw[:idx].strip()
                hi = raw[idx:].strip()
                matched_cta = True
                break
        if not matched_cta:
            prefix = raw
            hi = "Sign Up"
    else:
        prefix = raw

    return (
        f'<p {attr}="{pal["footer_text"]}">\n'
        f'  {prefix} <a href="{href}" {attr}="{pal["footer_link"]}">{hi}</a>\n'
        f'</p>'
    )


def _render_button_markup(
    attr: str,
    text: str,
    variant: str = "primary",
    full_width: bool = True,
    theme: str = "modern_dark"
) -> str:
    """Renders production CTA or secondary outline button with crisp inline SVG icon."""
    pal = _get_palette(theme)
    if variant == "secondary":
        return (
            f'<button type="button" {attr}="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl {pal["secondary_btn"]}">{text}</button>'
        )
    w_cls = "w-full " if full_width else ""
    btn_icon = _svg_button_icon(attr, text)
    return (
        f'<button type="button" {attr}="{w_cls}inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl {pal["primary_btn"]}">'
        f'{btn_icon}{text}</button>'
    )


def _is_footer_prompt_text(text: Optional[str]) -> bool:
    if not text:
        return False
    low = text.lower()
    return (
        "don't have an account" in low
        or "already have an account" in low
        or "new here?" in low
        or "need an account" in low
    )


def _build_state_declarations(state_tracker: Dict[str, Any]) -> Tuple[str, str]:
    """Builds React import line and useState hook declarations for generated components."""
    inputs_list = state_tracker.get("inputs") or []
    has_password = bool(state_tracker.get("has_password"))
    if not inputs_list and not has_password:
        return 'import React from "react";', ""

    hooks = [f'  const [{var_name}, {setter_name}] = useState("");' for var_name, setter_name in inputs_list]
    if has_password:
        hooks.append('  const [showPassword, setShowPassword] = useState(false);')
    return 'import React, { useState } from "react";', "\n".join(hooks) + "\n\n"


def _wrap_react_component(
    comp_name: str,
    container_max_w: str,
    jsx_content: str,
    theme: str,
    state_tracker: Dict[str, Any]
) -> str:
    pal = _get_palette(theme)
    import_line, hooks_block = _build_state_declarations(state_tracker)
    return (
        f'{import_line}\n\n'
        f'export default function {comp_name}() {{\n'
        f'{hooks_block}'
        f'  return (\n'
        f'    <div className="{pal["page_bg"]}">\n'
        f'      <div className="w-full {container_max_w} mx-auto p-6 {pal["card"]} space-y-4">\n'
        f'{jsx_content}\n'
        f'      </div>\n'
        f'    </div>\n'
        f'  );\n'
        f'}}'
    )


def _render_element_markup(
    elem: Dict[str, Any],
    ctx_counts: Dict[str, int],
    is_jsx: bool = True,
    in_row: bool = False,
    is_secondary_btn: bool = False,
    placeholder_override: Optional[str] = None,
    theme: str = "modern_dark",
    state_tracker: Optional[Dict[str, Any]] = None,
    form_context: Optional[Dict[str, bool]] = None
) -> str:
    """
    Synthesizes clean, responsive React JSX and Tailwind CSS markup:
      - BrandHeader / HeroImage / Image -> Brand Emblem or Gradient Mesh Visual
      - Heading -> text-2xl bold heading + optional muted subtitle
      - TextBox / input_field -> explicit <label> + icon + useState <input> (+ showPassword toggle)
      - Button -> gradient primary CTA or secondary outline with inline SVG icon
      - CheckBox, RadioButton, Select, Link, FooterLink
    """
    pal = _get_palette(theme)
    f_ctx = form_context or {}
    name_lower = (elem.get("class_name") or elem.get("name") or elem.get("label", "")).lower().replace("-", "_").replace(" ", "_")
    count = ctx_counts.get(name_lower, 0) + 1
    ctx_counts[name_lower] = count

    attr = "className" if is_jsx else "class"

    # 0. FooterLink (explicit or detected footer prompt text)
    if name_lower in ["footer_link", "footerlink", "footer"] or _is_footer_prompt_text(elem.get("text")):
        return _render_footer_link_markup(
            attr=attr,
            text=elem.get("text") or "Don't have an account?",
            highlight_text=elem.get("highlight_text"),
            href=elem.get("href") or "#signup",
            theme=theme,
        )

    # 1. Heading
    if name_lower in ["heading", "title", "header"]:
        extracted_text = _clean_ocr_text_value(elem.get("text"))
        if extracted_text:
            text = extracted_text
        else:
            heading_texts = [
                "Sign In to Workspace",
                "Account Settings",
                "Project Overview",
                "Workspace Analytics",
                "Team Preferences"
            ]
            text = heading_texts[(count - 1) % len(heading_texts)]
        subtitle = _infer_heading_subtitle(text, explicit_subtitle=elem.get("subtitle"))
        tag = "h2" if (count > 1 or (elem.get("level") and int(elem.get("level", 1)) > 1)) else "h1"
        return _render_heading_markup(attr=attr, text=text, subtitle=subtitle, tag=tag, theme=theme)

    # 2. Button
    elif name_lower in ["button", "btn", "submit"]:
        extracted_text = _clean_ocr_text_value(elem.get("text"))
        if is_secondary_btn and elem.get("variant") != "primary":
            sec_count = ctx_counts.get("sec_btn", 0) + 1
            ctx_counts["sec_btn"] = sec_count
            text = _infer_context_button_label(
                extracted_text, is_secondary=True, in_row=in_row, count=sec_count
            )
            return _render_button_markup(attr=attr, text=text, variant="secondary", full_width=False, theme=theme)
        else:
            prim_count = ctx_counts.get("prim_btn", 0) + 1
            ctx_counts["prim_btn"] = prim_count
            text = _infer_context_button_label(
                extracted_text,
                is_secondary=False,
                in_row=in_row,
                count=prim_count,
                has_password=f_ctx.get("has_password", False),
                has_email=f_ctx.get("has_email", False),
            )
            return _render_button_markup(attr=attr, text=text, variant="primary", full_width=not in_row, theme=theme)

    # 3. TextBox / input_field
    elif name_lower in ["textbox", "input_field", "input", "text_box", "textfield"]:
        raw_label = elem.get("label_above")
        if not raw_label and elem.get("label") and str(elem.get("label")).lower() not in ["textbox", "input", "textfield", "input_field"]:
            raw_label = elem.get("label")

        label_text, input_type, placeholder = _resolve_input_fields(
            raw_label=raw_label,
            raw_text=elem.get("text"),
            raw_placeholder=elem.get("placeholder"),
            explicit_type=elem.get("type"),
            count=count,
            placeholder_override=placeholder_override,
        )
        return _render_textbox_markup(
            attr=attr,
            label_text=label_text,
            input_type=input_type,
            placeholder=placeholder,
            in_row=in_row,
            theme=theme,
            state_tracker=state_tracker,
        )

    # 4. Paragraph / Label
    elif name_lower in ["paragraph", "label", "text", "description"]:
        extracted_text = _clean_ocr_text_value(elem.get("text"))
        if name_lower == "label":
            if extracted_text:
                text = extracted_text
            else:
                labels = ["Email Address", "Full Name", "Project Title", "Category Option", "Preferences"]
                text = labels[(count - 1) % len(labels)]
            return f'<label {attr}="{pal["label"]}">{text}</label>'
        else:
            if extracted_text:
                text = extracted_text
            else:
                paragraphs = [
                    "Turn your hand-drawn wireframes into production-ready UI components instantly.",
                    "Review the synthesized layout hierarchy and export clean Tailwind CSS code.",
                    "Responsive container dynamically optimized for mobile, tablet, and desktop views."
                ]
                text = paragraphs[(count - 1) % len(paragraphs)]
            return f'<p {attr}="{pal["paragraph"]}">{text}</p>'

    # 5. Image / BrandHeader / HeroImage
    elif name_lower in ["image", "img", "image_placeholder", "photo", "brandheader", "brand_header", "heroimage", "hero_image"]:
        return _render_brand_or_hero_image(
            attr=attr,
            context=elem.get("context"),
            caption=elem.get("text"),
            brand_name=elem.get("brand_name"),
            w=elem.get("w"),
            h=elem.get("h"),
            c_type=name_lower,
            theme=theme,
        )

    # 6. CheckBox
    elif name_lower in ["checkbox", "check_box"]:
        extracted_text = _clean_ocr_text_value(elem.get("text"))
        if extracted_text:
            text = extracted_text
        else:
            checkbox_labels = [
                "Remember me",
                "Enable automated layout synchronization",
                "I agree to the terms of service"
            ]
            text = checkbox_labels[(count - 1) % len(checkbox_labels)]
        return _render_checkbox_markup(attr=attr, label=text, checked=bool(elem.get("checked")), theme=theme)

    # 7. RadioButton
    elif name_lower in ["radiobutton", "radio_button", "radio"]:
        extracted_text = _clean_ocr_text_value(elem.get("text"))
        if extracted_text:
            text = extracted_text
        else:
            radio_labels = ["Standard Option", "Pro Tier Workflow", "Enterprise Architecture"]
            text = radio_labels[(count - 1) % len(radio_labels)]
        return (
            f'<label {attr}="{pal["checkbox_label"]}">\n'
            f'  <input type="radio" name="wireframe_radio_group" {attr}="{pal["checkbox"].replace("rounded ", "")}" />\n'
            f'  <span>{text}</span>\n'
            f'</label>'
        )

    # 8. Select / Dropdown
    elif name_lower in ["select", "dropdown"]:
        extracted_text = _clean_ocr_text_value(elem.get("text"))
        first_opt = extracted_text if extracted_text else "Choose workspace role..."
        width_cls = "flex-1 w-full" if in_row else "w-full"
        return (
            f'<select {attr}="{width_cls} px-3.5 py-2.5 rounded-xl {pal["select"]}">\n'
            f'  <option {attr}="{pal["option"]}">{first_opt}</option>\n'
            f'  <option {attr}="{pal["option"]}">Workspace Admin</option>\n'
            f'  <option {attr}="{pal["option"]}">Team Member</option>\n'
            f'</select>'
        )

    # 9. Link
    elif name_lower in ["link", "anchor"]:
        extracted_text = _clean_ocr_text_value(elem.get("text"))
        link_text = extracted_text if extracted_text else "Forgot Password?"
        return _render_link_markup(attr=attr, text=link_text, href=elem.get("href") or "#details", theme=theme)

    # Fallback element
    else:
        raw_name = _clean_ocr_text_value(elem.get("text")) or _clean_ocr_text_value(elem.get("name"))
        display_label = raw_name.replace("_", " ").title() if raw_name else "Workspace Module"
        return (
            f'<div {attr}="p-3 rounded-xl {pal["fallback_box"]} text-xs flex items-center justify-between">\n'
            f'  <span>{display_label}</span>\n'
            f'  <span {attr}="font-mono text-[10px] {pal["link"].split()[0]}">{elem["conf"]}</span>\n'
            f'</div>'
        )


def _render_tree(
    nodes: List[Dict[str, Any]],
    ctx_counts: Dict[str, int],
    is_jsx: bool = True,
    indent_level: int = 3,
    theme: str = "modern_dark",
    state_tracker: Optional[Dict[str, Any]] = None,
    form_context: Optional[Dict[str, bool]] = None
) -> List[str]:
    """Recursively converts hierarchical nodes into indented markup lines."""
    pal = _get_palette(theme)
    lines = []
    pad = "  " * indent_level
    child_pad = "  " * (indent_level + 1)
    attr = "className" if is_jsx else "class"

    clustered_items = cluster_elements_into_rows(nodes)

    for item in clustered_items:
        # Multi-element RowCluster
        if item.get("is_row") and item.get("elements"):
            row_elements = item["elements"]
            has_checkbox = any(el.get("name", "").lower() in ["checkbox", "check_box"] for el in row_elements)
            if item.get("is_buttons"):
                # Action buttons side-by-side
                lines.append(f'{pad}<div {attr}="flex items-center justify-end gap-3 w-full pt-2">')
                num_btns = len(row_elements)
                for b_idx, btn in enumerate(row_elements):
                    is_sec = (b_idx < num_btns - 1)
                    btn_markup = _render_element_markup(
                        btn, ctx_counts, is_jsx=is_jsx, in_row=True, is_secondary_btn=is_sec,
                        theme=theme, state_tracker=state_tracker, form_context=form_context
                    )
                    for m_line in btn_markup.split("\n"):
                        lines.append(f"{child_pad}{m_line}")
                lines.append(f"{pad}</div>")
            elif has_checkbox or item.get("is_checkbox_row"):
                # Checkbox row (e.g. Checkbox + Forgot Password or Checkbox row)
                lines.append(f'{pad}<div {attr}="flex items-center justify-between py-1">')
                for elem in row_elements:
                    elem_markup = _render_element_markup(
                        elem, ctx_counts, is_jsx=is_jsx, in_row=True,
                        theme=theme, state_tracker=state_tracker, form_context=form_context
                    )
                    for m_line in elem_markup.split("\n"):
                        lines.append(f"{child_pad}{m_line}")
                lines.append(f"{pad}</div>")
            else:
                # Responsive flex row (e.g. inputs, mixed controls)
                lines.append(f'{pad}<div {attr}="flex flex-col sm:flex-row items-center gap-4 w-full">')
                textbox_indices = [
                    idx for idx, el in enumerate(row_elements)
                    if el["name"].lower() in ["textbox", "input_field", "input", "text_box", "textfield"]
                ]
                for r_idx, elem in enumerate(row_elements):
                    placeholder_override = None
                    if len(textbox_indices) == 2 and r_idx in textbox_indices:
                        if r_idx == textbox_indices[0]:
                            placeholder_override = "First name..."
                        elif r_idx == textbox_indices[1]:
                            placeholder_override = "Last name..."

                    elem_markup = _render_element_markup(
                        elem,
                        ctx_counts,
                        is_jsx=is_jsx,
                        in_row=True,
                        placeholder_override=placeholder_override,
                        theme=theme,
                        state_tracker=state_tracker,
                        form_context=form_context,
                    )
                    for m_line in elem_markup.split("\n"):
                        lines.append(f"{child_pad}{m_line}")
                lines.append(f"{pad}</div>")

        elif item.get("children"):
            # Render as nested panel wrapping its children
            lines.append(f'{pad}<div {attr}="p-5 {pal["nested_card"]} space-y-3">')
            c_name = item["name"].lower()
            if c_name not in ["card", "container"]:
                header_line = _render_element_markup(
                    item, ctx_counts, is_jsx=is_jsx, in_row=False,
                    theme=theme, state_tracker=state_tracker, form_context=form_context
                )
                lines.append(f"{pad}  {header_line}")
            child_lines = _render_tree(
                item["children"], ctx_counts, is_jsx=is_jsx, indent_level=indent_level + 1,
                theme=theme, state_tracker=state_tracker, form_context=form_context
            )
            lines.extend(child_lines)
            lines.append(f"{pad}</div>")

        else:
            # Standalone element
            elem_markup = _render_element_markup(
                item, ctx_counts, is_jsx=is_jsx, in_row=False,
                theme=theme, state_tracker=state_tracker, form_context=form_context
            )
            for m_line in elem_markup.split("\n"):
                lines.append(f"{pad}{m_line}")

    return lines


def _build_ast(nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Builds clean AST dictionary for JSON export."""
    clustered_items = cluster_elements_into_rows(nodes)
    ast_list = []
    for item in clustered_items:
        if item.get("is_row") and item.get("elements"):
            cluster_ast = {
                "name": "RowCluster",
                "conf": "100%",
                "box": [item["y1"], item["x1"], item["y2"], item["x2"]],
                "dimensions": {"width": item["w"], "height": item["h"]},
                "cluster_type": "buttons" if item.get("is_buttons") else "flex_row",
                "children": []
            }
            for child in item["elements"]:
                child_dict = {
                    "name": child["name"],
                    "conf": child["conf"],
                    "box": [child["y1"], child["x1"], child["y2"], child["x2"]],
                    "dimensions": {"width": child["w"], "height": child["h"]},
                }
                if child.get("text"):
                    child_dict["text"] = child["text"]
                cluster_ast["children"].append(child_dict)
            ast_list.append(cluster_ast)
        else:
            node_ast = {
                "name": item["name"],
                "conf": item["conf"],
                "box": [item["y1"], item["x1"], item["y2"], item["x2"]],
                "dimensions": {"width": item["w"], "height": item["h"]},
            }
            if item.get("text"):
                node_ast["text"] = item["text"]
            if item.get("children"):
                node_ast["children"] = _build_ast(item["children"])
            ast_list.append(node_ast)
    return ast_list


def synthesize_layout_code(
    detected_elements: List[Dict[str, Any]],
    project_name: str = "Synthesized Wireframe",
    theme: str = "modern_dark"
) -> Dict[str, str]:
    """
    Transforms detected elements into:
      1. Interactive React JSX string with useState hooks, inline SVG icons, and theme styling.
      2. Semantic HTML + Tailwind CSS string.
      3. AST JSON string.
    """
    active_theme = _normalize_theme_name(theme)
    pal = _get_palette(active_theme)

    # Strictly sort elements by top-to-bottom bounding box position: [ymin, xmin, ymax, xmax]
    for elem in detected_elements:
        if "box" not in elem or not isinstance(elem["box"], (list, tuple)) or len(elem["box"]) != 4:
            y1 = elem.get("y1", elem.get("y", 0))
            x1 = elem.get("x1", elem.get("x", 0))
            y2 = elem.get("y2", y1 + elem.get("h", elem.get("height", 40)))
            x2 = elem.get("x2", x1 + elem.get("w", elem.get("width", 100)))
            elem["box"] = [y1, x1, y2, x2]
    detected_elements.sort(key=lambda elem: (elem['box'][0], elem['box'][1]))

    hierarchy = build_spatial_hierarchy(detected_elements)
    comp_name = "".join(c for c in project_name.title() if c.isalnum()) or "SynthesizedWireframe"

    # Safe fallback if empty detections
    if not hierarchy:
        empty_tracker: Dict[str, Any] = {"used_vars": set(), "inputs": [], "has_password": False}
        heading_jsx = _render_heading_markup(
            "className", project_name, subtitle="Sign in or configure your workspace below.", tag="h2", theme=active_theme
        )
        email_jsx = _render_textbox_markup(
            "className", "Email Address", "email", "alex@company.com", theme=active_theme, state_tracker=empty_tracker
        )
        btn_jsx = _render_button_markup("className", "Get Started", variant="primary", full_width=True, theme=active_theme)
        empty_body = "\n".join(
            f"      {line}" for line in f"{heading_jsx}\n{email_jsx}\n{btn_jsx}".split("\n")
        )
        jsx_empty = _wrap_react_component(comp_name, "max-w-md", empty_body, active_theme, empty_tracker)

        heading_tw = _render_heading_markup(
            "class", project_name, subtitle="Sign in or configure your workspace below.", tag="h2", theme=active_theme
        )
        email_tw = _render_textbox_markup(
            "class", "Email Address", "email", "alex@company.com", theme=active_theme
        )
        btn_tw = _render_button_markup("class", "Get Started", variant="primary", full_width=True, theme=active_theme)
        tw_body = "\n".join(f"  {line}" for line in f"{heading_tw}\n{email_tw}\n{btn_tw}".split("\n"))
        tailwind_empty = (
            f'<div class="{pal["page_bg"]}">\n'
            f'  <div class="w-full max-w-md mx-auto p-6 {pal["card"]} space-y-4">\n'
            f'{tw_body}\n'
            f'  </div>\n'
            f'</div>'
        )
        json_empty = json.dumps({
            "framework": "React + Tailwind",
            "project_name": project_name,
            "theme": active_theme,
            "elements_count": 0,
            "elements": []
        }, indent=2)

        return {
            "framework": "React + Tailwind",
            "jsx": jsx_empty,
            "tailwind": tailwind_empty,
            "json": json_empty
        }

    form_context = {
        "has_password": any(
            "password" in str(el.get("text") or el.get("label_above") or el.get("placeholder") or el.get("type") or "").lower()
            for el in detected_elements
        ),
        "has_email": any(
            "email" in str(el.get("text") or el.get("label_above") or el.get("placeholder") or el.get("type") or "").lower()
            or "@" in str(el.get("text") or el.get("placeholder") or "")
            for el in detected_elements
        ),
    }

    # Render JSX
    ctx_jsx: Dict[str, int] = {}
    state_tracker: Dict[str, Any] = {"used_vars": set(), "inputs": [], "has_password": False}
    jsx_body_lines = _render_tree(
        hierarchy, ctx_jsx, is_jsx=True, indent_level=3,
        theme=active_theme, state_tracker=state_tracker, form_context=form_context
    )
    jsx_content = "\n".join(jsx_body_lines)
    jsx_full = _wrap_react_component(comp_name, "max-w-md", jsx_content, active_theme, state_tracker)

    # Render Tailwind HTML
    ctx_tw: Dict[str, int] = {}
    tw_body_lines = _render_tree(
        hierarchy, ctx_tw, is_jsx=False, indent_level=1,
        theme=active_theme, form_context=form_context
    )
    tw_content = "\n".join(tw_body_lines)
    tailwind_full = (
        f'<div class="{pal["page_bg"]}">\n'
        f'  <div class="w-full max-w-md mx-auto p-6 {pal["card"]} space-y-4">\n'
        f'{tw_content}\n'
        f'  </div>\n'
        f'</div>'
    )

    # Build Layout AST
    ast_elements = _build_ast(hierarchy)
    layout_ast = {
        "framework": "React + Tailwind",
        "project_name": project_name,
        "theme": active_theme,
        "container": "GlassmorphicCard",
        "elements_count": len(detected_elements),
        "hierarchy": ast_elements
    }

    return {
        "framework": "React + Tailwind",
        "jsx": jsx_full,
        "tailwind": tailwind_full,
        "json": json.dumps(layout_ast, indent=2)
    }


def _infer_input_type(raw_type: Optional[str], placeholder: str, label: Optional[str]) -> str:
    """Infers HTML5 input type (email, password, text, etc.) from semantic cues."""
    if raw_type and raw_type.lower() in ["email", "password", "number", "tel", "search", "text"]:
        return raw_type.lower()
    p_low = (placeholder or "").lower()
    l_low = (label or "").lower()
    if "email" in p_low or "@" in p_low or "email" in l_low:
        return "email"
    if "password" in p_low or "password" in l_low:
        return "password"
    return "text"


def _strip_balanced_jsx_attr_py(markup: str, attr_name: str) -> str:
    """Removes a React JSX attribute with balanced braces, e.g., onChange={(e) => setX(e.target.value)}."""
    pattern = re.compile(rf"\s+{attr_name}=\{{")
    result = markup
    pos = 0
    while True:
        match = pattern.search(result, pos)
        if not match:
            break
        start = match.start()
        idx = match.end()
        depth = 1
        in_quote: Optional[str] = None
        while idx < len(result) and depth > 0:
            ch = result[idx]
            if in_quote:
                if ch == in_quote and result[idx - 1] != "\\":
                    in_quote = None
            elif ch in ('"', "'", "`"):
                in_quote = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            idx += 1
        if depth == 0:
            result = result[:start] + result[idx:]
            pos = start
        else:
            break
    return result


def _extract_tailwind_from_jsx(jsx_code: str) -> str:
    """Extracts and normalizes the JSX return markup into clean HTML + Tailwind classes without React preamble."""
    code = re.sub(r"\{\/\*[\s\S]*?\*\/\}", "", jsx_code or "").strip()

    # Locate the main component's return (<...>) block (only anchor at export default if it declares a function/component inline)
    search_start = 0
    export_match = re.search(r"\bexport\s+default\s+(?:function\b|\()", code)
    if export_match:
        search_start = export_match.start()

    ret_match = re.search(r"\breturn\s*(\()?\s*(?=<)", code[search_start:])
    if ret_match:
        jsx_start = search_start + ret_match.end()
        body = code[jsx_start:]
        if ret_match.group(1):
            body = re.sub(
                r"\s*\)\s*;?\s*\}(?:\s*;?\s*export\s+default\s+\w+\s*;?)?\s*$",
                "",
                body,
            )
        else:
            body = re.sub(
                r"\s*;?\s*\}(?:\s*;?\s*export\s+default\s+[\w]+\s*;?)?\s*$",
                "",
                body,
            )
    else:
        body = code

    # Guarantee extracted markup starts at the first HTML/JSX tag and ends at the last tag
    first_tag = body.find("<")
    last_tag = body.rfind(">")
    if first_tag != -1 and last_tag != -1 and last_tag >= first_tag:
        body = body[first_tag : last_tag + 1]

    # Strip React interactive expressions so Tailwind HTML is valid HTML5
    html = re.sub(r"type=\{[^}]*\}", 'type="password"', body)
    html = re.sub(
        r"\{\s*[a-zA-Z0-9_]+\s*\?\s*\(?\s*(<svg[\s\S]*?</svg>)\s*\)?\s*:\s*\(?\s*(<svg[\s\S]*?</svg>)\s*\)?\s*\}",
        r"\2",
        html,
    )
    for attr_name in ("value", "checked", "defaultValue", "readOnly", "disabled", "key", "onChange", "onClick", "onSubmit", "aria-label"):
        html = _strip_balanced_jsx_attr_py(html, attr_name)

    html = (
        html.replace("className=", "class=")
        .replace("htmlFor=", "for=")
        .replace("defaultChecked", "checked")
        .replace("strokeWidth=", "stroke-width=")
        .replace("strokeLinecap=", "stroke-linecap=")
        .replace("strokeLinejoin=", "stroke-linejoin=")
    )
    html = re.sub(r"<(div|span|p|label|button|a)\b([^>]*?)\s*\/>", r"<\1\2></\1>", html, flags=re.IGNORECASE)
    return html.strip()


def _normalize_production_jsx(raw_jsx: str, comp_name: str) -> str:
    """Ensures VLM-produced React JSX has React import and a valid default export."""
    code = (raw_jsx or "").strip()
    if code.startswith("```"):
        lines = code.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        code = "\n".join(lines).strip()

    if "export default" not in code:
        if "function " in code:
            code = f"export default {code}"
        else:
            code = (
                f"export default function {comp_name}() {{\n"
                f"  return (\n"
                f"    {code}\n"
                f"  );\n"
                f"}}"
            )
    if "import React" not in code:
        code = f'import React from "react";\n\n{code}'
    return code


def synthesize_vlm_ast(
    ast_data: Dict[str, Any],
    project_name: str = "Synthesized Wireframe",
    theme: Optional[str] = None
) -> Dict[str, Any]:
    """
    Transforms a Multimodal Vision VLM AST into production-standard React 19 JSX and Tailwind markup.
    Prioritizes direct VLM `production_jsx` when present, falling back to hierarchical AST synthesis
    with support for rows, grids, cards, navbars, selects, theme palettes, and React useState hooks.
    """
    comp_name = "".join(c for c in project_name.title() if c.isalnum()) or "SynthesizedWireframe"
    active_theme = _normalize_theme_name(
        theme or (ast_data.get("theme") if isinstance(ast_data, dict) else None)
    )
    pal = _get_palette(active_theme)

    # Priority 1: Direct high-fidelity VLM production_jsx
    raw_prod_jsx = ast_data.get("production_jsx") if isinstance(ast_data, dict) else None
    if isinstance(raw_prod_jsx, str) and raw_prod_jsx.strip() and "<" in raw_prod_jsx and ">" in raw_prod_jsx:
        prod_jsx = _normalize_production_jsx(raw_prod_jsx, comp_name)
        tailwind_html = _extract_tailwind_from_jsx(prod_jsx)
        return {
            "framework": "React + Tailwind",
            "jsx": prod_jsx,
            "tailwind": tailwind_html,
            "json": json.dumps(ast_data, indent=2),
            "production_jsx": prod_jsx,
        }

    components = ast_data.get("components", []) if isinstance(ast_data, dict) else []
    if not components:
        return synthesize_layout_code([], project_name=project_name, theme=active_theme)

    page_intent = (ast_data.get("page_intent") or "").lower() if isinstance(ast_data, dict) else ""
    has_auth_logo = any(
        "brand" in (c.get("type") or "").lower() or (c.get("context") or "").lower() == "auth_logo"
        for c in components
    )
    has_wide_layout = page_intent in ("dashboard", "landing") or any(
        (c.get("type") or "").lower() in ("grid", "navbar", "section")
        for c in components
    )
    container_max_w = "max-w-4xl" if has_wide_layout else "max-w-md"

    jsx_lines = []
    tw_lines = []
    pad = "      "
    input_count = 0
    state_tracker: Dict[str, Any] = {"used_vars": set(), "inputs": [], "has_password": False}

    def _append_block(markup_jsx: str, markup_tw: str, indent_jsx: str = pad, indent_tw: str = "  "):
        for m_line in markup_jsx.split("\n"):
            jsx_lines.append(f"{indent_jsx}{m_line}")
        for m_line in markup_tw.split("\n"):
            tw_lines.append(f"{indent_tw}{m_line}")

    def _emit_component(comp: Dict[str, Any], cur_pad: str = pad, cur_tw_pad: str = "  ", in_row: bool = False):
        nonlocal input_count
        c_type = (comp.get("type") or "textbox").lower()
        children = comp.get("elements") or comp.get("children") or []

        # 0. BrandHeader / HeroImage / Image
        if any(k in c_type for k in ["brand", "hero", "img", "image", "photo"]):
            _append_block(
                _render_brand_or_hero_image(
                    attr="className",
                    context=comp.get("context"),
                    caption=comp.get("caption") or comp.get("text"),
                    brand_name=comp.get("brand_name"),
                    c_type=c_type,
                    theme=active_theme,
                ),
                _render_brand_or_hero_image(
                    attr="class",
                    context=comp.get("context"),
                    caption=comp.get("caption") or comp.get("text"),
                    brand_name=comp.get("brand_name"),
                    c_type=c_type,
                    theme=active_theme,
                ),
                indent_jsx=cur_pad,
                indent_tw=cur_tw_pad,
            )

        # 1. Heading
        elif "head" in c_type or "title" in c_type:
            text = comp.get("text") or project_name
            level = comp.get("level", 1)
            tag = "h1" if level == 1 else "h2"
            subtitle = _infer_heading_subtitle(text, explicit_subtitle=comp.get("subtitle"), page_intent=page_intent)
            _append_block(
                _render_heading_markup("className", text, subtitle=subtitle, tag=tag, centered=has_auth_logo and not has_wide_layout, theme=active_theme),
                _render_heading_markup("class", text, subtitle=subtitle, tag=tag, centered=has_auth_logo and not has_wide_layout, theme=active_theme),
                indent_jsx=cur_pad,
                indent_tw=cur_tw_pad,
            )

        # 2a. Grid / Card / Navbar / Section hierarchical containers
        elif c_type == "grid" and children:
            cols = max(2, min(4, int(comp.get("columns") or len(children) or 2)))
            jsx_lines.append(f'{cur_pad}<div className="grid grid-cols-1 sm:grid-cols-{cols} gap-4 w-full">')
            tw_lines.append(f'{cur_tw_pad}<div class="grid grid-cols-1 sm:grid-cols-{cols} gap-4 w-full">')
            for child in children:
                _emit_component(child, cur_pad + "  ", cur_tw_pad + "  ", in_row=True)
            jsx_lines.append(f'{cur_pad}</div>')
            tw_lines.append(f'{cur_tw_pad}</div>')

        elif c_type in ("card", "section", "container") and children:
            jsx_lines.append(f'{cur_pad}<div className="p-4 {pal["nested_card"]} space-y-3">')
            tw_lines.append(f'{cur_tw_pad}<div class="p-4 {pal["nested_card"]} space-y-3">')
            for child in children:
                _emit_component(child, cur_pad + "  ", cur_tw_pad + "  ", in_row=False)
            jsx_lines.append(f'{cur_pad}</div>')
            tw_lines.append(f'{cur_tw_pad}</div>')

        elif c_type == "navbar" and children:
            jsx_lines.append(f'{cur_pad}<nav className="flex flex-wrap items-center justify-between gap-4 pb-3 {pal["nav_border"]} w-full">')
            tw_lines.append(f'{cur_tw_pad}<nav class="flex flex-wrap items-center justify-between gap-4 pb-3 {pal["nav_border"]} w-full">')
            for child in children:
                _emit_component(child, cur_pad + "  ", cur_tw_pad + "  ", in_row=True)
            jsx_lines.append(f'{cur_pad}</nav>')
            tw_lines.append(f'{cur_tw_pad}</nav>')

        # 2b. Row Cluster (side-by-side elements)
        elif c_type in ["row", "row_cluster"] or children:
            has_checkbox = any((c.get("type") or "").lower() in ["checkbox", "check_box"] for c in children)
            is_all_buttons = bool(children) and all((c.get("type") or "").lower() in ["button", "btn"] for c in children)

            if is_all_buttons:
                jsx_lines.append(f'{cur_pad}<div className="flex items-center justify-end gap-3 w-full pt-2">')
                tw_lines.append(f'{cur_tw_pad}<div class="flex items-center justify-end gap-3 w-full pt-2">')
                for b_idx, child in enumerate(children):
                    is_sec = (child.get("variant") == "secondary") or (b_idx < len(children) - 1)
                    variant = "secondary" if is_sec else "primary"
                    btn_text = _infer_context_button_label(
                        _clean_ocr_text_value(child.get("text")), is_secondary=is_sec, in_row=True, count=b_idx + 1
                    )
                    _append_block(
                        _render_button_markup("className", btn_text, variant=variant, full_width=False, theme=active_theme),
                        _render_button_markup("class", btn_text, variant=variant, full_width=False, theme=active_theme),
                        indent_jsx=cur_pad + "  ",
                        indent_tw=cur_tw_pad + "  ",
                    )
                jsx_lines.append(f'{cur_pad}</div>')
                tw_lines.append(f'{cur_tw_pad}</div>')

            elif has_checkbox:
                jsx_lines.append(f'{cur_pad}<div className="flex items-center justify-between py-1">')
                tw_lines.append(f'{cur_tw_pad}<div class="flex items-center justify-between py-1">')
                for child in children:
                    ch_type = (child.get("type") or "").lower()
                    if "check" in ch_type:
                        label = child.get("label") or child.get("text") or "Remember me"
                        _append_block(
                            _render_checkbox_markup("className", label, checked=bool(child.get("checked")), theme=active_theme),
                            _render_checkbox_markup("class", label, checked=bool(child.get("checked")), theme=active_theme),
                            indent_jsx=cur_pad + "  ",
                            indent_tw=cur_tw_pad + "  ",
                        )
                    elif "link" in ch_type or "anchor" in ch_type:
                        l_text = child.get("text") or "Forgot Password?"
                        href = child.get("href") or "#forgot"
                        _append_block(
                            _render_link_markup("className", l_text, href=href, theme=active_theme),
                            _render_link_markup("class", l_text, href=href, theme=active_theme),
                            indent_jsx=cur_pad + "  ",
                            indent_tw=cur_tw_pad + "  ",
                        )
                    else:
                        txt = child.get("text") or child.get("label") or "Workspace Status"
                        jsx_lines.append(f'{cur_pad}  <span className="{pal["label"].replace("block ", "")}">{txt}</span>')
                        tw_lines.append(f'{cur_tw_pad}  <span class="{pal["label"].replace("block ", "")}">{txt}</span>')
                jsx_lines.append(f'{cur_pad}</div>')
                tw_lines.append(f'{cur_tw_pad}</div>')

            else:
                jsx_lines.append(f'{cur_pad}<div className="flex flex-col sm:flex-row items-center gap-4 w-full">')
                tw_lines.append(f'{cur_tw_pad}<div class="flex flex-col sm:flex-row items-center gap-4 w-full">')
                for child in children:
                    _emit_component(child, cur_pad + "  ", cur_tw_pad + "  ", in_row=True)
                jsx_lines.append(f'{cur_pad}</div>')
                tw_lines.append(f'{cur_tw_pad}</div>')

        # 3. Select dropdown
        elif "select" in c_type or "drop" in c_type:
            sel_label = comp.get("label") or comp.get("text") or "Workspace Role"
            options = comp.get("options") or [sel_label, "Standard Plan", "Enterprise Plan"]
            opt_markup = "\n".join(f'    <option value="{o}">{o}</option>' for o in options)
            _append_block(
                f'<div className="w-full space-y-1.5">\n  <label className="{pal["label"]}">{sel_label}</label>\n  <select className="w-full px-3.5 py-2.5 rounded-xl {pal["select"]}">\n{opt_markup}\n  </select>\n</div>',
                f'<div class="w-full space-y-1.5">\n  <label class="{pal["label"]}">{sel_label}</label>\n  <select class="w-full px-3.5 py-2.5 rounded-xl {pal["select"]}">\n{opt_markup}\n  </select>\n</div>',
                indent_jsx=cur_pad,
                indent_tw=cur_tw_pad,
            )

        # 4. Text Input (always renders explicit <label> above <input>)
        elif "input" in c_type or "text" in c_type:
            input_count += 1
            label_text, in_type, placeholder = _resolve_input_fields(
                raw_label=comp.get("label"),
                raw_text=comp.get("text"),
                raw_placeholder=comp.get("placeholder"),
                explicit_type=comp.get("input_type") or comp.get("type"),
                count=input_count,
            )
            _append_block(
                _render_textbox_markup("className", label_text, in_type, placeholder, in_row=in_row, theme=active_theme, state_tracker=state_tracker),
                _render_textbox_markup("class", label_text, in_type, placeholder, in_row=in_row, theme=active_theme),
                indent_jsx=cur_pad,
                indent_tw=cur_tw_pad,
            )

        # 5. Button (real recognized text)
        elif "button" in c_type or "btn" in c_type or "submit" in c_type:
            variant = comp.get("variant", "primary")
            btn_text = _infer_context_button_label(
                _clean_ocr_text_value(comp.get("text")),
                is_secondary=(variant == "secondary"),
                in_row=in_row,
                count=1,
            )
            _append_block(
                _render_button_markup("className", btn_text, variant=variant, full_width=not in_row, theme=active_theme),
                _render_button_markup("class", btn_text, variant=variant, full_width=not in_row, theme=active_theme),
                indent_jsx=cur_pad,
                indent_tw=cur_tw_pad,
            )

        # 6. Footer Link
        elif "footer" in c_type or _is_footer_prompt_text(comp.get("text")):
            _append_block(
                _render_footer_link_markup(
                    attr="className",
                    text=comp.get("text") or "Don't have an account?",
                    highlight_text=comp.get("highlight_text"),
                    href=comp.get("href") or "#signup",
                    theme=active_theme,
                ),
                _render_footer_link_markup(
                    attr="class",
                    text=comp.get("text") or "Don't have an account?",
                    highlight_text=comp.get("highlight_text"),
                    href=comp.get("href") or "#signup",
                    theme=active_theme,
                ),
                indent_jsx=cur_pad,
                indent_tw=cur_tw_pad,
            )

        # 7. CheckBox (standalone)
        elif "check" in c_type:
            label = comp.get("label") or comp.get("text") or "Remember me"
            _append_block(
                _render_checkbox_markup("className", label, checked=bool(comp.get("checked")), theme=active_theme),
                _render_checkbox_markup("class", label, checked=bool(comp.get("checked")), theme=active_theme),
                indent_jsx=cur_pad,
                indent_tw=cur_tw_pad,
            )

        # 8. Link (standalone)
        elif "link" in c_type or "anchor" in c_type:
            l_text = comp.get("text") or "Learn More"
            href = comp.get("href") or "#details"
            _append_block(
                _render_link_markup("className", l_text, href=href, theme=active_theme),
                _render_link_markup("class", l_text, href=href, theme=active_theme),
                indent_jsx=cur_pad,
                indent_tw=cur_tw_pad,
            )

        # 9. Fallback / Paragraph
        else:
            p_text = _clean_ocr_text_value(comp.get("text") or comp.get("label")) or "Manage your workspace settings and preferences."
            jsx_lines.append(f'{cur_pad}<p className="{pal["paragraph"]}">{p_text}</p>')
            tw_lines.append(f'{cur_tw_pad}<p class="{pal["paragraph"]}">{p_text}</p>')

    for comp in components:
        _emit_component(comp, pad, "  ", in_row=False)

    jsx_body = "\n".join(jsx_lines)
    tw_body = "\n".join(tw_lines)

    jsx_full = _wrap_react_component(comp_name, container_max_w, jsx_body, active_theme, state_tracker)

    tailwind_full = (
        f'<div class="{pal["page_bg"]}">\n'
        f'  <div class="w-full {container_max_w} mx-auto p-6 {pal["card"]} space-y-4">\n'
        f'{tw_body}\n'
        f'  </div>\n'
        f'</div>'
    )

    return {
        "framework": "React + Tailwind",
        "jsx": jsx_full,
        "tailwind": tailwind_full,
        "json": json.dumps(ast_data, indent=2)
    }