"""Tests for JPEG encode helpers."""

import numpy as np
import pytest

from skellycam.core.types.jpeg_encode import (
    clamp_display_dimensions,
    encode_bgr_to_jpeg,
    resolve_display_dimensions,
)

try:
    import turbojpeg  # noqa: F401
    HAS_TURBOJPEG = True
except ImportError:
    HAS_TURBOJPEG = False


def test_encode_bgr_to_jpeg_opencv_fallback() -> None:
    image = np.zeros((32, 48, 3), dtype=np.uint8)
    image[:, :, 2] = 255
    jpeg_bytes = encode_bgr_to_jpeg(image, quality=80)
    assert jpeg_bytes[:2] == b"\xff\xd8"


@pytest.mark.skipif(not HAS_TURBOJPEG, reason="PyTurboJPEG not installed")
def test_encode_bgr_to_jpeg_turbojpeg_when_available() -> None:
    image = np.zeros((32, 48, 3), dtype=np.uint8)
    jpeg_bytes = encode_bgr_to_jpeg(image, quality=90)
    assert jpeg_bytes[:2] == b"\xff\xd8"


def test_resolve_display_dimensions_uses_per_camera_sizes() -> None:
    width, height = resolve_display_dimensions(
        camera_id="cam0",
        source_width=1920,
        source_height=1080,
        display_image_sizes={"cam0": {"width": 480.0, "height": 270.0}},
    )
    assert (width, height) == (480, 270)


def test_resolve_display_dimensions_clamps_to_source() -> None:
    width, height = resolve_display_dimensions(
        camera_id="cam0",
        source_width=640,
        source_height=480,
        display_image_sizes={"cam0": {"width": 9999.0, "height": 9999.0}},
    )
    assert (width, height) == (640, 480)


def test_clamp_display_dimensions_minimum_one() -> None:
    assert clamp_display_dimensions(
        width=0,
        height=0,
        source_width=640,
        source_height=480,
    ) == (1, 1)
