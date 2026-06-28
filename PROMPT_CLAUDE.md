# 给 Claude Code 的指令（一次性贴入）

> 把 virtual-ai-tutor 从 CLI 工具改造成带 Web 界面的交互式教学应用

---

## 先修问题

读项目目录下的 `agent.py`、`requirements.txt`、`.env`。

当前 **.env 变量名不匹配**导致项目跑不了：`.env` 里写的是 `DEEPSEEK_API_KEY=xxx`，但代码读的是 `LLM_API_KEY` 或 `OPENAI_API_KEY`。

**修复方案（二选一 A 或 B，我会做 B）**：
- A) 改 `.env`：把 `DEEPSEEK_API_KEY` 改成 `LLM_API_KEY`
- **B) 改 `agent.py`**：在 `get_llm()` 函数里，在现有检查逻辑前加一行 `api_key = api_key or os.getenv("DEEPSEEK_API_KEY")`，让代码兼容三种变量名

**选 B，我在改进 agent.py 时会把这个问题一并修掉。**

---

## 目标架构

```
virtual-ai-tutor/
├── agent.py              # 核心引擎（重构为可导入的函数）
├── requirements.txt      # + fastapi, uvicorn
├── .env                  # 不变
├── ARCHITECTURE.md       # 已有（读它了解设计）
├── server.py             # FastAPI 后端（新增）
└── static/
    ├── index.html        # 前端页面（新增）
    ├── style.css         # 样式（新增）
    └── script.js         # 前端逻辑（新增）
```

不能做的：

1. **不要把项目拆成多文件或包结构** — 保持单文件 agent.py + 单文件 server.py
2. **不要用数据库** — 无状态 API，每次请求重新调用 LLM
3. **不要用前端框架** — 纯 HTML + CSS + JS，不要 React/Vue
4. **不要引入 Jinja2 模板** — FastAPI 直接 serve static 文件
5. **不要动 .env 的结构** — 只需兼容 DEEPSEEK_API_KEY 变量名

---

## 我对你改好后的验证方式

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动后端
python server.py

# 3. 浏览器打开 http://localhost:8000，应看到完整页面
# 4. 输入"Python基础"，选 beginner，点"生成大纲"，应显示 Markdown 大纲
# 5. 点"开始教学"，应显示第一课内容
```

---

## 你要做的工作

### 1. 修复 agent.py（3处改动）

**改动1**：`get_llm()` 兼容 `DEEPSEEK_API_KEY`
```python
# 在第36行，原代码之后插入
api_key = api_key or os.getenv("DEEPSEEK_API_KEY")
```

**改动2**：把核心逻辑从 `main()` 抽成可导入的函数
把 `syllabus_planner()` 和 `lesson_generator()` 的逻辑封装成两个公有函数：

```python
def generate_syllabus(topic: str, level: str) -> str:
    """生成教学大纲，返回 Markdown 字符串"""
    ...

def generate_lesson(topic: str, level: str, syllabus: str, lesson_number: int = 1) -> str:
    """根据大纲生成指定课时的教学内容，返回 Markdown 字符串"""
    ...
```

要求：
- 这两个函数内部调用 `get_llm()` 创建 LLM 实例
- **不要打印到终端（不要 print）** — 只返回字符串，print 交给调用者
- 复用现有的 SystemMessage 模板内容，不需要改 prompt 质量

**改动3**：保留 CLI 入口但简化
保留 `if __name__ == "__main__": main()`，但让 `main()` 调用上面两个新函数来输出，保持向后兼容。

### 2. 创建 server.py（FastAPI 后端）

```python
# server.py
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn
from agent import generate_syllabus, generate_lesson  # 从 agent.py 导入

app = FastAPI(title="Virtual AI Tutor")

# 挂载静态文件
app.mount("/", StaticFiles(directory="static", html=True), name="static")

# --- API 路由 ---

class SyllabusRequest(BaseModel):
    topic: str
    level: str = "beginner"

class LessonRequest(BaseModel):
    topic: str
    level: str = "beginner"
    syllabus: str
    lesson_number: int = 1

@app.post("/api/syllabus")
async def api_syllabus(req: SyllabusRequest):
    syllabus = generate_syllabus(req.topic, req.level)
    return {"syllabus": syllabus}

@app.post("/api/lesson")
async def api_lesson(req: LessonRequest):
    lesson = generate_lesson(req.topic, req.level, req.syllabus, req.lesson_number)
    return {"lesson": lesson}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

**注意**：运行在 `host="0.0.0.0"` 方便局域网访问，`port=8000`。

### 3. 创建 static/index.html（前端页面）

一个三步骤的交互页面：

**布局结构**：
- 顶部：标题 "🎓 AI 导师" + 简短副标题
- Step 1：输入区 — 主题输入框 + 水平下拉框 + "生成大纲"按钮
- Step 2：大纲展示区 — Markdown 渲染的大纲 + "开始教学"按钮
- Step 3：教学内容展示区 — Markdown 渲染的课程内容 + "下一课"按钮

**样式要求**：
- 深色主题（深灰/深蓝背景，白色/浅灰文字），符合 AI 工具的风格
- 响应式，宽屏居中，窄屏全宽
- Markdown 内容用卡片样式展示，代码块用深色背景
- 加载中显示 loading spinner 或 "思考中..." 的提示
- 按钮用渐变/主题色（推荐蓝色渐变）

**交互逻辑**（写在 script.js 中）：
1. 用户输入主题+水平 → 点"生成大纲" → POST `/api/syllabus` → 显示大纲
2. 用户点"开始教学" → POST `/api/lesson`（lesson_number=1）→ 显示第一课
3. 用户点"下一课" → 增加 lesson_number → 再次 POST `/api/lesson` → 显示下一课
4. 所有 API 调用都显示加载状态，防止重复点击

**技术细节**：
- Markdown 渲染用 **marked.js**（CDN 引入，不要 npm）
- 代码高亮用 highlight.js（CDN 引入）
- 不要用 React/Vue，纯原生 JS fetch API
- API 调用失败时显示友好的错误提示

### 4. 更新 requirements.txt

在原有基础上添加：
```
fastapi>=0.110.0
uvicorn>=0.29.0
```

---

## 常见的坑（不要踩）

1. ❌ **不要改 agent.py 的 prompt 模板质量** — 现有的 SystemMessage 内容很好，只改如何导出函数
2. ❌ **不要在 server.py 里重新实现 agent 逻辑** — 从 agent import 函数即可
3. ❌ **不要在 agent.py 里加 print 到函数里** — 让 generate_syllabus/generate_lesson 纯返回字符串
4. ❌ **不要在 agent.py 开头加 `import argparse` 以外的导入** — 要导入的 FastAPI 相关的只在 server.py
5. ✅ 被调用时 `generate_syllabus` 内部调 `get_llm()` 是正常的，每次请求创建一个新实例

---

## 开始

先读 `ARCHITECTURE.md` 了解整体设计，然后按上述步骤逐项实现。每做完一项测试一下，不要全部写完再测。
