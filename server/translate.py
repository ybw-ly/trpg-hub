# -*- coding: utf-8 -*-
"""TRPG Hub 本机翻译：只走本机 Ollama（qwen3:14b，think=false），SQLite 缓存。"""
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
OLLAMA_TIMEOUT = float(os.environ.get("OLLAMA_TRANSLATE_TIMEOUT", "90"))

GLOSSARY = (
    "常用译名/保留原名：D&D=龙与地下城；Dungeons & Dragons=龙与地下城；Pathfinder=开拓者；"
    "Call of Cthulhu=克苏鲁的呼唤；Dungeon Crawl Classics=DCC；OSR=老派复兴；"
    "GM=主持人；Keeper=守秘人；Player=玩家；one-shot=一次性团；campaign=战役；adventure=冒险模组；"
    "supplement=扩展规则；sourcebook=资料集；VTT=虚拟桌面；DriveThruRPG / DMs Guild / Storytellers Vault / "
    "itch.io / Kickstarter / Humble Bundle / Bundle of Holding 保持原名。"
)

PROMPT = (
    "你是 TRPG（跑团）资料翻译器。把下面标题或摘要翻译成简体中文，使用跑团圈通行译名；"
    "专有系统名、模组名、作者名、平台名可保留原文或音译并在括号附原名。只输出译文，不要解释、不要加引号。\n"
    + GLOSSARY + "\n\n文本：\n{text}"
)


def _ensure_table(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS translations ("
        "cache_key TEXT PRIMARY KEY, source_text TEXT, target TEXT, "
        "translated TEXT, provider TEXT, created_at TEXT)"
    )
    conn.commit()


def _cache_key(text: str, target: str) -> str:
    return hashlib.sha1((target + "|" + text).encode("utf-8")).hexdigest()


def _ollama(text: str, timeout: float = OLLAMA_TIMEOUT) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": PROMPT.format(text=text[:1500]),
        "stream": False,
        "think": False,
        "keep_alive": "5m",
        "options": {"temperature": 0.1, "num_predict": 480},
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
    if not out:
        raise RuntimeError("ollama 返回空译文")
    return out.strip('"').strip()


def translate_text(conn, text: str, target: str = "zh-CN") -> dict:
    """Translate text into target (zh-CN) with local Ollama, using SQLite cache."""
    raw = str(text or "").strip()
    if not raw:
        return {"ok": False, "error": "empty text"}
    raw = raw[:1500]
    target = str(target or "zh-CN").strip() or "zh-CN"
    t0 = time.time()
    try:
        _ensure_table(conn)
        key = _cache_key(raw, target)
        row = conn.execute("SELECT translated, provider FROM translations WHERE cache_key=?", (key,)).fetchone()
        if row and row["translated"]:
            return {"ok": True, "translated": row["translated"], "provider": row["provider"],
                    "cached": True, "elapsed_ms": int((time.time() - t0) * 1000)}
        out = _ollama(raw)
        provider = f"ollama:{OLLAMA_MODEL}"
        conn.execute(
            "INSERT INTO translations(cache_key,source_text,target,translated,provider,created_at) "
            "VALUES(?,?,?,?,?,?) ON CONFLICT(cache_key) DO UPDATE SET translated=excluded.translated, "
            "provider=excluded.provider, created_at=excluded.created_at",
            (key, raw[:400], target, out, provider, time.strftime("%Y-%m-%dT%H:%M:%S%z")),
        )
        conn.commit()
        return {"ok": True, "translated": out, "provider": provider, "cached": False,
                "elapsed_ms": int((time.time() - t0) * 1000)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"translate failed: {type(exc).__name__}: {str(exc)[:160]}"}
