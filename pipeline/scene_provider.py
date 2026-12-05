"""Local provider contract. No provider is invoked by the detector."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Protocol

from scene import SceneConfiguration, dimensions, label


@dataclass(frozen=True)
class RepresentativeFrame:
    local_path: Path
    frame_index: int
    video_timestamp: float


@dataclass(frozen=True)
class SceneRequest:
    camera_id: str
    width: int
    height: int
    frames: tuple[RepresentativeFrame, ...]

    def __post_init__(self):
        label(self.camera_id, "camera identifier")
        dimensions(self.width, self.height)
        if not self.frames:
            raise ValueError("At least one local representative frame is required")
        for frame in self.frames:
            if (not isinstance(frame.local_path, Path) or not frame.local_path.is_file()
                    or type(frame.frame_index) is not int or frame.frame_index < 0
                    or type(frame.video_timestamp) not in (int, float)
                    or not isfinite(frame.video_timestamp) or frame.video_timestamp < 0):
                raise ValueError("Invalid representative frame")


class SceneProvider(Protocol):
    def propose(self, request: SceneRequest) -> Mapping:
        """Return a versioned scene proposal, or raise if generation fails."""


class SceneProviderFailure(RuntimeError):
    """The provider did not return a result."""


class InvalidSceneProposal(ValueError):
    """The provider returned data that cannot be used as a proposal."""


def propose_scene(provider: SceneProvider, request: SceneRequest) -> SceneConfiguration:
    try:
        response = provider.propose(request)
    except Exception:
        # Provider errors may contain private paths, request bodies, or credentials.
        raise SceneProviderFailure("Scene provider could not produce a proposal") from None
    try:
        scene = SceneConfiguration.from_mapping(response)
        if scene.review_status != "proposed":
            raise ValueError("Providers may return proposals only")
        scene.check_source(request.camera_id, request.width, request.height)
    except (TypeError, ValueError) as exc:
        raise InvalidSceneProposal(str(exc)) from None
    return scene
