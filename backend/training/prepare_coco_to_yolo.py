import argparse
import json
import random
import shutil
import sys
from pathlib import Path
from typing import Any


SUPPORTED_CLASSES = {
    "plastic",
    "paper",
    "metal",
    "glass",
    "organic waste",
    "hazardous",
    "other",
}
CLASS_ORDER = (
    "plastic",
    "paper",
    "metal",
    "glass",
    "organic waste",
    "hazardous",
    "other",
)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert COCO bounding boxes into Ultralytics YOLO format."
    )
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--images-dir", type=Path, required=True)
    parser.add_argument("--class-map", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--validation-fraction", type=float, default=0.2)
    parser.add_argument("--test-fraction", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def _load_json(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON file: {path}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def _safe_image_path(image_root: Path, file_name: str) -> Path:
    root = image_root.resolve()
    image_path = (root / file_name).resolve()
    if not image_path.is_relative_to(root):
        raise ValueError(f"Image path escapes the image directory: {file_name}")
    if not image_path.is_file():
        raise ValueError(f"Image file was not found: {image_path}")
    return image_path


def _split_images(
    images: list[dict[str, Any]],
    validation_fraction: float,
    test_fraction: float,
    seed: int,
) -> dict[str, list[dict[str, Any]]]:
    if not 0 < validation_fraction < 1:
        raise ValueError("Validation fraction must be greater than 0 and less than 1.")
    if not 0 <= test_fraction < 1:
        raise ValueError("Test fraction must be at least 0 and less than 1.")
    if validation_fraction + test_fraction >= 1:
        raise ValueError("Validation and test fractions must sum to less than 1.")
    if len(images) < 2:
        raise ValueError("At least two images are required to create train/val splits.")

    shuffled = images.copy()
    random.Random(seed).shuffle(shuffled)
    test_count = int(len(shuffled) * test_fraction)
    validation_count = max(1, int(len(shuffled) * validation_fraction))
    if test_fraction > 0 and len(shuffled) >= 4:
        test_count = max(1, test_count)
    if validation_count + test_count >= len(shuffled):
        raise ValueError("Split fractions leave no images for training.")

    test = shuffled[:test_count]
    validation = shuffled[test_count:test_count + validation_count]
    train = shuffled[test_count + validation_count:]
    return {"train": train, "val": validation, "test": test}


def _write_dataset_yaml(
    output_dir: Path,
    class_names: list[str],
    include_test: bool,
) -> None:
    output_path = output_dir.resolve().as_posix()
    lines = [
        f"path: {json.dumps(output_path)}",
        "train: images/train",
        "val: images/val",
    ]
    if include_test:
        lines.append("test: images/test")
    lines.extend(["names:", *[
        f"  {class_id}: {json.dumps(name)}"
        for class_id, name in enumerate(class_names)
    ]])
    (output_dir / "data.yaml").write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )


def convert_coco_to_yolo(
    annotations_path: Path,
    images_dir: Path,
    class_map_path: Path,
    output_dir: Path,
    validation_fraction: float = 0.2,
    test_fraction: float = 0.1,
    seed: int = 42,
) -> tuple[int, list[str]]:
    coco = _load_json(annotations_path)
    class_map = _load_json(class_map_path)
    categories = coco.get("categories")
    images = coco.get("images")
    annotations = coco.get("annotations")
    if not isinstance(categories, list) or not isinstance(images, list):
        raise ValueError("COCO JSON requires categories and images lists.")
    if not isinstance(annotations, list):
        raise ValueError("COCO JSON requires an annotations list.")
    if not all(isinstance(name, str) for name in class_map.values()):
        raise ValueError("Every class-map value must be a target class string.")

    unsupported = sorted(set(class_map.values()) - SUPPORTED_CLASSES)
    if unsupported:
        raise ValueError(
            "Class-map values must match categories supported by the backend: "
            + ", ".join(sorted(SUPPORTED_CLASSES))
        )

    source_categories = {
        category["id"]: category["name"]
        for category in categories
        if isinstance(category, dict)
        and "id" in category
        and isinstance(category.get("name"), str)
    }
    if len(source_categories) != len(categories) or not source_categories:
        raise ValueError("Every COCO category must have an id and name.")
    source_names = set(source_categories.values())
    unmapped = sorted(source_names - set(class_map))
    if unmapped:
        raise ValueError(
            "Add a class-map entry for every COCO category. Unmapped: "
            + ", ".join(unmapped)
        )
    unknown_mappings = sorted(set(class_map) - source_names)
    if unknown_mappings:
        raise ValueError(
            "Remove class-map entries not present in the COCO categories list: "
            + ", ".join(unknown_mappings)
        )

    class_names = [name for name in CLASS_ORDER if name in class_map.values()]
    category_to_class = {
        category_id: class_names.index(class_map[name])
        for category_id, name in source_categories.items()
    }
    image_by_id: dict[Any, dict[str, Any]] = {}
    for image in images:
        if not isinstance(image, dict) or not {
            "id", "file_name", "width", "height"
        }.issubset(image):
            raise ValueError("Every COCO image requires id, file_name, width, and height.")
        if image["id"] in image_by_id:
            raise ValueError(f"Duplicate COCO image id: {image['id']}")
        if not isinstance(image["file_name"], str):
            raise ValueError(f"Invalid file_name for COCO image {image['id']}.")
        if image["width"] <= 0 or image["height"] <= 0:
            raise ValueError(f"Invalid image dimensions for COCO image {image['id']}.")
        image_by_id[image["id"]] = image

    labels_by_image: dict[Any, list[str]] = {
        image_id: [] for image_id in image_by_id
    }
    for annotation in annotations:
        if not isinstance(annotation, dict):
            raise ValueError("COCO annotations must be JSON objects.")
        image_id = annotation.get("image_id")
        category_id = annotation.get("category_id")
        if image_id not in image_by_id:
            raise ValueError(f"Annotation references unknown image id: {image_id}")
        if category_id not in category_to_class:
            raise ValueError(
                f"Annotation references unknown category id: {category_id}"
            )
        if annotation.get("iscrowd", 0):
            continue
        bbox = annotation.get("bbox")
        if (
            not isinstance(bbox, list)
            or len(bbox) != 4
            or not all(isinstance(value, (int, float)) for value in bbox)
        ):
            raise ValueError(f"Invalid COCO bbox on image id {image_id}.")

        x, y, box_width, box_height = map(float, bbox)
        image = image_by_id[image_id]
        width, height = float(image["width"]), float(image["height"])
        x1 = max(0.0, min(width, x))
        y1 = max(0.0, min(height, y))
        x2 = max(0.0, min(width, x + box_width))
        y2 = max(0.0, min(height, y + box_height))
        if x2 <= x1 or y2 <= y1:
            continue

        center_x = ((x1 + x2) / 2) / width
        center_y = ((y1 + y2) / 2) / height
        normalized_width = (x2 - x1) / width
        normalized_height = (y2 - y1) / height
        class_id = category_to_class[category_id]
        labels_by_image[image_id].append(
            f"{class_id} {center_x:.6f} {center_y:.6f} "
            f"{normalized_width:.6f} {normalized_height:.6f}"
        )

    output_dir = output_dir.resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(
            f"Output directory is not empty; refusing to overwrite: {output_dir}"
        )

    splits = _split_images(
        list(image_by_id.values()),
        validation_fraction,
        test_fraction,
        seed,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    total_images = 0
    for split_name, split_images in splits.items():
        for image in split_images:
            source = _safe_image_path(images_dir, image["file_name"])
            image_name = f"{image['id']}_{source.name}"
            target_image = output_dir / "images" / split_name / image_name
            target_label = (
                output_dir / "labels" / split_name
                / f"{Path(image_name).stem}.txt"
            )
            target_image.parent.mkdir(parents=True, exist_ok=True)
            target_label.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target_image)
            target_label.write_text(
                "\n".join(labels_by_image[image["id"]])
                + ("\n" if labels_by_image[image["id"]] else ""),
                encoding="utf-8",
            )
            total_images += 1

    _write_dataset_yaml(output_dir, class_names, bool(splits["test"]))
    return total_images, class_names


def main() -> int:
    args = _arguments()
    try:
        total_images, class_names = convert_coco_to_yolo(
            annotations_path=args.annotations,
            images_dir=args.images_dir,
            class_map_path=args.class_map,
            output_dir=args.output_dir,
            validation_fraction=args.validation_fraction,
            test_fraction=args.test_fraction,
            seed=args.seed,
        )
    except (OSError, ValueError) as exc:
        print(f"Dataset conversion failed: {exc}", file=sys.stderr)
        return 2

    print(f"Converted {total_images} images to {args.output_dir.resolve()}")
    print(f"Classes ({len(class_names)}): {', '.join(class_names)}")
    print(f"Dataset config: {(args.output_dir.resolve() / 'data.yaml')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
