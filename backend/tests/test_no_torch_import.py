"""The API must start without importing torch. Only /api/health probes it, lazily."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_creating_the_app_does_not_import_torch():
    code = (
        "import sys; from app.main import create_app; create_app(); "
        "assert 'torch' not in sys.modules, 'torch imported'"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=BACKEND_DIR, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
