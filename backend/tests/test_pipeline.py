import numpy as np
import cv2

from app.services.image_processing import EngineeringDrawingEvaluator


def make_canvas():
    return np.full((500, 500, 3), 255, dtype=np.uint8)


def draw_reference():
    image = make_canvas()
    cv2.rectangle(image, (80, 80), (420, 420), (0, 0, 0), 4)
    cv2.line(image, (80, 250), (420, 250), (0, 0, 0), 4)
    cv2.line(image, (250, 80), (250, 420), (0, 0, 0), 4)
    cv2.circle(image, (250, 250), 75, (0, 0, 0), 4)
    return image


def test_preprocess_generates_edges():
    evaluator = EngineeringDrawingEvaluator()
    image = draw_reference()
    processed = evaluator.preprocess(image)
    assert processed["clean"].shape == image.shape[:2]
    assert processed["skeleton"].sum() > 0


def test_perfect_match_scores_high():
    evaluator = EngineeringDrawingEvaluator()
    reference = draw_reference()
    processed_ref = evaluator.preprocess(reference)
    lines = evaluator.extract_lines(processed_ref["skeleton"])
    contours = evaluator.extract_contours(processed_ref["clean"])

    line_matching = evaluator.compare_lines(lines, lines)
    structure_similarity = evaluator.compare_contours(contours, contours)
    noise_penalty = evaluator.estimate_noise_penalty(
        processed_ref["clean"],
        processed_ref["clean"],
        processed_ref["skeleton"],
        processed_ref["skeleton"],
    )

    assert line_matching["score"] >= 95
    assert structure_similarity["score"] >= 95
    assert noise_penalty["score"] == 0


def test_missing_components_reduce_score():
    evaluator = EngineeringDrawingEvaluator()
    reference = draw_reference()
    student = draw_reference()
    cv2.line(student, (250, 80), (250, 420), (255, 255, 255), 10)

    ref_pre = evaluator.preprocess(reference)
    stu_pre = evaluator.preprocess(student)

    ref_lines = evaluator.extract_lines(ref_pre["skeleton"])
    stu_lines = evaluator.extract_lines(stu_pre["skeleton"])
    comparison = evaluator.compare_lines(ref_lines, stu_lines)
    assert comparison["score"] < 100
    assert comparison["missing_count"] >= 1
    assert not comparison["low_confidence"]


def test_alignment_handles_rotation():
    evaluator = EngineeringDrawingEvaluator()
    reference = draw_reference()
    student = evaluator.rotate_image(draw_reference(), 8)

    aligned_reference, aligned_student, alignment = evaluator.align_images(reference, student)
    ref_pre = evaluator.preprocess(aligned_reference)
    stu_pre = evaluator.preprocess(aligned_student)

    overlap = evaluator.mask_overlap(ref_pre["clean"] > 0, stu_pre["clean"] > 0)
    assert alignment["score"] > 40
    assert overlap > 0.25
    assert alignment["method"] in {"orb_homography", "contour_transform_fallback"}


def test_clean_overlay_stays_empty_for_perfect_match():
    evaluator = EngineeringDrawingEvaluator()
    reference = draw_reference()
    processed = evaluator.preprocess(reference)
    lines = evaluator.extract_lines(processed["skeleton"])
    line_matching = evaluator.compare_lines(lines, lines)

    _, summary = evaluator.build_difference_overlay(reference, lines, lines, line_matching)

    assert summary["missing_lines"] == 0
    assert summary["extra_lines"] == 0
    assert summary["misaligned_segments"] == 0
    assert summary["drawn_overlays"] == 0


def test_overlay_reports_only_incorrect_elements():
    evaluator = EngineeringDrawingEvaluator()
    reference = draw_reference()
    student = draw_reference()
    cv2.line(student, (250, 80), (250, 420), (255, 255, 255), 10)
    cv2.line(student, (120, 120), (380, 380), (0, 0, 0), 4)

    ref_pre = evaluator.preprocess(reference)
    stu_pre = evaluator.preprocess(student)
    ref_lines = evaluator.extract_lines(ref_pre["skeleton"])
    stu_lines = evaluator.extract_lines(stu_pre["skeleton"])
    line_matching = evaluator.compare_lines(ref_lines, stu_lines)

    _, summary = evaluator.build_difference_overlay(reference, ref_lines, stu_lines, line_matching)

    assert summary["missing_lines"] >= 1 or summary["extra_lines"] >= 1 or summary["misaligned_segments"] >= 1
    assert summary["drawn_overlays"] <= 24


def test_tolerance_based_matching_accepts_small_variation():
    evaluator = EngineeringDrawingEvaluator()
    reference = {
        "points": (100, 100, 300, 100),
        "length": 200.0,
        "angle": 0.0,
        "midpoint": (200.0, 100.0),
    }
    student = {
        "points": (104, 103, 296, 109),
        "length": float(np.hypot(192, 6)),
        "angle": float((np.degrees(np.arctan2(6, 192)) + 180.0) % 180.0),
        "midpoint": (200.0, 106.0),
    }
    assert evaluator.is_match(reference, student, angle_threshold=5.0, midpoint_threshold=15.0, length_ratio_threshold=0.8)


def test_low_confidence_suppresses_overlay():
    evaluator = EngineeringDrawingEvaluator()
    reference = draw_reference()
    reference_lines = [
        {"points": (80, 80, 420, 80), "length": 340.0, "angle": 0.0, "midpoint": (250.0, 80.0)},
        {"points": (80, 420, 420, 420), "length": 340.0, "angle": 0.0, "midpoint": (250.0, 420.0)},
        {"points": (80, 80, 80, 420), "length": 340.0, "angle": 90.0, "midpoint": (80.0, 250.0)},
        {"points": (420, 80, 420, 420), "length": 340.0, "angle": 90.0, "midpoint": (420.0, 250.0)},
    ]
    student_lines = [
        {"points": (120, 120, 380, 380), "length": float(np.hypot(260, 260)), "angle": 45.0, "midpoint": (250.0, 250.0)}
    ]
    line_matching = evaluator.compare_lines(reference_lines, student_lines)
    _, summary = evaluator.build_difference_overlay(reference, reference_lines, student_lines, line_matching)

    assert line_matching["low_confidence"]
    assert summary["suppressed_due_to_low_confidence"]
    assert summary["drawn_overlays"] == 0


def test_contour_fallback_alignment_recovers_rotated_translated_student():
    evaluator = EngineeringDrawingEvaluator()
    reference = draw_reference()
    student = draw_reference()
    student = evaluator.rotate_image(student, 14)
    student = evaluator.translate_image(student, 40, -30)

    aligned_reference, aligned_student, alignment = evaluator.align_images(reference, student)
    ref_pre = evaluator.preprocess(aligned_reference)
    stu_pre = evaluator.preprocess(aligned_student)
    overlap = evaluator.mask_overlap(ref_pre["clean"] > 0, stu_pre["clean"] > 0)

    assert alignment["mask_overlap"] >= 0.2
    assert overlap >= 0.2


def test_ecc_refinement_returns_valid_score():
    evaluator = EngineeringDrawingEvaluator()
    reference = draw_reference()
    shifted = evaluator.translate_image(reference, 12, -10)
    reference_pre = evaluator.preprocess(reference)

    refined, ecc_score = evaluator.refine_with_ecc(reference_pre["clean"], shifted)
    assert refined.shape == shifted.shape
    assert 0.0 <= ecc_score <= 1.0
