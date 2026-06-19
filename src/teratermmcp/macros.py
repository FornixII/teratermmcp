"""Generation of Tera Term command-line arguments and TTL macros.

The server controls Tera Term by generating a small Tera Term Language (TTL)
macro per session and running it with ``ttpmacro.exe``. The macro:

  1. opens the connection (SSH / serial / telnet) using the command-line
     arguments built here,
  2. starts terminal logging to a file,
  3. enters a polling loop that waits for a *command file* to appear, sends
     its contents to the terminal, then deletes it,
  4. exits cleanly when it receives the exit sentinel.

Everything in this module is pure (no I/O, no Tera Term required) so it can be
unit-tested on any platform.
"""

from __future__ import annotations

from dataclasses import dataclass

# Sentinel command that tells a running session macro to close down.
EXIT_SENTINEL = "__TTMCP_EXIT__"

VALID_CONNECTION_TYPES = ("ssh", "telnet", "serial")


class MacroError(ValueError):
    """Raised when inputs cannot be turned into a safe macro/argument string."""


def _reject_quote(value: str, field: str) -> str:
    """Tera Term wraps the connect string in single quotes; a single quote in
    the value would break out of it. Reject those rather than silently
    corrupting the command line."""
    if "'" in value:
        raise MacroError(f"{field} must not contain a single quote (')")
    if "\n" in value or "\r" in value:
        raise MacroError(f"{field} must not contain newlines")
    return value


@dataclass
class ConnectionSpec:
    """Normalised description of a connection request."""

    connection_type: str
    host: str | None = None
    port: int | None = None
    username: str | None = None
    password: str | None = None
    key_file: str | None = None
    com_port: int | None = None
    baud: int = 9600
    extra_args: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.connection_type not in VALID_CONNECTION_TYPES:
            raise MacroError(
                f"connection_type must be one of {VALID_CONNECTION_TYPES}, "
                f"got {self.connection_type!r}"
            )
        if self.connection_type in ("ssh", "telnet") and not self.host:
            raise MacroError(f"{self.connection_type} requires a host")
        if self.connection_type == "serial" and self.com_port is None:
            raise MacroError("serial requires a com_port")


def build_connect_args(spec: ConnectionSpec) -> str:
    """Build the Tera Term command-line / ``connect`` argument string."""
    parts: list[str] = []

    if spec.connection_type == "ssh":
        port = spec.port or 22
        parts.append(f"{_reject_quote(spec.host, 'host')}:{port}")
        parts += ["/ssh", "/2"]
        if spec.username:
            parts.append(f"/user={_reject_quote(spec.username, 'username')}")
        if spec.key_file:
            parts.append("/auth=publickey")
            parts.append(f"/keyfile={_reject_quote(spec.key_file, 'key_file')}")
            if spec.password:  # treated as key passphrase
                parts.append(f"/passwd={_reject_quote(spec.password, 'password')}")
        elif spec.password:
            parts.append("/auth=password")
            parts.append(f"/passwd={_reject_quote(spec.password, 'password')}")

    elif spec.connection_type == "telnet":
        port = spec.port or 23
        parts.append(f"{_reject_quote(spec.host, 'host')}:{port}")
        parts.append("/telnet")

    elif spec.connection_type == "serial":
        parts.append(f"/C={int(spec.com_port)}")
        parts.append(f"/BAUD={int(spec.baud)}")

    for extra in spec.extra_args:
        parts.append(_reject_quote(str(extra), "extra_args"))

    return " ".join(parts)


def _ttl_path(path: str) -> str:
    """Return a path safe to embed in a single-quoted TTL string literal."""
    if "'" in path:
        raise MacroError(f"path must not contain a single quote: {path!r}")
    return path


def build_session_macro(
    connect_args: str,
    log_path: str,
    command_path: str,
    poll_ms: int = 150,
    post_send_ms: int = 200,
) -> str:
    """Render the interactive session macro.

    Parameters
    ----------
    connect_args:
        Output of :func:`build_connect_args`.
    log_path:
        File the terminal session is logged to (read back by the server).
    command_path:
        File the server writes a single command line into. The macro consumes
        and deletes it after sending.
    poll_ms / post_send_ms:
        Loop polling interval and the settle pause after sending a command.
    """
    if "'" in connect_args:
        raise MacroError("connect_args must not contain a single quote")

    log = _ttl_path(log_path)
    cmd = _ttl_path(command_path)

    return f"""; ------------------------------------------------------------------
; teratermmcp session macro (auto-generated -- do not edit by hand)
; ------------------------------------------------------------------
; Opens a connection, logs the terminal, and relays commands written by the
; MCP server into a per-session command file.

connect '{connect_args}'

; Open the terminal log: <file> <binary=0> <append=1>
logopen '{log}' 0 1

:mainloop
  filesearch '{cmd}'
  if result = 0 then
    mpause {int(poll_ms)}
    goto mainloop
  endif

  ; Read one command line, then consume (delete) the command file.
  fileopen cmdfh '{cmd}' 0
  filereadln cmdfh cmdline
  fileclose cmdfh
  filedelete '{cmd}'

  ; Shut down on the exit sentinel.
  strcompare cmdline '{EXIT_SENTINEL}'
  if result = 0 goto finish

  sendln cmdline
  mpause {int(post_send_ms)}
  goto mainloop

:finish
  logclose
  disconnect 0
end
"""
