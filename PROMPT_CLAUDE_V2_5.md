# 给 Claude Code 的指令

先读 ARCHITECTURE_V2_5.md 了解整体设计。

## Step 1：新建 storage.py

项目根目录下新建文件。纯 Python，只用标准库（json/os/pathlib），不加任何 pip 包。

实现4个函数：
- `save_session(session_data)` → 存到 sessions_db/{id}.json
- `load_session(session_id)` → 从 JSON 读取，不存在返回 None
- `list_sessions()` → 返回所有会话摘要（仅 id/topic/progress/时间）
- `delete_session(session_id)` → 删除文件，文件不存在不报错

sessions_db/ 目录自动创建。

## Step 2：改 tutor_engine.py

- 顶部加 `from storage import save_session`
- `start_session()`、`teach()`、`answer()` 三个方法 return 前调用 `save_session(session)` 自动保存

## Step 3：改 server.py

加2个新端点：
- `GET /api/tutor/sessions` → 返回 `list_sessions()`
- `POST /api/tutor/resume` → 接收 `{"session_id"}` → `load_session()` 恢复 BKT 状态 → 返回会话全状态

## Step 4：改 static/index.html

- Step 1 区加"继续学习"区域（初始隐藏）
- Step 4 区加"保存并退出"按钮

## Step 5：改 static/script.js

- 页面加载时调 `/api/tutor/sessions`，有活跃会话则显示"继续学习"列表
- 每个会话卡片可点击"继续学习"，调 resume 后进入交互式教学
- "保存并退出"按钮回到 Step 1

## Step 6：改 static/style.css

加会话卡片样式。

## 验证

1. 教学过程中操作 → sessions_db/ 下生成 JSON
2. 杀服务器重启 → GET /api/tutor/sessions 仍能查到会话
3. 前端刷新页面 → 显示"继续上次学习"卡片 → 点击可恢复

## 不能做的

- 不要改 agent.py、bkt_engine.py
- 不要加 pip 依赖
- 不要用 SQLite，就用 JSON 文件
