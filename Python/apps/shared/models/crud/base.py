from typing import cast


def strip_str[T](value: T) -> T:
    return cast(T, value.strip()) if isinstance(value, str) else value


def strip_upper[T](value: T) -> T:
    return cast(T, value.strip().upper()) if isinstance(value, str) else value


def strip_str_or_none[T](value: T) -> T | None:
    if isinstance(value, str):
        stripped = value.strip()
        return cast(T, stripped) if stripped else None
    return value
