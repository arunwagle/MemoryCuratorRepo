"""Path helpers."""

from __future__ import annotations

from pathlib import Path


def resolve_project_path(project_root: Path, value: str | Path) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return (project_root / path).resolve()


YUNET_FILE = "face_detection_yunet_2023mar.onnx"
BUNDLED_YUNET = Path(__file__).resolve().parents[1] / "vision" / "models" / YUNET_FILE


def face_model_path(root: Path, value: str | Path | None) -> Path:
    """Honor custom models and support the original checkout-relative default."""
    if value is None:
        return BUNDLED_YUNET
    path = resolve_project_path(root, value)
    if Path(value) == Path("models") / YUNET_FILE and not path.exists():
        return BUNDLED_YUNET
    return path
