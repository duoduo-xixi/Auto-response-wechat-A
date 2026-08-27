"""加载并合并项目配置（yaml + 环境变量）。"""
from __future__ import annotations

import logging
import os

import yaml

logger = logging.getLogger(__name__)


_DEFAULTS: dict = {
    "llm": {
        "base_url": "https://api.deepseek.com/v1",
        "api_key_env": "LLM_API_KEY",
        "api_key": "",
        "model": "deepseek-chat",
        "temperature": 0.8,
        "max_tokens": 500,
        "timeout": 60,
        "fallback_reply": "我先忙一下，待会儿回你～",
    },
    "wechat": {
        "poll_interval": 0.5,
        "reply_to_groups": False,
        "group_mention_only": True,
        "allowlist": [],
        "blocklist": [],
        "cooldown_seconds": 6,
        "never_reply_keywords": [],
        "max_reply_len": 120,
        "dry_run": False,
    },
    "memory": {
        "max_messages": 20,
        "ttl_seconds": 3600,
        "dir": "data/memory",
    },
    "bot": {
        "name": "小助手",
        "persona_file": "persona_template.md",
        "log_level": "INFO",
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    """递归合并：override 中的值覆盖 base，两者都是 dict 时递归合并。"""
    result = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _resolve_api_key(llm_cfg: dict) -> str:
    key = (llm_cfg.get("api_key") or "").strip()
    if key:
        return key
    env_name = (llm_cfg.get("api_key_env") or "LLM_API_KEY").strip()
    return os.environ.get(env_name, "").strip()


def load_config(path: str | None = None) -> dict:
    """从 yaml 读取配置，未配置项使用默认值；API Key 支持环境变量。"""
    path = path or os.environ.get("AUTO_RESPONSE_CONFIG", "config.yaml")
    cfg = _deep_merge(_DEFAULTS, {})

    candidates = [path]
    if not os.path.exists(path):
        example = "config.example.yaml"
        if os.path.exists(example):
            candidates.append(example)
            logger.warning("未找到配置文件 %s，改用了 %s。请复制为 config.yaml 再编辑。", path, example)

    for candidate in candidates:
        if not os.path.exists(candidate):
            continue
        try:
            with open(candidate, "r", encoding="utf-8") as f:
                user_cfg = yaml.safe_load(f) or {}
            cfg = _deep_merge(cfg, user_cfg)
            break
        except Exception as exc:
            logger.error("解析配置 %s 失败：%s", candidate, exc)

    cfg["llm"]["api_key"] = _resolve_api_key(cfg["llm"])
    return cfg
