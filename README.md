# teratermmcp

A [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server that
lets an AI agent (or any MCP client) drive [Tera Term](https://github.com/TeraTermProject/teraterm)
sessions — opening **SSH**, **serial / COM**, and **telnet** connections,
sending commands, and reading back terminal output.

It works by generating a small Tera Term Language (TTL) macro per session and
running it with `ttpmacro.exe`. The macro opens the connection, logs the
terminal to a file, and relays commands the server drops into a per-session
command file. The server reads output back from the log file.

```
MCP client  ──►  teratermmcp  ──►  ttpmacro.exe ──► Tera Term ──► host
   (tools)        (this repo)        (TTL macro)      (window)     (SSH/serial/telnet)
                      ▲                                  │
                      └────────── log file ◄─────────────┘
```

## Requirements

- **Windows** with [Tera Term](https://github.com/TeraTermProject/teraterm)
  installed (ships `ttpmacro.exe` and `ttermpro.exe`).
- **Python 3.10+**.

> The server is platform-portable Python; the *running of sessions* requires
> Windows + Tera Term. On other platforms you can still generate macros and run
> the test suite in dry-run mode (see below).

## Install

```bash
pip install -e .
```

## Configure

The server finds `ttpmacro.exe` automatically in the usual install locations.
Override with environment variables if needed:

| Variable               | Purpose                                                        |
| ---------------------- | -------------------------------------------------------------- |
| `TERATERM_DIR`         | Directory containing `ttpmacro.exe` / `ttermpro.exe`.          |
| `TERATERMMCP_MACRO`    | Full path to `ttpmacro.exe` (wins over `TERATERM_DIR`).        |
| `TERATERMMCP_WORKDIR`  | Where per-session files (macros, logs, command queue) are kept. |
| `TERATERMMCP_DRY_RUN`  | `1` to generate files without launching Tera Term.             |

## Use with an MCP client

Register the server (stdio transport). Example Claude Desktop config:

```json
{
  "mcpServers": {
    "teraterm": {
      "command": "teratermmcp",
      "env": { "TERATERM_DIR": "C:\\Program Files (x86)\\teraterm" }
    }
  }
}
```

Or run it directly:

```bash
python -m teratermmcp
```

## Tools

| Tool             | Description                                                          |
| ---------------- | ------------------------------------------------------------------- |
| `open_session`   | Open an `ssh` / `telnet` / `serial` connection; returns a session id. |
| `send_command`   | Send a command line; returns the output it produced.                |
| `read_output`    | Read new (or all) terminal output for a session.                    |
| `list_sessions`  | List active sessions.                                               |
| `close_session`  | Close a session and stop its Tera Term window.                      |

### `open_session` parameters

| Param             | Applies to     | Notes                                          |
| ----------------- | -------------- | ---------------------------------------------- |
| `connection_type` | all            | `"ssh"`, `"telnet"`, or `"serial"`.            |
| `host`, `port`    | ssh, telnet    | Port defaults: ssh `22`, telnet `23`.          |
| `username`        | ssh            | Login user.                                    |
| `password`        | ssh            | Password, or key passphrase with `key_file`.   |
| `key_file`        | ssh            | Private key path → public-key auth.            |
| `com_port`, `baud`| serial         | `com_port=3` → COM3; `baud` default `9600`.    |
| `extra_args`      | all            | Raw extra Tera Term command-line arguments.    |

### Example flow

```text
open_session(connection_type="ssh", host="10.0.0.1", username="admin", password="secret")
  -> { "session_id": "a1b2c3d4e5f6", "connection_type": "ssh", "alive": true, ... }

send_command(session_id="a1b2c3d4e5f6", command="show version")
  -> "...command output..."

close_session(session_id="a1b2c3d4e5f6")
```

## How output capture works

`send_command` does not require a known prompt string. It records the log
size, delivers the command, then watches the log grow and waits for it to go
quiet (`quiet_period`, default 0.7s) or until `timeout` (default 15s). The text
written during that window is returned. Increase `timeout` for slow commands.

## Development

```bash
pip install -e ".[dev]"
TERATERMMCP_DRY_RUN=1 pytest
```

The pure macro/argument generation (`macros.py`) and the controller's
file-handling logic (`teraterm.py`) are fully unit-tested without Tera Term.

## Security notes

- Passwords/passphrases are passed on Tera Term's command line and written into
  generated `.ttl` macro files under the working directory. Restrict access to
  that directory; prefer key-based auth where possible.
- Values containing a single quote or newline are rejected, since they would
  break out of the TTL string literal.

## License

MIT — see [LICENSE](LICENSE).
