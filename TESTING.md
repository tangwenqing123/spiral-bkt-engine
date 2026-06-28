# 虚拟 AI 导师 — 测试指南

> 4 层测试体系：纯逻辑单元测试 → mock LLM 集成测试 → 手动 curl 验证 → 浏览器验收

---

## 快速开始

```bash
# 运行所有单测（排除需要真实 LLM 的测试）
python -m pytest tests/agents/ tests/test_storage_sqlite.py tests/test_tutor_engine_adapter.py -v

# 运行全部
python -m pytest tests/ -v --ignore=tests/test_tutor_mcp.py

# 指定文件
python -m pytest tests/agents/test_knowledge_tracker.py -v
```

---

## 测试分层

### 第一层：纯逻辑单元测试（55 个）

确定性输入→确定性输出，不调 LLM，不要 mock。

```bash
# 知识追踪（BKT 算法）
pytest tests/agents/test_knowledge_tracker.py -v              # 7 个
pytest tests/agents/test_knowledge_tracker_dynamic.py -v      # 4 个

# 判卷反馈（答案匹配）
pytest tests/agents/test_evaluation.py -v                     # 4 个

# 学生画像（统计逻辑）
pytest tests/agents/test_student_profile.py -v                # 11 个
pytest tests/agents/test_student_profile_sqlite.py -v         # 6 个

# SQLite 存储
pytest tests/test_storage_sqlite.py -v                        # 13 个

# 间隔复习
pytest tests/test_spaced_repetition.py -v                     # 7 个

# 错误检测
pytest tests/test_error_detection.py -v                       # 6 个

# 用户认证
pytest tests/test_auth.py -v                                  # 7 个
```

### 第二层：mock LLM 集成测试（25 个）

验证 Agent 间通信和编排逻辑，LLM 调用用 `unittest.mock` 替代。

```bash
# Agent 基础结构
pytest tests/agents/test_base_agent.py -v                     # 2 个

# 课程设计（mock 大纲生成和知识点提取）
pytest tests/agents/test_curriculum.py -v                     # 6 个

# 教学讲解（mock LLM）
pytest tests/agents/test_teaching.py -v                       # 2 个

# 出题（mock LLM）
pytest tests/agents/test_assessment.py -v                     # 2 个

# Orchestrator 完整流程（mock 所有子 Agent）
pytest tests/agents/test_orchestrator.py -v                   # 12 个

# 知识图谱（mock LLM）
pytest tests/agents/test_knowledge_graph.py -v                # 4 个

# tutor_engine 适配层（mock Orchestrator）
pytest tests/test_tutor_engine_adapter.py -v                  # 7 个
```

### 第三层：手动 curl 验证（每次改动后必做）

启动服务器后用 curl 模拟完整用户流程。

#### 1. 启动服务

```bash
python server.py
```

#### 2. 注册/登录

```bash
# 注册
curl -s -X POST http://localhost:8080/api/auth/register \
  -H "Content-Type: application/json" \
  -d "{\"username\":\"test\",\"password\":\"test123\"}"

# 登录
curl -s -X POST http://localhost:8080/api/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"username\":\"test\",\"password\":\"test123\"}"
```

#### 3. 创建教学会话

```bash
SESSION=$(curl -s -X POST http://localhost:8080/api/tutor/start \
  -H "Content-Type: application/json" \
  -d "{\"topic\":\"Python基础\",\"level\":\"beginner\"}")
echo $SESSION | python -c "import sys,json;d=json.load(sys.stdin);print('session:',d.get('session_id','?')[:12])"
```

#### 4. 教学 + 答题

```bash
SID="<上一步的session_id>"

# 教学
curl -s -X POST http://localhost:8080/api/tutor/teach \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"$SID\"}"

# 答对
curl -s -X POST http://localhost:8080/api/tutor/answer \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"$SID\",\"concept_id\":\"<teach返回的concept_id>\",\"answer\":\"A\"}"

# 答错
curl -s -X POST http://localhost:8080/api/tutor/answer \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"$SID\",\"concept_id\":\"<concept_id>\",\"answer\":\"B\"}"
```

#### 5. 查数据库

```bash
python -c "
import sqlite3
conn = sqlite3.connect('sessions_db/tutor.db')
cur = conn.cursor()
print('=== sessions ===')
for r in cur.execute('SELECT session_id, topic, current_index, status FROM sessions'):
    print(r)
print('=== answers ===')
for r in cur.execute('SELECT concept_id, is_correct FROM answers'):
    print(r)
print('=== profiles ===')
for r in cur.execute('SELECT user_id, total_concepts, overall_mastery_avg, suggested_P_init FROM profiles'):
    print(r)
print('=== reviews ===')
for r in cur.execute('SELECT concept_id, interval_days, error_streak FROM reviews'):
    print(r)
conn.close()
"
```

#### 6. 查看报告

```bash
curl -s "http://localhost:8080/api/report?session_id=$SID" | python -c "
import sys,json
d=json.load(sys.stdin)
s=d['summary']
print(f'掌握度:{s[\"overall_mastery_avg\"]:.1%} 已掌握:{s[\"mastered_count\"]}/{s[\"total_concepts\"]}')
print(f'强项:{len(d[\"strengths\"])} 弱项:{len(d[\"weaknesses\"])}')
"
```

#### 7. 验证要点清单

```markdown
- [ ] 注册成功 → 返回 user_id
- [ ] 重复用户名 → 报错
- [ ] 密码错误 → 登录失败
- [ ] 创建会话 → session_id + 概念列表（带依赖关系）
- [ ] 教学 → 讲解+题目+选项+正确答案
- [ ] 答对 → mastery 上升、进度推进
- [ ] 答错 → mastery 下降、进度不动、error_streak+1
- [ ] 3次答错 → 阈值降低(0.6)
- [ ] 5次答错 → warning 字段
- [ ] 全部学完 → status=completed
- [ ] 报告 → summary + concept_breakdown + strengths + weaknesses + knowledge_graph
- [ ] 仪表盘 → 统计卡片 + 活跃会话列表
- [ ] 继续学习 → 恢复上次进度
- [ ] 间隔复习 → 到期复习项显示
```

### 第四层：浏览器验收（阶段性/上线前）

完整用户旅程，每次大版本或上线前做一次。

```markdown
## 浏览器验收清单

### 登录
- [ ] http://localhost:8080 → 自动跳转 /login
- [ ] 注册新用户 → 成功
- [ ] 重复注册 → 提示已存在
- [ ] 密码长度不足6位 → 提示
- [ ] 登录 → 进入仪表盘

### 仪表盘
- [ ] 顶部显示用户名 + 退出按钮
- [ ] 统计卡片（总概念、已掌握、掌握度）
- [ ] 活跃会话列表（初始为空）
- [ ] 新学习表单（可折叠）

### 教学流程
- [ ] 输入主题 → 生成大纲
- [ ] 点击"开始学习" → 进入交互式教学
- [ ] 知识图谱显示（节点颜色随掌握度变化）
- [ ] 待复习区显示（到期概念）
- [ ] 教学讲解显示
- [ ] 出题显示
- [ ] 选择答案 → 提交 → 反馈动画
- [ ] 答对 → 进度条更新、节点变绿
- [ ] 答错 → 反馈红框、掌握度下降

### 间隔复习
- [ ] 答错 → error_streak 增加
- [ ] 3次答错 → 健康警告（黄色）
- [ ] 5次答错 → 警告（红色）+ 暂停建议
- [ ] 重新答对 → 警告消除

### 报告页面
- [ ] 查看报告 → 摘要卡片
- [ ] 强弱项分析
- [ ] 概念分解表格
- [ ] 知识图谱
- [ ] 学习趋势图（Chart.js）

### 多主题
- [ ] 创建第二个主题 → 仪表盘显示两个会话
- [ ] 切换继续学习 → 恢复各自进度
- [ ] 退出登录 → 重新登录 → 会话仍在
```

---

## 端口冲突处理

```bash
# 查找占用 8080 的进程
netstat -ano | findstr :8080

# 杀死
taskkill /F /PID <PID>
```

---

## 测试数据文件

| 文件 | 说明 |
|------|------|
| sessions_db/tutor.db | SQLite 数据库（运行测试时自动创建） |
| sessions_db/*.json | 旧 JSON 数据（可删除） |

## 500 错误排查

```bash
# 查看服务器日志
# 前台运行时直接看控制台输出
# 后台运行时：
# 1. 切到前台再跑一次复现
# 2. 检查 storage.py 的 SCHEMA 是否匹配
# 3. 检查 tutor.db 是否存在且可写
```
