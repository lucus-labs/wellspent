"""Settings helpers shared by the app, modules and features."""

import os
import re
from pathlib import Path
from urllib.parse import urlsplit


def config_value(name: str, default: str | None = None) -> str | None:
    file_name = os.getenv(f"{name}_FILE")
    if file_name:
        try:
            return Path(file_name).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise RuntimeError(f"{name}_FILE could not be read: {file_name}") from exc

    value = os.getenv(name)
    return value if value is not None else default


def public_base_path(url: str) -> str:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("PUBLIC_BASE_URL must be an absolute HTTP(S) URL") from exc

    path = parsed.path.rstrip("/")
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or (port is not None and port == 0)
        or not re.fullmatch(r"[A-Za-z0-9._~/-]*", path)
        or any(part in {"", ".", ".."} for part in path.split("/")[1:])
    ):
        raise ValueError(
            "PUBLIC_BASE_URL must be an HTTP(S) origin with an optional plain path"
        )
    return path
