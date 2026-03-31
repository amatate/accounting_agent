"""OpenAI-compatible chat client（支持自建/聚合网关 Base URL）。"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()


def _api_key() -> str:
    return (
        os.getenv("OPENAI_API_KEY", "").strip()
        or os.getenv("LLM_API_KEY", "").strip()
        or os.getenv("OPENAI_API_TOKEN", "").strip()
    )


def _base_url() -> str | None:
    for key in ("OPENAI_BASE_URL", "OPENAI_API_BASE", "LLM_BASE_URL"):
        v = os.getenv(key, "").strip()
        if v:
            return v.rstrip("/")
    return None


def _model_id() -> str:
    return (
        os.getenv("OPENAI_MODEL", "").strip()
        or os.getenv("LLM_MODEL", "").strip()
        or "gpt-4o-mini"
    )


def _temperature() -> float:
    raw = os.getenv("LLM_TEMPERATURE", "0").strip()
    try:
        return float(raw)
    except ValueError:
        return 0.0


def is_llm_configured() -> bool:
    return bool(_api_key())


def get_chat_model() -> ChatOpenAI | None:
    """返回配置好的 ChatOpenAI；未设置任一 API Key 环境变量时返回 None。"""
    key = _api_key()
    if not key:
        return None
    kwargs: dict = {
        "model": _model_id(),
        "temperature": _temperature(),
        "api_key": key,
    }
    base = _base_url()
    if base:
        kwargs["base_url"] = base
    org = os.getenv("OPENAI_ORGANIZATION", "").strip()
    if org:
        kwargs["organization"] = org
    timeout_raw = os.getenv("LLM_TIMEOUT", "").strip()
    if timeout_raw:
        try:
            kwargs["timeout"] = float(timeout_raw)
        except ValueError:
            pass
    return ChatOpenAI(**kwargs)
