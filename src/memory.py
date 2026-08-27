"""每个联系人独立的滚动对话记忆，持久化到本地 JSON。"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time

logger = logging.getLogger(__name__)


class ChatMemory:
    def __init__(self, cfg: dict, memory_dir: str | None = None):
        self.max_messages = int(cfg.get("max_messages", 20))
        self.ttl = int(cfg.get("ttl_seconds", 3600))
        self.dir = memory_dir or cfg.get("dir", "data/memory")
        os.makedirs(self.dir, exist_ok=True)
        self._lock = threading.Lock()

    def _file(self, who: str) -> str:
        digest = hashlib.md5(who.encode("utf-8")).hexdigest()
        return os.path.join(self.dir, f"{digest}.json")

    def _load(self, who: str) -> list[dict]:
        path = self._file(who)
        if not os.path.exists(path):
            return []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception as exc:
            logger.warning("读取记忆 %s 失败：%s", who, exc)
            return []

    def _save(self, who: str, data: list[dict]) -> None:
        try:
            with open(self._file(who), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as exc:
            logger.warning("保存记忆 %s 失败：%s", who, exc)

    def get_context(self, who: str) -> list[dict]:
        """返回符合 OpenAI messages 格式、未过期的上下文。"""
        with self._lock:
            raw = self._load(who)
        context: list[dict] = []
        now = time.time()
        for item in raw:
            if self.ttl > 0 and now - item.get("ts", 0) > self.ttl:
                continue
            role = item.get("role")
            if role not in ("user", "assistant"):
                continue
            content = item.get("content", "")
            if not content:
                continue
            context.append({"role": role, "content": content})
        return context

    def add(self, who: str, role: str, content: str) -> None:
        with self._lock:
            raw = self._load(who)
            raw.append({"role": role, "content": content, "ts": time.time()})
            if self.max_messages > 0 and len(raw) > self.max_messages:
                raw = raw[-self.max_messages :]
            self._save(who, raw)
