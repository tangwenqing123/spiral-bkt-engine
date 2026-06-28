# 给 Claude Code 的指令 — Stage 2 升级

> 读 ARCHITECTURE_V2.md 了解整体设计。按以下步骤逐项实现。

---

## 前置：先读三个文件

1. `agent.py` — 核心引擎，不要改
2. `server.py` — 后端，要加端点
3. `static/script.js` — 前端，要加交互逻辑

---

## Step 1：创建 bkt_engine.py

项目根目录下新建文件。

要求：
- 纯 Python 实现，**不需要任何 pip 安装的依赖**
- 使用 `from __future__ import annotations` 和标准库

```python
"""
BKT (Bayesian Knowledge Tracing) Engine.

Tracks per-concept mastery probability.
"""
from __future__ import annotations


class BKTTracker:
    """Bayesian Knowledge Tracing for per-concept mastery tracking."""

    # Default BKT parameters for each concept
    DEFAULT_PARAMS = {
        "P_init": 0.30,   # Initial mastery probability
        "P_learn": 0.20,  # Learning transition probability
        "P_guess": 0.10,  # Guess probability (correct without knowing)
        "P_slip": 0.10,   # Slip probability (wrong despite knowing)
    }

    # Threshold for considering a concept "mastered"
    MASTERY_THRESHOLD = 0.80

    def __init__(self):
        # {concept_id: P_mastery}
        self._mastery: dict[str, float] = {}

    def init_concept(self, concept_id: str, params: dict | None = None) -> float:
        """Initialize a concept with initial mastery probability."""
        p = params or self.DEFAULT_PARAMS
        self._mastery[concept_id] = p["P_init"]
        return self._mastery[concept_id]

    def update(self, concept_id: str, correct: bool, params: dict | None = None) -> float:
        """
        Update mastery probability after a student answer.

        Args:
            concept_id: The concept being evaluated
            correct: Whether the student answered correctly
            params: Optional per-concept BKT parameters

        Returns:
            Updated mastery probability (0.0 to 1.0)
        """
        p = params or self.DEFAULT_PARAMS
        P_prev = self._mastery.get(concept_id, p["P_init"])

        if correct:
            # P(observed correct)
            P_obs = P_prev * (1 - p["P_slip"]) + (1 - P_prev) * p["P_guess"]
            # Posterior P(mastery | correct)
            P_post = P_prev * (1 - p["P_slip"]) / P_obs if P_obs > 0 else P_prev
        else:
            # P(observed wrong)
            P_obs = P_prev * p["P_slip"] + (1 - P_prev) * (1 - p["P_guess"])
            # Posterior P(mastery | wrong)
            P_post = P_prev * p["P_slip"] / P_obs if P_obs > 0 else P_prev

        # Learning transfer: even after wrong answer, student may learn
        P_new = P_post + (1 - P_post) * p["P_learn"]
        self._mastery[concept_id] = P_new
        return P_new

    def get_mastery(self, concept_id: str) -> float:
        """Get current mastery for a concept."""
        return self._mastery.get(concept_id, 0.0)

    def is_mastered(self, concept_id: str) -> bool:
        """Check if a concept is considered mastered."""
        return self.get_mastery(concept_id) >= self.MASTERY_THRESHOLD

    def get_all_mastery(self) -> dict[str, float]:
        """Get all concept mastery levels."""
        return dict(self._mastery)

    def reset(self):
        """Clear all mastery data."""
        self._mastery = {}
```

**验证：** `python -c "from bkt_engine import BKTTracker; b=BKTTracker(); b.init_concept('test'); print(b.update('test', True)); print(b.is_mastered('test'))"`

---

## Step 2：创建 tutor_engine.py

项目根目录下新建文件。

功能：
- 管理教学会话（session）
- 解析大纲为概念列表
- 生成教学内容+题目
- 评估学生答案

```python
"""
Tutor Engine — manages interactive teaching sessions.

Uses LLM (via agent.py) to teach concepts and generate questions.
Uses BKT (via bkt_engine.py) to track mastery.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime

from agent import generate_syllabus, get_llm
from bkt_engine import BKTTracker
from langchain_core.messages import HumanMessage, SystemMessage


class TutorEngine:
    """Manages interactive teaching sessions with knowledge tracing."""

    def __init__(self):
        self.sessions: dict[str, dict] = {}
        self.bkt = BKTTracker()

    def start_session(self, topic: str, level: str = "beginner") -> dict:
        """
        Start a new teaching session.

        1. Generate syllabus
        2. Parse into concept list
        3. Initialize BKT for each concept
        4. Return session info
        """
        # Generate syllabus
        syllabus_text = generate_syllabus(topic, level)

        # Parse concepts from syllabus
        concepts = self._parse_concepts(syllabus_text, topic, level)

        # Create session
        session_id = uuid.uuid4().hex[:8]
        session = {
            "id": session_id,
            "topic": topic,
            "level": level,
            "syllabus": syllabus_text,
            "concepts": concepts,
            "current_index": 0,
            "current_question": None,
            "history": [],
            "created_at": datetime.now().isoformat(),
            "status": "active",
        }

        # Initialize BKT for each concept
        for c in concepts:
            self.bkt.init_concept(c["id"])
            c["mastery"] = self.bkt.get_mastery(c["id"])

        self.sessions[session_id] = session
        return self._build_state(session)

    def teach(self, session_id: str) -> dict:
        """
        Teach the current concept and generate a test question.

        Uses LLM to generate:
        - A brief explanation of the concept
        - A multiple-choice question to test understanding

        Returns:
            {explanation: str, question: str, choices: list, concept: dict}
        """
        session = self._get_session(session_id)
        concept = self._get_current_concept(session)
        if not concept:
            return {"error": "All concepts mastered", "status": "complete"}

        llm = get_llm()
        level_desc = self._level_desc(session["level"])

        prompt = f"""你是一位AI导师。正在教学以下概念：

主题：{session['topic']}
学生水平：{session['level']} - {level_desc}
当前概念：{concept['title']}
概念序号：第{concept['index']}个，共{len(session['concepts'])}个

请按以下JSON格式输出（不要输出其他内容）：
{{
  "explanation": "对概念的简短教学讲解（2-4段，使用生活类比，匹配学生水平）",
  "question": "一道测试学生是否理解本题的单选题",
  "choices": ["A. 选项A", "B. 选项B", "C. 选项C", "D. 选项D"],
  "correct_answer": "A",
  "hint": "如果学生答错，给一个提示引导（不要直接给答案）"
}}

要求：
1. explanation 要简短易懂，用类比
2. question 必须测当前概念的核心理解，不要考边角知识
3. choices 是4个选项的字符串列表，带 A/B/C/D 前缀
4. correct_answer 是正确选项的字母（A/B/C/D）
5. hint 是开放式引导，不是答案"""

        response = llm.invoke([HumanMessage(content=prompt)])
        result = self._parse_llm_json(response.content)

        explanation = result.get("explanation", response.content[:500])
        question = result.get("question", "请解释这个概念")
        choices = result.get("choices", [])
        correct_answer = result.get("correct_answer", "A")
        hint = result.get("hint", "再想想这个概念的核心是什么？")

        question_data = {
            "question": question,
            "choices": choices,
            "correct_answer": correct_answer,
            "hint": hint,
        }
        session["current_question"] = question_data

        return {
            "session_id": session_id,
            "concept": concept,
            "explanation": explanation,
            "question": question_data,
            "concepts": [{"id": c["id"], "title": c["title"], "mastery": self.bkt.get_mastery(c["id"])}
                         for c in session["concepts"]],
            "progress": f"{session['current_index'] + 1}/{len(session['concepts'])}",
        }

    def answer(self, session_id: str, concept_id: str, answer: str) -> dict:
        """
        Evaluate student's answer, update BKT, return feedback.

        Args:
            session_id: Session ID
            concept_id: The concept being tested
            answer: Student's answer (e.g., "A", "B", etc.)

        Returns:
            {correct: bool, feedback: str, mastery: float, mastered: bool,
             recommended_action: str, next_concept: dict or None}
        """
        session = self._get_session(session_id)
        q = session.get("current_question")
        if not q:
            return {"error": "No active question. Call /api/tutor/teach first."}

        correct_answer = q.get("correct_answer", "")
        is_correct = answer.strip().upper() == correct_answer.strip().upper()

        # Update BKT
        mastery = self.bkt.update(concept_id, is_correct)

        # Update concept mastery in session
        for c in session["concepts"]:
            if c["id"] == concept_id:
                c["mastery"] = mastery

        # Record history
        session["history"].append({
            "concept_id": concept_id,
            "answer": answer,
            "correct": is_correct,
            "mastery_after": mastery,
            "timestamp": datetime.now().isoformat(),
        })

        # Determine feedback and next action
        mastered = self.bkt.is_mastered(concept_id)

        if is_correct:
            feedback = "✅ 回答正确！" if mastered else "✅ 回答正确！继续巩固一下。"
        else:
            feedback = f"❌ 答错了。提示：{q.get('hint', '再想想')}"

        if mastered:
            # Advance to next concept
            session["current_index"] += 1
            next_concept = self._get_current_concept(session)
            action = "advance" if next_concept else "complete"
            if action == "complete":
                session["status"] = "completed"
                feedback = "🎉 所有概念已掌握！学习完成。"
            else:
                feedback += f"\n👇 准备学习下一个概念：{next_concept['title']}"
        else:
            next_concept = self._get_current_concept(session)
            action = "retry"

        return {
            "correct": is_correct,
            "feedback": feedback,
            "mastery": mastery,
            "mastered": mastered,
            "recommended_action": action,
            "next_concept": next_concept,
            "concepts": [{"id": c["id"], "title": c["title"], "mastery": self.bkt.get_mastery(c["id"])}
                         for c in session["concepts"]],
            "progress": f"{session['current_index'] + 1}/{len(session['concepts'])}",
        }

    def get_state(self, session_id: str) -> dict:
        """Get current session state."""
        session = self._get_session(session_id)
        return self._build_state(session)

    # ==================== Internal Helpers ====================

    def _get_session(self, session_id: str) -> dict:
        if session_id not in self.sessions:
            raise ValueError(f"Session not found: {session_id}")
        return self.sessions[session_id]

    def _get_current_concept(self, session: dict) -> dict | None:
        idx = session["current_index"]
        if idx >= len(session["concepts"]):
            return None
        return session["concepts"][idx]

    def _parse_concepts(self, syllabus_text: str, topic: str, level: str) -> list[dict]:
        """
        Parse syllabus markdown into a list of concept dicts.
        Uses LLM to extract structured concepts.
        """
        llm = get_llm()
        prompt = f"""从以下教学大纲中提取知识点列表，以JSON数组格式输出（不要输出其他内容）。

大纲：
{syllabus_text}

输出格式：
[
  {{"id": "concept_1", "title": "第一个知识点的简短标题"}},
  {{"id": "concept_2", "title": "第二个知识点的简短标题"}}
]

要求：
- 提取5-10个核心知识点
- 每个知识点是一个独立的可教学单元
- 按大纲中的先后顺序排列
- title要简短（不超过15字）
- id从concept_1开始递增"""
        
        response = llm.invoke([HumanMessage(content=prompt)])
        try:
            concepts = json.loads(response.content)
        except json.JSONDecodeError:
            # Fallback: extract chapter titles with regex
            concepts = []
            lines = syllabus_text.split("\n")
            idx = 0
            for line in lines:
                if re.match(r"^#{1,3}\s+\d+[.、]", line) or re.match(r"^#{1,3}\s+第.+章", line):
                    title = re.sub(r"^#+\s+", "", line).strip()[:15]
                    idx += 1
                    concepts.append({"id": f"concept_{idx}", "title": title})
            if not concepts:
                concepts = [{"id": "concept_1", "title": topic[:15]}]

        # Normalize: assign sequential IDs
        for i, c in enumerate(concepts):
            c["id"] = f"concept_{i + 1}"
            c["mastery"] = BKTTracker.DEFAULT_PARAMS["P_init"]
            c["index"] = i + 1

        return concepts

    def _parse_llm_json(self, text: str) -> dict:
        """Parse JSON from LLM response, handling markdown fences."""
        # Try direct parse
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        # Try extracting from ```json ... ```
        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
        # Try finding { ... }
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
        return {"explanation": text[:500]}

    def _level_desc(self, level: str) -> str:
        descs = {
            "beginner": "零基础入门，不需要任何前置知识",
            "intermediate": "有基础了解，知道基本概念",
            "advanced": "已有扎实基础",
        }
        return descs.get(level, descs["beginner"])

    def _build_state(self, session: dict) -> dict:
        current = self._get_current_concept(session)
        return {
            "session_id": session["id"],
            "topic": session["topic"],
            "level": session["level"],
            "status": session["status"],
            "current_concept": current,
            "progress": f"{session['current_index'] + 1}/{len(session['concepts'])}" if current else f"{len(session['concepts'])}/{len(session['concepts'])}",
            "concepts": [{"id": c["id"], "title": c["title"], "mastery": self.bkt.get_mastery(c["id"])}
                         for c in session["concepts"]],
            "total_concepts": len(session["concepts"]),
            "history_len": len(session["history"]),
        }


# Module-level singleton
engine = TutorEngine()
```

---

## Step 3：修改 server.py

在原有代码基础上加 4 个新的 API 端点。

**在文件末尾、`if __name__` 之前添加：**

```python
# ==================== Stage 2: 交互式教学 API ====================

from pydantic import Field
from tutor_engine import engine


class TutorStartRequest(BaseModel):
    topic: str
    level: str = "beginner"


class TutorTeachRequest(BaseModel):
    session_id: str


class TutorAnswerRequest(BaseModel):
    session_id: str
    concept_id: str
    answer: str


@app.post("/api/tutor/start")
async def tutor_start(req: TutorStartRequest):
    """Start a new interactive teaching session."""
    try:
        result = engine.start_session(req.topic, req.level)
        return result
    except Exception as e:
        return {"error": f"创建会话失败: {str(e)}"}


@app.post("/api/tutor/teach")
async def tutor_teach(req: TutorTeachRequest):
    """Teach the current concept and generate a question."""
    try:
        result = engine.teach(req.session_id)
        return result
    except Exception as e:
        return {"error": f"教学失败: {str(e)}"}


@app.post("/api/tutor/answer")
async def tutor_answer(req: TutorAnswerRequest):
    """Evaluate student answer, update BKT, return feedback."""
    try:
        result = engine.answer(req.session_id, req.concept_id, req.answer)
        return result
    except Exception as e:
        return {"error": f"评估失败: {str(e)}"}


@app.get("/api/tutor/state")
async def tutor_state(session_id: str):
    """Get current session state."""
    try:
        result = engine.get_state(session_id)
        return result
    except Exception as e:
        return {"error": f"获取状态失败: {str(e)}"}
```

---

## Step 4：修改前端

### static/index.html

在 Step 3（课程展示区）后面加一个"交互式教学"功能区。

**在 `<!-- Step 3: 课程内容 -->` 的 section 标签之后添加：**

```html
<!-- Step 4: 交互式教学（Stage 2） -->
<section id="step4" class="card step" style="display:none">
    <div class="step-header">
        <span class="step-num">🎯</span>
        <h2>交互式教学</h2>
        <span id="progress-badge" class="badge">0/0</span>
    </div>
    
    <!-- 知识点进度条 -->
    <div id="concept-progress" class="concept-list"></div>
    
    <!-- 教学内容区 -->
    <div id="explanation-area" class="markdown-body card-inner"></div>
    
    <!-- 答题区 -->
    <div id="question-area" style="display:none">
        <div id="question-text" class="question-text"></div>
        <div id="choices" class="choices"></div>
        <button id="btn-submit" class="btn btn-primary">
            <span class="btn-text">提交答案</span>
        </button>
    </div>
    
    <!-- 反馈区 -->
    <div id="feedback-area" class="feedback" style="display:none"></div>
    
    <!-- 加载 -->
    <div id="loading-teach" class="loading" style="display:none">
        <span class="spinner"></span>
        正在生成教学内容...
    </div>
    
    <!-- 操作按钮 -->
    <div class="actions" id="tutor-actions" style="display:none">
        <button id="btn-next-concept" class="btn btn-primary">继续 →</button>
        <button id="btn-retry" class="btn btn-ghost">再学一次</button>
        <button id="btn-exit-tutor" class="btn btn-ghost">退出教学</button>
    </div>
</section>
```

### static/style.css 追加

```css
/* ===== Stage 2: Interactive Teaching ===== */

.concept-list {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 20px;
}

.concept-item {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 6px 12px;
    border-radius: 8px;
    font-size: 13px;
    border: 1px solid var(--border);
    background: var(--bg-input);
}

.concept-item.active {
    border-color: var(--accent);
    background: var(--accent-glow);
}

.concept-item.done {
    border-color: var(--green);
    opacity: 0.8;
}

.mastery-bar {
    width: 60px;
    height: 6px;
    background: var(--border);
    border-radius: 3px;
    overflow: hidden;
}

.mastery-fill {
    height: 100%;
    background: var(--accent);
    border-radius: 3px;
    transition: width 0.5s ease;
}

.mastery-fill.done {
    background: var(--green);
}

.card-inner {
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 20px;
    margin-bottom: 16px;
}

.question-text {
    font-size: 1.05rem;
    margin-bottom: 16px;
    padding: 12px;
    border-left: 3px solid var(--accent);
    background: rgba(88, 166, 255, 0.05);
    border-radius: 0 var(--radius) var(--radius) 0;
}

.choices {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-bottom: 16px;
}

.choice-btn {
    display: block;
    width: 100%;
    text-align: left;
    padding: 12px 16px;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    color: var(--text);
    font-size: 0.95rem;
    cursor: pointer;
    transition: all 0.2s;
}

.choice-btn:hover {
    border-color: var(--accent);
    background: var(--accent-glow);
}

.choice-btn.selected {
    border-color: var(--accent);
    background: var(--accent-glow);
}

.feedback {
    padding: 16px;
    border-radius: var(--radius);
    margin-bottom: 16px;
    font-size: 0.95rem;
    line-height: 1.6;
}

.feedback.correct {
    background: rgba(63, 185, 80, 0.1);
    border: 1px solid var(--green);
    color: var(--green);
}

.feedback.wrong {
    background: rgba(248, 81, 73, 0.1);
    border: 1px solid var(--red);
    color: var(--red);
}

.feedback.complete {
    background: rgba(163, 113, 247, 0.1);
    border: 1px solid #a371f7;
    color: #a371f7;
}

.loading {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 12px;
    padding: 20px;
    color: var(--text-dim);
}
```

---

## Step 5：修改 static/script.js

在文件末尾（`DOMContentLoaded` 事件内部）追加新的交互式教学逻辑。

**核心新增函数：**

```javascript
    // ===== Stage 2: 交互式教学 =====

    // DOM 引用（追加到 el 对象）
    el.step4 = $('step4');
    el.conceptProgress = $('concept-progress');
    el.explanationArea = $('explanation-area');
    el.questionArea = $('question-area');
    el.questionText = $('question-text');
    el.choices = $('choices');
    el.btnSubmit = $('btn-submit');
    el.feedbackArea = $('feedback-area');
    el.loadingTeach = $('loading-teach');
    el.tutorActions = $('tutor-actions');
    el.btnNextConcept = $('btn-next-concept');
    el.btnRetry = $('btn-retry');
    el.btnExitTutor = $('btn-exit-tutor');
    el.progressBadge = $('progress-badge');

    let tutorSessionId = null;
    let currentConceptId = null;
    let selectedChoice = null;

    // 渲染知识点进度条
    function renderConceptBar(concepts) {
        el.conceptProgress.innerHTML = concepts.map((c, i) => `
            <div class="concept-item ${c.mastery >= 0.8 ? 'done' : (i === concepts.findIndex(x => x.mastery < 0.8) ? 'active' : '')}">
                <span>${c.title}</span>
                <div class="mastery-bar">
                    <div class="mastery-fill ${c.mastery >= 0.8 ? 'done' : ''}" style="width:${Math.round(c.mastery * 100)}%"></div>
                </div>
                <span style="font-size:11px;color:var(--text-dim)">${Math.round(c.mastery * 100)}%</span>
            </div>
        `).join('');
    }

    // 进入交互式教学模式
    async function startInteractiveTeaching() {
        hideError();
        el.loadingTeach.style.display = 'flex';
        
        try {
            const data = await apiPost('/api/tutor/start', {
                topic: state.topic,
                level: state.level
            });
            
            tutorSessionId = data.session_id;
            
            // 隐藏旧步骤，显示新步骤
            showStep(el.step4);
            renderConceptBar(data.concepts);
            el.progressBadge.textContent = data.progress;
            
            // 自动开始第一个概念教学
            await doTeach();
        } catch (err) {
            showError('启动教学失败：' + err.message);
            el.loadingTeach.style.display = 'none';
        }
    }

    // 教学当前概念
    async function doTeach() {
        hideError();
        el.loadingTeach.style.display = 'flex';
        el.questionArea.style.display = 'none';
        el.feedbackArea.style.display = 'none';
        el.tutorActions.style.display = 'none';
        el.explanationArea.innerHTML = '';

        try {
            const data = await apiPost('/api/tutor/teach', { session_id: tutorSessionId });
            
            if (data.status === 'complete') {
                el.explanationArea.innerHTML = '<h2>🎉 学习完成！</h2><p>所有概念已掌握。</p>';
                el.loadingTeach.style.display = 'none';
                return;
            }
            
            currentConceptId = data.concept.id;
            
            // 显示教学内容
            el.explanationArea.innerHTML = renderMarkdown(data.explanation);
            renderConceptBar(data.concepts);
            el.progressBadge.textContent = data.progress;
            
            // 显示题目
            el.questionText.textContent = data.question.question;
            el.choices.innerHTML = data.question.choices.map(c => `
                <button class="choice-btn" data-value="${c.charAt(0)}">${c}</button>
            `).join('');
            
            // 绑定选项事件
            el.choices.querySelectorAll('.choice-btn').forEach(btn => {
                btn.addEventListener('click', function() {
                    el.choices.querySelectorAll('.choice-btn').forEach(b => b.classList.remove('selected'));
                    this.classList.add('selected');
                    selectedChoice = this.dataset.value;
                    el.btnSubmit.disabled = false;
                });
            });
            
            el.loadingTeach.style.display = 'none';
            el.questionArea.style.display = 'block';
            el.btnSubmit.disabled = true;
            el.btnSubmit.onclick = doAnswer;
            
        } catch (err) {
            showError('教学失败：' + err.message);
            el.loadingTeach.style.display = 'none';
        }
    }

    // 提交答案
    async function doAnswer() {
        if (!selectedChoice) {
            showError('请先选择一个答案');
            return;
        }
        
        hideError();
        el.btnSubmit.disabled = true;
        el.btnSubmit.textContent = '评估中...';

        try {
            const data = await apiPost('/api/tutor/answer', {
                session_id: tutorSessionId,
                concept_id: currentConceptId,
                answer: selectedChoice
            });
            
            // 显示反馈
            const feedbackClass = data.correct ? 'correct' : (data.recommended_action === 'complete' ? 'complete' : 'wrong');
            el.feedbackArea.className = `feedback ${feedbackClass}`;
            el.feedbackArea.textContent = data.feedback;
            el.feedbackArea.style.display = 'block';
            
            // 更新进度条
            renderConceptBar(data.concepts);
            el.progressBadge.textContent = data.progress;
            
            // 显示操作按钮
            el.tutorActions.style.display = 'flex';
            
            if (data.recommended_action === 'advance') {
                el.btnNextConcept.style.display = 'inline-flex';
                el.btnRetry.style.display = 'none';
                el.btnNextConcept.onclick = doTeach;
            } else if (data.recommended_action === 'complete') {
                el.btnNextConcept.style.display = 'none';
                el.btnRetry.style.display = 'none';
                el.tutorActions.innerHTML = '<button class="btn btn-primary" onclick="document.getElementById(\'btn-reset\').click()">🏁 完成</button>';
            } else {
                el.btnNextConcept.style.display = 'none';
                el.btnRetry.style.display = 'inline-flex';
                el.btnRetry.onclick = doTeach;
            }
            
        } catch (err) {
            showError('评估失败：' + err.message);
        } finally {
            el.btnSubmit.disabled = false;
            el.btnSubmit.textContent = '提交答案';
        }
    }

    // 修改"开始教学"按钮事件
    // 在原有 btnStart 事件监听中，改成启动交互式教学
    // 保留 btnNext 的旧版功能不变

    // 注册事件
    el.btnReset.addEventListener('click', () => {
        tutorSessionId = null;
        currentConceptId = null;
        selectedChoice = null;
    });
```

**重要：** 把原来 `el.btnStart.addEventListener('click', () => startLesson(1));` 这行改为：
```javascript
el.btnStart.addEventListener('click', startInteractiveTeaching);
```

保留 `btnNext` 的旧版功能不变（向后兼容）。

---

## Step 6：验证

按以下顺序逐一测试：

### 测试 1：创建会话
```bash
curl -s -X POST http://localhost:8080/api/tutor/start \
  -H 'Content-Type: application/json' \
  -d '{"topic":"Python基础","level":"beginner"}'
```
期望：返回 session_id + concepts[]（5-10个概念，每个有 title + mastery=0.3）

### 测试 2：教学+出题
```bash
curl -s -X POST http://localhost:8080/api/tutor/teach \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"上面的session_id"}'
```
期望：返回 explanation + question(含4个选项) + correct_answer

### 测试 3：答对
```bash
curl -s -X POST http://localhost:8080/api/tutor/answer \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"xxx","concept_id":"concept_1","answer":"A"}'
```
期望：correct=true, mastery>0.3, recommended_action="advance"或"retry"

### 测试 4：答错
```bash
curl -s -X POST http://localhost:8080/api/tutor/answer \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"xxx","concept_id":"concept_1","answer":"C"}'
```
期望：correct=false, mastery<答对时的值, recommended_action="retry"

---

## 不能做的事

1. **不要改 agent.py 的 generate_syllabus 和 generate_lesson 函数**
2. **不要改 .env 文件**
3. **不要加 pip 依赖** — BKT 纯 Python，不需要任何新包
4. **不要删旧 API 端点** — /api/syllabus 和 /api/lesson 必须保留
5. **不要加数据库** — 所有 session 存储在内存中
