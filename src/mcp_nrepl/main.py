import ipaddress
import json

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from mcp_nrepl import transport

app = MCPServer("mcp-nrepl")


def _normalize_host(host: str) -> str:
    if not host or any(
        char.isspace() or char in "/\\?#@" or ord(char) < 32 or ord(char) == 127
        for char in host
    ):
        raise ToolError("host must be a hostname or IP address, not a URL")
    bracketed = host.startswith("[") and host.endswith("]")
    address = host[1:-1] if bracketed else host
    if bracketed or any(char in host for char in ":[]"):
        try:
            ipaddress.IPv6Address(address)
        except ValueError:
            raise ToolError(
                "host must be a hostname or IP address without a port"
            ) from None
    try:
        # socket.getaddrinfo applies this codec and raises UnicodeError, not OSError.
        address.encode("idna")
    except UnicodeError:
        raise ToolError("host must be a valid hostname or IP address") from None
    return address


@app.tool()
def action_nrepl(
    host: str,
    port: int,
    code: str,
    ns: str | None = None,
    timeout_seconds: float = 30,
) -> str:
    """Evaluate Clojure on an nREPL server and return its response frames as JSON.

    Use a hostname or IP address without a port. Optionally provide an existing
    namespace (ns) and a timeout in seconds (default 30).
    """
    host = _normalize_host(host)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ToolError("port must be an integer between 1 and 65535")
    if isinstance(timeout_seconds, bool) or not 0 < timeout_seconds <= 3600:
        raise ToolError("timeout_seconds must be greater than 0 and at most 3600")
    if ns is not None and not ns.strip():
        raise ToolError("ns must be a non-empty namespace name")

    try:
        frames = transport.evaluate(host, port, code, ns, timeout_seconds)
    except TimeoutError as exc:
        raise ToolError(
            f"nREPL request timed out after {timeout_seconds:g} seconds"
        ) from exc
    except OSError as exc:
        raise ToolError("Could not communicate with the nREPL server") from exc
    except transport.ProtocolError as exc:
        raise ToolError(str(exc)) from exc
    return json.dumps(frames, ensure_ascii=False)


def main() -> None:
    app.run()


if __name__ == "__main__":
    main()
