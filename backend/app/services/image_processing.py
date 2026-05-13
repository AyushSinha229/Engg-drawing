from __future__ import annotations

import json
import math
import uuid
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from skimage.morphology import skeletonize

from ..config import PROCESSED_DIR, UPLOAD_DIR


@dataclass
class EvaluationArtifacts:
    reference_path: str
    student_path: str
    diff_path: str
    aligned_reference_path: str
    aligned_student_path: str


@dataclass
class EvaluationResult:
    score: float
    breakdown: dict
    metrics: dict
    feedback: list[str]
    errors_summary: str
    artifacts: EvaluationArtifacts

    def metrics_json(self) -> str:
        return json.dumps(self.metrics)


class EngineeringDrawingEvaluator:
    def __init__(self) -> None:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        self.target_size = (960, 960)

    def save_upload(self, content: bytes, prefix: str, filename: str) -> Path:
        extension = Path(filename or "upload.png").suffix or ".png"
        safe_name = f"{prefix}_{uuid.uuid4().hex}{extension}"
        target = UPLOAD_DIR / safe_name
        target.write_bytes(content)
        return target

    def evaluate(self, reference_path: Path, student_path: Path) -> EvaluationResult:
        reference_image = cv2.imread(str(reference_path))
        student_image = cv2.imread(str(student_path))

        if reference_image is None or student_image is None:
            raise ValueError("One or both images could not be read by OpenCV.")

        aligned_reference, aligned_student, alignment_quality = self.align_images(reference_image, student_image)
        ref_pre = self.preprocess(aligned_reference)
        stu_pre = self.preprocess(aligned_student)

        reference_lines = self.extract_lines(ref_pre["skeleton"])
        student_lines = self.extract_lines(stu_pre["skeleton"])
        line_matching = self.compare_lines(reference_lines, student_lines)

        reference_contours = self.extract_contours(ref_pre["clean"])
        student_contours = self.extract_contours(stu_pre["clean"])
        structure_similarity = self.compare_contours(reference_contours, student_contours)

        noise_penalty = self.estimate_noise_penalty(ref_pre["clean"], stu_pre["clean"], ref_pre["skeleton"], stu_pre["skeleton"])
        overlay_image, overlay_summary = self.build_difference_overlay(
            aligned_reference,
            reference_lines,
            student_lines,
            line_matching,
        )

        final_score = round(
            structure_similarity["score"] * 0.40
            + line_matching["score"] * 0.30
            + alignment_quality["score"] * 0.20
            + (100.0 - noise_penalty["score"]) * 0.10,
            2,
        )

        feedback = self.generate_feedback(
            structure_similarity=structure_similarity,
            line_matching=line_matching,
            alignment_quality=alignment_quality,
            noise_penalty=noise_penalty,
            final_score=final_score,
        )

        batch_id = uuid.uuid4().hex
        aligned_reference_path = PROCESSED_DIR / f"{batch_id}_reference_aligned.png"
        aligned_student_path = PROCESSED_DIR / f"{batch_id}_student_aligned.png"
        diff_path = PROCESSED_DIR / f"{batch_id}_overlay.png"
        cv2.imwrite(str(aligned_reference_path), aligned_reference)
        cv2.imwrite(str(aligned_student_path), aligned_student)
        cv2.imwrite(str(diff_path), overlay_image)

        return EvaluationResult(
            score=final_score,
            breakdown={
                "structure_similarity_score": round(structure_similarity["score"], 2),
                "line_matching_score": round(line_matching["score"], 2),
                "alignment_quality_score": round(alignment_quality["score"], 2),
                "noise_penalty_score": round(noise_penalty["score"], 2),
            },
            metrics={
                "structure_similarity": structure_similarity,
                "line_matching": line_matching,
                "alignment_quality": alignment_quality,
                "noise_penalty": noise_penalty,
                "overlay_summary": overlay_summary,
            },
            feedback=feedback,
            errors_summary=overlay_summary["summary"],
            artifacts=EvaluationArtifacts(
                reference_path=str(reference_path),
                student_path=str(student_path),
                diff_path=str(diff_path),
                aligned_reference_path=str(aligned_reference_path),
                aligned_student_path=str(aligned_student_path),
            ),
        )

    def preprocess(self, image: np.ndarray) -> dict[str, np.ndarray]:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        thresh = cv2.adaptiveThreshold(
            blurred,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV,
            11,
            2,
        )
        kernel = np.ones((3, 3), np.uint8)
        clean = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel, iterations=1)
        skeleton = (skeletonize(clean > 0).astype(np.uint8)) * 255
        return {"gray": gray, "thresh": thresh, "clean": clean, "skeleton": skeleton}

    def align_images(self, reference_image: np.ndarray, student_image: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
        reference_oriented, reference_rotation = self.normalize_orientation(reference_image)
        student_oriented, student_rotation = self.normalize_orientation(student_image)

        reference_canvas = self.fit_to_canvas(reference_oriented)
        student_canvas = self.fit_to_canvas(student_oriented)

        homography_attempt = self.align_with_orb(reference_canvas, student_canvas)
        if homography_attempt is not None:
            aligned_student, score, inlier_ratio, overlap = homography_attempt
            return reference_canvas, aligned_student, {
                "score": round(score, 2),
                "method": "orb_homography",
                "inlier_ratio": round(inlier_ratio, 3),
                "mask_overlap": round(overlap, 3),
                "reference_rotation_correction": round(reference_rotation, 2),
                "student_rotation_correction": round(student_rotation, 2),
            }

        fallback_student, bbox_iou, overlap, ecc_score = self.align_with_contour_transform(reference_canvas, student_canvas)
        score = np.clip((bbox_iou * 25.0) + (overlap * 55.0) + (ecc_score * 20.0), 0.0, 100.0)
        return reference_canvas, fallback_student, {
            "score": round(float(score), 2),
            "method": "contour_transform_fallback",
            "inlier_ratio": 0.0,
            "mask_overlap": round(float(overlap), 3),
            "bbox_iou": round(float(bbox_iou), 3),
            "ecc_score": round(float(ecc_score), 3),
            "reference_rotation_correction": round(reference_rotation, 2),
            "student_rotation_correction": round(student_rotation, 2),
        }

    def normalize_orientation(self, image: np.ndarray) -> tuple[np.ndarray, float]:
        working = self.fit_to_canvas(image)
        processed = self.preprocess(working)
        lines = cv2.HoughLinesP(
            processed["clean"],
            rho=1,
            theta=np.pi / 180,
            threshold=70,
            minLineLength=50,
            maxLineGap=15,
        )
        if lines is None:
            return working, 0.0

        skew_samples: list[float] = []
        for line in lines[:, 0]:
            x1, y1, x2, y2 = map(int, line.tolist())
            angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
            skew = ((angle + 45.0) % 90.0) - 45.0
            if abs(skew) <= 20:
                skew_samples.append(skew)

        if not skew_samples:
            return working, 0.0

        correction = -float(np.median(skew_samples))
        if abs(correction) < 1.0:
            return working, 0.0
        return self.rotate_image(working, correction), correction

    def fit_to_canvas(self, image: np.ndarray) -> np.ndarray:
        target_width, target_height = self.target_size
        scale = min(target_width / image.shape[1], target_height / image.shape[0])
        resized = cv2.resize(
            image,
            (max(1, int(image.shape[1] * scale)), max(1, int(image.shape[0] * scale))),
            interpolation=cv2.INTER_AREA,
        )
        canvas = np.full((target_height, target_width, 3), 255, dtype=np.uint8)
        offset_x = (target_width - resized.shape[1]) // 2
        offset_y = (target_height - resized.shape[0]) // 2
        canvas[offset_y : offset_y + resized.shape[0], offset_x : offset_x + resized.shape[1]] = resized
        return canvas

    def rotate_image(self, image: np.ndarray, angle: float) -> np.ndarray:
        height, width = image.shape[:2]
        matrix = cv2.getRotationMatrix2D((width / 2.0, height / 2.0), angle, 1.0)
        return cv2.warpAffine(image, matrix, (width, height), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))

    def align_with_orb(self, reference_image: np.ndarray, student_image: np.ndarray) -> tuple[np.ndarray, float, float, float] | None:
        reference_gray = cv2.cvtColor(reference_image, cv2.COLOR_BGR2GRAY)
        student_gray = cv2.cvtColor(student_image, cv2.COLOR_BGR2GRAY)
        orb = cv2.ORB_create(2500)
        ref_keypoints, ref_descriptors = orb.detectAndCompute(reference_gray, None)
        stu_keypoints, stu_descriptors = orb.detectAndCompute(student_gray, None)

        if ref_descriptors is None or stu_descriptors is None or len(ref_keypoints) < 12 or len(stu_keypoints) < 12:
            return None

        matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        matches = matcher.match(stu_descriptors, ref_descriptors)
        if len(matches) < 12:
            return None

        matches = sorted(matches, key=lambda item: item.distance)[:120]
        src_pts = np.float32([stu_keypoints[match.queryIdx].pt for match in matches]).reshape(-1, 1, 2)
        dst_pts = np.float32([ref_keypoints[match.trainIdx].pt for match in matches]).reshape(-1, 1, 2)

        homography, inliers = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 4.5)
        if homography is None or inliers is None:
            return None

        aligned_student = cv2.warpPerspective(student_image, homography, self.target_size, borderValue=(255, 255, 255))
        reference_mask = self.preprocess(reference_image)["clean"] > 0
        student_mask = self.preprocess(aligned_student)["clean"] > 0
        overlap = self.mask_overlap(reference_mask, student_mask)
        inlier_ratio = float(np.count_nonzero(inliers)) / float(len(inliers))
        score = np.clip((overlap * 65.0) + (inlier_ratio * 35.0), 0.0, 100.0)

        if overlap < 0.22 and inlier_ratio < 0.18:
            return None

        return aligned_student, float(score), float(inlier_ratio), float(overlap)

    def align_with_contour_transform(self, reference_image: np.ndarray, student_image: np.ndarray) -> tuple[np.ndarray, float, float, float]:
        reference_pre = self.preprocess(reference_image)
        student_pre = self.preprocess(student_image)
        reference_contour = self.largest_contour(reference_pre["clean"])
        student_contour = self.largest_contour(student_pre["clean"])

        if reference_contour is None or student_contour is None:
            return student_image, 0.0, 0.0, 0.0

        reference_descriptor = self.describe_contour(reference_contour)
        student_descriptor = self.describe_contour(student_contour)

        rotation_delta = reference_descriptor["orientation"] - student_descriptor["orientation"]
        rotated_student = self.rotate_image(student_image, rotation_delta)
        rotated_student_pre = self.preprocess(rotated_student)
        rotated_student_contour = self.largest_contour(rotated_student_pre["clean"])
        if rotated_student_contour is None:
            return student_image, 0.0, 0.0, 0.0

        rotated_student_descriptor = self.describe_contour(rotated_student_contour)

        scale_x = reference_descriptor["bbox"][2] / max(rotated_student_descriptor["bbox"][2], 1)
        scale_y = reference_descriptor["bbox"][3] / max(rotated_student_descriptor["bbox"][3], 1)
        scale = float(np.clip((scale_x + scale_y) / 2.0, 0.4, 2.5))
        scaled_student = self.scale_image_about_center(rotated_student, scale)

        scaled_student_pre = self.preprocess(scaled_student)
        scaled_student_contour = self.largest_contour(scaled_student_pre["clean"])
        if scaled_student_contour is None:
            return student_image, 0.0, 0.0, 0.0

        scaled_student_descriptor = self.describe_contour(scaled_student_contour)
        shift_x = reference_descriptor["centroid"][0] - scaled_student_descriptor["centroid"][0]
        shift_y = reference_descriptor["centroid"][1] - scaled_student_descriptor["centroid"][1]
        translated_student = self.translate_image(scaled_student, shift_x, shift_y)

        refined_student, ecc_score = self.refine_with_ecc(reference_pre["clean"], translated_student)
        aligned_mask = self.preprocess(refined_student)["clean"] > 0
        reference_mask_bool = reference_pre["clean"] > 0
        overlap = self.mask_overlap(reference_mask_bool, aligned_mask)

        final_student_bbox = self.primary_bbox((aligned_mask.astype(np.uint8)) * 255)
        bbox_iou = self.bbox_iou(reference_descriptor["bbox"], final_student_bbox) if final_student_bbox is not None else 0.0
        return refined_student, bbox_iou, overlap, ecc_score

    def largest_contour(self, binary_image: np.ndarray) -> np.ndarray | None:
        contours, _ = cv2.findContours(binary_image, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = [contour for contour in contours if cv2.contourArea(contour) >= 250]
        if not contours:
            return None
        return max(contours, key=cv2.contourArea)

    def describe_contour(self, contour: np.ndarray) -> dict:
        moments = cv2.moments(contour)
        if moments["m00"] == 0:
            centroid = (0.0, 0.0)
        else:
            centroid = (moments["m10"] / moments["m00"], moments["m01"] / moments["m00"])

        rect = cv2.minAreaRect(contour)
        (_, _), (width, height), angle = rect
        orientation = float(angle)
        if width < height:
            orientation += 90.0
        orientation = ((orientation + 90.0) % 180.0) - 90.0

        return {
            "centroid": centroid,
            "bbox": cv2.boundingRect(contour),
            "orientation": orientation,
        }

    def scale_image_about_center(self, image: np.ndarray, scale: float) -> np.ndarray:
        height, width = image.shape[:2]
        matrix = cv2.getRotationMatrix2D((width / 2.0, height / 2.0), 0, scale)
        return cv2.warpAffine(image, matrix, (width, height), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))

    def translate_image(self, image: np.ndarray, shift_x: float, shift_y: float) -> np.ndarray:
        height, width = image.shape[:2]
        matrix = np.float32([[1.0, 0.0, shift_x], [0.0, 1.0, shift_y]])
        return cv2.warpAffine(image, matrix, (width, height), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))

    def refine_with_ecc(self, reference_clean: np.ndarray, student_image: np.ndarray) -> tuple[np.ndarray, float]:
        reference_float = reference_clean.astype(np.float32) / 255.0
        student_clean = self.preprocess(student_image)["clean"]
        student_float = student_clean.astype(np.float32) / 255.0

        warp_matrix = np.eye(2, 3, dtype=np.float32)
        criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 50, 1e-5)

        try:
            ecc_score, warp_matrix = cv2.findTransformECC(
                reference_float,
                student_float,
                warp_matrix,
                cv2.MOTION_EUCLIDEAN,
                criteria,
                None,
                5,
            )
            height, width = student_image.shape[:2]
            refined = cv2.warpAffine(
                student_image,
                warp_matrix,
                (width, height),
                flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                borderValue=(255, 255, 255),
            )
            return refined, float(np.clip(ecc_score, 0.0, 1.0))
        except cv2.error:
            return student_image, 0.0

    def primary_bbox(self, binary_image: np.ndarray) -> tuple[int, int, int, int] | None:
        contours, _ = cv2.findContours(binary_image, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = [contour for contour in contours if cv2.contourArea(contour) >= 250]
        if not contours:
            return None
        x, y, width, height = cv2.boundingRect(np.vstack(contours))
        return x, y, width, height

    def crop_with_bbox(self, image: np.ndarray, bbox: tuple[int, int, int, int]) -> np.ndarray:
        x, y, width, height = bbox
        return image[y : y + height, x : x + width]

    def bbox_iou(self, reference_bbox: tuple[int, int, int, int], student_bbox: tuple[int, int, int, int]) -> float:
        rx, ry, rw, rh = reference_bbox
        sx, sy, sw, sh = student_bbox
        x1 = max(rx, sx)
        y1 = max(ry, sy)
        x2 = min(rx + rw, sx + sw)
        y2 = min(ry + rh, sy + sh)
        intersection = max(0, x2 - x1) * max(0, y2 - y1)
        union = (rw * rh) + (sw * sh) - intersection
        return float(intersection / union) if union else 0.0

    def mask_overlap(self, reference_mask: np.ndarray, student_mask: np.ndarray) -> float:
        intersection = np.logical_and(reference_mask, student_mask).sum()
        union = np.logical_or(reference_mask, student_mask).sum()
        return float(intersection / union) if union else 1.0

    def extract_lines(self, skeleton_image: np.ndarray) -> list[dict]:
        lines = cv2.HoughLinesP(
            skeleton_image,
            rho=1,
            theta=np.pi / 180,
            threshold=40,
            minLineLength=28,
            maxLineGap=10,
        )
        if lines is None:
            return []

        extracted: list[dict] = []
        for raw_line in lines[:, 0]:
            x1, y1, x2, y2 = map(int, raw_line.tolist())
            length = math.hypot(x2 - x1, y2 - y1)
            if length < 24:
                continue
            angle = (math.degrees(math.atan2(y2 - y1, x2 - x1)) + 180.0) % 180.0
            midpoint = ((x1 + x2) / 2.0, (y1 + y2) / 2.0)
            extracted.append(
                {
                    "points": (x1, y1, x2, y2),
                    "length": length,
                    "angle": angle,
                    "midpoint": midpoint,
                }
            )

        return self.merge_collinear_lines(extracted)

    def merge_collinear_lines(self, lines: list[dict]) -> list[dict]:
        groups: list[list[dict]] = []
        for line in sorted(lines, key=lambda item: item["length"], reverse=True):
            placed = False
            for group in groups:
                anchor = group[0]
                angle_gap = abs(line["angle"] - anchor["angle"])
                angle_gap = min(angle_gap, 180.0 - angle_gap)
                midpoint_gap = math.dist(line["midpoint"], anchor["midpoint"])
                if angle_gap <= 5.0 and midpoint_gap <= 30.0:
                    group.append(line)
                    placed = True
                    break
            if not placed:
                groups.append([line])

        merged: list[dict] = []
        for group in groups:
            pts = []
            for line in group:
                x1, y1, x2, y2 = line["points"]
                pts.append((x1, y1))
                pts.append((x2, y2))

            angle = group[0]["angle"]
            radians = math.radians(angle)
            direction = np.array([math.cos(radians), math.sin(radians)])
            projections = [float(np.dot(np.array(point), direction)) for point in pts]
            start = np.array(pts[int(np.argmin(projections))], dtype=float)
            end = np.array(pts[int(np.argmax(projections))], dtype=float)
            midpoint = ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
            merged.append(
                {
                    "points": (int(start[0]), int(start[1]), int(end[0]), int(end[1])),
                    "length": float(math.dist(start, end)),
                    "angle": angle,
                    "midpoint": midpoint,
                }
            )
        return merged

    def extract_contours(self, clean_image: np.ndarray) -> list[dict]:
        contours, _ = cv2.findContours(clean_image, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        extracted: list[dict] = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < 160:
                continue
            moments = cv2.moments(contour)
            if moments["m00"] == 0:
                continue
            centroid = (moments["m10"] / moments["m00"], moments["m01"] / moments["m00"])
            extracted.append(
                {
                    "contour": contour,
                    "area": area,
                    "centroid": centroid,
                    "bbox": cv2.boundingRect(contour),
                }
            )
        return extracted

    def compare_lines(self, reference_lines: list[dict], student_lines: list[dict]) -> dict:
        matched = self.match_lines(
            reference_lines,
            student_lines,
            angle_threshold=5.0,
            midpoint_threshold=15.0,
            length_ratio_threshold=0.8,
        )
        reference_count = len(reference_lines)
        student_count = len(student_lines)
        matched_count = len(matched["pairs"])
        missing_count = max(reference_count - matched_count, 0)
        extra_count = max(student_count - matched_count, 0)

        angle_deviations: list[float] = []
        midpoint_offsets: list[float] = []
        for ref_idx, stu_idx in matched["pairs"]:
            reference_line = reference_lines[ref_idx]
            student_line = student_lines[stu_idx]
            angle_gap = abs(reference_line["angle"] - student_line["angle"])
            angle_deviations.append(min(angle_gap, 180.0 - angle_gap))
            midpoint_offsets.append(math.dist(reference_line["midpoint"], student_line["midpoint"]))

        average_angle_deviation = float(np.mean(angle_deviations)) if angle_deviations else 90.0
        average_midpoint_offset = float(np.mean(midpoint_offsets)) if midpoint_offsets else float(max(self.target_size))
        accuracy_ratio = (2.0 * matched_count) / max(reference_count + student_count, 1)
        match_ratio = matched_count / max(reference_count, 1) if reference_count else 1.0
        score = np.clip(
            accuracy_ratio * 100.0
            - average_angle_deviation * 2.0
            - max(0.0, average_midpoint_offset - 5.0) * 1.1,
            0.0,
            100.0,
        )

        low_confidence = reference_count > 0 and match_ratio < 0.30
        confidence_warning = "Alignment failed – please upload clearer image" if low_confidence else ""

        return {
            "score": round(float(score), 2),
            "reference_count": reference_count,
            "student_count": student_count,
            "matched_count": matched_count,
            "match_ratio": round(float(match_ratio), 3),
            "missing_count": missing_count,
            "extra_count": extra_count,
            "average_angle_deviation": round(average_angle_deviation, 2),
            "average_midpoint_offset": round(average_midpoint_offset, 2),
            "pairs": matched["pairs"],
            "reference_matches": sorted(matched["reference_matches"]),
            "student_matches": sorted(matched["student_matches"]),
            "misaligned_pairs": matched["misaligned_pairs"],
            "low_confidence": low_confidence,
            "confidence_warning": confidence_warning,
        }

    def match_lines(
        self,
        reference_lines: list[dict],
        student_lines: list[dict],
        angle_threshold: float,
        midpoint_threshold: float,
        length_ratio_threshold: float,
    ) -> dict:
        pairs: list[tuple[int, int]] = []
        used_students: set[int] = set()
        reference_matches: set[int] = set()
        student_matches: set[int] = set()
        misaligned_pairs: list[tuple[int, int]] = []

        for ref_idx, reference_line in enumerate(reference_lines):
            best_choice: tuple[int, float] | None = None
            for stu_idx, student_line in enumerate(student_lines):
                if stu_idx in used_students:
                    continue
                angle_gap, midpoint_gap, length_ratio = self.line_match_metrics(reference_line, student_line)
                if not self.is_match(
                    reference_line,
                    student_line,
                    angle_threshold=angle_threshold,
                    midpoint_threshold=midpoint_threshold,
                    length_ratio_threshold=length_ratio_threshold,
                ):
                    continue
                cost = (angle_gap * 3.5) + midpoint_gap + (1.0 - length_ratio) * 35.0
                if best_choice is None or cost < best_choice[1]:
                    best_choice = (stu_idx, cost)

            if best_choice is not None:
                stu_idx = best_choice[0]
                used_students.add(stu_idx)
                reference_matches.add(ref_idx)
                student_matches.add(stu_idx)
                pairs.append((ref_idx, stu_idx))
                if self.is_misaligned(reference_lines[ref_idx], student_lines[stu_idx]):
                    misaligned_pairs.append((ref_idx, stu_idx))

        return {
            "pairs": pairs,
            "reference_matches": reference_matches,
            "student_matches": student_matches,
            "misaligned_pairs": misaligned_pairs,
        }

    def line_match_metrics(self, reference_line: dict, student_line: dict) -> tuple[float, float, float]:
        angle_gap = abs(reference_line["angle"] - student_line["angle"])
        angle_gap = min(angle_gap, 180.0 - angle_gap)
        midpoint_gap = math.dist(reference_line["midpoint"], student_line["midpoint"])
        max_length = max(reference_line["length"], student_line["length"], 1.0)
        length_ratio = min(reference_line["length"], student_line["length"]) / max_length
        return angle_gap, midpoint_gap, length_ratio

    def is_match(
        self,
        reference_line: dict,
        student_line: dict,
        angle_threshold: float,
        midpoint_threshold: float,
        length_ratio_threshold: float,
    ) -> bool:
        angle_gap, midpoint_gap, length_ratio = self.line_match_metrics(reference_line, student_line)
        return (
            angle_gap < angle_threshold
            and midpoint_gap < midpoint_threshold
            and length_ratio > length_ratio_threshold
        )

    def is_misaligned(self, reference_line: dict, student_line: dict) -> bool:
        angle_gap, midpoint_gap, length_ratio = self.line_match_metrics(reference_line, student_line)
        return (
            2.0 < angle_gap < 5.0
            or 8.0 < midpoint_gap < 15.0
            or 0.8 < length_ratio < 0.9
        )

    def compare_contours(self, reference_contours: list[dict], student_contours: list[dict]) -> dict:
        if not reference_contours and not student_contours:
            return {"score": 100.0, "matched_count": 0, "reference_count": 0, "student_count": 0, "average_similarity": 100.0}
        if not reference_contours:
            return {"score": 0.0, "matched_count": 0, "reference_count": 0, "student_count": len(student_contours), "average_similarity": 0.0}

        matched_count = 0
        similarities: list[float] = []
        used_students: set[int] = set()

        for reference in reference_contours:
            best_choice: tuple[int, float] | None = None
            for idx, student in enumerate(student_contours):
                if idx in used_students:
                    continue
                centroid_gap = math.dist(reference["centroid"], student["centroid"])
                if centroid_gap > 120:
                    continue
                shape_distance = cv2.matchShapes(reference["contour"], student["contour"], cv2.CONTOURS_MATCH_I1, 0.0)
                if best_choice is None or shape_distance < best_choice[1]:
                    best_choice = (idx, shape_distance)

            if best_choice is not None and best_choice[1] <= 0.35:
                used_students.add(best_choice[0])
                matched_count += 1
                similarity = np.clip(100.0 * (1.0 - (best_choice[1] / 0.35)), 0.0, 100.0)
                similarities.append(float(similarity))

        coverage = matched_count / max(len(reference_contours), 1)
        average_similarity = float(np.mean(similarities)) if similarities else 0.0
        score = np.clip((coverage * 70.0) + (average_similarity * 0.30), 0.0, 100.0)

        return {
            "score": round(float(score), 2),
            "matched_count": matched_count,
            "reference_count": len(reference_contours),
            "student_count": len(student_contours),
            "coverage_ratio": round(float(coverage), 3),
            "average_similarity": round(average_similarity, 2),
        }

    def estimate_noise_penalty(
        self,
        reference_clean: np.ndarray,
        student_clean: np.ndarray,
        reference_skeleton: np.ndarray,
        student_skeleton: np.ndarray,
    ) -> dict:
        ref_small_components, ref_foreground = self.count_small_components(reference_clean)
        stu_small_components, stu_foreground = self.count_small_components(student_clean)

        excess_components = max(stu_small_components - ref_small_components, 0)
        foreground_ratio = stu_foreground / max(student_clean.size, 1)
        skeleton_ratio = float(np.count_nonzero(student_skeleton)) / max(student_skeleton.size, 1)
        reference_skeleton_ratio = float(np.count_nonzero(reference_skeleton)) / max(reference_skeleton.size, 1)

        penalty = np.clip(
            excess_components * 4.0
            + max(0.0, foreground_ratio - 0.18) * 260.0
            + max(0.0, skeleton_ratio - reference_skeleton_ratio) * 900.0,
            0.0,
            100.0,
        )

        return {
            "score": round(float(penalty), 2),
            "excess_small_components": excess_components,
            "student_foreground_ratio": round(float(foreground_ratio), 4),
            "student_skeleton_ratio": round(float(skeleton_ratio), 4),
        }

    def count_small_components(self, binary_image: np.ndarray) -> tuple[int, int]:
        component_count, labels, stats, _ = cv2.connectedComponentsWithStats(binary_image, connectivity=8)
        small_components = 0
        foreground_pixels = int(np.count_nonzero(binary_image))

        for label in range(1, component_count):
            area = stats[label, cv2.CC_STAT_AREA]
            if area < 40:
                small_components += 1

        return small_components, foreground_pixels

    def build_difference_overlay(
        self,
        reference_image: np.ndarray,
        reference_lines: list[dict],
        student_lines: list[dict],
        line_matching: dict,
    ) -> tuple[np.ndarray, dict]:
        canvas = self.build_faded_reference_background(reference_image)
        if line_matching["low_confidence"]:
            summary = {
                "missing_lines": 0,
                "extra_lines": 0,
                "misaligned_segments": 0,
                "drawn_overlays": 0,
                "suppressed_due_to_low_confidence": True,
                "summary": line_matching["confidence_warning"],
            }
            return canvas, summary

        matched_reference = set(line_matching["reference_matches"])
        matched_student = set(line_matching["student_matches"])
        misaligned_pairs = set(tuple(pair) for pair in line_matching["misaligned_pairs"])

        overlay_segments: list[tuple[int, float, tuple[int, int, int, int]]] = []
        missing_count = 0
        extra_count = 0
        misaligned_count = 0
        max_overlays = 24

        for ref_idx, stu_idx in line_matching["pairs"]:
            if (ref_idx, stu_idx) not in misaligned_pairs:
                continue
            reference_line = reference_lines[ref_idx]
            student_line = student_lines[stu_idx]

            misaligned_segments = self.extract_misaligned_segments(reference_line, student_line)
            for segment in misaligned_segments:
                overlay_segments.append((3, self.segment_length(segment), segment))
                misaligned_count += 1

        for idx, reference_line in enumerate(reference_lines):
            if idx in matched_reference:
                continue
            x1, y1, x2, y2 = reference_line["points"]
            if reference_line["length"] < 20:
                continue
            overlay_segments.append((2, reference_line["length"], (x1, y1, x2, y2)))
            missing_count += 1

        for idx, student_line in enumerate(student_lines):
            if idx in matched_student:
                continue
            x1, y1, x2, y2 = student_line["points"]
            if student_line["length"] < 20:
                continue
            overlay_segments.append((2, student_line["length"], (x1, y1, x2, y2)))
            extra_count += 1

        overlay_segments = self.deduplicate_overlay_segments(overlay_segments)
        overlay_segments = sorted(overlay_segments, key=lambda item: item[1], reverse=True)[:max_overlays]

        for thickness, _, segment in overlay_segments:
            x1, y1, x2, y2 = segment
            cv2.line(canvas, (x1, y1), (x2, y2), (0, 0, 255), thickness, lineType=cv2.LINE_AA)

        summary = {
            "missing_lines": missing_count,
            "extra_lines": extra_count,
            "misaligned_segments": misaligned_count,
            "drawn_overlays": len(overlay_segments),
            "suppressed_due_to_low_confidence": False,
            "summary": f"{missing_count} missing, {extra_count} extra, {misaligned_count} misaligned issues highlighted.",
        }
        return canvas, summary

    def build_faded_reference_background(self, reference_image: np.ndarray) -> np.ndarray:
        white = np.full_like(reference_image, 255)
        return cv2.addWeighted(reference_image, 0.65, white, 0.35, 0)

    def extract_misaligned_segments(self, reference_line: dict, student_line: dict) -> list[tuple[int, int, int, int]]:
        angle_gap = abs(reference_line["angle"] - student_line["angle"])
        angle_gap = min(angle_gap, 180.0 - angle_gap)
        midpoint_gap = math.dist(reference_line["midpoint"], student_line["midpoint"])
        length_gap = abs(reference_line["length"] - student_line["length"])

        if angle_gap <= 1.5 and midpoint_gap <= 5.0 and length_gap <= 12.0:
            return []

        if angle_gap > 3.0 or midpoint_gap > 10.0:
            return self.trim_segment(student_line["points"], trim_ratio=0.22)

        return self.non_overlapping_collinear_segments(reference_line["points"], student_line["points"])

    def trim_segment(self, points: tuple[int, int, int, int], trim_ratio: float) -> list[tuple[int, int, int, int]]:
        x1, y1, x2, y2 = points
        start = np.array([x1, y1], dtype=float)
        end = np.array([x2, y2], dtype=float)
        vector = end - start
        length = float(np.linalg.norm(vector))
        if length < 20:
            return []

        trim = min(length * trim_ratio, length * 0.45)
        unit = vector / length
        trimmed_start = start + unit * trim
        trimmed_end = end - unit * trim
        segment = (
            int(round(trimmed_start[0])),
            int(round(trimmed_start[1])),
            int(round(trimmed_end[0])),
            int(round(trimmed_end[1])),
        )
        if self.segment_length(segment) < 20:
            return []
        return [segment]

    def non_overlapping_collinear_segments(
        self,
        reference_points: tuple[int, int, int, int],
        student_points: tuple[int, int, int, int],
    ) -> list[tuple[int, int, int, int]]:
        ref_start = np.array(reference_points[:2], dtype=float)
        ref_end = np.array(reference_points[2:], dtype=float)
        stu_start = np.array(student_points[:2], dtype=float)
        stu_end = np.array(student_points[2:], dtype=float)

        direction = stu_end - stu_start
        length = float(np.linalg.norm(direction))
        if length < 20:
            return []

        unit = direction / length
        ref_proj = sorted([float(np.dot(ref_start, unit)), float(np.dot(ref_end, unit))])
        stu_proj = sorted([float(np.dot(stu_start, unit)), float(np.dot(stu_end, unit))])

        overlap_start = max(ref_proj[0], stu_proj[0])
        overlap_end = min(ref_proj[1], stu_proj[1])
        if overlap_end <= overlap_start:
            return [student_points] if self.segment_length(student_points) >= 20 else []

        segments: list[tuple[int, int, int, int]] = []
        if overlap_start - stu_proj[0] >= 20:
            segments.append(self.projected_segment(stu_start, unit, stu_proj[0], overlap_start))
        if stu_proj[1] - overlap_end >= 20:
            segments.append(self.projected_segment(stu_start, unit, overlap_end, stu_proj[1]))
        return [segment for segment in segments if self.segment_length(segment) >= 20]

    def projected_segment(
        self,
        origin: np.ndarray,
        unit: np.ndarray,
        start_projection: float,
        end_projection: float,
    ) -> tuple[int, int, int, int]:
        origin_projection = float(np.dot(origin, unit))
        start_point = origin + unit * (start_projection - origin_projection)
        end_point = origin + unit * (end_projection - origin_projection)
        return (
            int(round(start_point[0])),
            int(round(start_point[1])),
            int(round(end_point[0])),
            int(round(end_point[1])),
        )

    def segment_length(self, segment: tuple[int, int, int, int]) -> float:
        x1, y1, x2, y2 = segment
        return float(math.hypot(x2 - x1, y2 - y1))

    def deduplicate_overlay_segments(
        self,
        overlay_segments: list[tuple[int, float, tuple[int, int, int, int]]],
    ) -> list[tuple[int, float, tuple[int, int, int, int]]]:
        deduplicated: list[tuple[int, float, tuple[int, int, int, int]]] = []
        for thickness, length, segment in overlay_segments:
            x1, y1, x2, y2 = segment
            midpoint = ((x1 + x2) / 2.0, (y1 + y2) / 2.0)
            angle = (math.degrees(math.atan2(y2 - y1, x2 - x1)) + 180.0) % 180.0

            duplicate = False
            for _, existing_length, existing_segment in deduplicated:
                ex1, ey1, ex2, ey2 = existing_segment
                existing_midpoint = ((ex1 + ex2) / 2.0, (ey1 + ey2) / 2.0)
                existing_angle = (math.degrees(math.atan2(ey2 - ey1, ex2 - ex1)) + 180.0) % 180.0
                angle_gap = abs(angle - existing_angle)
                angle_gap = min(angle_gap, 180.0 - angle_gap)
                midpoint_gap = math.dist(midpoint, existing_midpoint)
                if angle_gap <= 4.0 and midpoint_gap <= 14.0 and abs(length - existing_length) <= 18.0:
                    duplicate = True
                    break

            if not duplicate:
                deduplicated.append((thickness, length, segment))
        return deduplicated

    def generate_feedback(
        self,
        structure_similarity: dict,
        line_matching: dict,
        alignment_quality: dict,
        noise_penalty: dict,
        final_score: float,
    ) -> list[str]:
        feedback = [
            f"{line_matching['missing_count']} lines missing and {line_matching['extra_count']} extra lines detected.",
            f"Average angle deviation: {line_matching['average_angle_deviation']:.1f} degrees.",
            f"Position offset: {line_matching['average_midpoint_offset']:.1f} pixels.",
            f"Alignment used {alignment_quality['method']} with quality score {alignment_quality['score']:.1f}.",
        ]

        if line_matching["low_confidence"]:
            feedback.append(line_matching["confidence_warning"])
            return feedback

        if structure_similarity["reference_count"] > 0:
            feedback.append(
                f"Contour structure similarity is {structure_similarity['score']:.1f} with {structure_similarity['matched_count']} matched structural regions."
            )

        if noise_penalty["score"] > 0:
            feedback.append(f"Noise penalty applied: {noise_penalty['score']:.1f} due to excess small disconnected components.")
        else:
            feedback.append("Noise levels are low, so no meaningful penalty was applied.")

        if final_score >= 85:
            feedback.append("Overall structure is strong and should be considered a high-confidence match.")
        elif final_score >= 65:
            feedback.append("The submission is structurally reasonable but still has notable drawing discrepancies.")
        else:
            feedback.append("The submission diverges materially from the reference and needs substantial correction.")

        return feedback
