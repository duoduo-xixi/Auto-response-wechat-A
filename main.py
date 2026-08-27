"""微信 AI 自动回复入口。"""
from __future__ import annotations

import argparse
import logging
import os

from dotenv import load_dotenv

from src.config import load_config
from src.llm import LLMClient
from src.memory import ChatMemory
from src.persona import build_system_prompt, load_persona_text
from src.wechat_client import AutoReplyBot


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, str(level).upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="微信 AI 自动回复")
    parser.add_argument("--config", default=os.environ.get("AUTO_RESPONSE_CONFIG", "config.yaml"))
    parser.add_argument("--dry-run", action="store_true", help="只打印将要发送的内容，不真的发送")
    args = parser.parse_args(argv)

    load_dotenv()
    cfg = load_config(args.config)
    if args.dry_run:
        cfg["wechat"]["dry_run"] = True

    setup_logging(cfg["bot"]["log_level"])

    bot_name = cfg["bot"]["name"]
    persona_text = load_persona_text(cfg["bot"]["persona_file"])
    system_prompt = build_system_prompt(bot_name, persona_text)

    memory = ChatMemory(cfg["memory"], cfg["memory"]["dir"])
    llm = LLMClient(cfg["llm"])
    bot = AutoReplyBot(cfg, memory, llm, system_prompt)

    bot.start()
    bot.run()


if __name__ == "__main__":
    main()
