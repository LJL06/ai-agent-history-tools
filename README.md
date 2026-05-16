# AI & Agent 历史记录读取工具

自动读取本机 AI 平台和 Coding Agent 的使用历史，导出为 JSON 和 Markdown。

## 功能

### 1. AI 平台浏览器历史 (`ai_history_reader.py`)

扫描 Chrome / Edge / Firefox 浏览器历史，检测你对以下 AI 平台的访问记录：

ChatGPT、Claude、Gemini、文心一言、通义千问、Kimi、豆包、讯飞星火、智谱清言、Perplexity、Copilot、Mistral、DeepSeek

输出按日期和平台分类的访问链接列表。

### 2. Agent 会话历史 (`agent_history_reader.py`)

读取本地 Coding Agent 的完整对话记录，目前支持：

- **Claude Code** — 解析 `history.jsonl` 和 `projects/` 下的会话文件，提取完整的 Q&A 对话、思考过程、工具调用

计划支持：Cursor、GitHub Copilot、Windsurf、Ollama

## 输出格式

所有生成文件保存在 `output/` 目录：

| 文件 | 用途 |
|------|------|
| `ai_history_*.json` | 供 AI / Agent 读取的结构化数据 |
| `ai_history_*.md` | 按日期和平台分类的浏览记录 |
| `agent_history_*.json` | Agent 会话结构化数据 |
| `agent_history_*.md` | 按日期和 Agent 分类的对话记录，可直接阅读 |

### Markdown 对话示例

```markdown
## 2026-05-13 （周三）

### Claude Code

#### 10:58 — 帮我写一个AHT20传感器的Simulink实验报告

**你：** 帮我写一个AHT20传感器的Simulink实验报告

> *思考：用户需要一份基于Simulink建模的实验报告...*

**AI：** 让我先看看项目目录里有什么文件。

> `[调用]` Bash 列出项目文件

> `[结果]` test1.slx / fix_algorithm.m / AHT20规格书.pdf

**AI：** 现在我开始写实验报告...
```

## 使用方法

```bash
# 读取浏览器 AI 平台历史
python ai_history_reader.py

# 读取 Coding Agent 会话历史
python agent_history_reader.py
```

## 依赖

- Python 3.8+
- 无额外 pip 依赖（仅使用标准库）

## 注意事项

- **浏览器历史**只记录访问过的页面链接和标题，不含实际对话内容。要查看完整对话需点击链接访问对应平台
- **Agent 会话**能提取完整 Q&A 对话内容，但需要对应的 Agent 工具已安装且有历史数据
- Windows 终端如遇中文乱码，脚本已内置 UTF-8 强制输出

## 许可证

MIT
