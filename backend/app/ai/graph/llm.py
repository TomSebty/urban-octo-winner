"""Shared Gemini client for agent nodes."""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from typing import TypeVar

from langchain_google_genai import ChatGoogleGenerativeAI

DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_TIMEOUT_SEC = 30.0
DEFAULT_MAX_RETRIES = 0  # no silent multi-minute retry loops

T = TypeVar("T")


def gemini_timeout_sec() -> float:
    return float(os.getenv("GEMINI_TIMEOUT", str(DEFAULT_TIMEOUT_SEC)))


def make_gemini(*, temperature: float = 0) -> ChatGoogleGenerativeAI:
    """Build a Gemini chat model with client-level timeout + retry caps."""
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

    The Google client's timeout does not always fire on broken routes; this does.
    """
    limit = gemini_timeout_sec() if timeout is None else timeout
    with ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(fn)
        try:
            return fut.result(timeout=limit)
        except FuturesTimeout as exc:
            raise TimeoutError(
                f"Gemini call exceeded {limit:.0f}s — check network path to Google "
                f"(same class of hang as slow GitHub on this machine)."
            ) from exc
