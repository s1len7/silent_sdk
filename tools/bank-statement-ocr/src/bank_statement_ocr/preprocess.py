"""preprocess.py - 방향·기울기 보정과 워터마크 분석·제거."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class TiltResult:
    """기울기 측정 결과. angle_deg는 이미지 좌표계에서 오른쪽으로 내려가는 기울기."""

    angle_deg: float
    method: str
    confidence: float
    hough_deg: float | None = None
    projection_deg: float | None = None
    agreed: bool = False


@dataclass
class PreprocessResult:
    """전처리 결과."""

    image: np.ndarray
    tilt_angle_deg: float
    residual_tilt_deg: float
    is_rotated_90: bool
    is_rotated_180: bool
    watermark_removed: bool
    dark_pixel_loss_ratio: float
    watermark_info: dict = field(default_factory=dict)
    structure_error: str | None = None


def load_image(path: str) -> np.ndarray:
    """이미지 파일을 BGR numpy 배열로 로드 (유니코드 경로 지원)."""
    path_text = str(path)
    img = cv2.imread(path_text, cv2.IMREAD_COLOR) if path_text.isascii() else None
    if img is None:
        try:
            encoded = np.fromfile(path_text, dtype=np.uint8)
        except OSError:
            raise OSError("Cannot read image file") from None
        img = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError("Cannot decode image file")
    return img


def detect_orientation(img: np.ndarray, tessdata_dir: str | Path | None = None) -> tuple[bool, bool]:
    """90도/180도 방향 오류를 감지.

    Returns:
        (is_rotated_90, is_rotated_180)
    """
    height, width = img.shape[:2]
    is_rotated_90 = width > height * 1.5
    if is_rotated_90:
        return True, False

    is_rotated_180 = False
    # Tesseract OSD가 있으면 우선 사용한다.
    if tessdata_dir and (Path(tessdata_dir) / "osd.traineddata").is_file():
        try:
            import pytesseract
            from .ocr.tesseract_adapter import find_tesseract

            pytesseract.pytesseract.tesseract_cmd = find_tesseract()
            scale = 1200.0 / max(width, height)
            small = cv2.resize(img, None, fx=min(scale, 1.0), fy=min(scale, 1.0))
            osd = pytesseract.image_to_osd(
                cv2.cvtColor(small, cv2.COLOR_BGR2GRAY),
                config=f'--psm 0 --tessdata-dir "{tessdata_dir}"',
                output_type=pytesseract.Output.DICT,
            )
            if int(osd.get("rotate", 0)) == 180 and float(osd.get("orientation_conf", 0)) >= 1.0:
                is_rotated_180 = True
                return False, True
        except Exception as exc:  # noqa: BLE001
            logger.warning("Tesseract OSD failed; using dark-pixel fallback: %s", exc)

    # OSD 실패 시 진한 픽셀 무게중심이 페이지 아래쪽에 있는지로 추정한다.
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    dark = gray < 150
    if dark.any():
        ys = np.nonzero(dark)[0]
        if float(ys.mean()) > height * 0.55:
            is_rotated_180 = True
    return False, is_rotated_180


def correct_orientation(
    img: np.ndarray, is_rotated_90: bool, is_rotated_180: bool
) -> np.ndarray:
    """방향 오류를 보정."""
    if is_rotated_90:
        img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
        logger.info("Corrected 90-degree rotation")
    if is_rotated_180:
        img = cv2.rotate(img, cv2.ROTATE_180)
        logger.info("Corrected 180-degree rotation")
    return img


def _rotate(img: np.ndarray, angle_ccw_deg: float) -> np.ndarray:
    """OpenCV 회전 행렬로 이미지를 회전 (양수는 반시계 방향)."""
    if abs(angle_ccw_deg) < 1e-6:
        return img
    height, width = img.shape[:2]
    center = (width / 2.0, height / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle_ccw_deg, 1.0)
    return cv2.warpAffine(
        img,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


def _normalize_angle(angle: float) -> float:
    if angle > 90:
        angle -= 180
    elif angle < -90:
        angle += 180
    return angle


def detect_tilt_hough(img: np.ndarray) -> float | None:
    """긴 가로선과 글자 줄 선분의 각도 중앙값 (도)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    height, width = gray.shape
    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 180,
        threshold=80,
        minLineLength=max(60, width // 40),
        maxLineGap=10,
    )
    if lines is None:
        return None
    segments: list[tuple[float, float]] = []
    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        angle = _normalize_angle(float(np.degrees(np.arctan2(y2 - y1, x2 - x1))))
        # 수평에서 5도 넘게 벗어난 선분은 워터마크·표 세로선 등으로 보고 버린다.
        if abs(angle) <= 5.5:
            length = float(np.hypot(x2 - x1, y2 - y1))
            segments.append((length, angle))
    if not segments:
        return None
    # 글자 조각보다 긴 표·글자 줄 선분의 각도가 더 믿을 만하다.
    max_len = max(length for length, _ in segments)
    long_angles = [angle for length, angle in segments if length >= max_len * 0.5]
    return float(np.median(long_angles))


def _projection_sharpness(dark: np.ndarray, angle_ccw: float) -> float:
    height, width = dark.shape
    center = (width / 2.0, height / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle_ccw, 1.0)
    rotated = cv2.warpAffine(dark, matrix, (width, height), flags=cv2.INTER_NEAREST)
    row_sums = rotated.sum(axis=1, dtype=np.float64)
    return float(np.sum(row_sums * row_sums))


def _best_projection_rotation(dark: np.ndarray) -> tuple[float, float]:
    """가로 잉크 투영이 가장 뾰족해지는 회전 각도(CCW)와 점수."""
    coarse = [a for a in np.arange(-6.0, 6.001, 0.25)]
    scores = [(a, _projection_sharpness(dark, float(a))) for a in coarse]
    best_angle, best_score = max(scores, key=lambda x: x[1])
    fine = np.arange(best_angle - 0.3, best_angle + 0.301, 0.05)
    fine_scores = [(float(a), _projection_sharpness(dark, float(a))) for a in fine]
    angle, score = max(fine_scores, key=lambda x: x[1])
    return float(angle), score


def detect_tilt_projection(img: np.ndarray) -> float:
    """가로 잉크 투영 봉우리로 측정한 기울기 (도)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    target_width = 900
    scale = target_width / width if width > target_width else 1.0
    if scale < 1.0:
        gray = cv2.resize(gray, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)
    dark = (gray < 160).astype(np.uint8)
    rotation_ccw, _ = _best_projection_rotation(dark)
    # CV 회전(+c)으로 수평이 됐다면 원래 기울기도 +c(아래로 내려가는 방향)이다.
    return rotation_ccw


def correct_tilt(img: np.ndarray, skew_deg: float) -> np.ndarray:
    """측정한 기울기(skew_deg)를 보정해 바로 세움."""
    # convert_tilt는 측정한 기울기(skew_deg)를 보정해 바로 세운다.
    if abs(skew_deg) < 0.05:
        return img
    return _rotate(img, skew_deg)


def detect_watermark(img: np.ndarray) -> dict:
    """워터마크 존재 여부와 특성을 분석.

    글자 가장자리 번짐(블러)은 기울기가 크고, 옅은 워터마크 획의 내부는 평평하므로
    기울기가 작은 옅은 픽셀 비율로 워터마크를 판별한다.
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    light_mask = (gray >= 185) & (gray <= 242)
    light_pixel_ratio = float(np.mean(light_mask))
    mean_color = cv2.mean(img)[:3]

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.hypot(gx, gy)
    flat_light_ratio = float(np.mean(light_mask & (grad < 10.0)))

    edges = cv2.Canny(gray, 30, 90, apertureSize=3)
    height, width = gray.shape
    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 180,
        threshold=40,
        minLineLength=max(80, width // 40),
        maxLineGap=10,
    )
    has_diagonal = False
    if lines is not None:
        for x1, y1, x2, y2 in lines.reshape(-1, 4):
            angle = abs(float(np.degrees(np.arctan2(y2 - y1, x2 - x1))))
            if 30 <= angle <= 60 or 120 <= angle <= 150:
                has_diagonal = True
                break

    return {
        "has_watermark": flat_light_ratio > 0.001 or has_diagonal,
        "light_pixel_ratio": light_pixel_ratio,
        "flat_light_ratio": flat_light_ratio,
        "dominant_color": tuple(int(c) for c in mean_color),
        "has_diagonal_pattern": has_diagonal,
    }


def remove_watermark(img: np.ndarray, watermark_info: dict) -> tuple[np.ndarray, float]:
    """옅은 회색 워터마크 픽셀을 지우고 진한 픽셀 손실 비율을 반환."""
    if not watermark_info.get("has_watermark"):
        return img, 0.0

    gray_before = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    dark_before = int(np.sum(gray_before < 160))
    result = img.copy()
    mask = (gray_before >= 185) & (gray_before <= 242)
    result[mask] = (255, 255, 255)

    gray_after = cv2.cvtColor(result, cv2.COLOR_BGR2GRAY)
    dark_after = int(np.sum(gray_after < 160))
    loss = float(dark_before - dark_after) / float(dark_before) if dark_before > 0 else 0.0
    logger.info("Watermark removed: dark_pixel_loss=%.4f", loss)
    return result, loss


def preprocess(
    img: np.ndarray,
    remove_watermark_flag: bool = True,
    tessdata_dir: str | Path | None = None,
    thresholds=None,
) -> PreprocessResult:
    """방향 보정 → 기울기 보정 → 워터마크 제거 순서로 전처리."""
    if thresholds is None:
        from .config import Thresholds

        thresholds = Thresholds()

    is_rotated_90, is_rotated_180 = detect_orientation(img, tessdata_dir)
    img = correct_orientation(img, is_rotated_90, is_rotated_180)

    hough = detect_tilt_hough(img)
    projection = detect_tilt_projection(img)
    agreed = (
        hough is not None
        and abs(hough - projection) <= thresholds.tilt_agree_deg
    )
    tilt_method = "hough+projection"
    if not agreed and abs(projection) <= thresholds.tilt_agree_deg:
        # 격자선이 없어 Hough 선분을 못 찾은 경우, 투영 결과가 거의 수평이면 그대로 둔다.
        agreed = True
        tilt_method = "projection"
    if not agreed:
        reason = (
            f"tilt methods disagree: hough={hough}, projection={projection:.3f}"
        )
        return PreprocessResult(
            image=img,
            tilt_angle_deg=0.0,
            residual_tilt_deg=0.0,
            is_rotated_90=is_rotated_90,
            is_rotated_180=is_rotated_180,
            watermark_removed=False,
            dark_pixel_loss_ratio=0.0,
            structure_error=reason,
        )

    measured = (hough + projection) / 2.0 if hough is not None else projection
    img = correct_tilt(img, measured)

    residual = detect_tilt_projection(img)
    retried = False
    if abs(residual) > thresholds.residual_tilt_max_deg:
        img = correct_tilt(img, residual)
        residual = detect_tilt_projection(img)
        retried = True
    if abs(residual) > thresholds.residual_tilt_max_deg:
        reason = f"residual tilt too large after correction: {residual:.3f}"
        return PreprocessResult(
            image=img,
            tilt_angle_deg=measured,
            residual_tilt_deg=residual,
            is_rotated_90=is_rotated_90,
            is_rotated_180=is_rotated_180,
            watermark_removed=False,
            dark_pixel_loss_ratio=0.0,
            structure_error=reason,
        )

    watermark_info = detect_watermark(img)
    dark_loss = 0.0
    removed = False
    if remove_watermark_flag and watermark_info["has_watermark"]:
        img, dark_loss = remove_watermark(img, watermark_info)
        removed = True

    logger.info(
        "Preprocess done: tilt=%.3f residual=%.3f retry=%s rotated90=%s rotated180=%s watermark_removed=%s",
        measured,
        residual,
        retried,
        is_rotated_90,
        is_rotated_180,
        removed,
    )
    return PreprocessResult(
        image=img,
        tilt_angle_deg=measured,
        residual_tilt_deg=residual,
        is_rotated_90=is_rotated_90,
        is_rotated_180=is_rotated_180,
        watermark_removed=removed,
        dark_pixel_loss_ratio=dark_loss,
        watermark_info=watermark_info,
    )
