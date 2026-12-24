import re

_CONTAINER_DESIGNATION_RE = re.compile(r"^(\d+)([A-Za-z0-9]{1,6})$")
_CONTAINER_SUFFIX_RE = re.compile(r"^[A-Za-z0-9]{1,6}$")


def parse_container_designation(value: str) -> tuple[int, str]:
    if not isinstance(value, str):
        raise ValueError(f"Invalid container designation: {value!r}")
    match = _CONTAINER_DESIGNATION_RE.match(value.strip().upper())
    if not match:
        raise ValueError(f"Invalid container designation: {value!r}")
    size, suffix = match.groups()
    if suffix.isdigit():
        raise ValueError(f"Invalid container designation: {value!r}")
    return int(size), suffix


def normalize_container_suffix(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"Invalid container suffix: {value!r}")
    suffix = value.strip().upper()
    if not _CONTAINER_SUFFIX_RE.match(suffix):
        raise ValueError(f"Invalid container suffix: {value!r}")
    return suffix


def format_container_designation(value: str) -> str:
    size, suffix = parse_container_designation(value)
    return f"{size}{suffix}"
