# 微信 AI 自动回复（角色扮演）

> 监听 Windows 版微信 4.x 的消息，对接任意 **OpenAI 兼容**的大模型 API，让模型根据你写的“人设”扮演某个角色，以朋友的身份自动回复。
>
> 本文为项目说明文档，包含功能、架构、目录、配置、使用方式、FAQ 与风险说明。快速上手指南见 [README.md](README.md)。

---

## 1. 项目简介

本项目是一个运行在 **Windows** 上的微信自动化工具。它通过 `wechatauto`（微信 4.x 复刻版，本地库 + UI 自动化）连接本机已登录的微信客户端，监听指定联系人（默认好友 `A`）的来消息，将「人设 + 最近聊天记录 + 对方刚说的话」组装成提示词发送给大模型，再把模型的回复以朋友口吻自动发回。

可以实现：陪聊、角色扮演、以特定风格自动回复消息等。

---

## 2. 功能特性

- **微信 4.x 支持**：适配新版微信（Weixin）自绘界面。
- **角色扮演**：人设写在独立 Markdown 文件，随时可改，重启生效。
- **任意 OpenAI 兼容模型**：配置 `base_url` + `model` 即可，支持 DeepSeek / Kimi / 通义 / Ollama 等。
- **只对指定好友生效**：通过 `wechat.allowlist` 限定，当前默认为好友 `A`（wxid `wxid_n6lxu4bw3b5a22`）。
- **会话记忆**：每个联系人保留独立历史上下文，超时自动过期，支持连贯对话。
- **防刷屏 / 防死循环**：同聊天冷却、跳过自己/系统消息、群聊默认只在被 @ 时回复。
- **试跑模式**：`--dry-run` 只打印“将回复的内容”，不真的发送。
- **桌面控制面板**：`gui_app.py` 提供一键开关、实时日志、手动发送。
- **发送复用优化**：解析显示名后发送，第二次起直接在当前聊天发送、跳过重复搜索。

---

## 3. 工作原理（架构）

```
微信好友发消息
   → wechatauto 监听（读本地数据库增量）
   → 组装 system prompt（人设） + 最近对话历史 + 本条消息
   → 调用大模型（OpenAI 兼容 API）
   → 拿到回复
   → wechatauto 用坐标/OCR 把回复输入到微信并发送
```

**消息处理链路**

| 阶段 | 说明 |
| --- | --- |
| 监听 | 用 `wechatauto.WeChat.AddListenChat / AddListenAll` 注册回调，底层 `db.Listener` 轮询本地加密数据库（SQLCipher 4）增量读取新消息 |
| 组装 | `src/persona.py` 拼 system prompt；`src/memory.py` 取该联系人最近上下文；追加本条消息 |
| 生成 | `src/llm.py` 调用 `chat.completions`（OpenAI 兼容） |
| 发送 | `wechatauto.WeChatGUI.send_msg`：优先 UIA，失败退回坐标 + OCR |
| 过滤 | 跳过自己消息、系统消息、非文本消息、黑名单、冷却期 |

---

## 4. 技术栈与依赖

- Python 3.9+（建议 3.11 / 3.12，64 位）
- 微信 4.x（新版 Weixin 客户端），Windows 10/11
- `wechatauto-replica`（微信 4.x 复刻版，本地数据库 + UIA/坐标/OCR）
- `openai`（OpenAI 兼容 SDK）
- `PyYAML`（配置）、`python-dotenv`（环境变量）
- `requests`（通用 HTTP；预留）

依赖见 [requirements.txt](requirements.txt)。

---

## 5. 目录结构

```
.
├─ main.py               # 命令行入口
├─ gui_app.py            # 桌面控制面板（一键开关 / 日志 / 手动发送）
├─ config.yaml           # 实际配置文件（含密钥设定，已加入 .gitignore）
├─ config.example.yaml   # 配置示例（复制为 config.yaml）
├─ persona_template.md   # 人设 / 角色提示词（你主要改这个）
├─ requirements.txt
├─ run.bat               # 双击启动桌面面板
├─ PROJECT.md            # 项目说明文档
├─ README.md             # 快速上手
└─ src/
   ├─ config.py           # 配置加载与合并（yaml + 环境变量）
   ├─ persona.py          # 组装发给模型的 system prompt
   ├─ memory.py           # 每个联系人独立的滚动对话记忆（本地 JSON）
   ├─ llm.py              # OpenAI 兼容客户端
   └─ wechat_client.py    # wechatauto 监听/发送封装 + 自动回复逻辑
```

---

## 6. 快速开始

### 6.1 环境要求

- Windows 10/11
- 微信 4.x 已登录，且窗口保持开启、桌面未锁屏
- Python 3.9+（建议 3.11 / 3.12）

### 6.2 安装依赖

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
```

> 国内网络建议用镜像源（如上）。原版免费 `wxauto` 已从 PyPI 下架且不兼容微信 4.x，本项目使用 `wechatauto-replica`。

### 6.3 配置

```bash
copy config.example.yaml config.yaml
```

主要修改项：

```yaml
llm:
  base_url: "https://api.deepseek.com/v1"   # 换成你的模型地址
  api_key_env: "LLM_API_KEY"                # 也可直接填 api_key
  model: "deepseek-chat"

wechat:
  allowlist:
    - "wxid_n6lxu4bw3b5a22"                 # 只监听这个好友（示例为好友 A）
```

设置 API Key（二选一）：

- 在 `.env` 写 `LLM_API_KEY=sk-xxx`（从 `.env.example` 复制）；或
- 直接填到 `config.yaml` 的 `llm.api_key`。

### 6.4 运行

**桌面控制面板（推荐）**

```bash
python gui_app.py
```

也可双击 `run.bat`。

**命令行**

```bash
python main.py --dry-run   # 试跑：只打印将回复的内容，不发送
python main.py             # 真实运行：收到好友消息后自动发送
```

---

## 7. 配置详解（config.yaml）

| 配置 | 默认 | 说明 |
| --- | --- | --- |
| `llm.base_url` | `https://api.deepseek.com/v1` | 任意 OpenAI 兼容接口地址 |
| `llm.api_key_env` | `LLM_API_KEY` | 从哪个环境变量读取 Key |
| `llm.api_key` | `""` | 直接写 Key（不推荐，建议用环境变量） |
| `llm.model` | `deepseek-chat` | 模型名 |
| `llm.temperature` | `0.8` | 生成随机性 |
| `llm.max_tokens` | `500` | 单条回复最大 token |
| `llm.timeout` | `60` | 请求超时（秒） |
| `llm.fallback_reply` | `我先忙一下…` | 调用失败时的兜底回复 |
| `wechat.poll_interval` | `0.5` | 保留字段（当前由库内部轮询） |
| `wechat.reply_to_groups` | `false` | 是否回复群聊 |
| `wechat.group_mention_only` | `true` | 群聊只回复 @ 自己的消息 |
| `wechat.allowlist` | `[]` | 只监听/回复这些联系人（备注或 wxid）；空则监听全部 |
| `wechat.blocklist` | `[]` | 永不回复的联系人 |
| `wechat.cooldown_seconds` | `6` | 同聊天两次自动回复最小间隔（防刷屏） |
| `wechat.never_reply_keywords` | `[]` | 含这些关键词的消息不回复 |
| `wechat.max_reply_len` | `120` | 回复最大字符数（超长截断） |
| `memory.max_messages` | `20` | 每个联系人保留多少条上下文 |
| `memory.ttl_seconds` | `3600` | 上下文过期时间（秒） |
| `memory.dir` | `data/memory` | 记忆存储目录 |
| `bot.name` | `小助手` | 对外身份名，用于人设与群聊 @ 检测 |
| `bot.persona_file` | `persona_template.md` | 人设提示词文件 |
| `bot.log_level` | `INFO` | 日志级别 |

---

## 8. 人设定制（给大模型的提示词）

要改的角色只写在一个文件里：**`persona_template.md`**。

常见写法：先一句话定身份，再用列表描述性格、语气、口头禅、边界。

```markdown
你是我多年的闺蜜，嘴毒但心软，说话直接爱怼人，但从来不会真的伤害我。
- 我遇到烂桃花你会毫不留情地吐槽我，但最后一定会站我这边。
- 喜欢用挖苦和损人来关心我。
- 你消息回得快、短句多，偶尔发个无语的表情包。
- 如果你觉得我犯傻，会直接说“你是不是脑子进水了”。
```

**补充说明**：模型最终看到的提示词 = 你写的「人设」 + 代码里固定追加的规则（用中文、回复简短、不暴露自己是 AI、负面情绪先共情等，见 `src/persona.py`）。改完人设后需**重启程序**生效。

---

## 9. 使用方法

### 9.1 CLI

| 命令 | 作用 |
| --- | --- |
| `python main.py` | 真实运行，收到好友消息自动回复 |
| `python main.py --dry-run` | 试跑，只打印将回复的内容，不发送 |
| `python main.py --config <path>` | 指定配置文件 |

### 9.2 桌面控制面板

- **开始自动回复**：连接微信并开始监听（约 6~10 秒）。
- **停止**：暂停自动回复。
- **置顶**：让面板窗口保持在前。
- **日志区**：实时显示来消息、机器人回复、发送结果。
- **手动发送**：输入文字点“发送给好友”，即可直接给 A 发一条。

---

## 10. 模块说明

### src/config.py
加载 `config.yaml`，与内置默认值深度合并；`llm.api_key` 优先从环境变量读取。

### src/persona.py
读取 `persona_template.md`，并注入固定规则、当前日期，生成 system prompt。

### src/memory.py
`ChatMemory`：按联系人（wxid/显示名）维护滚动历史，持久化到 `data/memory/<md5>.json`，可限制条数与过期时间。

### src/llm.py
`LLMClient`：基于 openai SDK，`base_url` + `model` 可配，返回模型回复；失败时返回兜底文本。

### src/wechat_client.py
`AutoReplyBot`：负责
- `start()`：连接微信、注册监听（单好友用 `AddListenChat`，全局用 `AddListenAll`）；
- 消息过滤与自动回复：跳过自己/系统/非文本、黑名单、冷却；
- `_send()`：用**显示名**发送，从而让底库识别“会话已打开”并复用，**第二次起不再重复搜索**；失败回退 wxid；
- `stop()`：停止监听；
- `manual_send()`：手动发送。

---

## 11. 常见问题（FAQ）

**Q：原版 `wxauto` 用不了？**
原版免费 `wxauto` 面向微信 3.9.x，且已从 PyPI 下架；微信 4.x 是自绘界面，wxauto 无法驱动。本项目改用 `wechatauto-replica`。

**Q：收不到消息？**
确保微信 4.x 已登录、窗口开启、桌面未解锁、该联系人未屏蔽。首次读取需解密数据库（约 6 秒），之后为秒级。

**Q：为什么发消息要“搜索/打开会话”？**
底库要确认当前聊天窗口确实是这个会话，首次会搜索打开。本项目已改为用显示名发送，第二次起会复用已打开的会话、跳过搜索，更快。

**Q：为什么偶尔发送失败？**
底库发送走 UIA/坐标+OCR，微信 4.x 自绘界面在部分状态下会偶发定位失败（如 `BoundingRectangle (0,0,0,0)`、`事件无法调用任何订户`）。属已知不稳定，可重试或强制 OCR 兜底。

**Q：模型不回复？**
检查 `base_url`、`model`、API Key 是否正确、网络是否可达；可用 `--dry-run` 先验证模型调用与剧本效果。

**Q：能让不同好友用不同人设吗？**
当前为全局人设。可按需扩展为“按联系人/群组设置不同 persona”。

---

## 12. 已知限制与稳定性说明

- 发送链路（坐标/OCR + UIA）在微信 4.x 上**偶发不稳定**，个别消息可能发送失败。
- 首次打开会话会搜索一次；之后复用已打开会话，但若手动切换到其他聊天，可能需要重新定位（慢但不会发错人）。
- 只处理**文本消息**；图片、表情包、语音、文件默认不回复。
- 需要桌面解锁、微信窗口可见、无顶置窗口遮挡。

---

## 13. 安全与合规声明

本项目通过本地数据库 + UI 自动化方式操作微信客户端，属于**对个人微信的自动化操作**，**违反微信的用户协议**，存在账号被限制/封禁的风险。请：

- 只用**小号、测试环境**；
- 不要用于营销、骚扰、批量等行为；
- 自行承担由此产生的一切后果。

`config.yaml`、`.env` 已加入 `.gitignore`，请勿把 API Key 提交到公共仓库；废弃的 Key 建议在平台侧轮换。

---

## 14. 后续改进方向

- 提高发送稳定性：失败自动重试、强制 OCR 路径、按窗口状态自适应。
- 按联系人/群组设置不同人设。
- 增加 Web 控制面板，方便远程查看/暂停。
- 支持回复图片/表情包（识别后以文字回应）。
- 会话记忆持久化更细粒度（按会话 + 主题）。

---

*文档更新：2026-08-27*
