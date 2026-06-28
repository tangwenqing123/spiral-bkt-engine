# Virtual AI Tutor — Stage 2 升级架构

> 目标：从"一次性输出"升级为"交互式逐概念教学 + BKT 知识追踪"

---

## 核心变化

### 现在 vs 升级后

| 维度 | 现在（Stage 1） | 升级后（Stage 2） |
|------|---------------|-----------------|
| 教学方式 | 一次性输出整章内容 | **逐概念教学**，讲一个问一个 |
| 学生模型 | 无（最多3级） | **BKT知识追踪**，每个知识点独立掌握度 |
| 交互 | 只看不答 | **回答→评估→反馈→下一概念** |
| 进度控制 | 用户手动点"下一课" | **系统判断掌握度达标后自动推进** |

---

## 新增模块

### 1. `bkt_engine.py` — 贝叶斯知识追踪

纯 Python 实现，无外部依赖。

核心逻辑：每个知识点维护一个"已掌握概率"(0→1)，学生答对/答错后更新。

```
知识点"变量"初始掌握度: 30%
学生答对 → 更新为 55%
两次答对 → 更新为 78%
三次答对 → 更新为 92% → 达标（>80%），可学下一知识点
```

### 2. `tutor_engine.py` — 教学引擎

3个核心函数：

| 函数 | 做什么 |
|------|--------|
| `start_session(topic, level)` | 生成大纲→LLM解析为概念列表→初始化BKT→返回session |
| `teach_concept(session)` | LLM生成当前概念的教学内容+出一道测试题 |
| `evaluate_answer(session, concept_id, answer)` | LLM判断对错→BKT更新→返回反馈+推荐下一步 |

### 3. `server.py` — 新增4个API端点

| 端点 | 方法 | 作用 |
|------|------|------|
| `/api/tutor/start` | POST | 创建教学会话 |
| `/api/tutor/teach` | POST | 教学当前概念+出题 |
| `/api/tutor/answer` | POST | 提交答案+评估 |
| `/api/tutor/state` | GET | 获取会话状态 |

**旧端点保留不变**（向后兼容）。

---

## 教学流程

```
用户：输入"Python基础/入门"

POST /api/tutor/start
  → LLM生成大纲
  → LLM解析大纲为概念列表 ["Python是什么","安装环境","第一个程序","变量","数据类型"...]
  → BKT初始化（每个概念掌握度=30%）
  → 返回 session_id + 概念列表

前端：显示概念列表（带进度条）

用户：点击"开始学习"

POST /api/tutor/teach （session_id）
  → LLM讲解当前概念（简短，3-5段）
  → LLM出一道选择题/判断题
  → 返回 {explanation, question, choices}

前端：显示教学内容 → 显示题目

用户：选择答案

POST /api/tutor/answer （session_id, concept_id, answer）
  → LLM判断对错
  → BKT更新掌握度
  → 正确 + 掌握度>80% → 自动推荐下一概念
  → 错误 + 掌握度<80% → 建议再学一次
  → 返回 {correct, feedback, mastery, recommended_action}

前端：显示对错 + 反馈 → 更新进度条 → 自动或手动进入下一概念
```

---

## 不需要改的

- **agent.py** — 保持不动，generate_syllabus 和 generate_lesson 继续用
- **requirements.txt** — BKT纯Python，无需加依赖
- **.env** — 不变
- **旧API** — /api/syllabus 和 /api/lesson 保留

---

## 文件变化清单

| 文件 | 操作 | 说明 |
|------|------|------|
| bkt_engine.py | **新增** | BKT算法，约50行 |
| tutor_engine.py | **新增** | 教学引擎，约120行 |
| server.py | **修改** | 加4个端点，约+40行 |
| static/script.js | **修改** | 加交互UI逻辑，约+150行 |
| static/index.html | **修改** | 加交互式教学区DOM，约+30行 |
| static/style.css | **修改** | 加进度条/答题区样式，约+50行 |

---

## 验证方式

```bash
# 1. 创建会话
curl -s -X POST http://localhost:8080/api/tutor/start \
  -H 'Content-Type: application/json' \
  -d '{"topic":"Python基础","level":"beginner"}'

# 2. 获取状态（看概念列表）
curl -s http://localhost:8080/api/tutor/state?session_id=xxx

# 3. 教学+出题
curl -s -X POST http://localhost:8080/api/tutor/teach \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"xxx"}'

# 4. 提交答案
curl -s -X POST http://localhost:8080/api/tutor/answer \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"xxx","concept_id":"concept_1","answer":"A"}'
```
