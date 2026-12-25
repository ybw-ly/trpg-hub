# -*- coding: utf-8 -*-
"""Shared local-Ollama background generator with SQLite cache (no external calls)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:14b")
OLLAMA_TIMEOUT = float(os.environ.get("OLLAMA_BACKGROUND_TIMEOUT", "90"))

PROMPT = """你是{kind}编辑。请根据下面提供的标题、来源、摘要等信息，用简体中文写一段 180-320 字的「背景介绍」，帮助读者快速理解这件事的来龙去脉、相关方与背景以及为什么值得关注。
要求：
1. 严格只依据给定信息，不编造未提供的数字、日期、人物、地点或事实；信息不足时只写能确认的部分，并简短说明信息有限。
2. 用简体中文输出，外文材料也请用中文写。
3. 2-3 个自然段，不要小标题、序号、项目符号或引号。
4. 只输出正文，不要解释你做了什么。

{material}
"""


def _ensure_table(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS backgrounds ("
        "cache_key TEXT PRIMARY KEY, body TEXT, provider TEXT, created_at TEXT)"
    )
    conn.commit()


def _cache_key(key: str, material: str) -> str:
    raw = (str(key or "").strip() or hashlib.sha1(material.encode("utf-8")).hexdigest())
    return raw[:120]


def generate_background(material: str, kind: str = "情报", timeout: float = OLLAMA_TIMEOUT) -> str:
    material = (material or "").strip()
    if not material:
        raise RuntimeError("没有可用于生成背景介绍的内容")
    prompt = PROMPT.format(kind=kind, material=material[:2200])
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "keep_alive": "5m",
        "options": {"temperature": 0.2, "num_predict": 560},
    }
    req = urllib.request.Request(
        OLLAMA_URL + "/api/generate",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=max(10.0, float(timeout))) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    out = str(data.get("response") or "").strip()
    out = re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()
    out = out.strip('"').strip()
    if not out:
        raise RuntimeError("Ollama 返回空背景介绍")
    return out


def background_for(conn, key: str, material: str, kind: str = "情报", timeout: float = OLLAMA_TIMEOUT) -> dict:
    t0 = time.time()
    material = (material or "").strip()
    if not material:
        return {"ok": False, "error": "no content for background"}
    try:
        _ensure_table(conn)
        ck = _cache_key(key, material)
        row = conn.execute("SELECT body, provider FROM backgrounds WHERE cache_key=?", (ck,)).fetchone()
        if row:
            try:
                body = row["body"]
                provider = row["provider"]
            except Exception:
                body, provider = row[0], row[1]
            if body:
                return {"ok": True, "background": body, "provider": provider, "cached": True,
                        "elapsed_ms": int((time.time() - t0) * 1000)}
        body = generate_background(material, kind=kind, timeout=timeout)
        provider = f"ollama:{OLLAMA_MODEL}"
        conn.execute(
            "INSERT INTO backgrounds(cache_key,body,provider,created_at) VALUES(?,?,?,?) "
            "ON CONFLICT(cache_key) DO UPDATE SET body=excluded.body, provider=excluded.provider, created_at=excluded.created_at",
            (ck, body, provider, time.strftime("%Y-%m-%dT%H:%M:%S%z")),
        )
        conn.commit()
        return {"ok": True, "background": body, "provider": provider, "cached": False,
                "elapsed_ms": int((time.time() - t0) * 1000)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"背景介绍生成失败：{type(exc).__name__}: {str(exc)[:160]}"}
