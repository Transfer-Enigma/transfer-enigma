import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "bump_version.py"
if not SCRIPT.exists():
    # The dockerized test image copies only apps/ and tests/, not scripts/.
    pytest.skip("scripts/bump_version.py is not present in this environment", allow_module_level=True)

_spec = importlib.util.spec_from_file_location("bump_version", SCRIPT)
assert _spec is not None and _spec.loader is not None
bump_version = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bump_version)


@pytest.fixture()
def project_root(tmp_path: Path) -> Path:
    (tmp_path / "Python").mkdir()
    (tmp_path / "Python/pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "1.2.3"\n\n[tool.example]\nversion = "9.9.9"\n',
        encoding="utf-8",
    )
    for rel in bump_version.FRONTEND_DIRS:
        manifest_dir = tmp_path / rel
        manifest_dir.mkdir(parents=True)
        (manifest_dir / "package.json").write_text(json.dumps({"name": "demo", "version": "1.2.3"}), encoding="utf-8")
    return tmp_path


class RecordingRunner:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        return subprocess.CompletedProcess(args, 0)


def test_bump_updates_pyproject_and_calls_uv_and_npm(project_root: Path) -> None:
    runner = RecordingRunner()
    bump_version.bump(project_root, "1.3.0", run=runner)

    pyproject = (project_root / "Python/pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "1.3.0"' in pyproject
    assert 'version = "9.9.9"' in pyproject
    assert runner.calls[0] == ["uv", "lock"]
    assert runner.calls[1:] == [
        ["npm", "version", "--no-git-tag-version", "1.3.0"],
        ["npm", "version", "--no-git-tag-version", "1.3.0"],
    ]


def test_bump_rejects_out_of_sync_versions(project_root: Path) -> None:
    manifest = project_root / bump_version.FRONTEND_DIRS[0] / "package.json"
    manifest.write_text(json.dumps({"name": "demo", "version": "1.2.4"}), encoding="utf-8")

    with pytest.raises(SystemExit, match="out of sync"):
        bump_version.bump(project_root, "1.3.0", run=RecordingRunner())


def test_bump_is_noop_when_already_at_version(project_root: Path) -> None:
    runner = RecordingRunner()
    bump_version.bump(project_root, "1.2.3", run=runner)
    assert runner.calls == []


@pytest.mark.parametrize("argv", [[], ["1.2"], ["1.2.3.4"], ["a.b.c"]])
def test_main_rejects_invalid_arguments(argv: list[str]) -> None:
    assert bump_version.main(argv) == 2
