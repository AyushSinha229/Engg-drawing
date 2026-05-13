from datetime import datetime

from sqlalchemy import Column, DateTime, Float, Integer, String, Text

from .database import Base


class Submission(Base):
    __tablename__ = "submissions"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String(120), nullable=False, index=True)
    reference_image_path = Column(String(500), nullable=False)
    student_image_path = Column(String(500), nullable=False)
    diff_image_path = Column(String(500), nullable=False)
    aligned_reference_path = Column(String(500), nullable=True)
    aligned_student_path = Column(String(500), nullable=True)
    structure_similarity_score = Column(Float, nullable=False)
    line_matching_score = Column(Float, nullable=False)
    alignment_quality_score = Column(Float, nullable=False)
    noise_penalty_score = Column(Float, nullable=False)
    final_score = Column(Float, nullable=False, index=True)
    errors_summary = Column(Text, nullable=False)
    feedback = Column(Text, nullable=False)
    metrics_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
