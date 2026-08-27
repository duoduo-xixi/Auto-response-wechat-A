"""OpenAI 兼容的对话客户端，可接入任意兼容 base_url 的模型。"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(self, cfg: dict):
        self.base_url = str(cfg.get("base_url", "")).rstrip("/")
        self.api_key = cfg.get("api_key", "")
        self.model = cfg.get("model", "")
        self.temperature = float(cfg.get("temperature", 0.8))
        self.max_tokens = int(cfg.get("max_tokens", 500))
        self.timeout = float(cfg.get("timeout", 60))
        self.fallback = cfg.get("fallback_reply", "")

        if not self.api_key:
            raise ValueError("缺少 LLM API Key，请在环境变量或 config.yaml 中配置。")

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("缺少 openai 库，请先执行: pip install -r requirements.txt") from exc

        self._client = OpenAI(
            base_url=self.base_url or None,
            api_key=self.api_key,
            timeout=self.timeout,
        )

    def generate(self, messages: list[dict]) -> str:
        """返回模型回复；调用失败时返回兜底回复。"""
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            content = (resp.choices[0].message.content or "").strip()
            return content or self.fallback
        except Exception as exc:
            logger.exception("LLM 调用失败：%s", exc)
            return self.fallback
