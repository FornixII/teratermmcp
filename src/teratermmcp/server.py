"""MCP server exposing Tera Term as a set of tools.

Tools
-----
open_session   - open an SSH / serial / telnet connection
send_command   - send a command line and capture the resulting output
read_output    - read new (or all) terminal output for a session
list_sessions  - list active sessions
close_session  - close a session and stop its Tera Term window
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .macros import ConnectionSpec, MacroError
from .teraterm import SessionError, TeraTermController

mcp = FastMCP("teratermmcp")
controller = TeraTermController()


@mcp.tool()
def open_session(
    connection_type: str,
    host: str | None = None,
    port: int | None = None,
    username: str | None = None,
    password: str | None = None,
    key_file: str | None = None,
    com_port: int | None = None,
    baud: int = 9600,
    extra_args: list[str] | None = None,
) -> dict:
    """Open a Tera Term session.

    Args:
        connection_type: One of ``"ssh"``, ``"telnet"`` or ``"serial"``.
        host: Hostname / IP for ssh and telnet.
        port: TCP port (defaults: ssh=22, telnet=23).
        username: Login user for ssh.
        password: SSH password, or key passphrase when ``key_file`` is set.
        key_file: Path to a private key file for SSH public-key auth.
        com_port: COM port number for serial (e.g. ``3`` for COM3).
        baud: Serial baud rate (default 9600).
        extra_args: Extra raw Tera Term command-line arguments.

    Returns:
        A dict with the new ``session_id`` and connection metadata.
    """
    try:
        spec = ConnectionSpec(
            connection_type=connection_type,
            host=host,
            port=port,
            username=username,
            password=password,
            key_file=key_file,
            com_port=com_port,
            baud=baud,
            extra_args=tuple(extra_args or ()),
        )
        session = controller.open_session(spec)
    except (MacroError, SessionError) as exc:
        raise ValueError(str(exc)) from exc
    return session.summary()


@mcp.tool()
def send_command(
    session_id: str,
    command: str,
    timeout: float = 15.0,
    quiet_period: float = 0.7,
) -> str:
    """Send a command to a session and return the output it produces.

    Output is captured by watching the terminal log settle, so no specific
    prompt string is required. Increase ``timeout`` for long-running commands.
    """
    try:
        return controller.send_command(
            session_id, command, timeout=timeout, quiet_period=quiet_period
        )
    except SessionError as exc:
        raise ValueError(str(exc)) from exc


@mcp.tool()
def read_output(session_id: str, from_start: bool = False) -> str:
    """Return terminal output. New output since the last read by default, or
    the entire session log when ``from_start`` is true."""
    try:
        return controller.read_output(session_id, from_start=from_start)
    except SessionError as exc:
        raise ValueError(str(exc)) from exc


@mcp.tool()
def list_sessions() -> list[dict]:
    """List all active Tera Term sessions."""
    return controller.list_sessions()


@mcp.tool()
def close_session(session_id: str) -> dict:
    """Close a session and stop its Tera Term window."""
    try:
        return controller.close_session(session_id)
    except SessionError as exc:
        raise ValueError(str(exc)) from exc


def run() -> None:
    """Run the MCP server over stdio."""
    mcp.run()
