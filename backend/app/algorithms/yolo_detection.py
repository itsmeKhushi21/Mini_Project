import io
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any

import numpy as np


logger = logging.getLogger(__name__)

MAX_IMAGE_PIXELS = 25_000_000
SUPPORTED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
INPUT_SIZE = 640
CONFIDENCE_THRESHOLD = 0.16
IOU_THRESHOLD = 0.45
CLASS_NAMES = (
    "plastic",
    "paper",
    "metal",
    "glass",
    "organic waste",
    "hazardous",
    "other",
)

_model: Any = None
_model_path: Path | None = None
_input_name: str | None = None
_output_name: str | None = None
_model_lock = threading.Lock()
_inference_lock = threading.Lock()


class InvalidImageError(ValueError):
    pass


class UnsupportedImageFormatError(ValueError):
    pass


class ModelUnavailableError(RuntimeError):
    pass


class DetectionInferenceError(RuntimeError):
    pass


def _decode_image(image_data: bytes) -> tuple[Any, int, int]:
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError as exc:
        raise ModelUnavailableError(
            "Pillow is not installed. Install the backend requirements."
        ) from exc

    try:
        with Image.open(io.BytesIO(image_data)) as source:
            if source.format not in SUPPORTED_IMAGE_FORMATS:
                raise UnsupportedImageFormatError(
                    "Only JPEG, PNG, and WebP images are supported."
                )
            width, height = source.size
            if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                raise InvalidImageError(
                    "Image dimensions are invalid or exceed the 25-megapixel limit."
                )
            source.load()
            image = ImageOps.exif_transpose(source).convert("RGB")
    except UnsupportedImageFormatError:
        raise
    except InvalidImageError:
        raise
    except UnidentifiedImageError as exc:
        raise InvalidImageError("Uploaded data is not a valid image.") from exc
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise InvalidImageError("Could not decode the uploaded image.") from exc

    return image, image.width, image.height


def _weights_path() -> Path:
    configured_path = os.getenv("WASTE_YOLO_MODEL_PATH", "").strip()
    if not configured_path:
        return Path(__file__).resolve().parents[2] / "weights" / "best.onnx"

    path = Path(configured_path).expanduser()
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    return path.resolve()


def _load_model() -> Any:
    global _model, _model_path, _input_name, _output_name

    path = _weights_path()
    if not path.is_file():
        raise ModelUnavailableError(
            "Waste ONNX model is missing. Configure WASTE_YOLO_MODEL_PATH "
            "to a trained .onnx model."
        )

    with _model_lock:
        if _model is not None and _model_path == path:
            return _model

        try:
            import onnxruntime as ort

            model = ort.InferenceSession(
                str(path),
                providers=["CPUExecutionProvider"],
            )
            inputs = model.get_inputs()
            outputs = model.get_outputs()
            if len(inputs) != 1 or list(inputs[0].shape) != [1, 3, 640, 640]:
                raise ValueError("Expected one model input with shape (1, 3, 640, 640).")
            if len(outputs) != 1 or list(outputs[0].shape) != [1, 11, 8400]:
                raise ValueError("Expected one model output with shape (1, 11, 8400).")
        except Exception as exc:
            logger.exception("Could not load configured waste ONNX model")
            raise ModelUnavailableError(
                "Could not load the configured waste ONNX model with "
                "ONNX Runtime on CPU."
            ) from exc

        _model = model
        _model_path = path
        _input_name = inputs[0].name
        _output_name = outputs[0].name
        return _model


def _category_for_label(label: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", label.casefold()).strip()
    categories = (
        ("hazardous", ("hazardous", "battery", "chemical", "syringe",
                       "medical", "e waste", "electronic", "pesticide")),
        ("plastic", ("plastic", "polyethylene", "polythene")),
        ("paper", ("paper", "cardboard", "carton")),
        ("metal", ("metal", "aluminium", "aluminum", "steel", "tin can")),
        ("glass", ("glass",)),
        ("organic waste", ("organic", "food", "banana", "fruit",
                           "vegetable", "compost", "leaves")),
    )
    for category, aliases in categories:
        if any(alias in normalized for alias in aliases):
            return category
    return "other"


def _letterbox(image: Any) -> tuple[np.ndarray, float, int, int]:
    from PIL import Image

    width, height = image.size
    scale = min(INPUT_SIZE / width, INPUT_SIZE / height)
    resized_width = int(round(width * scale))
    resized_height = int(round(height * scale))
    resized = image.resize(
        (resized_width, resized_height),
        Image.Resampling.BILINEAR,
    )

    horizontal_padding = INPUT_SIZE - resized_width
    vertical_padding = INPUT_SIZE - resized_height
    left = int(round(horizontal_padding / 2 - 0.1))
    top = int(round(vertical_padding / 2 - 0.1))
    canvas = Image.new("RGB", (INPUT_SIZE, INPUT_SIZE), (114, 114, 114))
    canvas.paste(resized, (left, top))

    tensor = np.asarray(canvas, dtype=np.float32) / 255.0
    tensor = np.ascontiguousarray(tensor.transpose(2, 0, 1)[None, ...])
    return tensor, scale, left, top


def _non_max_suppression(
    boxes: np.ndarray,
    scores: np.ndarray,
    class_ids: np.ndarray,
) -> list[int]:
    order = scores.argsort()[::-1]
    keep: list[int] = []

    while order.size:
        current = int(order[0])
        keep.append(current)
        remaining = order[1:]
        if remaining.size == 0:
            break

        x1 = np.maximum(boxes[current, 0], boxes[remaining, 0])
        y1 = np.maximum(boxes[current, 1], boxes[remaining, 1])
        x2 = np.minimum(boxes[current, 2], boxes[remaining, 2])
        y2 = np.minimum(boxes[current, 3], boxes[remaining, 3])
        intersection = np.maximum(0, x2 - x1) * np.maximum(0, y2 - y1)
        current_area = (
            (boxes[current, 2] - boxes[current, 0])
            * (boxes[current, 3] - boxes[current, 1])
        )
        remaining_areas = (
            (boxes[remaining, 2] - boxes[remaining, 0])
            * (boxes[remaining, 3] - boxes[remaining, 1])
        )
        union = current_area + remaining_areas - intersection
        overlaps = np.divide(
            intersection,
            union,
            out=np.zeros_like(intersection, dtype=np.float32),
            where=union > 0,
        )
        suppress = (class_ids[remaining] == class_ids[current]) & (
            overlaps > IOU_THRESHOLD
        )
        order = remaining[~suppress]

    return keep


def _decode_detections(
    output: np.ndarray,
    scale: float,
    pad_left: int,
    pad_top: int,
    image_width: int,
    image_height: int,
) -> list[dict[str, Any]]:
    predictions = np.asarray(output, dtype=np.float32)
    if predictions.shape != (1, 11, 8400):
        raise ValueError(
            f"Unexpected YOLO output shape: {predictions.shape}; expected (1, 11, 8400)."
        )

    predictions = predictions[0].T
    class_scores = predictions[:, 4:]
    class_ids = class_scores.argmax(axis=1)
    scores = class_scores[np.arange(class_scores.shape[0]), class_ids]
    selected = scores >= CONFIDENCE_THRESHOLD
    if not np.any(selected):
        return []

    predictions = predictions[selected]
    scores = scores[selected]
    class_ids = class_ids[selected]
    centers = predictions[:, :2]
    sizes = predictions[:, 2:4]
    valid_sizes = np.all(sizes > 0, axis=1)
    centers = centers[valid_sizes]
    sizes = sizes[valid_sizes]
    scores = scores[valid_sizes]
    class_ids = class_ids[valid_sizes]
    if not scores.size:
        return []

    boxes = np.empty((len(scores), 4), dtype=np.float32)
    boxes[:, :2] = centers - sizes / 2
    boxes[:, 2:] = centers + sizes / 2
    kept = _non_max_suppression(boxes, scores, class_ids)

    detections = []
    for index in kept:
        x1 = np.clip((boxes[index, 0] - pad_left) / scale, 0, image_width)
        y1 = np.clip((boxes[index, 1] - pad_top) / scale, 0, image_height)
        x2 = np.clip((boxes[index, 2] - pad_left) / scale, 0, image_width)
        y2 = np.clip((boxes[index, 3] - pad_top) / scale, 0, image_height)
        if x2 <= x1 or y2 <= y1:
            continue

        label = CLASS_NAMES[int(class_ids[index])]
        detections.append({
            "label": label,
            "category": _category_for_label(label),
            "confidence": round(float(scores[index]), 4),
            "bounding_box": {
                "x1": round(float(x1), 2),
                "y1": round(float(y1), 2),
                "x2": round(float(x2), 2),
                "y2": round(float(y2), 2),
            },
        })

    return detections


def detect_waste(image_data: bytes) -> dict[str, Any]:
    image, width, height = _decode_image(image_data)

    try:
        model = _load_model()
        tensor, scale, pad_left, pad_top = _letterbox(image)
        with _inference_lock:
            output = model.run([_output_name], {_input_name: tensor})[0]
        detections = _decode_detections(
            output,
            scale,
            pad_left,
            pad_top,
            width,
            height,
        )
    except ModelUnavailableError:
        raise
    except Exception as exc:
        logger.exception("Waste YOLO inference failed")
        raise DetectionInferenceError(
            "YOLO inference failed while processing the uploaded image."
        ) from exc

    return {
        "status": "detected" if detections else "no_detections",
        "image_width": width,
        "image_height": height,
        "detections": detections,
    }
