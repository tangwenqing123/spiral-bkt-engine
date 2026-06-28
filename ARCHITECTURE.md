# Virtual AI Tutor — 架构文档

> 把 CLI 工具改造成带 Web 界面的交互式 AI 教学应用（给指挥者看的，不是给 Claude Code 的）

---

## 为什么要加 Web 界面

原有 CLI 版本的缺点：
- 每次跑完就结束，不能交互
- 不能看到 Markdown 格式渲染的效果
- 使用门槛高（需要开终端输命令）

改造后：
- 浏览器打开就能用
- Markdown 内容美化显示，代码高亮
- 支持逐课教学，交互式学习

---

## 整体架构

```
┌──────────┐    HTTP/JSON    ┌──────────────┐    调用      ┌──────────────────┐
│  Browser │  ◄───────────►  │  FastAPI     │  ◄───────  │  agent.py        │
│ (static) │    POST /api/   │  server.py   │             │  (LangGraph)     │
└──────────┘                 └──────────────┘             │                  │
                                                           │  ├ syllabus()    │
                                                           │  ├ lesson()      │
                                                           │  └ → DeepSeek    │
                                                           └──────────────────┘
```

### 三层

| 层 | 文件 | 职责 |
|---|------|------|
| **核心引擎** | `agent.py` | LangGraph 状态机，调用 DeepSeek 生成教学大纲和课程内容 |
| **API 层** | `server.py` | FastAPI 后端，接收前端请求，调用 agent 核心函数返回 JSON |
| **展示层** | `static/` | 纯静态 HTML+CSS+JS，rendered Markdown 展示，用户交互 |

### 数据流

```
用户输入"Python基础/beginner"
  → POST /api/syllabus → generate_syllabus(topic, level)
    → LLM 生成教学大纲（5-8章）
    → 返回 Markdown 字符串
  → 前端渲染显示大纲

用户点"开始教学"
  → POST /api/lesson → generate_lesson(topic, level, syllabus, 1)
    → LLM 按大纲第一章生成教学内容
    → 返回 Markdown 字符串
  → 前端渲染显示课程内容（含代码高亮）

用户点"下一课"
  → POST /api/lesson → generate_lesson(topic, level, syllabus, N+1)
  → 循环...
```

---

## 关键设计决策

### 1. 为什么 agent.py 要抽出纯函数而不是保留 main()

| 方案 | 问题 |
|------|------|
| 在 server.py 里 subprocess 调 `python agent.py` | 每次启动一个新进程，巨慢，无法传参 |
| 直接 import 后调 `main()` | main() 里有 print+argparse，无法复用 |
| ✅ **抽成 `generate_syllabus()` 和 `generate_lesson()`** | 纯函数返回字符串，server.py import 后直接调用 |

### 2. 为什么用纯静态前端而不是 Jinja2 模板

- 前后端分离：前端的改动不影响后端逻辑
- 部署简单：所有静态文件挂载一次即可
- 未来如果要做 SPA，这套架构可以直接对接

### 3. 为什么不做数据库/会话管理

当前是 MVP 阶段，每个请求独立调用 LLM。用户输入的 topic/level/syllabus 通过前端 JS 变量保存，每次请求携带到后端。

**未来可以加**：SQLite 保存会话历史，Redis 缓存大纲结果避免重复请求。

---

## API 规格

### POST /api/syllabus

请求：
```json
{"topic": "Python基础", "level": "beginner"}
```

响应：
```json
{"syllabus": "## 第一章：...\n\n### 核心知识点\n- ..."}
```

### POST /api/lesson

请求：
```json
{
  "topic": "Python基础",
  "level": "beginner",
  "syllabus": "## 第一章：...（上一步返回的大纲）",
  "lesson_number": 1
}
```

响应：
```json
{"lesson": "### 什么是Python？\n\nPython是一种高级编程语言..."}
```

---

## 文件职责对照

| 文件 | 该做什么 | 不该做什么 |
|------|---------|-----------|
| `agent.py` | LangGraph 逻辑、LLM 调用、生成文本 | 不负责网络、不负责渲染、不 print 业务内容 |
| `server.py` | API 路由、CORS、静态文件挂载 | 不包含任何教学业务逻辑 |
| `static/index.html` | 页面结构、布局 | 不含 JS 逻辑、不含 API 地址硬编码 |
| `static/style.css` | 视觉样式、深色主题、响应式 | 不控制交互逻辑 |
| `static/script.js` | 事件绑定、fetch API、DOM 操作 | 不包含样式、不包含 HTML 结构 |
| `.env` | API Key 配置 | 不被版本控制（已 gitignore） |
| `requirements.txt` | 依赖声明 | pip install 时自动安装 |

---

## 启动方式

```bash
# 一次设置
pip install -r requirements.txt

# 每次启动
python server.py

# 浏览器打开
# http://localhost:8000
```

---

## 备忘：给 Claude Code 的一次性指令

把 `PROMPT_CLAUDE.md` 完整贴给 Claude Code，它包含了所有改动细节、代码模板、避免的坑。不需要额外解释，直接贴就行。

验证通过后，你再检查：
1. 前端页面美观度是否够
2. API 响应是否报错
3. `.env` 变量名问题是否已修复
