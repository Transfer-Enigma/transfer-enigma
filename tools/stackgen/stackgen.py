#!/usr/bin/env python3
"""Render docker-compose and nginx configuration from @VAR@ templates.

Templates live in tools/stackgen/templates. Both the template and its
reference file are rendered with the default token set and must be byte
identical, which is what `check` enforces. The single exception is the base
compose: its reference bakes the nginx template into the image and carries no
mount line, while the template carries one so a generated preset can point
nginx at its own output. That line is excluded from the byte diff and
asserted separately, see MOUNT_CHECKS.

Token defaults live in DEFAULT_TOKENS; --ssl-*, --cert-dir and the termux
port flags override them, while @PREFIX@ and @REPO_ROOT@ are derived from
the environment and this script's location.
"""

import argparse
import difflib
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple

STACKGEN_DIR = Path(__file__).resolve().parent
REPO_ROOT = STACKGEN_DIR.parent.parent
TEMPLATES_DIR = STACKGEN_DIR / "templates"
NGINX_OUT = REPO_ROOT / "generated" / "nginx"

# Tokens are @VAR@ because an nginx config is full of its own $uri variables
# and a compose file is full of docker ${VAR} - both must pass through verbatim.
TOKEN_RE = re.compile(r"@[A-Z][A-Z_0-9]*@")
MOUNT_RE = re.compile(
    r'^[ \t]*- "[^"]*:/etc/nginx/templates/default\.conf\.template:ro"[ \t]*(?:\r?\n|$)',
    re.MULTILINE,
)
MOUNT_SOURCE_RE = re.compile(
    r'^[ \t]*- "([^"]*):/etc/nginx/templates/default\.conf\.template:ro"[ \t]*$',
    re.MULTILINE,
)

DEFAULT_TOKENS: dict[str, str] = {
    "@SSL_CERT@": "/etc/ssl/server.crt",
    "@SSL_KEY@": "/etc/ssl/server.key",
    "@SSL_CA@": "/etc/ssl/ca.crt",
    "@CERT_DIR@": "./cert",
    "@NGINX_TEMPLATE@": "./config/nginx/conf/nginx.conf.template",
    "@NGINX_DEV_TEMPLATE@": "./config/nginx/conf/nginx-dev.conf.template",
    "@NGINX_BACKEND_TEMPLATE@": "./config/nginx/conf/nginx-dev-backend.conf.template",
    "@PREFIX@": os.environ.get("PREFIX", "/data/data/com.termux/files/usr"),
    "@REPO_ROOT@": str(REPO_ROOT),
    "@APP_PORT@": "8090",
    "@FRONTEND_PORT@": "5173",
    "@ADMIN_FRONT_PORT@": "3001",
}

# template -> reference file, both relative to the repository root
PAIRS: tuple[tuple[str, str], ...] = (
    ("docker-compose.yml", "docker-compose.yml"),
    ("docker-compose.hot-dev.yml", "docker-compose.hot-dev.yml"),
    ("docker-compose.hot-dev.backend.yml", "docker-compose.hot-dev.backend.yml"),
    ("nginx.conf.template", "config/nginx/conf/nginx.conf.template"),
    ("nginx-dev.conf.template", "config/nginx/conf/nginx-dev.conf.template"),
    ("nginx-dev-backend.conf.template", "config/nginx/conf/nginx-dev-backend.conf.template"),
    ("termux-nginx.conf", "termux/nginx/nginx.conf"),
    ("termux-nginx-dev.conf", "termux/nginx/nginx-dev.conf"),
)

# template -> (mounts in rendered file, mounts in reference, mounted file suffix)
MOUNT_CHECKS: dict[str, tuple[int, int, str]] = {
    "docker-compose.yml": (1, 0, "nginx.conf.template"),
    "docker-compose.hot-dev.yml": (1, 1, "nginx-dev.conf.template"),
    "docker-compose.hot-dev.backend.yml": (1, 1, "nginx-dev-backend.conf.template"),
}

# template -> the token that carries its nginx template mount path
NGINX_MOUNT_TOKENS: dict[str, str] = {
    "nginx.conf.template": "@NGINX_TEMPLATE@",
    "nginx-dev.conf.template": "@NGINX_DEV_TEMPLATE@",
    "nginx-dev-backend.conf.template": "@NGINX_BACKEND_TEMPLATE@",
}


class PresetFile(NamedTuple):
    template: str
    output: str
    compose: bool


# Compose output always goes to the repository root: compose resolves include,
# extends and bind mounts from the project directory, which is the directory of
# the compose file itself. Only nginx configs are relocatable, hence --out.
# Naming: the compose file is docker-compose.generated[.preset].yml with prod
# as the unsuffixed default - consumers (scripts/stack-up.sh, the Makefile)
# derive the name from the preset with that one rule, so outputs mirror the
# preset name, not the reference file name.
PRESETS: dict[str, tuple[PresetFile, ...]] = {
    "prod": (
        PresetFile("docker-compose.yml", "docker-compose.generated.yml", True),
        PresetFile("nginx.conf.template", "nginx.conf.template", False),
    ),
    "hot-dev": (
        PresetFile("docker-compose.hot-dev.yml", "docker-compose.generated.hot-dev.yml", True),
        PresetFile("nginx-dev.conf.template", "nginx-dev.conf.template", False),
    ),
    "hot-dev-backend": (
        PresetFile("docker-compose.hot-dev.backend.yml", "docker-compose.generated.hot-dev-backend.yml", True),
        PresetFile("nginx-dev-backend.conf.template", "nginx-dev-backend.conf.template", False),
    ),
    "termux-prod": (PresetFile("termux-nginx.conf", "nginx.conf", False),),
    "termux-dev": (PresetFile("termux-nginx-dev.conf", "nginx.conf", False),),
}


def render(text: str, tokens: dict[str, str]) -> str:
    for token, value in tokens.items():
        text = text.replace(token, value)
    return text


def strip_mounts(text: str) -> str:
    return MOUNT_RE.sub("", text)


def mount_sources(text: str) -> list[str]:
    return MOUNT_SOURCE_RE.findall(text)


def differs_from(rendered: str, expected: str, template: str) -> bool:
    check = MOUNT_CHECKS.get(template)
    if check is None or check[0] == check[1]:
        return rendered != expected
    return strip_mounts(rendered) != strip_mounts(expected)


def relative_to_root(path: Path) -> str | None:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return None


def mount_path(path: Path) -> str:
    relative = relative_to_root(path)
    return f"./{relative}" if relative is not None else path.resolve().as_posix()


def display_path(path: Path) -> str:
    return relative_to_root(path) or str(path)


def echo(message: str = "") -> None:
    sys.stdout.write(message + "\n")


def echo_err(message: str) -> None:
    sys.stderr.write(message + "\n")


def preset_tokens(preset: str, nginx_dir: Path) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for item in PRESETS[preset]:
        token = NGINX_MOUNT_TOKENS.get(item.template)
        if token is not None:
            tokens[token] = mount_path(nginx_dir / item.output)
    return tokens


def cmd_generate(args: argparse.Namespace) -> int:
    tokens = dict(DEFAULT_TOKENS)
    for name in ("ssl_cert", "ssl_key", "ssl_ca", "cert_dir", "app_port", "frontend_port", "admin_front_port"):
        value = getattr(args, name)
        if value:
            tokens[f"@{name.upper()}@"] = value
    tokens.update(preset_tokens(args.preset, args.out))

    outputs: list[tuple[Path, str]] = []
    for item in PRESETS[args.preset]:
        source = TEMPLATES_DIR / item.template
        if not source.is_file():
            echo_err(f"stackgen: template not found: {source}")
            return 2
        rendered = render(source.read_text(encoding="utf-8"), tokens)
        leftover = sorted(set(TOKEN_RE.findall(rendered)))
        if leftover:
            echo_err(f"stackgen: unresolved tokens in {item.template}: {', '.join(leftover)}")
            return 2
        outputs.append(((REPO_ROOT if item.compose else args.out) / item.output, rendered))

    for target, rendered in outputs:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered, encoding="utf-8", newline="")
        echo(f"wrote {display_path(target)}")
    return 0


def mount_problems(template: str, rendered: str, expected: str) -> list[str]:
    check = MOUNT_CHECKS.get(template)
    if check is None:
        return []
    want_rendered, want_reference, suffix = check
    rendered_sources = mount_sources(rendered)
    reference_sources = mount_sources(expected)
    problems: list[str] = []
    if len(rendered_sources) != want_rendered:
        problems.append(f"expected {want_rendered} nginx template mount(s), found {len(rendered_sources)}")
    if len(reference_sources) != want_reference:
        problems.append(f"reference: expected {want_reference} mount(s), found {len(reference_sources)}")
    for source in [*rendered_sources, *reference_sources]:
        if not source.endswith(suffix):
            problems.append(f"mounted file is not {suffix}: {source}")
    return problems


def echo_diff(template: str, rendered: str, expected: str) -> None:
    diff = difflib.unified_diff(
        expected.splitlines(keepends=True),
        rendered.splitlines(keepends=True),
        fromfile=f"reference/{template}",
        tofile=f"rendered/{template}",
    )
    for index, line in enumerate(diff):
        if index >= 40:
            echo("     ... (diff truncated)")
            break
        echo("     " + line.removesuffix("\n"))


def check_pair(template: str, reference: str) -> int:
    source = TEMPLATES_DIR / template
    target = REPO_ROOT / reference
    if not source.is_file():
        echo(f"FAIL {template}: template not found")
        return 1
    if not target.is_file():
        echo(f"FAIL {template}: reference not found: {reference}")
        return 1
    rendered = render(source.read_text(encoding="utf-8"), DEFAULT_TOKENS)
    expected = render(target.read_text(encoding="utf-8"), DEFAULT_TOKENS)
    problems = mount_problems(template, rendered, expected)
    for side, text in (("template", rendered), ("reference", expected)):
        leftover = sorted(set(TOKEN_RE.findall(text)))
        if leftover:
            problems.append(f"{side} has unknown tokens: {', '.join(leftover)}")
    differs = differs_from(rendered, expected, template)
    if differs:
        problems.append("content differs after rendering with default tokens")
    if not problems:
        echo(f"OK   {template}")
        return 0
    echo(f"FAIL {template}")
    for problem in problems:
        echo(f"     - {problem}")
    if differs:
        echo_diff(template, rendered, expected)
    return len(problems)


def check_coverage(known: set[str]) -> int:
    on_disk = {entry.name for entry in TEMPLATES_DIR.iterdir() if entry.is_file()}
    orphans = sorted(on_disk - known)
    for name in orphans:
        echo(f"FAIL {name}: template is not covered by check")
    return len(orphans)


def check_presets(known: set[str]) -> int:
    failures = 0
    for name, items in PRESETS.items():
        for item in items:
            source = TEMPLATES_DIR / item.template
            if not source.is_file():
                echo(f"FAIL preset {name}: template not found: {item.template}")
                failures += 1
            elif item.template not in known:
                echo(f"FAIL preset {name}: template is not covered by check: {item.template}")
                failures += 1
    return failures


def cmd_check() -> int:
    known = {template for template, _ in PAIRS}
    failures = sum(check_pair(template, reference) for template, reference in PAIRS)
    failures += check_coverage(known)
    failures += check_presets(known)
    if failures:
        echo("")
        echo(f"{failures} problem(s) found")
        return 1
    echo("")
    echo(f"all {len(PAIRS)} templates match the reference files")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stackgen", description=__doc__.splitlines()[0])
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate", help="render a preset into the repository")
    generate.add_argument("--preset", required=True, choices=sorted(PRESETS))
    generate.add_argument("--out", type=Path, default=NGINX_OUT, help="directory for rendered nginx configs")
    generate.add_argument("--ssl-cert", help="nginx ssl_certificate path")
    generate.add_argument("--ssl-key", help="nginx ssl_certificate_key path")
    generate.add_argument("--ssl-ca", help="nginx ssl_trusted_certificate path")
    generate.add_argument("--cert-dir", help="host directory mounted at /etc/ssl")
    generate.add_argument("--app-port", help="nginx listen port (termux presets)")
    generate.add_argument("--frontend-port", help="user frontend vite port (termux dev)")
    generate.add_argument("--admin-front-port", help="admin frontend vite port (termux dev)")

    subparsers.add_parser("check", help="compare rendered templates with the reference files")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "generate":
        return cmd_generate(args)
    return cmd_check()


if __name__ == "__main__":
    sys.exit(main())
