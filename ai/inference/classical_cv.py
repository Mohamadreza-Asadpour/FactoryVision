"""Classical computer-vision inspection detector (demonstration engine).

This backend makes the platform fully functional without a trained neural
model. It runs REAL deterministic computer-vision algorithms through the
C++ core (with a cv2 fallback) - morphology top/bottom-hat stroke analysis,
blob analysis, hole counting and calibrated geometric measurement.

HONESTY NOTE (enforced by design, not just documentation):
  * engine tag is "classical-cv-demo" and is_demo is True on every detection.
  * these are rule-based heuristics tuned for the synthetic demo parts.
  * they are NOT a trained neural network and must never be presented as one.
  * for production defect detection, register a trained YOLO model (.pt or
    .onnx) in the model registry - the pipeline switches automatically.
"""
from __future__ import annotations

import logging
from typing import Any

import cv2
import numpy as np

from .base import BaseDetector, ModelInfo
from .detections import Detection, DetectionConfig

logger = logging.getLogger(__name__)

def _core():
    """Resolve the C++ extension lazily.

    The import is retried because this package may be imported before the
    backend bootstrapped sys.path (module import order in scripts/tests).
    """
    global _fvcore
    if _fvcore is None:
        try:
            import factoryvision_core as core
            _fvcore = core
        except ImportError:
            return None
    return _fvcore


_fvcore = None

DEFAULT_PROFILE: dict[str, Any] = {
    "shape": "circular",          # circular | rectangular
    "px_per_mm": 8.0,             # camera calibration
    "expected_diameter_mm": 30.0,
    "expected_width_mm": 40.0,
    "expected_height_mm": 25.0,
    "diameter_tolerance_mm": 0.6,
    "width_tolerance_mm": 0.8,
    "height_tolerance_mm": 0.8,
    "expected_circularity": 0.88,
    "expected_holes": 0,
    "painted": False,
    "rotation_tolerance_deg": 15.0,
    "scratch_min_area": 12,
    "scratch_max_area": 4000,
    "blob_min_area": 25,
    "blob_max_area": 2500,
}


class ClassicalCVDemoDetector(BaseDetector):
    """Rule-based multi-check inspection engine for demonstration pipelines."""

    engine_tag = "classical-cv-demo"

    # ------------------------------------------------------------------ core
    @classmethod
    def availability(cls) -> dict[str, Any]:
        return {
            "available": True,
            "reason": "",
            "cpp_core": _core() is not None,
            "note": "demonstration detector - rule-based classical CV, not a "
                    "trained neural model",
        }

    @property
    def info(self) -> ModelInfo:
        return ModelInfo(
            name="classical-cv-demo",
            version="1.0.0",
            engine=self.engine_tag,
            format="builtin",
            is_demo=True,
            class_names=self.config.class_names,
            device="cpu",
        )

    # ------------------------------------------------------------ localization
    def localize_part(self, image_bgr: np.ndarray) -> tuple[tuple[int, int, int, int] | None, dict[str, Any]]:
        """Segment the product and compute its shape features.

        Returns (bbox_xywh, features) - bbox is None when no part is found.
        """
        gray = self._to_gray(image_bgr)
        mask = self._part_mask_from_gray(gray)
        if mask is None:
            return None, {}
        features: dict[str, Any] = {}
        _c = _core()
        if _c is not None:
            f = _c.GeometryEngine.analyze_part(mask)
            if f["area"] <= 0:
                return None, features
            features = dict(f)
            x, y, w, h = features["bbox"]
        else:  # cv2 fallback
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                           cv2.CHAIN_APPROX_SIMPLE)
            if not contours:
                return None, features
            contour = max(contours, key=cv2.contourArea)
            if cv2.contourArea(contour) <= 0:
                return None, features
            features = self._describe_fallback(contour)
            x, y, w, h = features["bbox"]
        return (int(x), int(y), int(w), int(h)), features

    # ----------------------------------------------------------------- detect
    def detect(self, image_bgr: np.ndarray,
               conf_threshold: float | None = None,
               iou_threshold: float | None = None) -> list[Detection]:
        self.ensure_loaded()
        conf_min = self.config.confidence_threshold if conf_threshold is None else conf_threshold
        profile = {**DEFAULT_PROFILE, **self.config.product_profile}

        bbox, features = self.localize_part(image_bgr)
        if bbox is None:
            return []
        x, y, w, h = bbox
        gray = self._to_gray(image_bgr)
        part_mask = self._part_mask_from_gray(gray)
        if part_mask is None:  # degenerate segmentation - fall back to bbox
            part_mask = np.zeros(gray.shape, np.uint8)
            part_mask[y:y + h, x:x + w] = 255

        # Surface analysis must ignore machined features (bolt holes): they are
        # part of the design, not defects. The same positions drive the
        # missing-component check.
        hole_positions = self._expected_hole_positions(profile, features)
        # Erode the part mask to keep machined rim/edge rings out of the
        # surface analysis (boundary transitions create persistent artifacts).
        eroded = self._erode(part_mask, 21)
        surface_mask = self._surface_mask(eroded, hole_positions,
                                          self._hole_radius(features, profile))

        detections: list[Detection] = []
        detections += self._check_dimensions(bbox, features, profile)
        detections += self._check_deformation(features, profile)
        detections += self._check_missing_components(gray, hole_positions,
                                                     features, profile)
        detections += self._check_assembly(features, profile)
        # Surface analysis is a complementary partition of stroke/blob shapes:
        #   fat elongated strokes -> scratches, thin strokes -> cracks,
        #   compact blobs -> contamination. Claimed regions are excluded
        #   from the later checks to prevent duplicate reporting.
        claimed: list[tuple[int, int, int, int]] = []
        scratch_dets = self._check_scratches(gray, surface_mask, profile, claimed)
        detections += scratch_dets
        crack_dets = self._check_cracks(gray, surface_mask, profile, claimed)
        detections += crack_dets
        detections += self._check_contamination(gray, surface_mask, profile, claimed)
        if profile.get("painted"):
            detections += self._check_coating(image_bgr, part_mask, profile)

        return [d for d in detections
                if d.confidence >= conf_min][: self.config.max_detections]

    # ----------------------------------------------------------------- checks
    def _check_dimensions(self, bbox, features, profile) -> list[Detection]:
        px_per_mm = float(profile["px_per_mm"])
        w_px, h_px = features["rect_width"], features["rect_height"]
        width_mm, height_mm = w_px / px_per_mm, h_px / px_per_mm
        if profile["shape"] == "circular":
            expected = float(profile["expected_diameter_mm"])
            tol = float(profile["diameter_tolerance_mm"])
            deviation = max(abs(width_mm - expected), abs(height_mm - expected))
        else:
            expected_w = float(profile["expected_width_mm"])
            expected_h = float(profile["expected_height_mm"])
            tol = float(profile["width_tolerance_mm"])
            # Orientation-invariant: the part may lie rotated on the belt, so
            # compare short side vs min(expected) and long side vs max(expected).
            short_mm, long_mm = sorted((width_mm, height_mm))
            e_short, e_long = sorted((expected_w, expected_h))
            deviation = max(abs(short_mm - e_short) / max(e_short, 1e-6),
                            abs(long_mm - e_long) / max(e_long, 1e-6))
            deviation = deviation * e_long
        if deviation <= tol:
            return []
        confidence = min(0.99, 0.55 + deviation / max(tol * 6, 1e-6) * 0.4)
        return [Detection(
            class_name="dimension_incorrect",
            confidence=confidence,
            bbox=bbox,
            severity=self.config.severity_for("dimension_incorrect"),
            engine=self.engine_tag, is_demo=True,
            metadata={"width_mm": round(width_mm, 2),
                      "height_mm": round(height_mm, 2),
                      "deviation_mm": round(deviation, 2),
                      "tolerance_mm": tol, "px_per_mm": px_per_mm},
        )]

    def _check_deformation(self, features, profile) -> list[Detection]:
        """Shape-deviation check.

        Circularity alone cannot separate a mildly squashed circle from
        rasterization noise, so circular parts are judged by the bbox aspect
        ratio (robust) and rectangular parts by circularity/extent deviation.
        """
        if profile["shape"] == "circular":
            aspect = float(features.get("aspect_ratio", 1.0))
            limit = float(profile.get("aspect_tolerance", 1.06))
            if aspect <= limit:
                return []
            confidence = min(0.98, 0.55 + (aspect - limit) * 1.6)
            metadata = {"aspect_ratio": round(aspect, 3),
                        "aspect_limit": limit}
        else:
            circularity = float(features.get("circularity", 1.0))
            # Rectangles are inherently less circular than circles; use a
            # shape-aware default so healthy rectangular parts do not trip.
            default_circ = 0.72 if profile["shape"] == "rectangular" else 0.88
            expected = float(profile.get("expected_circularity_rect", default_circ))
            if circularity >= expected:
                return []
            confidence = min(0.98, 0.55 + (expected - circularity) * 2.2)
            metadata = {"circularity": round(circularity, 3),
                        "expected_circularity": expected}
        return [Detection(
            class_name="deformation",
            confidence=confidence,
            bbox=self._features_bbox(features),
            severity=self.config.severity_for("deformation"),
            engine=self.engine_tag, is_demo=True,
            metadata=metadata,
        )]

    def _check_missing_components(self, gray, hole_positions, features,
                                  profile) -> list[Detection]:
        expected = int(profile.get("expected_holes", 0))
        if expected <= 0 or not hole_positions:
            return []
        hole_r = self._hole_radius(features, profile)
        # Adaptive presence threshold: machined holes are clearly darker than
        # the surrounding surface - works for steel (bright) and painted
        # (darker) parts alike.
        surface_vals = gray[features["bbox"][1]:features["bbox"][1] + features["bbox"][3],
                            features["bbox"][0]:features["bbox"][0] + features["bbox"][2]]
        surface_level = float(np.median(surface_vals)) if surface_vals.size else 128.0
        presence_limit = surface_level * 0.75
        missing = 0
        for (hx, hy) in hole_positions:
            disk = self._disk_mean(gray, hx, hy, max(3, int(hole_r * 0.55)))
            if disk is None or disk > presence_limit:
                missing += 1
        if missing == 0:
            return []
        px, py, pw, ph = self._features_bbox(features)
        missing_pts = [list(map(int, p)) for p in hole_positions]
        return [Detection(
            class_name="missing_component",
            confidence=0.9,
            bbox=(px, py, pw, ph),
            severity=self.config.severity_for("missing_component"),
            engine=self.engine_tag, is_demo=True,
            metadata={"holes_found": expected - missing,
                      "holes_expected": expected,
                      "hole_positions": missing_pts},
        )]

    def _check_assembly(self, features, profile) -> list[Detection]:
        tol = float(profile.get("rotation_tolerance_deg", 15.0))
        angle = abs(float(features.get("rotation_deg", 0.0)))
        angle = min(angle, 180 - angle)
        if profile["shape"] == "circular" or angle <= tol:
            return []
        confidence = min(0.95, 0.55 + (angle - tol) / 45.0 * 0.4)
        return [Detection(
            class_name="incorrect_assembly",
            confidence=confidence,
            bbox=tuple(features["bbox"]),  # type: ignore[arg-type]
            severity=self.config.severity_for("incorrect_assembly"),
            engine=self.engine_tag, is_demo=True,
            metadata={"rotation_deg": round(float(features.get("rotation_deg", 0.0)), 1),
                      "tolerance_deg": tol},
        )]

    def _check_scratches(self, gray, surface_mask, profile,
                         claimed=None) -> list[Detection]:
        min_area = float(profile["scratch_min_area"])
        max_area = float(profile["scratch_max_area"])
        detections: list[Detection] = []
        claimed = claimed if claimed is not None else []
        for hat, kind in ((self._top_hat(gray, 25), "bright"),
                          (self._bottom_hat(gray, 25), "dark")):
            masked = cv2.bitwise_and(hat, hat, mask=surface_mask)
            vals = masked[surface_mask > 0]
            if vals.size == 0:
                continue
            thresh = float(np.median(vals) + 3.0 * vals.std())
            thresh = max(thresh, 30.0)
            binary = self._threshold(masked, thresh)
            # Merge fragmented stroke pieces so one physical scratch is one
            # detection (standard morphological linking).
            binary = self._morph_close(binary, 7)
            strokes, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL,
                                          cv2.CHAIN_APPROX_SIMPLE)
            for s in strokes:
                area = cv2.contourArea(s)
                if area < min_area or area > max_area:
                    continue
                rw, rh, _angle = self._min_rect_dims(s)
                elongation = rh / max(rw, 1e-6)  # long / short side
                thickness = area / max(cv2.arcLength(s, True), 1e-6)
                # Scratches are elongated strokes with real width (thickness
                # ~ stroke width after merging); hairline strokes are cracks.
                if elongation < 3.0 or rh < 18 or thickness < 1.5:
                    continue
                bx, by, bw, bh = cv2.boundingRect(s)
                contrast = float(np.max(hat[by:by + bh, bx:bx + bw]))
                detections.append(Detection(
                    class_name="surface_scratch",
                    confidence=min(0.97, 0.55 + elongation / 20 + contrast / 600),
                    bbox=(bx, by, bw, bh),
                    severity=self.config.severity_for("surface_scratch"),
                    engine=self.engine_tag, is_demo=True,
                    metadata={"elongation": round(elongation, 2),
                              "area_px": round(area, 1), "polarity": kind},
                ))
                claimed.append((bx, by, bw, bh))
        return detections

    def _check_cracks(self, gray, surface_mask, profile,
                      claimed=None) -> list[Detection]:
        claimed = claimed if claimed is not None else []
        detections: list[Detection] = []
        hat = self._bottom_hat(gray, 11)
        masked = cv2.bitwise_and(hat, hat, mask=surface_mask)
        thresh = self._threshold(masked, 42)
        segments, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_SIMPLE)
        for seg in segments:
            # Thin 1px structures have near-zero contourArea - approximate the
            # area with the point count so cracks are not silently dropped.
            area = max(cv2.contourArea(seg), len(seg) * 1.5)
            perimeter = cv2.arcLength(seg, True)
            if area < 8 or perimeter <= 0:
                continue
            bx, by, bw, bh = cv2.boundingRect(seg)
            if self._overlaps_claimed((bx, by, bw, bh), claimed):
                continue  # already reported as a scratch
            thickness = area / perimeter  # thin structure -> small ratio
            rw, rh, _angle = self._min_rect_dims(seg)
            length = rh
            # Cracks are hairline strokes (area/perimeter ~ width); broader
            # strokes belong to the scratch class.
            if length < 22 or thickness > 1.2:
                continue
            claimed.append((bx, by, bw, bh))
            detections.append(Detection(
                class_name="crack",
                confidence=min(0.96, 0.6 + length / 120),
                bbox=(bx, by, bw, bh),
                severity=self.config.severity_for("crack"),
                engine=self.engine_tag, is_demo=True,
                metadata={"length_px": round(length, 1),
                          "thickness_px": round(thickness, 2)},
            ))
        return detections

    def _check_contamination(self, gray, surface_mask, profile,
                             claimed=None) -> list[Detection]:
        """Compact blobs that are neither elongated strokes nor design holes."""
        claimed = claimed if claimed is not None else []
        min_area = float(profile["blob_min_area"])
        max_area = float(profile["blob_max_area"])
        detections: list[Detection] = []
        for hat, kind in ((self._top_hat(gray, 25), "bright"),
                          (self._bottom_hat(gray, 25), "dark")):
            masked = cv2.bitwise_and(hat, hat, mask=surface_mask)
            vals = masked[surface_mask > 0]
            if vals.size == 0:
                continue
            thresh = max(float(np.median(vals) + 3.5 * vals.std()), 35.0)
            binary = self._morph_close(self._threshold(masked, thresh), 5)
            blobs, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL,
                                        cv2.CHAIN_APPROX_SIMPLE)
            for blob in blobs:
                area = cv2.contourArea(blob)
                if area < min_area or area > max_area:
                    continue
                hull_area = cv2.contourArea(cv2.convexHull(blob)) or 1.0
                solidity = area / hull_area
                rw, rh, _angle = self._min_rect_dims(blob)
                elongation = rh / max(rw, 1e-6)
                if elongation > 3.0 or solidity < 0.75:
                    continue  # elongated = scratch/crack territory
                bx, by, bw, bh = cv2.boundingRect(blob)
                if self._overlaps_claimed((bx, by, bw, bh), claimed):
                    continue
                claimed.append((bx, by, bw, bh))
                detections.append(Detection(
                    class_name="contamination",
                    confidence=min(0.95, 0.5 + area / (max_area * 2)),
                    bbox=(bx, by, bw, bh),
                    severity=self.config.severity_for("contamination"),
                    engine=self.engine_tag, is_demo=True,
                    metadata={"area_px": round(area, 1),
                              "solidity": round(solidity, 2),
                              "polarity": kind},
                ))
        return detections

    def _check_coating(self, image_bgr, part_mask, profile) -> list[Detection]:
        if image_bgr.ndim < 3 or image_bgr.shape[2] < 3:
            return []  # coating check needs color input (BGR)
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        h, s, v = cv2.split(hsv)
        s_part = s[part_mask > 0]
        v_part = v[part_mask > 0]
        if s_part.size == 0:
            return []
        sat_median = float(np.median(s_part))
        # Unpainted / damaged zones show near-zero saturation against a
        # saturated painted surface.
        unsaturated_fraction = float(np.mean(s_part < max(20, sat_median * 0.35)))
        dark_fraction = float(np.mean(v_part < 60))
        fault_fraction = max(unsaturated_fraction, dark_fraction)
        if fault_fraction < 0.06:  # noise margin against texture/paint variation
            return []
        ys, xs = np.where(part_mask > 0)
        bx, by = int(xs.min()), int(ys.min())
        bw, bh = int(xs.max() - xs.min()), int(ys.max() - ys.min())
        return [Detection(
            class_name="coating_defect",
            confidence=min(0.95, 0.5 + fault_fraction * 2.5),
            bbox=(bx, by, bw, bh),
            severity=self.config.severity_for("coating_defect"),
            engine=self.engine_tag, is_demo=True,
            metadata={"fault_fraction": round(fault_fraction, 3),
                      "saturation_median": round(sat_median, 1)},
        )]

    # ------------------------------------------------------- feature geometry
    @staticmethod
    def _features_bbox(features) -> tuple[int, int, int, int]:
        x, y, w, h = features["bbox"]
        return (int(x), int(y), int(w), int(h))

    @staticmethod
    def _hole_radius(features, profile) -> float:
        """Nominal machined-hole radius derived from the detected part size."""
        rw, rh = float(features["rect_width"]), float(features["rect_height"])
        if profile.get("shape", "circular") == "circular":
            return max(6.0, ((rw + rh) / 4.0) / 12.0 + 4.0)
        return max(6.0, (rw / 2.0) / 20.0 + 4.0)

    def _expected_hole_positions(self, profile, features) -> list[tuple[float, float]]:
        """Bolt-hole centers for the part design (mirrors the part renderer)."""
        n = int(profile.get("expected_holes", 0))
        if n <= 0:
            return []
        cx, cy = features["centroid"]
        rw, rh = float(features["rect_width"]), float(features["rect_height"])
        positions: list[tuple[float, float]] = []
        if profile.get("shape", "circular") == "circular":
            radius = (rw + rh) / 4.0
            orbit = 0.62 * radius
            for i in range(n):
                angle = 2 * np.pi * i / n
                positions.append((cx + orbit * np.cos(angle),
                                  cy + orbit * np.sin(angle)))
        else:
            margin_x, margin_y = 0.36 * rh, 0.34 * rw
            spots = [(-margin_x, -margin_y), (margin_x, -margin_y),
                     (-margin_x, margin_y), (margin_x, margin_y),
                     (0, -margin_y), (0, margin_y)]
            for dx, dy in spots[:n]:
                positions.append((cx + dx, cy + dy))
        return positions

    @staticmethod
    def _overlaps_claimed(bbox, claimed) -> bool:
        """True when bbox overlaps any already-claimed stroke region."""
        x, y, w, h = bbox
        for (cx, cy, cw, ch) in claimed:
            ox = max(0, min(x + w, cx + cw) - max(x, cx))
            oy = max(0, min(y + h, cy + ch) - max(y, cy))
            if ox * oy > 0.3 * min(w * h, cw * ch):
                return True
        return False

    @staticmethod
    def _surface_mask(part_mask, hole_positions, hole_r) -> np.ndarray:
        """Part surface without the machined-feature neighborhoods."""
        mask = part_mask.copy()
        for (hx, hy) in hole_positions:
            cv2.circle(mask, (int(hx), int(hy)), int(hole_r * 1.6), 0, -1)
        return mask

    @staticmethod
    def _disk_mean(gray, cx, cy, r) -> float | None:
        h, w = gray.shape[:2]
        x0, x1 = max(0, int(cx - r)), min(w, int(cx + r) + 1)
        y0, y1 = max(0, int(cy - r)), min(h, int(cy + r) + 1)
        if x0 >= x1 or y0 >= y1:
            return None
        roi = gray[y0:y1, x0:x1]
        yy, xx = np.ogrid[:roi.shape[0], :roi.shape[1]]
        disk = (xx - (cx - x0)) ** 2 + (yy - (cy - y0)) ** 2 <= r * r
        if not disk.any():
            return None
        return float(roi[disk].mean())

    # ------------------------------------------------------- cv2/C++ utilities
    def _part_mask_from_gray(self, gray: np.ndarray) -> np.ndarray | None:
        """Filled mask of the actual part shape (not its bounding box).

        Segmentation strategy: the conveyor backdrop level is estimated from
        the image border median (parts are centered in industrial cells) and
        a fixed threshold separates part from backdrop. This stays correct
        for painted parts where a bright coating patch would break plain
        Otsu. Otsu remains as a fallback candidate.
        """
        border = np.concatenate(
            [gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
        backdrop_level = float(np.median(border))
        threshold_value = max(25.0, backdrop_level + 25.0)
        mask = self._largest_filled(self._morph_close(
            self._threshold(gray, threshold_value), 7), gray.shape)
        if mask is None:  # fallback: Otsu segmentation
            mask = self._largest_filled(self._morph_close(self._otsu(gray), 7),
                                        gray.shape)
        return mask

    def _largest_filled(self, binary: np.ndarray,
                        shape: tuple[int, int]) -> np.ndarray | None:
        """Fill the largest contour of a binary image (None when degenerate)."""
        area_fraction = cv2.countNonZero(binary) / (shape[0] * shape[1])
        if area_fraction < 0.01 or area_fraction > 0.92:
            return None
        _c = _core()
        if _c is not None:
            contours = _c.ContourAnalyzer.find_contours(binary)
            if not contours:
                return None
            areas = []
            for c in contours:
                arr = np.array(c, dtype=np.int32).reshape(-1, 1, 2)
                areas.append(cv2.contourArea(arr))
            idx = int(np.argmax(areas))
            if areas[idx] <= 0:
                return None
            mask = np.zeros(shape, np.uint8)
            cv2.drawContours(
                mask, [np.array(contours[idx], np.int32).reshape(-1, 1, 2)],
                -1, 255, -1)
            return mask
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        contour = max(contours, key=cv2.contourArea)
        if cv2.contourArea(contour) <= 0:
            return None
        mask = np.zeros(shape, np.uint8)
        cv2.drawContours(mask, [contour], -1, 255, -1)
        return mask

    @staticmethod
    def _min_rect_dims(contour) -> tuple[float, float, float]:
        """Return (short_side, long_side, angle) handling both OpenCV binding styles.

        cv2.minAreaRect returns a RotatedRect object in some builds and a plain
        ((x, y), (w, h), angle) tuple in others (e.g. 4.13 headless wheels).
        """
        rect = cv2.minAreaRect(contour)
        try:
            size = rect.size
            return (min(size.width, size.height),
                    max(size.width, size.height), float(rect.angle))
        except AttributeError:
            _center, (w, h), angle = rect  # tuple binding: ((x, y), (w, h), angle)
            return (min(w, h), max(w, h), float(angle))

    def _to_gray(self, image_bgr: np.ndarray) -> np.ndarray:
        _c = _core()
        if _c is not None:
            return _c.ImageProcessor.to_grayscale(image_bgr)
        return cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    def _otsu(self, gray: np.ndarray) -> np.ndarray:
        _c = _core()
        if _c is not None:
            return _c.ImageProcessor.threshold_otsu(gray)
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        return binary

    def _erode(self, mask: np.ndarray, ksize: int) -> np.ndarray:
        _c = _core()
        if _c is not None:
            return _c.ImageProcessor.morphology(mask, 0, ksize, 1)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
        return cv2.erode(mask, kernel)

    def _morph_close(self, binary: np.ndarray, ksize: int) -> np.ndarray:
        _c = _core()
        if _c is not None:
            return _c.ImageProcessor.morphology(binary, 3, ksize, 1)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
        return cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

    def _top_hat(self, gray: np.ndarray, ksize: int) -> np.ndarray:
        _c = _core()
        if _c is not None:
            return _c.DefectPreprocessor.top_hat(gray, ksize)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
        return cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)

    def _bottom_hat(self, gray: np.ndarray, ksize: int) -> np.ndarray:
        _c = _core()
        if _c is not None:
            return _c.DefectPreprocessor.bottom_hat(gray, ksize)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
        return cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)

    def _median_blur(self, gray: np.ndarray, ksize: int) -> np.ndarray:
        return cv2.medianBlur(gray, ksize if ksize % 2 else ksize + 1)

    def _threshold(self, image: np.ndarray, value: float) -> np.ndarray:
        _c = _core()
        if _c is not None:
            return _c.ImageProcessor.threshold(image, value)
        _, out = cv2.threshold(image, value, 255, cv2.THRESH_BINARY)
        return out

    @staticmethod
    def _describe_fallback(contour) -> dict[str, Any]:
        area = cv2.contourArea(contour)
        perimeter = cv2.arcLength(contour, True)
        bx, by, bw, bh = cv2.boundingRect(contour)
        rw, rh, rect_angle = ClassicalCVDemoDetector._min_rect_dims(contour)
        hull_area = cv2.contourArea(cv2.convexHull(contour)) or 1.0
        return {
            "area": float(area),
            "perimeter": float(perimeter),
            "bbox": [bx, by, bw, bh],
            "aspect_ratio": rw / max(rh, 1e-6),
            "circularity": (4 * np.pi * area / (perimeter ** 2)) if perimeter > 0 else 0.0,
            "extent": area / (bw * bh) if bw * bh > 0 else 0.0,
            "solidity": area / hull_area,
            "rotation_deg": float(rect_angle),
            "rect_width": float(rw),
            "rect_height": float(rh),
            "polygon": [],
            "centroid": [bx + bw / 2, by + bh / 2],
        }

    @staticmethod
    def _mask_bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
        ys, xs = np.where(mask > 0)
        if xs.size == 0:
            return (0, 0, 0, 0)
        return (int(xs.min()), int(ys.min()),
                int(xs.max() - xs.min()), int(ys.max() - ys.min()))

    def load(self) -> None:  # no weights to load - builtin engine
        logger.info("Classical CV demo detector ready (cpp_core=%s)",
                    _core() is not None)
