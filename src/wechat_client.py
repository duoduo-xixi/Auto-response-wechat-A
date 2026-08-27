"""基于 wechatauto（微信 4.x 复刻版）的微信消息监听与自动回复。"""
from __future__ import annotations

import logging
import re
import time

logger = logging.getLogger(__name__)

# 这些会话永不自动回复（例如自己的文件传输助手）
DEFAULT_SKIP = {"filehelper", "文件传输助手"}


def _safe_attr(obj, name, default=""):
    try:
        value = getattr(obj, name, default)
        return value if value is not None else default
    except Exception:
        return default


class AutoReplyBot:
    def __init__(self, cfg: dict, memory, llm, system_prompt: str):
        self.cfg = cfg
        self.wechat_cfg = cfg["wechat"]
        self.memory = memory
        self.llm = llm
        self.system_prompt = system_prompt
        self.last_reply_time: dict[str, float] = {}
        self._name_cache: dict[str, str] = {}
        self._wx = None

    # ------------------------------------------------------------------ 启动
    def start(self) -> bool:
        from wechatauto import WeChat

        try:
            self._wx = WeChat()
        except Exception as exc:
            raise RuntimeError(
                "无法连接微信。请确认：微信 4.x 已登录、窗口保持开启、桌面未锁屏。"
            ) from exc

        allowlist = [x for x in self.wechat_cfg.get("allowlist") or [] if x]
        callback = self._make_callback()

        if allowlist:
            for name in allowlist:
                try:
                    resp = self._wx.AddListenChat(name, callback)
                    logger.info("已监听：%s（%s）", name, self._resp_msg(resp))
                except Exception as exc:
                    logger.warning("监听 %s 失败：%s", name, exc)
        else:
            self._wx.AddListenAll(callback)
            logger.info("已开启全局监听（监听所有会话；私聊自动回复，群聊按配置处理）。")
        return True

    @staticmethod
    def _resp_msg(resp) -> str:
        if isinstance(resp, dict):
            return resp.get("message") or resp.get("status") or "ok"
        return (
            getattr(resp, "message", None)
            or getattr(resp, "status", None)
            or str(resp)
        )

    def _make_callback(self):
        def on_msg(msg, chat):
            try:
                self._handle_message(chat, msg)
            except Exception:
                logger.exception("处理消息时出错")

        return on_msg

    # ------------------------------------------------------------------ 主循环
    def run(self) -> None:
        if self._wx is None:
            raise RuntimeError("请先调用 start()。")
        self._wx.StartListening()
        logger.info("微信 AI 自动回复已启动，按 Ctrl+C 停止。")
        try:
            self._wx.KeepRunning()
        except KeyboardInterrupt:
            logger.info("已停止自动回复。")
        except Exception as exc:
            logger.exception("运行异常：%s", exc)

    def stop(self) -> None:
        """停止监听与自动回复。"""
        if self._wx is None:
            return
        try:
            self._wx.StopListening(remove=True)
        except Exception as exc:
            logger.warning("停止监听失败：%s", exc)

    def manual_send(self, who: str, reply: str) -> bool:
        """手动发送一条消息（走统一的显示名复用逻辑）。"""
        return self._send(who, reply)

    # ------------------------------------------------------------------ 消息处理
    def _handle_message(self, chat, msg) -> None:
        who = _safe_attr(chat, "who") or _safe_attr(chat, "name") or "未知"
        attr = _safe_attr(msg, "attr", "friend")
        mtype = _safe_attr(msg, "type", "base")
        content = (_safe_attr(msg, "content", "") or "").strip()

        if attr == "self":
            return
        if mtype != "text":
            return
        if not content:
            return
        if who in DEFAULT_SKIP:
            return

        if self._is_group(chat):
            if not self.wechat_cfg.get("reply_to_groups"):
                return
            if not self._is_mentioned(content):
                return
            content = self._strip_mention(content)

        if self._should_skip(who, content):
            return
        if self._in_cooldown(who):
            return

        self._reply(chat, who, content)

    def _is_group(self, chat) -> bool:
        try:
            if hasattr(chat, "ChatInfo"):
                info = chat.ChatInfo()
                if info.get("chat_type") == "group":
                    return True
        except Exception:
            pass
        return str(_safe_attr(chat, "who", "")).endswith("@chatroom")

    def _is_mentioned(self, content: str) -> bool:
        if "@" not in content:
            return False
        name = self.cfg["bot"].get("name")
        return (not name) or (name in content)

    def _strip_mention(self, content: str) -> str:
        # 去掉群消息可能的 wxid_xxx: 前缀
        content = re.sub(r"^wxid_[0-9a-zA-Z_]+:\s*\n?", "", content)
        if content.startswith("@"):
            parts = content.split()
            if parts and parts[0].startswith("@"):
                content = content.replace(parts[0], "", 1).strip()
        return content

    def _should_skip(self, who: str, content: str) -> bool:
        blocklist = [x for x in self.wechat_cfg.get("blocklist") or [] if x]
        if who in blocklist:
            return True
        allowlist = [x for x in self.wechat_cfg.get("allowlist") or [] if x]
        if allowlist and who not in allowlist:
            return True
        for keyword in self.wechat_cfg.get("never_reply_keywords") or []:
            if keyword and keyword in content:
                return True
        return False

    # ------------------------------------------------------------------ 回复
    def _reply(self, chat, who: str, content: str) -> None:
        history = self.memory.get_context(who)
        messages = [{"role": "system", "content": self.system_prompt}]
        messages.extend(history)
        messages.append({"role": "user", "content": content})

        reply = self._limit_len(self.llm.generate(messages))
        if not reply:
            logger.info("[%s] 无回复内容，跳过。", who)
            return

        self.memory.add(who, "user", content)
        self.memory.add(who, "assistant", reply)

        if self.wechat_cfg.get("dry_run"):
            logger.info("[DRY] %s -> %s", who, reply)
            return

        if self._send(who, reply):
            self._set_cooldown(who)
            logger.info("[%s] 已回复（%d 字）。", who, len(reply))

    def _display_name(self, who: str) -> str:
        """把 wxid 解析成显示名，供底库识别“会话已打开”并复用，避免重复搜索。"""
        if who in self._name_cache:
            return self._name_cache[who]
        try:
            name = (self._wx._db.get_nickname(who) or "").strip()
        except Exception:
            name = ""
        self._name_cache[who] = name or who
        return self._name_cache[who]

    @staticmethod
    def _is_success(resp) -> bool:
        if bool(getattr(resp, "is_success", False)):
            return True
        if isinstance(resp, dict):
            return str(resp.get("status", "")) in ("成功", "success")
        return False

    def _send(self, who: str, reply: str) -> bool:
        # 用显示名发送：底库据此判断当前会话是否已打开，第二次起直接复用，
        # 不再每次搜索/打开会话。显示名失败时退回 wxid。
        disp = self._display_name(who)
        attempts = (disp, who) if disp != who else (disp,)
        for target in attempts:
            try:
                resp = self._wx._gui.send_msg(reply, target)
                if self._is_success(resp):
                    return True
                logger.warning("发送给 %s 的结果：%s", target, self._resp_msg(resp))
            except Exception as exc:
                logger.error("发送给 %s 失败：%s", target, exc)
        return False

    def _limit_len(self, reply: str) -> str:
        if not reply:
            return reply
        max_len = int(self.wechat_cfg.get("max_reply_len", 120))
        if max_len <= 0 or len(reply) <= max_len:
            return reply
        return reply[:max_len]

    # ------------------------------------------------------------------ 冷却控制
    def _in_cooldown(self, who: str) -> bool:
        cooldown = float(self.wechat_cfg.get("cooldown_seconds", 0))
        if cooldown <= 0:
            return False
        now = time.monotonic()
        return now - self.last_reply_time.get(who, 0) < cooldown

    def _set_cooldown(self, who: str) -> None:
        self.last_reply_time[who] = time.monotonic()
