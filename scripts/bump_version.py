#!/usr/bin/env python3
"""Bump the project version in every file that declares it.

Updates pyproject.toml (plus uv.lock via `uv lock`) and both frontend
package.json manifests (plus their lockfiles via `npm version`).
"""

import json
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIRS = ("Node/apps/user-frontend", "Node/apps/admin-frontend")
VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
Runner = Callable[..., "subprocess.CompletedProcess[str]"]


def read_versions(root: Path) -> dict[str, str]:
    pyproject = tomllib.loads((root / "Python/pyproject.toml").read_text(encoding="utf-8"))
    versions = {"pyproject": str(pyproject["project"]["version"])}
    for rel in FRONTEND_DIRS:
        manifest = json.loads((root / rel / "package.json").read_text(encoding="utf-8"))
        versions[rel] = str(manifest["version"])
    return versions


def replace_pyproject_version(path: Path, version: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    in_project = False
    for index, line in enumerate(lines):
        header = line.strip()
        if header.startswith("["):
            in_project = header == "[project]"
            continue
        if in_project and re.match(r"version\s*=", header):
            lines[index] = f'version = "{version}"\n'
            break
    else:
        raise SystemExit(f"no version line in the [project] section of {path}")
    path.write_text("".join(lines), encoding="utf-8")


def bump(root: Path, version: str, run: Runner = subprocess.run) -> None:
    versions = read_versions(root)
    if len(set(versions.values())) > 1:
        raise SystemExit(f"version files are out of sync: {versions}")
    current = versions["pyproject"]
    if current == version:
        sys.stdout.write(f"versions already at {version}, nothing to do\n")
        return
    sys.stdout.write(f"bumping version {current} -> {version}\n")
    replace_pyproject_version(root / "Python/pyproject.toml", version)
    run(["uv", "lock"], cwd=root / "Python", check=True, text=True)
    for rel in FRONTEND_DIRS:
        run(["npm", "version", "--no-git-tag-version", version], cwd=root / rel, check=True, text=True)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        sys.stderr.write("usage: bump_version.py <x.y.z>\n")
        return 2
    version = args[0].removeprefix("v")
    if not VERSION_RE.fullmatch(version):
        sys.stderr.write(f"invalid version '{args[0]}', expected x.y.z\n")
        return 2
    bump(ROOT, version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
