"""Isolated runtime paths; source PDFs and pinned models are read-only inputs."""
import os
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE_PROJECT = ROOT.parents[1]
SOURCE_PDF_ROOT = ROOT.parents[3]
MODEL_CACHE = ROOT.parents[2] / "granite_experiment" / "granite_rag_baseline" / "cache" / "huggingface" / "hub"


def configure() -> None:
    sys.dont_write_bytecode = True
    local_paths = {
        "TEMP": "tmp",
        "MPLCONFIGDIR": "cache/matplotlib",
        "NUMBA_CACHE_DIR": "cache/numba",
        "TMP": "tmp",
        "TMPDIR": "tmp",
        "HF_HOME": "cache/huggingface",
        "HF_HUB_CACHE": "cache/huggingface/hub",
        "TORCH_HOME": "cache/torch",
        "GRADIO_TEMP_DIR": "tmp/gradio",
        "XDG_CACHE_HOME": "cache/xdg",
    }
    for key, relative in local_paths.items():
        path = ROOT / relative
        path.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(path)
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        GRADIO_ANALYTICS_ENABLED="False",
        PYTHONDONTWRITEBYTECODE="1",
    )
    tempfile.tempdir = str(ROOT / "tmp")


def model_path(identifier: str) -> str:
    snapshot_root = MODEL_CACHE / ("models--" + identifier.replace("/", "--")) / "snapshots"
    if not snapshot_root.is_dir():
        raise FileNotFoundError(f"Pinned local model snapshot is missing: {identifier}")
    snapshots = sorted(path for path in snapshot_root.iterdir() if path.is_dir())
    if len(snapshots) != 1:
        raise RuntimeError(
            f"Expected exactly one pinned local snapshot for {identifier}; found {len(snapshots)}."
        )
    return str(snapshots[0])
