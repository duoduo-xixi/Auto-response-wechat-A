# 微信 AI 自动回复（角色扮演）

监听 Windows 版微信 4.x 的消息，接入任意 **OpenAI 兼容**的大模型 API，让模型根据你写的“人设”扮演某个角色，以朋友的身份自动回复。

> ⚠️ **重要提醒（请务必先看）**
> 本项目通过本地数据库 + UI 自动化方式操作微信 4.x 客户端。自动化操作**违反微信的用户协议**，有可能导致账号被限制/封禁。请只用**小号、测试环境**，切勿用于营销、骚扰等行为，风险自负。

---

## 它做了什么

1. 用 `wechatauto`（微信 4.x 复刻版）连接本机正在运行的微信客户端。
2. 监听指定联系人（或开启全局监听所有会话）发来的文本消息。
3. 把「人设 + 最近的聊天记录 + 对方刚说的话」组装成提示词，发给大模型。
4. 拿到回复后，通过微信输入框把内容发回给对方。

可以用来做：陪聊好友、人设/角色扮演、用指定风格回复消息等。

## 工作原理（消息流）

```
微信好友发消息
   → wechatauto 监听（读本地数据库增量）
   → 组装 system prompt（人设） + 最近的对话历史 + 本条消息
   → 调用大模型（OpenAI 兼容 API）
   → 拿到回复
   → wechatauto 用坐标/OCR 把回复输入到微信并发送
```

## 环境要求

- Windows 10/11
- 微信 **4.x**（新版 Weixin 客户端），已登录且窗口保持开启、桌面未被锁屏
- Python **3.9+**（建议 3.11/3.12）

> 本项目的发送走“坐标 + OCR”路线，因此要求微信窗口可见、屏幕已解锁，且首次使用会校准布局。

## 快速开始

### 1. 安装依赖

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
```

### 2. 配置

复制示例配置并编辑：

```bash
copy config.example.yaml config.yaml
```

主要关注这几项：

```yaml
llm:
  base_url: "https://api.deepseek.com/v1"   # 换成你的模型地址
  api_key_env: "LLM_API_KEY"                 # 也可直接填 api_key
  model: "deepseek-chat"

wechat:
  reply_to_groups: false                     # 是否回复群聊
  allowlist: []                              # 只对这些联系人自动回复；留空则监听全部
```

设置 API Key（二选一）：

- 在 `.env` 里写 `LLM_API_KEY=sk-xxx`（从 `.env.example` 复制）；或
- 直接填到 `config.yaml` 的 `llm.api_key`。

### 3. 定制人设

编辑 [persona_template.md](persona_template.md)，把它改成你想扮演的角色和说话风格。想要更具体的效果（比如“毒舌闺蜜”“元气少女”“温柔学长”）就写出这个人的性格、口头禅、语气等。

### 4. 运行

**方式一：桌面控制面板（推荐）**

打开一个小窗口，点一下“开始自动回复”就连上微信、只处理指定好友（默认 A）的对话，并实时显示日志、支持手动发送：

```bash
python gui_app.py
```

也可以双击 `run.bat`。

**方式二：命令行**

先试跑（不真正发送）：

```bash
python main.py --dry-run
```

确认回复内容符合预期后，再去掉 `--dry-run` 真正发送：

```bash
python main.py
```

> `--dry-run` 会打印“将要回复的内容”，但不操作微信窗口，适合先看剧本效果。

## 配置项说明

| 配置 | 说明 |
| --- | --- |
| `llm.base_url` | 任意 OpenAI 兼容地址，如 DeepSeek / Kimi / Qwen / Ollama |
| `llm.api_key_env` | 从哪个环境变量读取 API Key |
| `llm.model` | 模型名，如 `deepseek-chat`、`moonshot-v1-8k` |
| `llm.temperature` | 随机性，越高越发散 |
| `llm.fallback_reply` | 调用失败时的兜底回复 |
| `wechat.poll_interval` | 保留字段（当前由库内部轮询，未直接使用） |
| `wechat.reply_to_groups` | 是否回复群聊 |
| `wechat.group_mention_only` | 群聊只回复 @ 自己的消息 |
| `wechat.allowlist` | 只监听/回复这些联系人（备注或昵称），空则监听全部会话 |
| `wechat.blocklist` | 永不回复的联系人 |
| `wechat.cooldown_seconds` | 同一个聊天的两次自动回复最小间隔（防刷屏/死循环） |
| `wechat.never_reply_keywords` | 含这些关键词的消息不回复 |
| `wechat.max_reply_len` | 回复最大长度（字符），超长截断 |
| `memory.max_messages` | 每个联系人保留多少条上下文 |
| `memory.ttl_seconds` | 上下文过期时间（秒） |
| `bot.name` | 对外身份名，会写进人设和群聊 @ 检测 |
| `bot.persona_file` | 人设提示词文件 |

## 目录结构

```
.
├─ main.py               # 入口
├─ gui_app.py            # 桌面控制面板（点击开关+日志+手动发送）
├─ config.example.yaml   # 配置示例（复制为 config.yaml）
├─ persona_template.md   # 人设/角色提示词
├─ requirements.txt
├─ run.bat
└─ src/
   ├─ config.py           # 配置加载
   ├─ persona.py          # 组装 system prompt
   ├─ memory.py           # 每个联系人的对话记忆
   ├─ llm.py              # OpenAI 兼容客户端
   └─ wechat_client.py    # wechatauto 监听/发送封装
```

## 常见问题

**为什么不用原来的 `wxauto`？**
原版免费 `wxauto` 面向微信 3.9.x，且目前已从 PyPI 下架；你的微信是 4.x（自绘界面），wxauto 无法驱动。本方案改用 `wechatauto-replica`（微信 4.x 复刻版）。

**收不到消息？**
确保微信 4.x 客户端已登录、窗口保持开启、桌面未锁屏。`WeChatDB` 首次读取需要解密本地数据库（约 6 秒），之后为秒级。

**发送偏慢？**
发送走“坐标 + OCR”，每条约 3~10 秒，属于正常现象。建议在 `allowlist` 里只填需要自动回复的人，并调大 `cooldown_seconds` 避免刷屏。

**大模型不回复？**
检查 `config.yaml` 的 `base_url`、`model`、API Key 是否正确，以及网络能否访问该地址。可用 `python main.py --dry-run` 先验证模型调用与剧本效果。

## 免责声明

本项目仅供学习与个人工具使用。请遵守当地法律法规及微信的用户协议，因使用本项目产生的一切后果由使用者自行承担。
