"""The live package must hold run03, the word list and nothing from run01.

Builds the same package as the release (phase5/stage.py) in a temporary folder.
No network, no model and no credentials are needed.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem + "_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def package(tmp_path_factory) -> Path:
    folder = str(tmp_path_factory.mktemp("stage"))
    done = subprocess.run(
        [sys.executable, "-B", str(ROOT / "phase5/stage.py"), "backend"],
        capture_output=True, text=True, cwd=ROOT,
        env={**os.environ, "TMP": folder, "TEMP": folder, "TMPDIR": folder},
    )
    assert done.returncode == 0, done.stderr
    return Path(done.stdout.strip()) / "backend"


def test_nothing_in_the_package_names_the_old_model(package: Path) -> None:
    named = [str(p.relative_to(package)) for p in package.rglob("*")
             if p.is_file() and b"run01" in p.read_bytes()]
    assert named == []


def test_every_part_names_run03(package: Path) -> None:
    manifest = json.loads((package / "phase5/model-manifest.json").read_bytes())
    build = _load(package / "build_model.py")
    assert manifest["model"] == build.MODEL == "run03"
    assert manifest["artifacts"]["model.safetensors"].startswith("65033ca521db")
    assert set(build.SIZES) == set(manifest["artifacts"])
    for name in ("app/main.py", "phase5/verify_model_package.py", "phase5/benchmark_inference.py"):
        assert "run03" in (package / name).read_text(encoding="utf-8")


def test_the_word_list_is_packaged(package: Path) -> None:
    assert (package / "app/data/ordinary_words.txt").stat().st_size > 0


@pytest.mark.parametrize("setting, expected", [(None, True), ("false", False)])
def test_live_settings(package: Path, setting, expected) -> None:
    """Harmful-content rules on unless switched off; the optional model never on."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("HARMFUL_", "PROMPTSHIELD_"))}
    env.update(PROMPTSHIELD_SKIP_DOTENV="1", ENVIRONMENT="development",
               DATABASE_URL="sqlite:///:memory:", HARMFUL_MODEL_ENABLED="true")
    if setting:
        env["HARMFUL_CONTENT_ENABLED"] = setting
    code = ("import os, app.main; from app.core.config import get_settings; s = get_settings();"
            "print(s.harmful_content_enabled, s.harmful_model_enabled,"
            " os.path.basename(os.environ['PROMPTSHIELD_MODEL_PATH']))")
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=package, env=env,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == [str(expected), "False", "run03"]
