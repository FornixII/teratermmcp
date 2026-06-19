"""Configuration and environment discovery for teratermmcp.

This module is responsible for locating the Tera Term macro runner
(``ttpmacro.exe``) and for deciding where the server keeps its per-session
working files (generated macros, terminal logs and the command queue).

All settings are overridable through environment variables so the server can
be configured without code changes:

``TERATERM_DIR``
    Directory that contains ``ttpmacro.exe`` / ``ttermpro.exe``.
``TERATERMMCP_MACRO``
    Full path to ``ttpmacro.exe`` (wins over ``TERATERM_DIR``).
``TERATERMMCP_WORKDIR``
    Base directory for per-session working files. Defaults to a
    ``teratermmcp`` folder inside the system temp directory.
``TERATERMMCP_DRY_RUN``
    When set to a truthy value the server generates macro / log files but
    never launches Tera Term. Useful for testing on non-Windows hosts.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

# Common install locations for recent Tera Term releases. Checked in order.
_DEFAULT_INSTALL_DIRS = (
    r"C:\Program Files (x86)\teraterm",
    r"C:\Program Files\teraterm",
    r"C:\Program Files (x86)\teraterm5",
    r"C:\Program Files\teraterm5",
    r"C:\teraterm",
)

MACRO_EXE = "ttpmacro.exe"
TERM_EXE = "ttermpro.exe"


def _truthy(value: str | None) -> bool:
    return bool(value) and value.strip().lower() not in {"0", "false", "no", ""}


def is_dry_run() -> bool:
    """Return True when the server should not actually launch Tera Term."""
    return _truthy(os.environ.get("TERATERMMCP_DRY_RUN"))


def find_macro_runner() -> Path | None:
    """Locate ``ttpmacro.exe``.

    Resolution order:
      1. ``TERATERMMCP_MACRO`` (explicit full path)
      2. ``TERATERM_DIR``/ttpmacro.exe
      3. ``ttpmacro.exe`` on ``PATH``
      4. Well-known install directories
    """
    explicit = os.environ.get("TERATERMMCP_MACRO")
    if explicit:
        p = Path(explicit)
        return p if p.exists() else None

    term_dir = os.environ.get("TERATERM_DIR")
    if term_dir:
        candidate = Path(term_dir) / MACRO_EXE
        if candidate.exists():
            return candidate

    on_path = shutil.which(MACRO_EXE)
    if on_path:
        return Path(on_path)

    for d in _DEFAULT_INSTALL_DIRS:
        candidate = Path(d) / MACRO_EXE
        if candidate.exists():
            return candidate

    return None


def workdir_base() -> Path:
    """Base directory for per-session working files (created if missing)."""
    configured = os.environ.get("TERATERMMCP_WORKDIR")
    base = Path(configured) if configured else Path(tempfile.gettempdir()) / "teratermmcp"
    base.mkdir(parents=True, exist_ok=True)
    return base
