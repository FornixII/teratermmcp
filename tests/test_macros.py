import pytest

from teratermmcp.macros import (
    EXIT_SENTINEL,
    ConnectionSpec,
    MacroError,
    build_connect_args,
    build_session_macro,
)


def test_ssh_password_args():
    spec = ConnectionSpec(
        connection_type="ssh",
        host="10.0.0.1",
        username="admin",
        password="secret",
    )
    args = build_connect_args(spec)
    assert "10.0.0.1:22" in args
    assert "/ssh" in args and "/2" in args
    assert "/user=admin" in args
    assert "/auth=password" in args
    assert "/passwd=secret" in args


def test_ssh_custom_port_and_key():
    spec = ConnectionSpec(
        connection_type="ssh",
        host="host",
        port=2222,
        username="u",
        key_file=r"C:\keys\id_rsa",
    )
    args = build_connect_args(spec)
    assert "host:2222" in args
    assert "/auth=publickey" in args
    assert r"/keyfile=C:\keys\id_rsa" in args


def test_telnet_defaults_to_port_23():
    spec = ConnectionSpec(connection_type="telnet", host="device")
    args = build_connect_args(spec)
    assert "device:23" in args
    assert "/telnet" in args


def test_serial_args():
    spec = ConnectionSpec(connection_type="serial", com_port=3, baud=115200)
    args = build_connect_args(spec)
    assert "/C=3" in args
    assert "/BAUD=115200" in args


def test_extra_args_appended():
    spec = ConnectionSpec(
        connection_type="serial", com_port=1, extra_args=("/W=switch",)
    )
    assert "/W=switch" in build_connect_args(spec)


def test_invalid_connection_type():
    with pytest.raises(MacroError):
        ConnectionSpec(connection_type="rlogin")


def test_ssh_requires_host():
    with pytest.raises(MacroError):
        ConnectionSpec(connection_type="ssh")


def test_serial_requires_com_port():
    with pytest.raises(MacroError):
        ConnectionSpec(connection_type="serial")


def test_single_quote_is_rejected():
    spec = ConnectionSpec(
        connection_type="ssh", host="h", username="a'b", password="x"
    )
    with pytest.raises(MacroError):
        build_connect_args(spec)


def test_session_macro_contains_key_commands():
    macro = build_session_macro(
        connect_args="host:22 /ssh /2 /user=u /auth=password /passwd=p",
        log_path=r"C:\tmp\s.log",
        command_path=r"C:\tmp\c.in",
    )
    assert "connect 'host:22 /ssh /2 /user=u /auth=password /passwd=p'" in macro
    assert "logopen 'C:\\tmp\\s.log' 0 1" in macro
    assert "filesearch 'C:\\tmp\\c.in'" in macro
    assert "sendln cmdline" in macro
    assert EXIT_SENTINEL in macro
    assert macro.strip().endswith("end")
