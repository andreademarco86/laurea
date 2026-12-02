"""Polite requests to scholarly databases, shared by verify_refs.py and search_literature.py.

Every request to a service waits its turn: each service has a minimum gap between requests, taken from its published
limits, with room to spare (arXiv, which asks for one request every three seconds, gets one every five), and the gap holds across threads and, through a small lock
file, across Laurea runs at the same time. A "too many requests" or "busy" reply is retried after the wait the service
asks for (at most 30 seconds). A service that refuses twice in a row is left alone for 15 minutes instead of being asked again.
Answers are cached on this Mac: lookups by DOI or arXiv id for 30 days, searches for a day.

The cache and the shared turn-taking live in $DE_DATA/cache/scholarly when Laurea runs the scripts; run standalone,
the gaps are kept within the one process and nothing is cached. Standard library only; uses the system curl.
"""
import hashlib
import json
import os
import subprocess
import threading
import time
import urllib.parse

UA = "Laurea/1.3 (desktop app; reference and literature checks for an examiner)"

# Minimum seconds between requests to each service, from its published guidance.
GAP = {
    "export.arxiv.org": 5.0,           # arXiv asks for one request every 3 seconds, one at a time; leave more room
    "api.semanticscholar.org": 1.1,    # 1 request a second without a key
    "api.openreview.net": 0.5,
    "inspirehep.net": 0.4,             # 15 requests in 5 seconds
    "api.openalex.org": 0.2,           # 10 a second; stay well below
    "api.crossref.org": 0.2,
    "api.adsabs.harvard.edu": 0.2,
}
DEFAULT_GAP = 0.5
REST = 15 * 60  # seconds to leave a service alone after it refuses twice in a row
MAX_WAIT = 30
DAY = 86400

_lock = threading.Lock()
_next = {}       # host -> earliest time of its next request, within this process
_refusals = {}   # host -> refusals in a row


def _folder():
    data = os.environ.get("DE_DATA")
    if not data:
        return None
    path = os.path.join(data, "cache", "scholarly")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        return None
    return path


def _turn(host):
    """Wait until this service may be asked again, and reserve the next slot."""
    gap = GAP.get(host, DEFAULT_GAP)
    folder = _folder()
    with _lock:
        now = time.time()
        start = max(now, _next.get(host, 0.0))
        if folder:  # share the turn with other Laurea runs
            import fcntl
            try:
                with open(os.path.join(folder, f"turn-{host}"), "a+") as f:
                    fcntl.flock(f, fcntl.LOCK_EX)
                    f.seek(0)
                    try:
                        start = max(start, float(f.read().strip() or 0))
                    except ValueError:
                        pass
                    f.seek(0)
                    f.truncate()
                    f.write(str(start + gap))
            except OSError:
                pass
        _next[host] = start + gap
    wait = start - time.time()
    if wait > 0:
        time.sleep(wait)


def _resting(host):
    folder = _folder()
    if not folder:
        return _refusals.get(host, 0) >= 3
    try:
        with open(os.path.join(folder, f"rest-{host}")) as f:
            return time.time() < float(f.read().strip() or 0)
    except (OSError, ValueError):
        return False


def _refused(host):
    with _lock:
        _refusals[host] = _refusals.get(host, 0) + 1
        count = _refusals[host]
    if count >= 2:  # refused twice in a row: leave it alone for a while
        folder = _folder()
        if folder:
            try:
                with open(os.path.join(folder, f"rest-{host}"), "w") as f:
                    f.write(str(time.time() + REST))
            except OSError:
                pass


def _cached(url, ttl):
    folder = _folder()
    if not folder or not ttl:
        return None
    path = os.path.join(folder, hashlib.sha1(url.encode()).hexdigest() + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            entry = json.load(f)
        if time.time() - entry["t"] < ttl:
            return entry["body"]
    except (OSError, ValueError, KeyError):
        pass
    return None


def _store(url, body):
    folder = _folder()
    if not folder:
        return
    try:
        with open(os.path.join(folder, hashlib.sha1(url.encode()).hexdigest() + ".json"), "w", encoding="utf-8") as f:
            json.dump({"t": time.time(), "body": body}, f)
    except OSError:
        pass


def fetch(url, timeout=20, ttl=None, headers=None):
    """The response body, or None for a missing record or a service that refused. Busy services are retried after
    the wait they ask for. ttl: seconds to reuse a cached answer (default: 30 days for lookups, a day for searches)."""
    host = urllib.parse.urlparse(url).netloc
    if ttl is None:
        ttl = DAY if ("search" in url or "query=" in url or "q=" in url) else 30 * DAY
    hit = _cached(url, ttl)
    if hit is not None:
        return hit
    if _resting(host):
        return None
    for attempt in range(4):
        _turn(host)
        cmd = ["/usr/bin/curl", "-sSL", "--max-time", str(timeout), "-A", UA,
               "-w", "\n%{http_code} %header{retry-after}"]
        for k, v in (headers or {}).items():
            cmd += ["-H", f"{k}: {v}"]
        try:
            r = subprocess.run(cmd + [url], capture_output=True, timeout=timeout + 5)
        except subprocess.TimeoutExpired:
            raise ConnectionError("network timeout")
        if r.returncode in (6, 7, 28, 35):  # cannot resolve / connect / timeout / TLS
            raise ConnectionError("network unavailable")
        body, _, tail = r.stdout.decode("utf-8", errors="replace").rpartition("\n")
        code, _, retry = tail.partition(" ")
        if r.returncode == 0 and code.startswith("2"):
            _refusals[host] = 0
            _store(url, body)
            return body
        if code == "403":  # refused outright: stop asking now, and rest the service if it refuses again
            _refused(host)
            return None
        if code == "429" and attempt >= 1:  # still too many requests after waiting
            _refused(host)
        if code in ("429", "500", "502", "503", "504") or r.returncode != 0:
            try:
                wait = float(retry.strip()) if retry.strip() else 2.0 * (attempt + 1)
            except ValueError:
                wait = 2.0 * (attempt + 1)
            time.sleep(min(max(wait, 1.0), MAX_WAIT))
            continue
        return None  # HTTP error such as 404
    return None
