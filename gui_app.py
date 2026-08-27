"""微信 AI 陪聊 · 桌面控制面板（Tkinter）。

打开后点“开始自动回复”即可连上微信、只处理配置中指定好友（默认 A）的对话。
实时显示日志，并支持手动发送一条消息。
"""
from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

from dotenv import load_dotenv

from src.config import load_config
from src.llm import LLMClient
from src.memory import ChatMemory
from src.persona import build_system_prompt, load_persona_text
from src.wechat_client import AutoReplyBot


EVENT_PREFIX = "@@EVENT:"


class QueueLogHandler(logging.Handler):
    """把日志均匀地推入线程安全的队列，由主线程统一刷新到界面。"""

    def __init__(self, sink: queue.Queue):
        super().__init__()
        self.sink = sink
        self.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.sink.put(self.format(record))
        except Exception:
            pass


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("微信 AI 陪聊")
        self.q: queue.Queue = queue.Queue()
        self.bot: AutoReplyBot | None = None
        self.target_who: str | None = None
        self.target_disp: str | None = None

        self._build_ui()
        self._setup_logging()
        self._load()
        self._poll()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="状态：").pack(side="left")
        self.status_var = tk.StringVar(value="未连接")
        ttk.Label(top, textvariable=self.status_var, foreground="#0a7a4a").pack(side="left")

        self.topmost_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="置顶", variable=self.topmost_var, command=self._on_topmost).pack(side="left", padx=12)

        self.stop_btn = ttk.Button(top, text="停止", command=self._on_stop, state="disabled")
        self.stop_btn.pack(side="right", padx=4)
        self.start_btn = ttk.Button(top, text="开始自动回复", command=self._on_start)
        self.start_btn.pack(side="right")

        self.log_text = scrolledtext.ScrolledText(self.root, height=16, state="disabled", font=("Consolas", 9))
        self.log_text.pack(fill="both", expand=True, padx=8, pady=4)

        bottom = ttk.Frame(self.root, padding=8)
        bottom.pack(fill="x")
        self.entry = ttk.Entry(bottom)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda _e: self._on_send())
        self.send_btn = ttk.Button(bottom, text="发送给好友", command=self._on_send, state="disabled")
        self.send_btn.pack(side="right", padx=4)

    def _setup_logging(self) -> None:
        handler = QueueLogHandler(self.q)
        handler.setLevel(logging.INFO)
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        root_logger.addHandler(handler)
        # 降低网络/第三方日志噪音
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        logging.getLogger("urllib3").setLevel(logging.WARNING)

    def _load(self) -> None:
        load_dotenv()
        cfg = load_config("config.yaml")
        self.cfg = cfg
        allow = [x for x in cfg["wechat"].get("allowlist") or [] if x]
        self.target_who = allow[0] if allow else None
        self._persona = build_system_prompt(
            cfg["bot"]["name"], load_persona_text(cfg["bot"]["persona_file"])
        )
        self.memory = ChatMemory(cfg["memory"], cfg["memory"]["dir"])
        self.llm = LLMClient(cfg["llm"])
        self.bot = AutoReplyBot(cfg, self.memory, self.llm, self._persona)
        if self.target_who:
            self.send_btn.config(state="normal")

    # --------------------------------------------------------------- 线程安全排队
    def _log_line(self, line: str) -> None:
        self.log_text.config(state="normal")
        self.log_text.insert("end", line + "\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _poll(self) -> None:
        try:
            while True:
                item = self.q.get_nowait()
                if isinstance(item, str) and item.startswith(EVENT_PREFIX):
                    self._handle_event(item[len(EVENT_PREFIX):])
                else:
                    self._log_line(item)
        except queue.Empty:
            pass
        self.root.after(120, self._poll)

    def _handle_event(self, event: str) -> None:
        if event == "started":
            self.status_var.set(f"● 已连接，自动回复中（好友：{self.target_disp or self.target_who}）")
            self.start_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
            self.send_btn.config(state="normal" if self.target_who else "disabled")
        elif event == "stopped":
            self.status_var.set("已停止")
            self.start_btn.config(state="normal")
            self.stop_btn.config(state="disabled")
        elif event == "start_error":
            self.status_var.set("连接失败")
            self.start_btn.config(state="normal")
            self.stop_btn.config(state="disabled")

    # ------------------------------------------------------------------ 行为
    def _on_topmost(self) -> None:
        self.root.attributes("-topmost", self.topmost_var.get())

    def _on_start(self) -> None:
        if self.bot is None or self.target_who is None:
            messagebox.showerror("错误", "未配置监听对象（请检查 config.yaml 的 wechat.allowlist）。")
            return
        self.status_var.set("正在连接微信...")
        self.start_btn.config(state="disabled")

        def work() -> None:
            try:
                self.bot.start()
            except Exception as exc:
                self.q.put(EVENT_PREFIX + "start_error")
                self.q.put(f"[错误] 连接失败：{exc}")
                return
            try:
                self.target_disp = self.bot._display_name(self.target_who)
            except Exception:
                self.target_disp = None
            self.q.put(EVENT_PREFIX + "started")
            self.q.put("已连接微信，开始自动回复。")

        threading.Thread(target=work, daemon=True).start()

    def _on_stop(self) -> None:
        self.status_var.set("正在停止...")

        def work() -> None:
            try:
                self.bot.stop()
            except Exception as exc:
                self.q.put(f"[错误] 停止失败：{exc}")
            self.q.put(EVENT_PREFIX + "stopped")
            self.q.put("已停止自动回复。")

        threading.Thread(target=work, daemon=True).start()

    def _on_send(self) -> None:
        text = self.entry.get().strip()
        if not text or self.bot is None or self.target_who is None:
            return
        self.entry.delete(0, "end")
        self.q.put(f"[手动发送] -> {text}")

        def work() -> None:
            ok = self.bot.manual_send(self.target_who, text)
            self.q.put(f"[手动发送结果] -> {'成功' if ok else '失败'}")

        threading.Thread(target=work, daemon=True).start()

    def _on_close(self) -> None:
        try:
            if self.bot is not None:
                self.bot.stop()
        except Exception:
            pass
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    app = App(root)
    root.protocol("WM_DELETE_WINDOW", app._on_close)
    root.geometry("600x460")
    root.mainloop()


if __name__ == "__main__":
    main()
