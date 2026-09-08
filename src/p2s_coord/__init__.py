"""Package version from source metadata, or installed distribution metadata."""

import tomllib
from importlib.metadata import version
from pathlib import Path

_project_file = Path(__file__).resolve().parents[2] / "pyproject.toml"
if _project_file.is_file():
    with _project_file.open("rb") as _project_stream:
        __version__ = tomllib.load(_project_stream)["project"]["version"]
else:
    __version__ = version("p2s-agent-coordinator")
