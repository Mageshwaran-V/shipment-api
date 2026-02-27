"""
Server-Sent Events parser.

Implements the subset of the SSE spec (RFC 8895) used by this API:
  event: <type>
  id:    <event-id>
  data:  <json-string>
  :      keepalive (comment — ignored)

Blank lines terminate a message.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import AsyncIterator, Iterator


@dataclass
class RawSSEMessage:
    event: str = ""
    id: str = ""
    data: str = ""
    _lines: list[str] = field(default_factory=list, repr=False)

    def is_empty(self) -> bool:
        return not self.data

    def parse_data(self) -> dict:
        try:
            return json.loads(self.data)
        except json.JSONDecodeError as exc:
            raise ValueError(f"SSE data is not valid JSON: {self.data!r}") from exc


def _process_line(msg: RawSSEMessage, line: str) -> None:
    """Mutate *msg* in place for a single SSE line."""
    if line.startswith(":"):
        return  # comment / keepalive
    if ":" in line:
        field_name, _, value = line.partition(":")
        value = value.lstrip(" ")
    else:
        field_name, value = line, ""

    if field_name == "event":
        msg.event = value
    elif field_name == "id":
        msg.id = value
    elif field_name == "data":
        # The spec allows multi-line data by repeating the data: field
        msg.data = (msg.data + "\n" + value) if msg.data else value


def iter_sse_messages(lines: Iterator[str]) -> Iterator[RawSSEMessage]:
    """
    Yield complete SSE messages from a line iterator.

    Usage (httpx sync streaming)::

        with client.stream("GET", url, headers={"Accept": "text/event-stream"}) as r:
            for msg in iter_sse_messages(r.iter_lines()):
                ...
    """
    current = RawSSEMessage()
    for line in lines:
        line = line.rstrip("\r\n")
        if line == "":
            # Blank line → dispatch message
            if not current.is_empty():
                yield current
            current = RawSSEMessage()
        else:
            _process_line(current, line)
    # Yield any unterminated final message
    if not current.is_empty():
        yield current


async def aiter_sse_messages(lines: AsyncIterator[str]) -> AsyncIterator[RawSSEMessage]:
    """
    Yield complete SSE messages from an async line iterator.

    Usage (httpx async streaming)::

        async with client.stream("GET", url, headers={"Accept": "text/event-stream"}) as r:
            async for msg in aiter_sse_messages(r.aiter_lines()):
                ...
    """
    current = RawSSEMessage()
    async for line in lines:
        line = line.rstrip("\r\n")
        if line == "":
            if not current.is_empty():
                yield current
            current = RawSSEMessage()
        else:
            _process_line(current, line)
    if not current.is_empty():
        yield current
