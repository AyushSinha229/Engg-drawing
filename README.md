# AutoED Checker

AutoED Checker is a full-stack MVP for evaluating Engineering Drawing submissions by comparing a student drawing against a reference drawing using OpenCV. The app includes a React + Tailwind frontend, a FastAPI backend, a modular computer-vision scoring pipeline, local file storage, PostgreSQL-ready persistence, and export support for Excel, CSV, and JSON.

## Features

- Upload a reference drawing and a student drawing
- Normalize, align, and compare drawings
- Score submissions from 0-100 using weighted metrics
- Highlight missing, extra, and misaligned features
- Review all submissions in a dashboard
- Export results to `.xlsx`, `.csv`, or `.json`
- Store data locally for MVP with PostgreSQL-ready configuration

## Project Structure

```text
backend/
  app/
    services/
frontend/
storage/
  uploads/
  processed/
```

## Backend

- Framework: FastAPI
- CV: OpenCV + NumPy
- Persistence: SQLAlchemy
- Export: Pandas
- Default DB: SQLite for local development
- Production-ready DB: PostgreSQL via `DATABASE_URL`

## Frontend

- React + Vite
- Tailwind CSS
- React Router

## Quick Start

### 1. Backend

```powershell
cd "E:\Engg drawing\backend"
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API runs at `http://127.0.0.1:8000`.

### 2. Frontend

```powershell
cd "E:\Engg drawing\frontend"
npm install
npm run dev
```

The UI runs at `http://127.0.0.1:5173`.

## Environment

Create `backend/.env` if you want to override defaults:

```env
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/autoed_checker
APP_NAME=AutoED Checker
FRONTEND_ORIGIN=http://localhost:5173
```

If `DATABASE_URL` is not set, the backend uses local SQLite at `backend/autoed_checker.db`.

## API

- `POST /upload` - uploads the reference and student images, triggers evaluation, and stores the result
- `GET /result/{submission_id}` - fetches a processed submission with score, metrics, and overlays
- `GET /submissions` - lists all previous submissions
- `GET /export?format=xlsx|csv|json` - exports all submissions
- `GET /health` - health check

## Scoring Model

- Structure similarity via contour matching: 40%
- Line matching accuracy: 30%
- Alignment quality: 20%
- Noise penalty: 10% deducted through a cleanliness penalty term

## Performance Notes

The pipeline is optimized for noisy mobile captures by:

- converting to grayscale
- applying adaptive thresholding and morphological closing
- skeletonizing line work to 1-pixel traces
- using hybrid alignment with ORB homography and contour-bounding-box fallback
- comparing contours and line structure instead of raw pixels

This MVP is designed for reasonably clean engineering drawing photos and scanned drawings. For classroom deployment, additional calibration and dataset-specific tuning will improve robustness.

## Testing Scenarios

Suggested test cases are included in `backend/tests/test_pipeline.py`:

- perfect match
- small rotation
- missing elements

## Future Upgrades

- S3 storage
- bulk upload
- teacher analytics dashboard
- ML-assisted grading
- drawing type classification
