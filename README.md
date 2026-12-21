<p align="center"><img src="docs/assets/banner.png" alt="mcp-nrepl: Lets AI assistants evaluate Clojure code in running nREPL servers" width="880"></p>

<p align="center"><strong>Lets AI assistants evaluate Clojure code in running nREPL servers</strong></p>

<p align="center"><a href="LICENSE"><img src="https://img.shields.io/github/license/conao3/python-mcp-nrepl" alt="License"></a> <a href="https://github.com/conao3/python-mcp-nrepl/stargazers"><img src="https://img.shields.io/github/stars/conao3/python-mcp-nrepl?style=flat" alt="GitHub stars"></a></p>

<p align="center"><a href="#installation">Installation</a> | <a href="#usage">Usage</a> | <a href="#development">Development</a> | <a href="#license">License</a></p>

<h1>mcp-nrepl</h1>

An MCP (Model Context Protocol) server that connects to nREPL servers, enabling AI assistants like Claude to evaluate Clojure code interactively.

## Overview

This server provides a bridge between MCP-compatible clients and nREPL, the standard network REPL protocol used in Clojure development. It allows AI assistants to connect to running Clojure processes and evaluate code in real-time.

## Features

- Connect to an nREPL server over TCP using a hostname, IPv4, or IPv6 address
- Return all evaluation responses, including printed output and error details
- Optionally choose an existing namespace and a request timeout
- Seamless integration with Claude Desktop and other MCP clients

## Requirements

- Python 3.13 or higher
- A running nREPL server

## Installation

Run the server directly from PyPI with `uvx mcp-nrepl`.

For a persistent installation, choose one of these commands:

```sh
uv tool install mcp-nrepl
# Or use pip in a virtual environment
pip install mcp-nrepl
```

Find the launcher with `command -v mcp-nrepl` on Unix or `where.exe mcp-nrepl` on Windows.

## Configuration

### Claude Desktop

Add the following to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "nrepl": {
      "command": "mcp-nrepl"
    }
  }
}
```

## Usage

Once configured, the MCP server provides an `action_nrepl` tool that accepts:

- `host`: Hostname or IP address, without a scheme or port. IPv6 addresses can
  be bare (`::1`) or bracketed (`[::1]`).
- `port`: nREPL server port, from 1 to 65535.
- `code`: Clojure code to evaluate.
- `ns` (optional): Existing Clojure namespace in which to evaluate the code.
  When omitted, the nREPL server chooses the namespace as before.
- `timeout_seconds` (optional): Socket I/O deadline for the exchange, 30
  seconds by default. Set it to a number greater than zero and at most 3600.
  Operating-system hostname resolution can take longer than this deadline.

For example, the following arguments evaluate a form in an existing namespace
on a local development server:

```json
{"host":"127.0.0.1","port":7888,"code":"(+ 1 2)","ns":"user"}
```

The tool returns a JSON string containing the response dictionaries in wire
order, including the terminal `done` status. Values and output can arrive in
separate dictionaries. For example, a standard response might contain
`[{"value":"3","ns":"user"},{"status":["done"]}]`. Clojure evaluation errors
are returned in the server's response dictionaries, not reported as connection
errors. Missing completion, malformed responses, timeouts, and responses
exceeding 4 MiB or 4096 frames are reported as MCP tool errors.

Use the bridge only with an nREPL endpoint you control or are authorized to
use. It can evaluate code with the REPL process's permissions, and this bridge
does not add authentication or encryption. Prefer a trusted local endpoint.
Each call uses a dedicated connection and closes it on completion or error;
closing the connection on timeout does not guarantee that the running
evaluation stopped.

## Development

For development from a checkout, install [PDM](https://pdm-project.org/) and run `pdm install`.

```bash
pdm run python -m unittest discover -s tests -v
```

Tests use synthetic bencode messages and loopback TCP fixtures. They do not
start a Clojure process or contact an external service. The suite also runs the
installed `mcp-nrepl` command over MCP stdio. To start the server directly,
run `pdm run mcp-nrepl`.

### NixOS Users

If PDM fails with a missing virtualenv error, configure it to use the built-in venv module instead:

```bash
pdm config venv.backend venv
```

See [NixOS/nixpkgs#225730](https://github.com/NixOS/nixpkgs/issues/225730) for more details.

## Release

Register `conao3/python-mcp-nrepl` and `release.yml` as a trusted publisher on PyPI with the `pypi` environment.
From the repository root, run:

```sh
gh workflow run release.yml --ref master -f version_bump=patch
```

Choose `patch`, `minor`, or `major`. The workflow verifies the package, pushes the
version commit and tag together, publishes to PyPI via OIDC, and creates a GitHub Release.

## License

Apache-2.0
