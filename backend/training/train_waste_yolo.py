import argparse
import shutil
import sys
from pathlib import Path


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fine-tune a pretrained Ultralytics detector on waste data."
    )
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--model", default="yolo11n.pt")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--device",
        default="",
        help="Ultralytics device selector (for example cpu, 0, or 0,1).",
    )
    parser.add_argument(
        "--project",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "runs" / "detect",
    )
    parser.add_argument("--name", default="waste")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "weights"
        / "waste_yolo.pt",
    )
    return parser.parse_args()


def train(args: argparse.Namespace) -> Path:
    if not args.data.is_file():
        raise FileNotFoundError(f"Dataset YAML does not exist: {args.data}")
    if args.epochs < 1 or args.imgsz < 32 or args.batch < 1 or args.workers < 0:
        raise ValueError("epochs, imgsz, batch, and workers must be valid positive values.")

    try:
        from ultralytics import YOLO
    except Exception as exc:
        raise RuntimeError(
            "Could not import Ultralytics/PyTorch. Use an approved environment "
            "where the installed PyTorch runtime is permitted to load."
        ) from exc

    model = YOLO(args.model)
    if getattr(model, "task", None) != "detect":
        raise ValueError(
            f"Expected an object-detection checkpoint, got task={model.task!r}."
        )

    train_options = {
        "data": str(args.data.resolve()),
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "workers": args.workers,
        "project": str(args.project.resolve()),
        "name": args.name,
        "pretrained": True,
    }
    if args.device:
        train_options["device"] = args.device

    model.train(**train_options)
    trainer = getattr(model, "trainer", None)
    best_checkpoint = Path(trainer.best) if trainer is not None else None
    if best_checkpoint is None or not best_checkpoint.is_file():
        raise RuntimeError("Training finished without producing a best.pt checkpoint.")

    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_checkpoint, output)

    trained_model = YOLO(str(output))
    if getattr(trained_model, "task", None) != "detect":
        output.unlink(missing_ok=True)
        raise RuntimeError("The exported checkpoint is not an object-detection model.")

    class_names = getattr(trained_model, "names", {})
    print(f"Saved trained detection checkpoint: {output}")
    print(f"Model classes: {class_names}")
    return output


def main() -> int:
    args = _arguments()
    try:
        train(args)
    except Exception as exc:
        print(f"YOLO training failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
