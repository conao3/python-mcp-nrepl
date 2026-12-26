"""A bounded, byte-oriented transport for the nREPL eval exchange."""

import io
import socket
from time import monotonic

_MAX_RESPONSE_BYTES = 4 * 1024 * 1024
_MAX_FRAMES = 4096
_MAX_DEPTH = 32
_MAX_NUMBER_BYTES = 20


class ProtocolError(Exception):
    """The peer did not send a complete, valid nREPL response."""


def _encode_request(fields: dict[str, str]) -> bytes:
    # Join once to avoid repeatedly copying a large code string.
    parts = [b"d"]
    for key in sorted(fields):
        for value in (key, fields[key]):
            data = value.encode("utf-8")
            parts.extend((str(len(data)).encode("ascii"), b":", data))
    parts.append(b"e")
    return b"".join(parts)


class _Decoder:
    def __init__(self, stream: io.BufferedIOBase, budget: int):
        self.stream = stream
        self.budget = budget

    def _read(self, size: int) -> bytes:
        if size > self.budget:
            raise ProtocolError("nREPL response exceeded the byte limit")
        data = self.stream.read(size)
        if len(data) != size:
            raise ProtocolError("nREPL closed the connection before sending done")
        self.budget -= size
        return data

    def _number(self, first: bytes, end: bytes, *, signed: bool = False) -> int:
        negative = signed and first == b"-"
        digits = bytearray()
        token = self._read(1) if negative else first
        while token != end:
            if not token.isdigit() or len(digits) >= _MAX_NUMBER_BYTES:
                raise ProtocolError("Invalid bencode number in nREPL response")
            digits.extend(token)
            token = self._read(1)
        if not digits:
            raise ProtocolError("Missing bencode number in nREPL response")
        if signed and digits.startswith(b"0") and (negative or len(digits) > 1):
            raise ProtocolError("Noncanonical bencode integer in nREPL response")
        return (-1 if negative else 1) * int(digits)

    def _value(self, token: bytes, depth: int):
        if depth > _MAX_DEPTH:
            raise ProtocolError("nREPL response exceeded the nesting limit")
        if token.isdigit():
            size = self._number(token, b":")
            try:
                return self._read(size).decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ProtocolError("Invalid UTF-8 in nREPL response") from exc
        if token == b"i":
            return self._number(self._read(1), b"e", signed=True)
        if token == b"l":
            values = []
            while (item := self._read(1)) != b"e":
                values.append(self._value(item, depth + 1))
            return values
        if token == b"d":
            fields = {}
            while (key := self._read(1)) != b"e":
                if not key.isdigit():
                    raise ProtocolError(
                        "Invalid bencode dictionary key in nREPL response"
                    )
                name = self._value(key, depth + 1)
                if name in fields:
                    raise ProtocolError(
                        "Duplicate bencode dictionary key in nREPL response"
                    )
                fields[name] = self._value(self._read(1), depth + 1)
            return fields
        raise ProtocolError("Invalid bencode token in nREPL response")

    def frame(self):
        token = self._read(1)
        if token != b"d":
            raise ProtocolError("Expected an nREPL response dictionary")
        return self._value(token, 0)


def _remaining(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError
    return remaining


def _connect(host: str, port: int, deadline: float) -> socket.socket:
    last_error = OSError("No addresses found for the nREPL server")
    # The OS resolver may take longer than the socket I/O deadline.
    for family, socktype, proto, _, address in socket.getaddrinfo(
        host, port, type=socket.SOCK_STREAM
    ):
        remaining = _remaining(deadline)
        connection = None
        try:
            connection = socket.socket(family, socktype, proto)
            connection.settimeout(remaining)
            connection.connect(address)
        except OSError as exc:
            if connection is not None:
                connection.close()
            last_error = exc
        else:
            return connection
    raise last_error


class _SocketReader(io.RawIOBase):
    def __init__(self, connection: socket.socket, deadline: float):
        super().__init__()
        self.connection = connection
        self.deadline = deadline

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        # Recalculate the timeout for every underlying receive, including when
        # a peer continuously sends small amounts of data.
        self.connection.settimeout(_remaining(self.deadline))
        return self.connection.recv_into(buffer)


def evaluate(host: str, port: int, code: str, ns: str | None, timeout_seconds: float):
    fields = {"op": "eval", "code": code}
    if ns is not None:
        fields["ns"] = ns
    request = _encode_request(fields)
    deadline = monotonic() + timeout_seconds
    with _connect(host, port, deadline) as connection:
        connection.settimeout(_remaining(deadline))
        connection.sendall(request)
        with io.BufferedReader(_SocketReader(connection, deadline)) as stream:
            decoder = _Decoder(stream, _MAX_RESPONSE_BYTES)
            frames = []
            for _ in range(_MAX_FRAMES):
                _remaining(deadline)
                frame = decoder.frame()
                frames.append(frame)
                status = frame.get("status", [])
                if not isinstance(status, list) or not all(
                    isinstance(item, str) for item in status
                ):
                    raise ProtocolError("Expected nREPL status to be a list of strings")
                if "done" in status:
                    return frames
    raise ProtocolError("nREPL response exceeded the frame limit")
