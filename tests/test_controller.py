"""Controller tests exercised in dry-run mode (no Tera Term required)."""

import os

import pytest

from teratermmcp.macros import ConnectionSpec


@pytest.fixture()
def controller(tmp_path, monkeypatch):
    monkeypatch.setenv("TERATERMMCP_DRY_RUN", "1")
    monkeypatch.setenv("TERATERMMCP_WORKDIR", str(tmp_path))
    # Import after env is set so config picks up the overrides.
    from teratermmcp.teraterm import TeraTermController

    return TeraTermController()


def test_open_session_writes_macro_and_log(controller, tmp_path):
    spec = ConnectionSpec(connection_type="ssh", host="h", username="u", password="p")
    session = controller.open_session(spec)

    assert session.macro_path.exists()
    assert session.log_path.exists()
    assert "connect 'h:22 /ssh /2 /user=u /auth=password /passwd=p'" in (
        session.macro_path.read_text()
    )
    assert session.summary()["session_id"] == session.id


def test_send_command_dry_run_consumes_file(controller):
    spec = ConnectionSpec(connection_type="serial", com_port=1)
    session = controller.open_session(spec)
    out = controller.send_command(session.id, "show version", timeout=1.0)
    # No real terminal output in dry-run, but the command file is consumed.
    assert out == ""
    assert not session.command_path.exists()


def test_read_output_tracks_position(controller):
    spec = ConnectionSpec(connection_type="telnet", host="h")
    session = controller.open_session(spec)

    session.log_path.write_bytes(b"hello world\n")
    assert controller.read_output(session.id) == "hello world\n"
    # Second read returns only new data.
    assert controller.read_output(session.id) == ""

    with session.log_path.open("ab") as fh:
        fh.write(b"more\n")
    assert controller.read_output(session.id) == "more\n"
    # from_start returns everything.
    assert controller.read_output(session.id, from_start=True) == "hello world\nmore\n"


def test_list_and_close(controller):
    spec = ConnectionSpec(connection_type="ssh", host="h", username="u")
    session = controller.open_session(spec)
    assert any(s["session_id"] == session.id for s in controller.list_sessions())

    result = controller.close_session(session.id)
    assert result["closed"] is True
    assert controller.list_sessions() == []


def test_unknown_session_raises(controller):
    from teratermmcp.teraterm import SessionError

    with pytest.raises(SessionError):
        controller.get("nope")
