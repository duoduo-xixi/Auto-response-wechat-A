# -*- coding: utf-8 -*-
"""临时：找到并恢复(显示)微信主窗口，便于机器人连接。"""
import ctypes
import time
from ctypes import wintypes


u = ctypes.windll.user32
SW_RESTORE = 9
SW_SHOW = 5


def win_text(h):
    buf = ctypes.create_unicode_buffer(256)
    u.GetWindowTextW(h, buf, 256)
    return buf.value.strip()


def win_class(h):
    buf = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(h, buf, 256)
    return buf.value.strip()


def pid_of(h):
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return pid.value


def rect_of(h):
    r = wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    return r.right - r.left, r.bottom - r.top


import psutil

weixin = set()
for proc in psutil.process_iter(["pid", "name"]):
    if (proc.info["name"] or "").lower() == "weixin.exe":
        weixin.add(proc.info["pid"])

candidates = []


def cb(h, lp):
    if not u.IsWindow(h):
        return True
    p = pid_of(h)
    if p not in weixin:
        return True
    cls = win_class(h)
    title = win_text(h)
    if cls.startswith("Qt51514QWindowIcon") or "Weixin" in title:
        candidates.append((h, cls, title, rect_of(h)))
    return True


WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
u.EnumWindows(WNDENUMPROC(cb), 0)

if not candidates:
    print("NO_CANDIDATE")
    raise SystemExit(0)

# 优先：标题含 Weixin 的 Qt 主窗口；否则取尺寸最大的 Qt 窗口
hwnd = None
for h, cls, title, rect in candidates:
    if "Weixin" in title and cls.startswith("Qt51514QWindowIcon"):
        hwnd = h
        break
if hwnd is None:
    candidates = [(h, c, t, r) for h, c, t, r in candidates if c.startswith("Qt51514QWindowIcon")]
    if candidates:
        hwnd = max(candidates, key=lambda x: x[3][0] * x[3][1])[0]

if not hwnd:
    print("NO_QTWINDOW")
    raise SystemExit(0)

print("choose hwnd=%s" % hwnd)
u.ShowWindow(hwnd, SW_RESTORE)
u.ShowWindow(hwnd, SW_SHOW)
u.SetForegroundWindow(hwnd)
time.sleep(1.0)
print("visible after restore:", bool(u.IsWindowVisible(hwnd)))
print("new size:", rect_of(hwnd))
