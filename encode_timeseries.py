#!/usr/bin/env python3
"""
Prompts for label name/value pairs and writes a binary-encoded
Prometheus TimeSeries protobuf to stdout.

Proto schema (prompb/types.proto):
    message Label      { string name = 1; string value = 2; }
    message TimeSeries { repeated Label labels = 1; ... }

Wire format reference: https://protobuf.dev/programming-guides/encoding/
"""

import argparse
import sys


# ---------------------------------------------------------------------------
# Protobuf wire-format primitives
# ---------------------------------------------------------------------------

def _varint(value: int) -> bytes:
    """Encode a non-negative integer as a protobuf varint."""
    out = []
    while True:
        bits = value & 0x7F
        value >>= 7
        if value:
            out.append(0x80 | bits)
        else:
            out.append(bits)
            break
    return bytes(out)


def _field_string(field_number: int, text: str) -> bytes:
    """Encode a string field (wire type 2 = length-delimited)."""
    payload = text.encode("utf-8")
    tag = _varint((field_number << 3) | 2)
    return tag + _varint(len(payload)) + payload


def _field_bytes(field_number: int, payload: bytes) -> bytes:
    """Encode a bytes/embedded-message field (wire type 2)."""
    tag = _varint((field_number << 3) | 2)
    return tag + _varint(len(payload)) + payload


# ---------------------------------------------------------------------------
# Message encoders
# ---------------------------------------------------------------------------

def encode_label(name: str, value: str) -> bytes:
    """
    message Label {
        string name  = 1;
        string value = 2;
    }
    """
    return _field_string(1, name) + _field_string(2, value)


def encode_timeseries(labels: list[tuple[str, str]]) -> bytes:
    """
    message TimeSeries {
        repeated Label labels = 1;
    }
    Labels must be sorted lexicographically by name per the spec.
    """
    labels = sorted(labels, key=lambda kv: kv[0])
    out = b""
    for name, value in labels:
        out += _field_bytes(1, encode_label(name, value))
    return out


# ---------------------------------------------------------------------------
# Interactive prompt
# ---------------------------------------------------------------------------

def prompt_labels() -> list[tuple[str, str]]:
    # When stdout is being used for binary, write prompts to stderr so they
    # don't corrupt the binary output file.
    if sys.stdout.isatty():
        def prompt(msg: str) -> str:
            return input(msg)
        def blank_line() -> None:
            print()
    else:
        def prompt(msg: str) -> str:
            sys.stderr.write(msg)
            sys.stderr.flush()
            line = sys.stdin.readline()
            if not line:
                raise EOFError
            return line.rstrip("\n")
        def blank_line() -> None:
            sys.stderr.write("\n")

    print("Enter label name/value pairs (leave name blank to finish).\n", file=sys.stderr)
    labels = []
    while True:
        try:
            name = prompt("  label name  : ").strip()
        except EOFError:
            break
        if not name:
            break
        try:
            value = prompt("  label value : ").strip()
        except EOFError:
            break
        labels.append((name, value))
        blank_line()
    return labels


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reprfile", metavar="FILE", help="write repr() of encoded bytes to this file")
    args = parser.parse_args()

    labels = prompt_labels()

    if not labels:
        print("No labels entered — nothing to encode.", file=sys.stderr)
        sys.exit(1)

    binary_to_stdout = not sys.stdout.isatty()
    # When binary output goes to stdout, send all human-readable output to stderr
    # so the redirected file contains only the raw protobuf bytes.
    info = sys.stderr if binary_to_stdout else sys.stdout

    print("\nEncoded labels:", file=info)
    for name, value in sorted(labels, key=lambda kv: kv[0]):
        print(f"  Label {{ name: {name!r}, value: {value!r} }}", file=info)

    ts_bytes = encode_timeseries(labels)

    print(f"\nTimeSeries binary ({len(ts_bytes)} bytes):", file=info)
    print("  hex :", ts_bytes.hex(), file=info)
    print("  repr:", repr(ts_bytes), file=info)

    if args.reprfile:
        with open(args.reprfile, "w") as f:
            f.write(repr(ts_bytes))
        print(f"\nrepr written to {args.reprfile}", file=info)

    if binary_to_stdout:
        sys.stdout.buffer.write(ts_bytes)
    else:
        print("\n(Redirect stdout to a file to capture raw bytes, e.g. python encode_timeseries.py > out.bin)")


if __name__ == "__main__":
    main()
