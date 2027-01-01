"""The public player and its annotations must refer to the same frames."""
import hashlib
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("clip", ["gallery", "crossing"])
def test_public_sample_matches_observations(clip):
    assets = ROOT / "frontend/public/samples"
    result = json.loads((ROOT / "deploy/observations" / f"{clip}.json").read_text())
    assert result["clip"] == clip
    assert (assets / f"{clip}.jpg").is_file()
    assert hashlib.sha256((assets / f"{clip}.mp4").read_bytes()).hexdigest() == result["sha256"]
    assert result["fps"] == 10
    assert len(result["frames"]) == 12 * result["fps"]
    width, height = result["size"]
    assert (width, height) == (960, 540)
    for frame in result["frames"]:
        assert len(frame["tracks"]) <= frame["detections"]
        for track, x, y, right, bottom in frame["tracks"]:
            assert track > 0
            assert 0 <= x < right <= width
            assert 0 <= y < bottom <= height
