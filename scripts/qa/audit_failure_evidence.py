"""Bounded, structured evidence from a disposable audit server's log."""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

_TAIL_BYTES = 256 * 1024
_MAX_RECORDS = 10
_MAX_FRAMES = 40
_REFERENCE = re.compile(r"E-[A-F0-9]{24}")
_ROUTE = re.compile(r"/api/v1(?:/[A-Za-z0-9_-]+|/\{[A-Za-z0-9_]+\})+")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,79}")
_FILE = re.compile(r"(?:[A-Za-z_][A-Za-z0-9_]*\/)*[A-Za-z_][A-Za-z0-9_]*\.py|external")


def failure_evidence(path: Path) -> list[dict[str, Any]]:
    """Return only metadata emitted by the structured HTTP failure reporter.

    Never print raw lines, exception messages, locals, request bodies or URLs
    with query parameters. Bound both input and output; a missing log must not
    hide the original browser assertion.
    """
    try:
        with path.open("rb") as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - _TAIL_BYTES))
            raw = stream.read(_TAIL_BYTES)
    except OSError:
        return []
    if size > _TAIL_BYTES:
        raw = raw.partition(b"\n")[2]
    records: list[dict[str, Any]] = []
    for line in raw.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError, RecursionError):
            continue
        if not isinstance(event, dict) or event.get("event") != "failure" or event.get("operation") != "http.request":
            continue
        reference, route, exception = (event.get(key) for key in ("error_id", "route", "exception"))
        if not all(isinstance(value, str) and pattern.fullmatch(value) for value, pattern in (
            (reference, _REFERENCE), (route, _ROUTE), (exception, _IDENTIFIER),
        )):
            continue
        frames = []
        trace = event.get("traceback")
        if isinstance(trace, list):
            for frame in trace[-_MAX_FRAMES:]:
                if not isinstance(frame, dict):
                    continue
                file, number, function = (frame.get(key) for key in ("file", "line", "function"))
                if (isinstance(file, str) and len(file) <= 160 and _FILE.fullmatch(file)
                        and type(number) is int and 0 < number <= 1_000_000
                        and isinstance(function, str) and _IDENTIFIER.fullmatch(function)):
                    frames.append({"file": file, "line": number, "function": function})
        records.append({"error_id": reference, "route": route, "exception": exception, "traceback": frames})
    return records[-_MAX_RECORDS:]
