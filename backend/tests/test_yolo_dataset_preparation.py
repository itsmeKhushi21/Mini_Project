import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from training.prepare_coco_to_yolo import convert_coco_to_yolo


class CocoToYoloPreparationTests(unittest.TestCase):
    def _make_dataset(self, root: Path) -> tuple[Path, Path, Path]:
        images_dir = root / "source_images"
        images_dir.mkdir()
        images = []
        annotations = []
        for image_id in range(10):
            file_name = f"image_{image_id}.jpg"
            Image.new("RGB", (100, 50), color="white").save(
                images_dir / file_name,
                format="JPEG",
            )
            images.append({
                "id": image_id,
                "file_name": file_name,
                "width": 100,
                "height": 50,
            })
            annotations.append({
                "image_id": image_id,
                "category_id": 1 if image_id % 2 == 0 else 2,
                "bbox": [10, 5, 20, 10],
                "iscrowd": 0,
            })

        annotations_path = root / "annotations.json"
        annotations_path.write_text(
            json.dumps({
                "images": images,
                "categories": [
                    {"id": 1, "name": "Plastic bottle"},
                    {"id": 2, "name": "Glass bottle"},
                ],
                "annotations": annotations,
            }),
            encoding="utf-8",
        )
        class_map_path = root / "class-map.json"
        class_map_path.write_text(
            json.dumps({
                "Plastic bottle": "plastic",
                "Glass bottle": "glass",
            }),
            encoding="utf-8",
        )
        return images_dir, annotations_path, class_map_path

    def test_converter_splits_images_and_writes_normalized_yolo_boxes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            images_dir, annotations_path, class_map_path = self._make_dataset(root)
            output_dir = root / "prepared"

            count, classes = convert_coco_to_yolo(
                annotations_path,
                images_dir,
                class_map_path,
                output_dir,
                seed=7,
            )

            self.assertEqual(count, 10)
            self.assertEqual(classes, ["plastic", "glass"])
            for split in ("train", "val", "test"):
                self.assertTrue((output_dir / "images" / split).is_dir())
                label_files = list((output_dir / "labels" / split).glob("*.txt"))
                self.assertTrue(label_files)
                fields = label_files[0].read_text(encoding="utf-8").split()
                self.assertEqual(len(fields), 5)
                self.assertIn(fields[0], {"0", "1"})
                self.assertEqual(
                    [float(value) for value in fields[1:]],
                    [0.2, 0.2, 0.2, 0.2],
                )
            self.assertIn('0: "plastic"', (output_dir / "data.yaml").read_text())

    def test_converter_requires_a_mapping_for_every_source_category(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            images_dir, annotations_path, class_map_path = self._make_dataset(root)
            class_map_path.write_text(
                json.dumps({"Plastic bottle": "plastic"}),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "Unmapped: Glass bottle"):
                convert_coco_to_yolo(
                    annotations_path,
                    images_dir,
                    class_map_path,
                    root / "prepared",
                )

    def test_converter_refuses_to_overwrite_a_non_empty_output(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            images_dir, annotations_path, class_map_path = self._make_dataset(root)
            output_dir = root / "prepared"
            output_dir.mkdir()
            marker = output_dir / "keep.txt"
            marker.write_text("existing", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "refusing to overwrite"):
                convert_coco_to_yolo(
                    annotations_path,
                    images_dir,
                    class_map_path,
                    output_dir,
                )

            self.assertEqual(marker.read_text(encoding="utf-8"), "existing")


if __name__ == "__main__":
    unittest.main()
