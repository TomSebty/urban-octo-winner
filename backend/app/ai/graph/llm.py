"""Shared Gemini client for agent nodes."""

from __future__ import annotations

import os
import socket
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from typing import TypeVar

from langchain_google_genai import ChatGoogleGenerativeAI

# 3.8-flash hangs/503s for new API keys on this route; 3.5-flash-lite is what
# Google currently steers new users to, and answers in ~1s on a healthy path.
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TIMEOUT_SEC = 45.0
DEFAULT_MAX_RETRIES = 0  # LangChain client retries (keep 0; we retry ourselves)
DEFAULT_TRANSIENT_ATTEMPTS = 3

T = TypeVar("T")

_ipv4_patched = False


def prefer_ipv4() -> None:
    """Prefer IPv4 for outbound sockets.

    On some Windows setups, IPv6 routes to Google hang until our hard timeout
    while IPv4 (curl -4) answers in under a second. Opt out with
    GEMINI_PREFER_IPV4=0.
    """
    global _ipv4_patched
    if _ipv4_patched:
        return
    flag = os.getenv("GEMINI_PREFER_IPV4")
    if flag is None:
        enabled = sys.platform.startswith("win")
    else:
        enabled = flag.strip().lower() in {"1", "true", "yes"}
    if not enabled:
        return

    original = socket.getaddrinfo

    def getaddrinfo_ipv4_first(host, port, family=0, type=0, proto=0, flags=0):
        infos = original(host, port, family, type, proto, flags)
        v4 = [info for info in infos if info[0] == socket.AF_INET]
        return v4 or infos

    socket.getaddrinfo = getaddrinfo_ipv4_first  # type: ignore[assignment]
    _ipv4_patched = True


def gemini_timeout_sec() -> float:
    return float(os.getenv("GEMINI_TIMEOUT", str(DEFAULT_TIMEOUT_SEC)))


def _transient_attempts() -> int:
    return int(os.getenv("GEMINI_TRANSIENT_ATTEMPTS", str(DEFAULT_TRANSIENT_ATTEMPTS)))


def _is_transient(exc: BaseException) -> bool:
    name = type(exc).__name__
    text = str(exc).lower()
    if name in {"ConnectError", "ConnectTimeout", "ReadTimeout", "RemoteProtocolError"}:
        return True
    markers = (
        "10054",  # connection reset (Windows)
        "forcibly closed",
        "connection reset",
        "temporarily unavailable",
        "503",
        "unavailable",
    )
    return any(m in text for m in markers)


def make_gemini(*, temperature: float = 0) -> ChatGoogleGenerativeAI:
    """Build a Gemini chat model with client-level timeout + retry caps."""
    prefer_ipv4()
    timeout = gemini_timeout_sec()
    return ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL),
        temperature=temperature,
        api_key=os.getenv("GEMINI_API_KEY"),
        timeout=timeout,
        max_retries=int(os.getenv("GEMINI_MAX_RETRIES", str(DEFAULT_MAX_RETRIES))),
    )


def call_with_timeout(fn: Callable[[], T], *, timeout: float | None = None) -> T:
    """Hard wall-clock deadline around a Gemini invoke.

    The Google client's own timeout often does not fire on broken routes.
    We also shut the pool down with wait=False so a timed-out call does not
    keep blocking the test for minutes while the hung HTTP request finishes.
    Transient connect resets get a few short retries.
    """
    prefer_ipv4()
    limit = gemini_timeout_sec() if timeout is None else timeout
    attempts = max(1, _transient_attempts())
    last_exc: BaseException | None = None

    for attempt in range(1, attempts + 1):
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            fut = pool.submit(fn)
            try:
                return fut.result(timeout=limit)
            except FuturesTimeout as exc:
                fut.cancel()
                raise TimeoutError(
                    f"Gemini call exceeded {limit:.0f}s — Google did not answer in time. "
                    f"Retry later, or set GEMINI_TIMEOUT higher if the API is just slow."
                ) from exc
            except Exception as exc:
                last_exc = exc
                if attempt >= attempts or not _is_transient(exc):
                    raise
                time.sleep(min(2.0, 0.4 * attempt))
        finally:
            # Do not wait for a stuck worker thread / HTTP call.
            pool.shutdown(wait=False, cancel_futures=True)

    assert last_exc is not None
    raise last_exc
