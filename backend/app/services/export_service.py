from __future__ import annotations

from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from ..config import EXPORT_DIR
from ..models import Submission


class ExportService:
    def __init__(self) -> None:
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    def export(self, db: Session, format_name: str) -> Path:
        rows = db.query(Submission).order_by(Submission.created_at.desc()).all()
        frame = pd.DataFrame(
            [
                {
                    "Student ID": row.student_id,
                    "Score": row.final_score,
                    "Errors": row.errors_summary,
                    "Structure Similarity": row.structure_similarity_score,
                    "Line Matching": row.line_matching_score,
                    "Alignment Quality": row.alignment_quality_score,
                    "Noise Penalty": row.noise_penalty_score,
                    "Created At": row.created_at.isoformat(),
                }
                for row in rows
            ]
        )

        if frame.empty:
            frame = pd.DataFrame(
                columns=[
                    "Student ID",
                    "Score",
                    "Errors",
                    "Structure Similarity",
                    "Line Matching",
                    "Alignment Quality",
                    "Noise Penalty",
                    "Created At",
                ]
            )

        if format_name == "xlsx":
            path = EXPORT_DIR / "autoed_results.xlsx"
            frame.to_excel(path, index=False)
            return path
        if format_name == "csv":
            path = EXPORT_DIR / "autoed_results.csv"
            frame.to_csv(path, index=False)
            return path
        if format_name == "json":
            path = EXPORT_DIR / "autoed_results.json"
            frame.to_json(path, orient="records", indent=2)
            return path

        raise ValueError("Unsupported export format.")
