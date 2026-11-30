"""Bounded JSON frames for the single-device STASS relay."""
import json
import struct

MAX_FRAME = 16 * 1024 * 1024


def receive(stream):
    header = stream.read(4)
    if len(header) != 4:
        raise EOFError("Connection closed")
    size, = struct.unpack("!I", header)
    if not 0 < size <= MAX_FRAME:
        raise ValueError("Invalid relay frame length")
    data = stream.read(size)
    if len(data) != size:
        raise EOFError("Incomplete relay frame")
    frame = json.loads(data)
    if not isinstance(frame, dict):
        raise ValueError("Expected a relay object")
    return frame


def send(sock, frame):
    data = json.dumps(frame, ensure_ascii=True, allow_nan=False).encode()
    if len(data) > MAX_FRAME:
        raise ValueError("Relay message exceeds 16 MiB")
    sock.sendall(struct.pack("!I", len(data)) + data)


def operation(message):
    op = message.get("op")
    if op == "list":
        return op, None, None
    if op == "call" and isinstance(message.get("name"), str) and isinstance(message.get("arguments"), dict):
        return op, message["name"], message["arguments"]
    raise ValueError("Expected a STASS tool list or call")
