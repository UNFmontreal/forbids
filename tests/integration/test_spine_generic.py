"""End-to-end runs on the spine-generic multi-subject dataset (opt-in).

Requires a local clone at `data-multi-subject/` (git-ignored); images may be git-annex placeholders.
Run with `pytest -m integration`.

The full dataset mixes sites whose acquisition parameters are not consistent, so `init` must
fail cleanly on it; a single homogeneous site (mniS) must go through init and validate end to end.
"""

from __future__ import annotations

import logging
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "spec"))
from adapter import run_init, run_validate, schema_files  # noqa: E402

DATASET = Path(__file__).resolve().parents[2] / "data-multi-subject"
HOMOGENEOUS_SITE = "mniS"
IGNORE = shutil.ignore_patterns(".git", "derivatives", ".forbids", "code")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (DATASET / "dataset_description.json").exists(), reason="data-multi-subject not present"),
]


def _copy(destination: Path, subject_glob: str = "sub-*") -> Path:
    """Copy top-level files and matching subjects (without git metadata, derivatives or protocol schema)."""
    destination.mkdir(parents=True)
    for item in DATASET.iterdir():
        if item.is_file():
            shutil.copy(item, destination)
    for subject in DATASET.glob(subject_glob):
        if subject.is_dir():
            shutil.copytree(subject, destination / subject.name, ignore=IGNORE, symlinks=True)
    return destination


def test_homogeneous_site_init_then_validate(tmp_path):
    root = _copy(tmp_path / "ds", f"sub-{HOMOGENEOUS_SITE}[0-9]*")
    assert run_init(root).success
    assert schema_files(root)
    subject = sorted(p.name[4:] for p in root.glob("sub-*"))[0]
    result = run_validate(root, subject)
    assert result.load_error is None
    assert result.compliant, result.issues[:10]


def test_inconsistent_multi_site_init_fails_cleanly(tmp_path):
    root = _copy(tmp_path / "ds")
    result = run_init(root)  # must not raise
    assert not result.success
    failed = [m for m in result.messages(logging.ERROR) if "failed to generate a schema" in m]
    assert failed
    assert all("sub-ref" in m for m in failed)  # each failure names the series
