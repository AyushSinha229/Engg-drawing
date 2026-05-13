from __future__ import annotations

import json
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .config import BASE_DIR, PROCESSED_DIR, STORAGE_DIR, get_settings
from .database import Base, engine, get_db
from .models import Submission
from .schemas import SubmissionCreateResponse, SubmissionListItem, SubmissionListResponse, SubmissionResult
from .services.export_service import ExportService
from .services.image_processing import EngineeringDrawingEvaluator


settings = get_settings()
app = FastAPI(title=settings.app_name, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STORAGE_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
Base.metadata.create_all(bind=engine)

evaluator = EngineeringDrawingEvaluator()
export_service = ExportService()

app.mount("/assets", StaticFiles(directory=STORAGE_DIR), name="assets")


def to_asset_url(path_str: str) -> str:
    path = Path(path_str).resolve()
    try:
        relative = path.relative_to(STORAGE_DIR.resolve())
    except ValueError as exc:
        raise ValueError("Asset path must be inside storage directory.") from exc
    return f"/assets/{relative.as_posix()}"


def serialize_submission(submission: Submission) -> SubmissionResult:
    metrics = json.loads(submission.metrics_json)
    feedback = [item.strip() for item in submission.feedback.split("\n") if item.strip()]
    return SubmissionResult(
        id=submission.id,
        student_id=submission.student_id,
        score=submission.final_score,
        breakdown={
            "structure_similarity_score": submission.structure_similarity_score,
            "line_matching_score": submission.line_matching_score,
            "alignment_quality_score": submission.alignment_quality_score,
            "noise_penalty_score": submission.noise_penalty_score,
        },
        metrics=metrics,
        feedback=feedback,
        errors_summary=submission.errors_summary,
        reference_image_url=to_asset_url(submission.reference_image_path),
        student_image_url=to_asset_url(submission.student_image_path),
        diff_image_url=to_asset_url(submission.diff_image_path),
        aligned_reference_url=to_asset_url(submission.aligned_reference_path) if submission.aligned_reference_path else None,
        aligned_student_url=to_asset_url(submission.aligned_student_path) if submission.aligned_student_path else None,
        created_at=submission.created_at,
    )


@app.get("/health")
def health_check():
    return {"status": "ok", "name": settings.app_name}


@app.post("/upload", response_model=SubmissionCreateResponse)
async def upload_submission(
    student_id: str = Form(...),
    reference_image: UploadFile = File(...),
    student_image: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    reference_content = await reference_image.read()
    student_content = await student_image.read()

    if not reference_content or not student_content:
        raise HTTPException(status_code=400, detail="Both images are required.")

    try:
        reference_path = evaluator.save_upload(reference_content, "reference", reference_image.filename or "reference.png")
        student_path = evaluator.save_upload(student_content, "student", student_image.filename or "student.png")
        result = evaluator.evaluate(reference_path, student_path)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Failed to process submission: {exc}") from exc

    submission = Submission(
        student_id=student_id,
        reference_image_path=result.artifacts.reference_path,
        student_image_path=result.artifacts.student_path,
        diff_image_path=result.artifacts.diff_path,
        aligned_reference_path=result.artifacts.aligned_reference_path,
        aligned_student_path=result.artifacts.aligned_student_path,
        structure_similarity_score=result.breakdown["structure_similarity_score"],
        line_matching_score=result.breakdown["line_matching_score"],
        alignment_quality_score=result.breakdown["alignment_quality_score"],
        noise_penalty_score=result.breakdown["noise_penalty_score"],
        final_score=result.score,
        errors_summary=result.errors_summary,
        feedback="\n".join(result.feedback),
        metrics_json=result.metrics_json(),
    )

    db.add(submission)
    db.commit()
    db.refresh(submission)

    return SubmissionCreateResponse(submission_id=submission.id, score=submission.final_score, feedback=result.feedback)


@app.get("/result/{submission_id}", response_model=SubmissionResult)
def get_result(submission_id: int, db: Session = Depends(get_db)):
    submission = db.query(Submission).filter(Submission.id == submission_id).first()
    if submission is None:
        raise HTTPException(status_code=404, detail="Submission not found.")
    return serialize_submission(submission)


@app.get("/submissions", response_model=SubmissionListResponse)
def list_submissions(db: Session = Depends(get_db)):
    rows = db.query(Submission).order_by(Submission.created_at.desc()).all()
    items = [
        SubmissionListItem(
            id=row.id,
            student_id=row.student_id,
            score=row.final_score,
            errors_summary=row.errors_summary,
            created_at=row.created_at,
        )
        for row in rows
    ]
    return SubmissionListResponse(items=items)


@app.get("/export")
def export_results(
    format: str = Query("xlsx", pattern="^(xlsx|csv|json)$"),
    db: Session = Depends(get_db),
):
    try:
        export_path = export_service.export(db, format)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    media_types = {
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
        "json": "application/json",
    }
    return FileResponse(path=export_path, filename=export_path.name, media_type=media_types[format])
