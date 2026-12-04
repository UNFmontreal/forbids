"""End-to-end run on the spine-generic multi-subject dataset (opt-in).

Requires a local clone at `data-multi-subject/` (git-ignored); images may be git-annex placeholders.
Run with `pytest -m integration`.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "spec"))
from adapter import run_init, run_validate, schema_files  # noqa: E402

DATASET = Path(__file__).resolve().parents[2] / "data-multi-subject"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (DATASET / "dataset_description.json").exists(), reason="data-multi-subject not present"),
]


@pytest.fixture(scope="module")
def spine_generic(tmp_path_factory):
    """Copy of the dataset without git metadata, derivatives or an existing protocol schema."""
    copy = tmp_path_factory.mktemp("spine") / "ds"
    shutil.copytree(
        DATASET, copy, ignore=shutil.ignore_patterns(".git", "derivatives", ".forbids", "code"), symlinks=True
    )
    return copy


@pytest.mark.xfail(strict=True, reason="#11 init crash")
def test_init_then_validate_subject(spine_generic):
    assert run_init(spine_generic).success
    assert schema_files(spine_generic)
    subject = sorted(p.name[4:] for p in spine_generic.glob("sub-*") if p.is_dir())[0]
    result = run_validate(spine_generic, subject)
    assert result.load_error is None
    assert result.compliant, result.issues[:10]
