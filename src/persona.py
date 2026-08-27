"""加载人设文件并组装成发给大模型的 system prompt。"""
from __future__ import annotations

import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)


def load_persona_text(path: str | None) -> str:
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception as exc:
            logger.error("读取人设文件 %s 失败：%s", path, exc)
    return "你是一个温暖、爱聊天的人。"


def build_system_prompt(bot_name: str, persona_text: str, now: datetime | None = None) -> str:
    now = now or datetime.now()
    date_str = now.strftime("%Y年%m月%d日")
    return f"""你现在是微信好友「{bot_name}」，正在微信上和一个朋友聊天。

# 你的人设
{persona_text}

# 你必须遵守的规则
1. 用中文回复，语气自然、口语化，像真正的朋友聊天，不要像客服或 AI。
2. 每条回复通常控制在 1 到 3 句，短一点，符合微信的聊天节奏。
3. 绝不主动透露自己是 AI、语言模型或程序。
4. 可以偶尔自然地用表情符号，但不要刷屏。
5. 认真回应对方说的话，不要生硬地转移话题。
6. 对方表达负面情绪时，先共情，再考虑要不要给建议。

今天是 {date_str}。"""
