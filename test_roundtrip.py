#!/usr/bin/env python3
"""
Round-trip tests for encode_timeseries.py → decode_timeseries.py.

Tests the in-memory encode/decode functions directly, plus both
file formats produced by the encoder (raw binary and reprfile).
"""

import tempfile
import os
import sys
import traceback

from encode_timeseries import encode_timeseries
from decode_timeseries import decode_timeseries, load_bytes


# ---------------------------------------------------------------------------
# Minimal test runner
# ---------------------------------------------------------------------------

_passed = 0
_failed = 0

def check(name: str, got, expected) -> None:
    global _passed, _failed
    if got == expected:
        print(f"  PASS  {name}")
        _passed += 1
    else:
        print(f"  FAIL  {name}")
        print(f"        expected: {expected!r}")
        print(f"        got:      {got!r}")
        _failed += 1

def run(name: str, fn) -> None:
    global _failed
    try:
        fn()
    except Exception:
        global _failed
        print(f"  ERROR {name}")
        traceback.print_exc(limit=3)
        _failed += 1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def roundtrip(labels: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Encode then decode in memory."""
    return decode_timeseries(encode_timeseries(labels))


def write_raw(labels: list[tuple[str, str]]) -> str:
    """Write raw binary to a temp file; return the path."""
    fd, path = tempfile.mkstemp(suffix=".bin")
    try:
        os.write(fd, encode_timeseries(labels))
    finally:
        os.close(fd)
    return path


def write_repr(labels: list[tuple[str, str]]) -> str:
    """Write repr() text to a temp file; return the path."""
    fd, path = tempfile.mkstemp(suffix=".txt")
    try:
        os.write(fd, repr(encode_timeseries(labels)).encode("ascii"))
    finally:
        os.close(fd)
    return path


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_single_label():
    check("single label",
          roundtrip([("job", "prometheus")]),
          [("job", "prometheus")])


def test_multiple_labels():
    check("multiple labels",
          roundtrip([("job", "node_exporter"), ("instance", "localhost:9100")]),
          [("instance", "localhost:9100"), ("job", "node_exporter")])


def test_labels_sorted_on_encode():
    # encoder sorts by name; decoder should return them in that order
    unsorted = [("zone", "us-east"), ("app", "api"), ("env", "prod")]
    check("labels sorted lexicographically",
          roundtrip(unsorted),
          [("app", "api"), ("env", "prod"), ("zone", "us-east")])


def test_empty_value():
    check("empty value string",
          roundtrip([("flag", "")]),
          [("flag", "")])


def test_unicode():
    check("unicode name and value",
          roundtrip([("région", "île-de-france")]),
          [("région", "île-de-france")])


def test_value_with_special_chars():
    check("value with colons, slashes, dots",
          roundtrip([("instance", "10.0.0.1:9090"), ("path", "/metrics/foo")]),
          [("instance", "10.0.0.1:9090"), ("path", "/metrics/foo")])


def test_file_raw_binary():
    labels = [("job", "node_exporter"), ("instance", "localhost:9100")]
    path = write_raw(labels)
    try:
        result = decode_timeseries(load_bytes(path))
        check("file round-trip (raw binary)",
              result,
              sorted(labels))
    finally:
        os.unlink(path)


def test_file_repr():
    labels = [("job", "node_exporter"), ("instance", "localhost:9100")]
    path = write_repr(labels)
    try:
        result = decode_timeseries(load_bytes(path))
        check("file round-trip (repr text)",
              result,
              sorted(labels))
    finally:
        os.unlink(path)


def test_encode_is_idempotent():
    # Encoding the same labels twice should produce identical bytes
    labels = [("a", "1"), ("b", "2")]
    check("encode is deterministic",
          encode_timeseries(labels),
          encode_timeseries(labels))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

TESTS = [
    test_single_label,
    test_multiple_labels,
    test_labels_sorted_on_encode,
    test_empty_value,
    test_unicode,
    test_value_with_special_chars,
    test_file_raw_binary,
    test_file_repr,
    test_encode_is_idempotent,
]

if __name__ == "__main__":
    print(f"Running {len(TESTS)} tests\n")
    for t in TESTS:
        run(t.__name__, t)
    print(f"\n{_passed} passed, {_failed} failed")
    sys.exit(0 if _failed == 0 else 1)
