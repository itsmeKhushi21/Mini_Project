# Garbage Management System Backend

## Requirements

- Python 3.12+
- PostgreSQL

## Configuration

Copy `.env.example` to `.env`, then set the local PostgreSQL credentials and
a secure random JWT secret.

```powershell
Copy-Item .env.example .env
```

Do not commit `.env`.

## Install and run

```powershell
cd backend
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Database initialization

The application uses SQLAlchemy. Starting the app does not delete or reset
existing PostgreSQL records. To create missing tables from the current models:

```powershell
python -c "from app.database import engine; from app.models.base import Base; import app.models; Base.metadata.create_all(engine)"
```

For an explicit additive upgrade that creates the evidence and driver-issue
tables without altering existing records, apply the included SQL migration:

```powershell
psql -v ON_ERROR_STOP=1 -d garbage_management -f .\20260611_add_media_and_driver_issues.sql
```

Set `MEDIA_STORAGE_DIR` in `.env` to a persistent local path for uploaded
complaint and collection evidence. Uploads are limited to JPEG, PNG, and WebP
images up to 5 MB. Do not serve the upload directory directly; use the
authenticated `/media/{media_id}` endpoint.

## Waste image detection

The API exposes `POST /algorithms/detect` as a multipart upload with the field
name `file`. It accepts JPEG, PNG, or WebP images up to 5 MB and returns
detection labels, mapped waste categories, confidence scores, and pixel
bounding boxes.

The detector uses ONNX Runtime with `CPUExecutionProvider`; it does not use
PyTorch or Ultralytics for inference. Install the backend requirements and
optionally set `WASTE_YOLO_MODEL_PATH` in `.env` to an ONNX detection model.
Relative paths are resolved from the backend directory. By default, the API
loads `weights\best.onnx`, which must be a YOLO11 detection model with input
shape `(1, 3, 640, 640)`, output shape `(1, 11, 8400)`, and these classes in
order: `plastic`, `paper`, `metal`, `glass`, `organic waste`, `hazardous`,
`other`. Detection requests return HTTP 503 if the configured model is
missing or cannot be loaded; the API does not fall back to another model or
fabricate predictions.

The detector converts uploads to RGB, letterboxes to 640×640, normalizes the
NCHW tensor, decodes class scores, applies confidence filtering and
class-aware NMS, then maps and clips boxes to original image pixel coordinates.

### Dataset and training

The recommended starting dataset is [TACO (Trash Annotations in Context)](https://github.com/pedropro/TACO), also published as [TACO v1.0 on Zenodo](https://doi.org/10.5281/zenodo.3587843). It contains litter images with COCO-style annotations (including segmentation polygons and bounding boxes). TACO is relatively small and long-tailed, and its outdoor litter imagery may not represent the waste, lighting, and camera angles in your bins. Review its license and class distribution before use; evaluate on a held-out set representative of your application.

[TrashCan 1.0](https://conservancy.umn.edu/handle/11299/214366) is another candidate for marine/underwater debris rather than household bin waste. A public [research implementation](https://github.com/42array/Underwater-Trash-Detection) describes using it for object detection, but I could not verify the primary record's current download/annotation details from this environment; confirm access, box annotations, and license before choosing it. Its domain may not transfer to this application. Image-classification datasets such as [TrashNet](https://github.com/garythung/trashnet) do not contain object bounding boxes and cannot train this detection endpoint without adding box annotations.

The training script below is separate from backend inference: it saves a
training checkpoint (`.pt`), while the API consumes the exported ONNX model
at `weights\best.onnx`. Do not point the detection endpoint at a `.pt` training
checkpoint.

Use Ultralytics [**YOLO11n detection**](https://github.com/ultralytics/ultralytics/blob/main/docs/en/models/yolo11.md) (`yolo11n.pt`) as the transfer-learning starting point. This pretrained COCO model is a generic starting architecture/weight initialization, not a waste detector; fine-tuning on labeled waste bounding boxes is required for the selected waste classes. Review Ultralytics licensing terms for your deployment.

1. Download TACO from its official repository/Zenodo record and extract the images and COCO annotation JSON. Do not assume the images/JSON filenames; pass their actual extracted paths to the converter.
2. Make a complete class map from **every** source category name in the COCO `categories` list to one of the backend's supported coarse labels: `plastic`, `paper`, `metal`, `glass`, `organic waste`, `hazardous`, or `other`. Do not map ambiguous source classes such as a material-unspecified "bottle" to a material unless you have verified its annotation meaning. `training\class_map.example.json` shows the format, not a complete TACO mapping.
3. Use a clean output directory. The converter refuses to overwrite a non-empty directory, checks every source category is mapped, clips valid COCO pixel boxes to image bounds, creates deterministic train/validation/test splits, and writes YOLO normalized `class x_center y_center width height` labels and `data.yaml`.

```powershell
cd backend
Copy-Item .\training\class_map.example.json .\training\class_map.json
# Edit class_map.json so it covers every category in your source COCO JSON.
python .\training\prepare_coco_to_yolo.py `
  --annotations C:\datasets\TACO\annotations.json `
  --images-dir C:\datasets\TACO `
  --class-map .\training\class_map.json `
  --output-dir C:\datasets\waste_yolo

python .\training\train_waste_yolo.py `
  --data C:\datasets\waste_yolo\data.yaml `
  --model yolo11n.pt `
  --epochs 100 `
  --imgsz 640 `
  --batch 8 `
  --output .\weights\waste_yolo.pt
```

The converter needs only the Python standard library. The optional training
script requires Ultralytics/PyTorch in a separate approved training
environment; those packages are intentionally not backend inference
dependencies. If Windows Application Control blocks a DLL, use an
organization-approved runtime/environment or ask the administrator to review
the policy. Do not disable or work around that control. The training script
does not claim a model was trained until it finishes and verifies the saved
detection checkpoint.

For Flutter, configure the API URL for the device and environment as described
in the Flutter README. Start the backend with the exported ONNX model at its
default path (or set `WASTE_YOLO_MODEL_PATH` to that `.onnx` file) and upload
**real held-out images**:

```powershell
curl.exe -sS -X POST http://127.0.0.1:8000/algorithms/detect `
  -F "file=@C:\datasets\waste_yolo\images\test\YOUR_HELD_OUT_IMAGE.jpg"
```

The response must be checked for `status`, `detections`, `label`, `category`,
`confidence`, and `bounding_box`. This migration's automated tests verify the
ONNX adapter and response contract; evaluate model predictions on real
held-out waste images before relying on them operationally.

Create an initial administrator interactively:

```powershell
python create_admin.py
```

## API documentation

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`
- Database health: `http://127.0.0.1:8000/db-health`

### Login

`POST /auth/login` authenticates citizens, drivers, managers, and admins using
the same registered user records and password-hash verification. An optional
`role` field lets clients require a matching account role:

```json
{
  "email": "driver@example.com",
  "password": "<account password>",
  "role": "driver"
}
```

Allowed role values are `citizen`, `driver`, `manager`, and `admin`. Omitting
`role` preserves compatibility with existing API clients. Incorrect email or
password uses the same generic 401 response; inactive accounts and role
mismatches are rejected.

### Genetic route optimization

`POST /algorithms/genetic` accepts a depot/start coordinate and up to 100
distinctly identified bin locations. The genetic algorithm uses tournament
selection, order-preserving crossover, swap mutation, and elitism. Distance is
the Haversine distance in kilometres, including the return trip to the start.
The endpoint is available in Swagger under **Algorithms**.

Example request:

```json
{
  "start": {"latitude": 12.9410, "longitude": 77.5655},
  "bins": [
    {"id": "BIN001", "latitude": 12.9450, "longitude": 77.5700},
    {"id": "BIN002", "latitude": 12.9420, "longitude": 77.5660},
    {"id": "BIN003", "latitude": 12.9500, "longitude": 77.5750}
  ]
}
```

Example response shape (the actual route and distance are computed from the
submitted coordinates):

```json
{
  "route": ["BIN001", "BIN003", "BIN002"],
  "total_distance_km": 2.88
}
```

The empty-bin request returns an empty route and zero distance. Coordinates,
non-empty unique IDs, and the 100-bin limit are validated by the API.

### Fill-level forecasting status

`POST /algorithms/forecast` accepts chronological historical day numbers and
measured fill percentages:

```json
{
  "days": [1, 2, 3, 4, 5],
  "fill_levels": [20, 35, 50, 65, 80],
  "future_day": 6
}
```

The prior implementation fit a straight line to each request and returned
that estimate; it was not an LSTM and did not use trained weights. No trained
fill-level LSTM model or scaler is present in `models` or `weights` (the
existing `.pt`/`.onnx` assets are for waste detection). To avoid presenting
an untrained estimate as a model prediction, valid requests currently return
HTTP 503 with an explicit “no compatible trained LSTM model and scaler”
message. Invalid history is rejected before that availability check. A real
forecast requires a trained model, its matching preprocessing/scaler
artifacts, and a compatible inference loader; the API does not synthesize a
prediction in their absence.

For Flutter Web opened from a LAN hostname or IP address, add that exact origin
to `CORS_ALLOWED_ORIGINS` as a comma-separated value. Android emulator builds
should use `http://10.0.2.2:8000`; physical devices should use the development
computer's LAN IP and run Uvicorn with `--host 0.0.0.0`.
