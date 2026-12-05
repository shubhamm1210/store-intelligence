import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from media_clock import MediaClock


@pytest.mark.parametrize("fps", [None, 0, -1, float("nan"), float("inf")])
def test_invalid_fps_uses_valid_pts_or_fails(fps):
    clock = MediaClock(fps)
    assert clock.timestamp(0, 0) == 0
    assert clock.timestamp(4, 175) == 0.175
    with pytest.raises(ValueError, match="no usable media timestamp or FPS"):
        clock.timestamp(5, 175)


def test_fallback_uses_original_frame_index_and_rejects_nonmonotonic_timestamps():
    clock = MediaClock(20)
    assert clock.timestamp(0, float("nan")) == 0
    assert clock.timestamp(10, 0) == 0.5
    assert clock.timestamp(15, 400) == 0.75
    assert clock.timestamp(20, 2000) == 2.0
    assert clock.timestamp(30, 1900) == 2.5  # Continue from PTS when absolute CFR would regress.
    with pytest.raises(ValueError, match="indices must increase"):
        clock.timestamp(30, 2600)
