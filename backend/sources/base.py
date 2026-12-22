"""How every outside value is fetched and labelled.

A *section* is one block of information from one source. It is one of:
  ok             values the source returned
  not_available  the source answered and has nothing here, or no free source exists
  setup          the source is free but needs a key an admin has not added
  error          the source could not be reached; nothing is stored and nothing is guessed
"""
import json
import logging
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timezone

import httpx

log = logging.getLogger("sources")
TIMEOUT = httpx.Timeout(25, connect=8)
# Agriculture Canada's server stops accepting connections when many arrive at once, so limit each host.
_slots: defaultdict[str, threading.BoundedSemaphore] = defaultdict(lambda: threading.BoundedSemaphore(3))
_client = httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": "farm-crm"})


class SourceError(Exception):
    def __init__(self, message: str, http_status: int | None = None):
        super().__init__(message)
        self.http_status = http_status


def compact_json(value) -> str:
    return json.dumps(value, separators=(",", ":"))


def fetch(method: str, url: str, **kw):
    """JSON from a source. ArcGIS reports errors with HTTP 200, so those are checked too."""
    with _slots[httpx.URL(url).host]:
        return _fetch(method, url, **kw)


def fetch_text(url: str) -> str:
    with _slots[httpx.URL(url).host]:
        return _fetch("GET", url, as_text=True)


def _fetch(method: str, url: str, as_text: bool = False, **kw):
    try:
        try:
            r = _client.request(method, url, **kw)
            again = r.status_code >= 500
        except (httpx.ConnectError, httpx.ConnectTimeout):
            again = True
        if again:
            time.sleep(1)
            r = _client.request(method, url, **kw)
        r.raise_for_status()
        if as_text:
            return r.text
        body = r.json()
    except httpx.HTTPStatusError as exc:
        raise SourceError(f"HTTP {r.status_code} from {httpx.URL(url).host}", r.status_code) from None
    except (httpx.HTTPError, ValueError) as exc:
        raise SourceError(f"{type(exc).__name__} from {httpx.URL(url).host}") from exc
    if isinstance(body, dict) and body.get("error"):
        raise SourceError(f"{httpx.URL(url).host} returned an error")
    return body


def section(id: str, title: str, source: str, url: str, *, as_of: str | None = None, note: str | None = None,
            columns: list[str] | None = None, rows: list[list] | None = None, data=None, partial: bool = False) -> dict:
    """`partial` marks an answer with gaps from failed requests. It is shown but not cached."""
    return {"id": id, "title": title, "status": "ok", "source": source, "source_url": url, "as_of": as_of,
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "note": note,
            "columns": columns or [], "rows": rows or [], "data": data, "partial": partial}


def missing(id: str, title: str, reason: str, source: str | None = None, url: str | None = None,
            status: str = "not_available") -> dict:
    return {"id": id, "title": title, "status": status, "reason": reason, "source": source, "source_url": url,
            "as_of": None, "retrieved_at": datetime.now(timezone.utc).isoformat(), "note": None,
            "columns": [], "rows": [], "data": None}


def guarded(id: str, title: str, source: str, url: str, build: Callable[[], dict]) -> dict:
    """Turns a failed source into a visible 'error' section, so one outage never blanks the page."""
    try:
        return build()
    except SourceError as exc:
        log.warning("%s: %s", id, exc)
        return missing(id, title, "The source could not be reached. Try again later.", source, url, "error")
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        log.exception("%s: unexpected answer (%s)", id, exc)
        return missing(id, title, "The source answered in a form this app does not understand.", source, url, "error")
