# Virtual AI Tutor — Stage 2.5：会话持久化与继续学习

> 目标：会话数据从内存存储改为 JSON 文件持久化，支持保存进度和继续学习。

---

## 解决的问题

| 问题 | 表现 | 影响 |
|------|------|------|
| 会话只在内存中 | 服务器重启或关闭浏览器，进度全丢 | 无法分多次学完 |
| 没有退出功能 | 学一半只能硬关页面 | 体验差 |
| 没有继续学习 | 每次进来重新生成大纲 | 重复操作 |

---

## 方案设计

### 存储方式

不加数据库，用 **JSON 文件**存储。原因：

| 方案 | 优点 | 缺点 |
|------|------|------|
| 内存（现状） | 速度快 | 重启丢失 ❌ |
| SQLite | 专业 | 多一个依赖 |
| **JSON 文件** ✅ | 零依赖、可视化、易调试 | 适合个人使用无压力 |

### 存储了什么

每个 session 存为一个文件：

```
sessions_db/
├── a1b2c3d4.json        ← session_id 为文件名
├── e5f6g7h8.json
└── ...
```

每个 JSON 文件内容：

```json
{
  "id": "a1b2c3d4",
  "topic": "Python基础",
  "level": "beginner",
  "status": "active",
  "current_index": 3,
  "concepts": [
    {"concept_id": "variable", "name": "变量", "mastery": 0.83},
    {"concept_id": "data_type", "name": "数据类型", "mastery": 0.30},
    ...
  ],
  "history": [...],
  "created_at": "2026-06-13T10:00:00",
  "updated_at": "2026-06-13T10:15:00"
}
```

---

## 新增文件

### storage.py

纯 Python，不需要任何 pip 依赖。只使用 `json` + `os` + `pathlib` 标准库。

3 个函数：

```python
def save_session(session_data: dict) -> None
    """保存会话到 JSON 文件"""

def load_session(session_id: str) -> dict | None
    """读取指定会话，不存在返回 None"""

def list_sessions() -> list[dict]
    """返回所有已保存的会话摘要列表（不含完整 history）"""

def delete_session(session_id: str) -> None
    """删除指定会话文件"""
```

存储目录：项目根目录下 `sessions_db/`，自动创建。

---

## 改动的文件

### tutor_engine.py

在 `start_session()`、`teach()`、`answer()` 三个方法的末尾，每次操作后调用 `save_session()` 自动保存。

在 `__init__` 中，启动时调用 `load_session` 恢复已有会话的 BKT 状态。

### server.py

加 2 个端点：

```
GET /api/tutor/sessions
  返回所有可继续的会话列表（id + topic + progress + created_at）

POST /api/tutor/resume
  接收 {session_id}
  恢复会话状态，返回当前概念 + 教学数据
  相当于 resume = load + teach 的组合
```

### static/script.js

新增交互：

- 页面加载时，调用 `/api/tutor/sessions`
- 如果有已保存的会话，在步骤 1（输入区）下面显示 "继续学习" 卡片列表
- 每个卡片：主题 + 进度（第 N/总共 M 个）+ 上次学习时间 + "继续" 按钮
- 交互式教学界面加 "保存并退出" 按钮
- 点击 "保存并退出" → 回到步骤 1，并刷新会话列表

### static/index.html

在 Step 1 输入区下面加一个区域：

```html
<div id="saved-sessions" style="display:none">
  <h3>📂 继续上次学习</h3>
  <div id="session-list"></div>
</div>
```

在交互式教学区加 "保存并退出" 按钮。

---

## 不修改的文件

- `agent.py` — 不动
- `bkt_engine.py` — 不动
- `requirements.txt` — 不需要新依赖
- `.env` — 不动
