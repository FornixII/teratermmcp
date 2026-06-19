"""Session management: launching Tera Term and relaying commands.

A :class:`TeraTermController` owns a set of :class:`Session` objects. Each
session corresponds to one running ``ttpmacro.exe`` process which keeps a
Tera Term window connected. Commands are delivered through a per-session
command file (written atomically by the server, consumed by the macro), and
output is read back from the session's terminal log file.
"""

from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .macros import (
    EXIT_SENTINEL,
    ConnectionSpec,
    build_connect_args,
    build_session_macro,
)


class SessionError(RuntimeError):
    """Raised for session lifecycle / command delivery problems."""


@dataclass
class Session:
    id: str
    connection_type: str
    workdir: Path
    macro_path: Path
    log_path: Path
    command_path: Path
    process: object | None = None  # subprocess.Popen | None (None in dry-run)
    created_at: float = field(default_factory=time.time)
    # Byte offset into the log that has already been returned to the caller.
    read_pos: int = 0

    def is_alive(self) -> bool:
        if self.process is None:
            return config.is_dry_run()
        return self.process.poll() is None

    def summary(self) -> dict:
        return {
            "session_id": self.id,
            "connection_type": self.connection_type,
            "alive": self.is_alive(),
            "created_at": self.created_at,
            "log_path": str(self.log_path),
        }


def _read_range(path: Path, start: int) -> tuple[str, int]:
    """Read ``path`` from byte ``start`` to EOF.

    Returns the decoded text and the new end offset. Decoding is lenient so a
    partially-flushed multibyte sequence never raises.
    """
    if not path.exists():
        return "", start
    with path.open("rb") as fh:
        fh.seek(start)
        data = fh.read()
    return data.decode("utf-8", errors="replace"), start + len(data)


def _file_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


class TeraTermController:
    """Owns all active Tera Term sessions for the MCP server."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    # -- lifecycle ---------------------------------------------------------

    def open_session(self, spec: ConnectionSpec) -> Session:
        connect_args = build_connect_args(spec)

        session_id = uuid.uuid4().hex[:12]
        base = config.workdir_base() / session_id
        base.mkdir(parents=True, exist_ok=True)

        log_path = base / "session.log"
        command_path = base / "command.in"
        macro_path = base / "session.ttl"

        macro = build_session_macro(
            connect_args=connect_args,
            log_path=str(log_path),
            command_path=str(command_path),
        )
        macro_path.write_text(macro, encoding="utf-8")
        # Ensure the log exists so the first read never has to special-case it.
        log_path.touch()

        process = None
        if not config.is_dry_run():
            runner = config.find_macro_runner()
            if runner is None:
                raise SessionError(
                    "Could not find ttpmacro.exe. Install Tera Term and/or set "
                    "the TERATERM_DIR or TERATERMMCP_MACRO environment variable. "
                    "Set TERATERMMCP_DRY_RUN=1 to generate macros without running."
                )
            import subprocess  # local import: not needed in dry-run/tests

            process = subprocess.Popen(
                [str(runner), str(macro_path)],
                cwd=str(base),
            )

        session = Session(
            id=session_id,
            connection_type=spec.connection_type,
            workdir=base,
            macro_path=macro_path,
            log_path=log_path,
            command_path=command_path,
            process=process,
        )
        self._sessions[session_id] = session
        return session

    def get(self, session_id: str) -> Session:
        session = self._sessions.get(session_id)
        if session is None:
            raise SessionError(f"Unknown session id: {session_id!r}")
        return session

    def list_sessions(self) -> list[dict]:
        return [s.summary() for s in self._sessions.values()]

    def close_session(self, session_id: str, grace: float = 3.0) -> dict:
        session = self.get(session_id)
        # Ask the macro to shut down cleanly via the exit sentinel.
        try:
            self._deliver(session, EXIT_SENTINEL, deliver_timeout=grace)
        except SessionError:
            pass

        if session.process is not None:
            try:
                session.process.wait(timeout=grace)
            except Exception:
                try:
                    session.process.terminate()
                except Exception:
                    pass

        self._sessions.pop(session_id, None)
        return {"session_id": session_id, "closed": True}

    # -- command / output --------------------------------------------------

    def _deliver(
        self, session: Session, command: str, deliver_timeout: float
    ) -> None:
        """Write a single command line to the session command file atomically
        and wait for the macro to consume (delete) it."""
        if not session.is_alive():
            raise SessionError(f"Session {session.id} is not running")

        # Wait for any previous command to be consumed first.
        deadline = time.time() + deliver_timeout
        while session.command_path.exists():
            if time.time() > deadline:
                raise SessionError("Previous command was not consumed in time")
            time.sleep(0.05)

        tmp = session.command_path.with_suffix(".tmp")
        # The macro reads a single line; strip embedded newlines defensively.
        line = command.replace("\r", "").replace("\n", " ")
        tmp.write_text(line + "\n", encoding="utf-8")
        os.replace(tmp, session.command_path)

        if config.is_dry_run():
            # No macro is running to consume the file; remove it ourselves so
            # subsequent commands are not blocked.
            session.command_path.unlink(missing_ok=True)
            return

        while session.command_path.exists():
            if time.time() > deadline:
                raise SessionError("Command was not picked up by Tera Term in time")
            time.sleep(0.05)

    def send_command(
        self,
        session_id: str,
        command: str,
        timeout: float = 15.0,
        quiet_period: float = 0.7,
    ) -> str:
        """Send ``command`` and return the terminal output it produced.

        Output boundaries are detected by watching the log file grow and then
        go quiet for ``quiet_period`` seconds (no prompt string required).
        """
        session = self.get(session_id)
        start_pos = _file_size(session.log_path)

        self._deliver(session, command, deliver_timeout=min(timeout, 5.0))

        deadline = time.time() + timeout
        last_size = _file_size(session.log_path)
        last_change = time.time()
        saw_growth = False

        while time.time() < deadline:
            time.sleep(0.1)
            size = _file_size(session.log_path)
            if size != last_size:
                last_size = size
                last_change = time.time()
                saw_growth = True
            elif saw_growth and (time.time() - last_change) >= quiet_period:
                break

        text, end_pos = _read_range(session.log_path, start_pos)
        session.read_pos = end_pos
        return text

    def read_output(self, session_id: str, from_start: bool = False) -> str:
        """Return new log output since the last read (or the whole log)."""
        session = self.get(session_id)
        start = 0 if from_start else session.read_pos
        text, end_pos = _read_range(session.log_path, start)
        session.read_pos = end_pos
        return text
