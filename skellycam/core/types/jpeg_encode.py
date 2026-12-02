"""JPEG encoding helpers for the frontend display path."""

from __future__ import annotations

import logging
import os

import cv2
import numpy as np

logger = logging.getLogger(__name__)

JPEG_QUALITY = int(os.environ.get("SKELLYCAM_JPEG_QUALITY", "80"))
DEFAULT_IMAGE_SCALE = float(os.environ.get("SKELLYCAM_JPEG_DEFAULT_SCALE", "0.5"))

_ENCODER_LOGGED = False
_TURBOJPEG: object | None | bool = None


def _get_turbojpeg():
    global _TURBOJPEG
    if _TURBOJPEG is None:
        try:
            from turbojpeg import TurboJPEG

            _TURBOJPEG = TurboJPEG()
        except (ImportError, OSError, RuntimeError):
            _TURBOJPEG = False
    return _TURBOJPEG if _TURBOJPEG is not False else None


def log_jpeg_encoder_once() -> None:
    global _ENCODER_LOGGED
    if _ENCODER_LOGGED:
        return
    _ENCODER_LOGGED = True
    if _get_turbojpeg() is not None:
        logger.info("JPEG encoder: turbojpeg")
    else:
        logger.info("JPEG encoder: opencv fallback")


def resize_for_display(
    image: np.ndarray,
    *,
    width: int,
    height: int,
) -> np.ndarray:
    if width <= 0 or height <= 0:
        raise ValueError(f"Invalid resize dimensions: {width}x{height}")
    src_h, src_w = image.shape[:2]
    if width == src_w and height == src_h:
        return image
    interpolation = cv2.INTER_AREA if width < src_w or height < src_h else cv2.INTER_LINEAR
    return cv2.resize(image, dsize=(width, height), interpolation=interpolation)


def clamp_display_dimensions(
    *,
    width: int,
    height: int,
    source_width: int,
    source_height: int,
) -> tuple[int, int]:
    clamped_w = max(1, min(int(width), int(source_width)))
    clamped_h = max(1, min(int(height), int(source_height)))
    return clamped_w, clamped_h


def resolve_display_dimensions(
    *,
    camera_id: str,
    source_width: int,
    source_height: int,
    display_image_sizes: dict[str, dict[str, float]] | None,
) -> tuple[int, int]:
    if display_image_sizes is not None and camera_id in display_image_sizes:
        size = display_image_sizes[camera_id]
        return clamp_display_dimensions(
            width=int(size["width"]),
            height=int(size["height"]),
            source_width=source_width,
            source_height=source_height,
        )
    return clamp_display_dimensions(
        width=max(1, int(source_width * DEFAULT_IMAGE_SCALE)),
        height=max(1, int(source_height * DEFAULT_IMAGE_SCALE)),
        source_width=source_width,
        source_height=source_height,
    )


def encode_bgr_to_jpeg(
    image: np.ndarray,
    *,
    quality: int | None = None,
) -> bytes:
    log_jpeg_encoder_once()
    jpeg_quality = JPEG_QUALITY if quality is None else int(quality)
    turbo = _get_turbojpeg()
    if turbo is not None:
        from turbojpeg import TJPF_BGR

        return bytes(turbo.encode(image, quality=jpeg_quality, pixel_format=TJPF_BGR))
    success, jpeg_data = cv2.imencode(
        ".jpg",
        image,
        [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality],
    )
    if not success:
        raise RuntimeError("cv2.imencode failed")
    return jpeg_data.tobytes()
