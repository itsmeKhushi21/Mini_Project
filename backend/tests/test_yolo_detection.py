import asyncio
import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi import HTTPException
from PIL import Image
from starlette.datastructures import UploadFile

from app.algorithms.yolo_detection import (
    InvalidImageError,
    ModelUnavailableError,
    UnsupportedImageFormatError,
    _category_for_label,
    _load_model,
    _weights_path,
    detect_waste,
)
from app.routes.algorithms import (
    MAX_DETECTION_IMAGE_SIZE,
    detect_waste_image,
)


class _FakeSession:
    def __init__(self, output):
        self.output = output
        self.tensor = None

    def run(self, output_names, inputs):
        self.tensor = inputs["images"]
        return [self.output]


def _png_image():
    buffer = io.BytesIO()
    Image.new("RGB", (40, 50), color="white").save(buffer, format="PNG")
    return buffer.getvalue()


def _detection_output():
    output = np.zeros((1, 11, 8400), dtype=np.float32)
    center_x = 64 + 16 * 12.8
    center_y = 21.5 * 12.8
    clipped_box = [
        64 + 20 * 12.8,
        25 * 12.8,
        50 * 12.8,
        60 * 12.8,
    ]
    box_width = 28 * 12.8
    box_height = 37 * 12.8
    output[0, :4, :4] = np.array([
        [center_x, center_x, center_x, clipped_box[0]],
        [center_y, center_y, center_y, clipped_box[1]],
        [box_width, box_width, box_width, clipped_box[2]],
        [box_height, box_height, box_height, clipped_box[3]],
    ])
    output[0, 4, 0] = 0.87654
    output[0, 4, 1] = 0.8
    output[0, 5, 2] = 0.8
    output[0, 6, 3] = 0.7
    return output


class WasteDetectionTests(unittest.TestCase):
    def _infer_with_output(self, output):
        session = _FakeSession(output)
        with (
            patch("app.algorithms.yolo_detection._load_model", return_value=session),
            patch("app.algorithms.yolo_detection._input_name", "images"),
            patch("app.algorithms.yolo_detection._output_name", "output0"),
        ):
            result = detect_waste(_png_image())
        return result, session

    def test_default_model_path_is_the_onnx_file(self):
        with patch.dict(os.environ, {"WASTE_YOLO_MODEL_PATH": ""}):
            self.assertEqual(
                _weights_path(),
                Path(__file__).resolve().parents[1] / "weights" / "best.onnx",
            )

    def test_model_path_honors_environment_override(self):
        configured_path = Path(__file__).parent / "custom-model.onnx"
        with patch.dict(
            os.environ,
            {"WASTE_YOLO_MODEL_PATH": str(configured_path)},
        ):
            self.assertEqual(_weights_path(), configured_path.resolve())

    def test_model_loads_with_cpu_execution_provider(self):
        model_path = Path(__file__).resolve().parents[1] / "weights" / "best.onnx"
        with (
            patch.dict(os.environ, {"WASTE_YOLO_MODEL_PATH": ""}),
            patch("app.algorithms.yolo_detection._model", None),
            patch("app.algorithms.yolo_detection._model_path", None),
        ):
            model = _load_model()

        self.assertIn("CPUExecutionProvider", model.get_providers())
        self.assertEqual(model.get_inputs()[0].shape, [1, 3, 640, 640])
        self.assertEqual(model.get_outputs()[0].shape, [1, 11, 8400])
        self.assertTrue(model_path.is_file())

    def test_inference_preprocesses_and_returns_mapped_pixel_boxes(self):
        result, session = self._infer_with_output(_detection_output())

        self.assertEqual(result["status"], "detected")
        self.assertEqual((result["image_width"], result["image_height"]), (40, 50))
        self.assertEqual(
            result["detections"],
            [
                {
                    "label": "plastic",
                    "category": "plastic",
                    "confidence": 0.8765,
                    "bounding_box": {
                        "x1": 2.0,
                        "y1": 3.0,
                        "x2": 30.0,
                        "y2": 40.0,
                    },
                },
                {
                    "label": "paper",
                    "category": "paper",
                    "confidence": 0.8,
                    "bounding_box": {
                        "x1": 2.0,
                        "y1": 3.0,
                        "x2": 30.0,
                        "y2": 40.0,
                    },
                },
                {
                    "label": "metal",
                    "category": "metal",
                    "confidence": 0.7,
                    "bounding_box": {
                        "x1": 0.0,
                        "y1": 0.0,
                        "x2": 40.0,
                        "y2": 50.0,
                    },
                },
            ],
        )
        self.assertEqual(session.tensor.shape, (1, 3, 640, 640))
        self.assertEqual(session.tensor.dtype, np.float32)
        self.assertGreaterEqual(float(session.tensor.min()), 0)
        self.assertLessEqual(float(session.tensor.max()), 1)

    def test_empty_model_output_has_no_detections_status(self):
        result, _ = self._infer_with_output(np.zeros((1, 11, 8400), dtype=np.float32))

        self.assertEqual(result["status"], "no_detections")
        self.assertEqual(result["detections"], [])

    def test_invalid_image_is_rejected(self):
        with self.assertRaises(InvalidImageError):
            detect_waste(b"not an image")

    def test_unsupported_image_format_is_rejected(self):
        buffer = io.BytesIO()
        Image.new("RGB", (10, 10), color="white").save(buffer, format="BMP")

        with self.assertRaises(UnsupportedImageFormatError):
            detect_waste(buffer.getvalue())

    def test_missing_onnx_model_is_reported(self):
        missing_path = Path(__file__).parent / "missing-waste-model.onnx"
        with patch.dict(os.environ, {"WASTE_YOLO_MODEL_PATH": str(missing_path)}):
            with self.assertRaisesRegex(ModelUnavailableError, "ONNX model is missing"):
                _load_model()

    def test_labels_without_a_known_waste_category_remain_other(self):
        self.assertEqual(_category_for_label("unknown object"), "other")
        self.assertEqual(_category_for_label("cardboard box"), "paper")

    def test_api_returns_detection_response_structure(self):
        expected = {
            "status": "no_detections",
            "image_width": 40,
            "image_height": 50,
            "detections": [],
        }
        uploaded_file = UploadFile(
            filename="waste.png",
            file=io.BytesIO(_png_image()),
        )
        with patch("app.routes.algorithms.detect_waste", return_value=expected):
            result = asyncio.run(detect_waste_image(uploaded_file))

        self.assertEqual(result, expected)

    def test_api_returns_service_unavailable_when_model_is_missing(self):
        uploaded_file = UploadFile(
            filename="waste.png",
            file=io.BytesIO(_png_image()),
        )
        missing_path = Path(__file__).parent / "missing-waste-model.onnx"
        with patch.dict(os.environ, {"WASTE_YOLO_MODEL_PATH": str(missing_path)}):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(detect_waste_image(uploaded_file))

        self.assertEqual(raised.exception.status_code, 503)

    def test_api_rejects_invalid_and_unsupported_images(self):
        invalid_file = UploadFile(filename="invalid.png", file=io.BytesIO(b"invalid"))
        with self.assertRaises(HTTPException) as invalid:
            asyncio.run(detect_waste_image(invalid_file))
        self.assertEqual(invalid.exception.status_code, 400)

        bmp = io.BytesIO()
        Image.new("RGB", (10, 10), color="white").save(bmp, format="BMP")
        bmp.seek(0)
        unsupported_file = UploadFile(filename="unsupported.bmp", file=bmp)
        with self.assertRaises(HTTPException) as unsupported:
            asyncio.run(detect_waste_image(unsupported_file))
        self.assertEqual(unsupported.exception.status_code, 415)

    def test_api_rejects_images_over_the_upload_limit(self):
        uploaded_file = UploadFile(
            filename="large.png",
            file=io.BytesIO(b"x" * (MAX_DETECTION_IMAGE_SIZE + 1)),
        )
        with self.assertRaises(HTTPException) as raised:
            asyncio.run(detect_waste_image(uploaded_file))

        self.assertEqual(raised.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()
