import asyncio
import io
import json
import shutil
import socket
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from unittest.mock import patch

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server.mcpserver.exceptions import ToolError

from mcp_nrepl import transport
from mcp_nrepl.main import action_nrepl


@contextmanager
def peer(handler, host="127.0.0.1", family=socket.AF_INET):
    """Run a fake peer that exchanges only predetermined bytes."""
    with socket.socket(family) as listener, ThreadPoolExecutor(1) as executor:
        listener.bind((host, 0))
        listener.listen(1)
        listener.settimeout(3)

        def serve():
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(3)
                handler(connection)

        future = executor.submit(serve)
        yield listener.getsockname()[1]
        future.result(timeout=4)


def receive(connection, size):
    data = bytearray()
    while len(data) < size:
        chunk = connection.recv(size - len(data))
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data)


REQUEST = b"d4:code3:nil2:op4:evale"
DONE = b"d6:statusl4:doneee"


class DecoderTests(unittest.TestCase):
    def test_falsey_values_and_negative_integer(self):
        message = b"d5:bytes0:4:dictde4:listle8:negativei-42e4:zeroi0ee"
        decoder = transport._Decoder(io.BytesIO(message), len(message))
        self.assertEqual(
            decoder.frame(),
            {"bytes": "", "dict": {}, "list": [], "negative": -42, "zero": 0},
        )

    def test_malformed_frames(self):
        for message in (
            b"4:done",
            b"dli1ee0:e",
            b"d1:a0:1:a0:e",
            b"d1:a1:\xffe",
            b"d1:ai123456789012345678901ee",
            b"d1:a1x:ze",
        ):
            with (
                self.subTest(message=message),
                self.assertRaises(transport.ProtocolError),
            ):
                transport._Decoder(io.BytesIO(message), 512).frame()

    def test_missing_integer(self):
        message = b"d1:ai-ee"
        with self.assertRaisesRegex(transport.ProtocolError, "Missing bencode number"):
            transport._Decoder(io.BytesIO(message), len(message)).frame()

    def test_noncanonical_integers(self):
        for message in (b"d1:ai-0ee", b"d1:ai03ee", b"d1:ai-03ee"):
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(transport.ProtocolError, "Noncanonical"),
            ):
                transport._Decoder(io.BytesIO(message), len(message)).frame()

    def test_excessive_nesting(self):
        message = b"d1:a" + b"l" * 40 + b"i0e" + b"e" * 41
        with self.assertRaisesRegex(transport.ProtocolError, "nesting limit"):
            transport._Decoder(io.BytesIO(message), len(message)).frame()

    def test_rejects_oversize_string_before_reading_the_body(self):
        stream = io.BytesIO(b"d1:a1000:")
        with self.assertRaisesRegex(transport.ProtocolError, "byte limit"):
            transport._Decoder(stream, 64).frame()


class ActionTests(unittest.TestCase):
    def test_utf8_namespace_and_multiple_frames(self):
        request = 'd4:code9:"雪🙂"2:ns4:demo2:op4:evale'.encode()
        response = "d3:out4:雪\ned5:value4:🙂ed5:value0:e".encode() + DONE

        def serve(connection):
            self.assertEqual(receive(connection, len(request)), request)
            connection.sendall(response[:9])
            connection.sendall(response[9:])
            self.assertEqual(connection.recv(1), b"")

        with peer(serve) as port:
            result = action_nrepl("127.0.0.1", port, '"雪🙂"', ns="demo")
        self.assertEqual(
            json.loads(result),
            [{"out": "雪\n"}, {"value": "🙂"}, {"value": ""}, {"status": ["done"]}],
        )

    def test_eval_error_frames_are_preserved(self):
        def serve(connection):
            self.assertEqual(receive(connection, len(REQUEST)), REQUEST)
            connection.sendall(b"d3:err4:oopsed6:statusl10:eval-error4:doneee")

        with peer(serve) as port:
            result = action_nrepl("127.0.0.1", port, "nil")
        self.assertEqual(
            json.loads(result), [{"err": "oops"}, {"status": ["eval-error", "done"]}]
        )

    def test_eof_before_done_is_an_error(self):
        def serve(connection):
            self.assertEqual(receive(connection, len(REQUEST)), REQUEST)
            connection.sendall(b"d5:value3:nil")

        with (
            peer(serve) as port,
            self.assertRaisesRegex(ToolError, "before sending done"),
        ):
            action_nrepl("127.0.0.1", port, "nil")

    def test_non_list_status_is_an_error(self):
        def serve(connection):
            self.assertEqual(receive(connection, len(REQUEST)), REQUEST)
            connection.sendall(b"d6:status4:donee")

        with peer(serve) as port, self.assertRaisesRegex(ToolError, "list of strings"):
            action_nrepl("127.0.0.1", port, "nil")

    def test_frame_limit_closes_connection(self):
        def serve(connection):
            self.assertEqual(receive(connection, len(REQUEST)), REQUEST)
            connection.sendall(b"d3:out1:xe" * 2)
            self.assertEqual(connection.recv(1), b"")

        with (
            patch.object(transport, "_MAX_FRAMES", 2),
            peer(serve) as port,
            self.assertRaisesRegex(ToolError, "frame limit"),
        ):
            action_nrepl("127.0.0.1", port, "nil")

    def test_timeout_with_continuing_output(self):
        def serve(connection):
            self.assertEqual(receive(connection, len(REQUEST)), REQUEST)
            for _ in range(100):
                try:
                    connection.sendall(b"d3:out1:xe")
                except (BrokenPipeError, ConnectionResetError):
                    return
                time.sleep(0.03)
            self.fail("bridge did not close the connection after timing out")

        with peer(serve) as port, self.assertRaisesRegex(ToolError, "timed out"):
            action_nrepl("127.0.0.1", port, "nil", timeout_seconds=0.25)

    def test_connection_error_has_clear_message(self):
        with (
            patch.object(transport.socket, "getaddrinfo", side_effect=OSError),
            self.assertRaisesRegex(ToolError, "Could not communicate"),
        ):
            action_nrepl("127.0.0.1", 1234, "nil")

    def test_invalid_arguments_do_not_connect(self):
        values = [
            ("host", "nrepl://localhost"),
            ("host", "localhost:7888"),
            ("host", "localhost/path"),
            ("host", "[not-ipv6]"),
            ("host", "white space"),
            ("host", ""),
            ("host", "a..b"),
            ("host", "a" * 64 + ".example"),
            ("host", "\ud800"),
            ("port", 0),
            ("port", 65536),
            ("port", True),
            ("ns", "  "),
            ("timeout_seconds", float("nan")),
            ("timeout_seconds", float("inf")),
            ("timeout_seconds", 0),
            ("timeout_seconds", 3601),
        ]
        with patch.object(transport, "evaluate") as evaluate:
            for key, value in values:
                args = {"host": "127.0.0.1", "port": 1234, "code": "nil"}
                with (
                    self.subTest(key=key, value=value),
                    self.assertRaisesRegex(ToolError, key),
                ):
                    action_nrepl(**(args | {key: value}))
            evaluate.assert_not_called()

    def test_ipv6_bracketed_and_unbracketed(self):
        try:
            with socket.socket(socket.AF_INET6) as probe:
                probe.bind(("::1", 0))
        except OSError as exc:
            self.skipTest(f"IPv6 loopback is unavailable: {exc}")

        def serve(connection):
            self.assertEqual(receive(connection, len(REQUEST)), REQUEST)
            connection.sendall(DONE)

        for host in ("[::1]", "::1"):
            with self.subTest(host=host), peer(serve, "::1", socket.AF_INET6) as port:
                result = action_nrepl(host, port, "nil")
                self.assertEqual(json.loads(result), [{"status": ["done"]}])


class EntryPointTests(unittest.TestCase):
    def test_installed_command_exposes_tool_and_completes_exchange(self):
        asyncio.run(self._exchange())

    async def _exchange(self):
        command = shutil.which("mcp-nrepl")
        self.assertIsNotNone(
            command, "install the project and run tests in its environment"
        )

        def serve(connection):
            self.assertEqual(receive(connection, len(REQUEST)), REQUEST)
            connection.sendall(b"d5:value3:nile" + DONE)
            self.assertEqual(connection.recv(1), b"")

        async with Client(
            StdioServerParameters(command=command), read_timeout_seconds=5
        ) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual([tool.name for tool in tools], ["action_nrepl"])
            schema = tools[0].input_schema
            self.assertEqual(set(schema["required"]), {"code", "host", "port"})
            self.assertIn("ns", schema["properties"])
            self.assertIn("timeout_seconds", schema["properties"])
            with peer(serve) as port:
                result = await client.call_tool(
                    "action_nrepl", {"host": "127.0.0.1", "port": port, "code": "nil"}
                )
            self.assertFalse(result.is_error, result.content)
            text = result.structured_content["result"]
            self.assertEqual(
                json.loads(text), [{"value": "nil"}, {"status": ["done"]}]
            )
            self.assertEqual(result.content[0].text, text)
            invalid = await client.call_tool(
                "action_nrepl", {"host": "127.0.0.1", "port": 0, "code": "nil"}
            )
            self.assertTrue(invalid.is_error)
            self.assertIn("port must be an integer", invalid.content[0].text)
