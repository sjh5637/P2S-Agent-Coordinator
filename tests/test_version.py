import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from p2s_coord import __version__


def test_package_version_is_1_0_0() -> None:
    assert __version__ == "1.0.1"


def test_package_version_uses_project_metadata() -> None:
    root = Path(__file__).parents[1]
    assert __version__ == tomllib.loads((root / 'pyproject.toml').read_text())['project']['version']


def test_copied_source_reads_its_own_version(tmp_path: Path) -> None:
    root = Path(__file__).parents[1]
    shutil.copytree(root / 'src', tmp_path / 'src', ignore=shutil.ignore_patterns('__pycache__'))
    (tmp_path / 'pyproject.toml').write_text('[project]\nversion = "1.0.1"\n')
    result = subprocess.run([sys.executable, '-B', '-m', 'p2s_coord', 'version'],
                            env={**os.environ, 'PYTHONPATH': str(tmp_path / 'src')},
                            capture_output=True, text=True, check=True, cwd=tmp_path)
    assert result.stdout.strip() == '1.0.1'
