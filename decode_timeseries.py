#!/usr/bin/env python3
"""
Reads a file written by encode_timeseries.py, parses the binary protobuf
content into a TimeSeries struct, and prints the Labels in human-readable form.

Accepts both file formats produced by encode_timeseries.py:
  --reprfile output  : text file containing a Python bytes repr literal,
                       e.g.  b'\n\x1a\n\x08instance\x12\x0elocalhost:9100'
  stdout redirect    : raw binary bytes, e.g.  python encode_timeseries.py > out.bin

Usage:
  python decode_timeseries.py <file>
"""

import ast
import sys


# ---------------------------------------------------------------------------
# Protobuf wire-format decoder
# ---------------------------------------------------------------------------

def _read_varint(data: bytes, pos: int) -> tuple[int, int]:
    """Read a varint from data at pos; return (value, new_pos)."""
    result = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise ValueError(f"Unexpected end of data reading varint at pos {pos}")
        b = data[pos]; pos += 1
        result |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            return result, pos


def _read_field(data: bytes, pos: int) -> tuple[int, int, bytes, int]:
    """
    Read one field from data at pos.
    Returns (field_number, wire_type, payload, new_pos).
    Only wire type 2 (length-delimited) is supported; others raise ValueError.
    """
    tag, pos = _read_varint(data, pos)
    field_number = tag >> 3
    wire_type = tag & 0x7
    if wire_type != 2:
        raise ValueError(
            f"Unsupported wire type {wire_type} for field {field_number} — "
            "only length-delimited (type 2) fields are expected in TimeSeries/Label"
        )
    length, pos = _read_varint(data, pos)
    payload = data[pos:pos + length]
    if len(payload) != length:
        raise ValueError(f"Truncated payload: expected {length} bytes, got {len(payload)}")
    return field_number, wire_type, payload, pos + length


# ---------------------------------------------------------------------------
# Message decoders
# ---------------------------------------------------------------------------

def decode_label(data: bytes) -> tuple[str, str]:
    """
    message Label {
        string name  = 1;
        string value = 2;
    }
    """
    name = value = ""
    pos = 0
    while pos < len(data):
        field_number, _, payload, pos = _read_field(data, pos)
        if field_number == 1:
            name = payload.decode("utf-8")
        elif field_number == 2:
            value = payload.decode("utf-8")
    return name, value


def decode_timeseries(data: bytes) -> list[tuple[str, str]]:
    """
    message TimeSeries {
        repeated Label labels = 1;
        ...
    }
    Returns the labels list; other fields (samples, exemplars, histograms) are ignored.
    """
    labels = []
    pos = 0
    while pos < len(data):
        field_number, _, payload, pos = _read_field(data, pos)
        if field_number == 1:
            labels.append(decode_label(payload))
    return labels


# ---------------------------------------------------------------------------
# File loading — handles both repr and raw binary formats
# ---------------------------------------------------------------------------

def load_bytes(path: str) -> bytes:
    """
    Load protobuf bytes from a file.
    Detects whether the file is a Python bytes repr literal (text)
    or raw binary by checking if the content starts with b' or b".
    """
    with open(path, "rb") as f:
        raw = f.read()

    stripped = raw.strip()
    if stripped.startswith(b"b'") or stripped.startswith(b'b"'):
        # repr format written by --reprfile
        try:
            result = ast.literal_eval(stripped.decode("ascii"))
        except Exception as e:
            raise ValueError(f"File looks like a repr literal but could not be parsed: {e}")
        if not isinstance(result, bytes):
            raise ValueError("repr literal did not evaluate to bytes")
        return result

    # raw binary format
    return raw


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0 if sys.argv[1:] else 1)

    path = sys.argv[1]

    try:
        data = load_bytes(path)
    except FileNotFoundError:
        print(f"error: file not found: {path}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"error loading file: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        labels = decode_timeseries(data)
    except ValueError as e:
        print(f"error decoding TimeSeries: {e}", file=sys.stderr)
        sys.exit(1)

    if not labels:
        print("No labels found in TimeSeries.")
        return

    print(f"TimeSeries — {len(labels)} label(s):")
    for name, value in labels:
        print(f"  {name} = {value}")


if __name__ == "__main__":
    main()
