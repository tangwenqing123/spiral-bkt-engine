"""
Tutor Engine — 交互式教学引擎

管理整个教学会话的生命周期：生成大纲、提取知识点、教学、出题、评估、追踪掌握度。

使用方式:
    from tutor_engine import TutorEngine, engine
    e = TutorEngine()
    session = e.start_session("Python基础", "beginner")
    lesson = e.teach(session["session_id"])
    result = e.answer(session["session_id"], lesson["concept_id"], "A")
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from agent import generate_syllabus, get_llm, LEVEL_DESCRIPTIONS
from bkt_engine import BKTTracker
from storage import save_session, record_answer
from langchain_core.messages import HumanMessage, SystemMessage


# ==================== Session Data Model ====================
#
# session = {
#     "session_id": str,
#     "topic": str,
#     "level": str,
#     "user_id": str,
#     "syllabus": str,
#     "concepts": [{"concept_id": str, "name": str, "description": str, "dependency_ids": list}],
#     "mastery": {concept_id: float},
#     "current_index": int,
#     "total_concepts": int,
#     "status": "in_progress" | "completed",
#     "created_at": str,
#     "updated_at": str,
#     "_bkt": BKTTracker (transient, not serialized),
#     "_quiz_cache": {concept_id: {"correct_answer": str, "explanation": str}} (transient)
# }


class TutorEngine:
    """交互式教学引擎 — 管理会话生命周期 + BKT 知识追踪。"""

    def __init__(self):
        self._sessions: dict[str, dict] = {}

    # ============================================================
    # Public API — 与任务规范一致的方法名
    # ============================================================

    def start_session(self, topic: str, level: str = "beginner",
                      user_id: str = "anonymous") -> dict:
        """
        开始新的学习会话。
        调 LLM 生成大纲 → 解析为概念列表 → 初始化 BKT → 返回 session。

        Args:
            topic: 学习主题
            level: 学习水平 (beginner/intermediate/advanced)
            user_id: 用户 ID (可选)

        Returns:
            会话信息 dict，包含:
            - session_id, topic, level, concepts, mastery, syllabus
        """
        session_id = str(uuid.uuid4())[:8]

        # 1. 生成教学大纲
        syllabus = generate_syllabus(topic, level)

        # 2. 从大纲中提取知识点列表
        concepts = self._extract_concepts(topic, level, syllabus)

        # 3. 初始化 BKT
        bkt = BKTTracker()
        mastery = {}
        for c in concepts:
            mastery[c["concept_id"]] = bkt.get_mastery(c["concept_id"])

        # 4. 构建会话
        session = {
            "session_id": session_id,
            "topic": topic,
            "level": level,
            "user_id": user_id,
            "syllabus": syllabus,
            "concepts": concepts,
            "mastery": mastery,
            "current_index": 0,
            "total_concepts": len(concepts),
            "status": "in_progress",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "_bkt": bkt,
            "_quiz_cache": {},
        }

        self._sessions[session_id] = session

        # 持久化会话（V3 重写时丢失的缝，2026-12-21 接回；失败不阻断主流程）
        self._persist(session)

        # 返回公开数据
        return self._public_session(session)

    def teach_concept(self, session_or_id: str | dict) -> dict:
        """
        教学当前概念：调 LLM 生成教学内容 + 出一道选择题。

        Args:
            session_or_id: 会话 ID 或 会话 dict

        Returns:
            教学内容 dict，包含:
            - concept_id, concept_name, explanation, question, choices,
              correct_answer, mastery, current_index, total_concepts
        """
        session = self._resolve_session(session_or_id)
        if not session:
            return {"error": "session not found"}

        if session["status"] == "completed":
            return {"error": "session already completed"}

        idx = session["current_index"]
        if idx >= len(session["concepts"]):
            session["status"] = "completed"
            return {"error": "all concepts completed"}

        concept = session["concepts"][idx]
        concept_id = concept["concept_id"]
        concept_name = concept["name"]

        # 调用 LLM 生成讲解 + 选择题
        quiz_data = self._generate_quiz(
            topic=session["topic"],
            level=session["level"],
            concept_name=concept_name,
            concept_desc=concept.get("description", ""),
        )

        # 缓存正确答案和解析
        session["_quiz_cache"][concept_id] = {
            "question": quiz_data.get("question", ""),
            "correct_answer": quiz_data["correct_answer"],
            "explanation_full": quiz_data.get("answer_explanation", ""),
        }
        session["updated_at"] = datetime.now().isoformat()

        mastery = session["_bkt"].get_mastery(concept_id)

        return {
            "session_id": session["session_id"],
            "concept_id": concept_id,
            "concept_name": concept_name,
            "explanation": quiz_data["explanation"],
            "question": quiz_data["question"],
            "choices": quiz_data["choices"],
            "correct_answer": quiz_data["correct_answer"],
            "hint": quiz_data.get("hint", ""),
            "mastery": mastery,
            "current_index": idx,
            "total_concepts": session["total_concepts"],
        }

    def evaluate_answer(self, session_or_id: str | dict,
                        concept_id: str, answer: str) -> dict:
        """
        评估答案：判断对错 → 更新 BKT → 返回反馈 + 推荐下一步。

        Args:
            session_or_id: 会话 ID 或 会话 dict
            concept_id: 知识点 ID
            answer: 学生答案 (如 "A", "B")

        Returns:
            评估结果 dict，包含:
            - correct, correct_answer, feedback, mastery, is_mastered,
              recommended_action, current_index, total_concepts
        """
        session = self._resolve_session(session_or_id)
        if not session:
            return {"error": "session not found"}

        # 从缓存获取正确答案（未 teach 过该概念时明确报错，绝不退回默认值判卷）
        cache = session["_quiz_cache"].get(concept_id)
        if not cache or "correct_answer" not in cache:
            return {"error": "quiz not found; call teach first"}
        correct_answer = cache["correct_answer"]
        answer_explanation = cache.get("explanation_full", "")

        is_correct = answer.strip().upper() == correct_answer.strip().upper()

        # 更新 BKT（记录更新前掌握度，供答题历史使用）
        bkt = session["_bkt"]
        mastery_before = bkt.get_mastery(concept_id)
        bkt.update(concept_id, is_correct)
        mastery = bkt.get_mastery(concept_id)
        is_mastered = bkt.is_mastered(concept_id)

        # 更新会话掌握度记录
        session["mastery"][concept_id] = mastery
        session["updated_at"] = datetime.now().isoformat()

        # 答题历史入账（进度/掌握度随后由 _persist 统一落库，保证索引推进后落的是最终态）
        record_answer({
            "session_id": session["session_id"],
            "user_id": session.get("user_id", "anonymous"),
            "concept_id": concept_id,
            "question": cache.get("question", ""),
            "correct_answer": correct_answer,
            "user_answer": answer,
            "is_correct": is_correct,
            "mastery_before": mastery_before,
            "mastery_after": mastery,
        })

        # 生成反馈
        if is_correct:
            feedback = f"回答正确！{answer_explanation}".strip()
            if is_mastered:
                feedback += " 你已经很好地掌握了这个知识点！"
        else:
            feedback = f"回答错误。正确答案是 {correct_answer}。{answer_explanation}".strip()

        # 决定下一步
        idx = session["current_index"]
        recommended_action = self._decide_next_action(session, concept_id, is_correct)

        # 如果是继续且当前概念已掌握，前进到下一个概念
        if recommended_action == "continue" and is_mastered:
            next_idx = idx + 1
            if next_idx >= len(session["concepts"]):
                session["status"] = "completed"
                recommended_action = "completed"
            else:
                session["current_index"] = next_idx
        elif recommended_action == "continue":
            # 没掌握但继续前进（也可以设为 retry，这里简单处理为继续）
            next_idx = idx + 1
            if next_idx >= len(session["concepts"]):
                session["status"] = "completed"
                recommended_action = "completed"
            else:
                session["current_index"] = next_idx

        # 持久化：会话落库（必须在索引推进之后，保证库里是最终态；2026-12-22 修正顺序）
        self._persist(session)

        return {
            "session_id": session["session_id"],
            "concept_id": concept_id,
            "correct": is_correct,
            "correct_answer": correct_answer,
            "feedback": feedback,
            "mastery": mastery,
            "is_mastered": is_mastered,
            "recommended_action": recommended_action,
            "current_index": session["current_index"],
            "total_concepts": session["total_concepts"],
            "all_mastery": bkt.get_all_mastery(),
        }

    def get_session_state(self, session_id: str) -> dict:
        """
        获取当前会话进度。

        Args:
            session_id: 会话 ID

        Returns:
            会话状态 dict
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"error": "session not found"}

        return {
            "session_id": session["session_id"],
            "topic": session["topic"],
            "level": session["level"],
            "status": session["status"],
            "current_index": session["current_index"],
            "total_concepts": session["total_concepts"],
            "concepts": session["concepts"],
            "mastery": dict(session["mastery"]),
            "user_id": session["user_id"],
        }

    def resume_session(self, session_data: dict) -> dict:
        """
        反序列化恢复会话。

        Args:
            session_data: 序列化的会话数据 dict

        Returns:
            恢复后的会话信息 dict
        """
        session_id = session_data.get("session_id", str(uuid.uuid4())[:8])

        # 重建 BKT
        bkt = BKTTracker()
        mastery_data = session_data.get("mastery", {})
        for cid, m in mastery_data.items():
            bkt._mastery[cid] = m

        concepts = session_data.get("concepts", [])

        session = {
            "session_id": session_id,
            "topic": session_data.get("topic", ""),
            "level": session_data.get("level", "beginner"),
            "user_id": session_data.get("user_id", "anonymous"),
            "syllabus": session_data.get("syllabus", ""),
            "concepts": concepts,
            "mastery": dict(mastery_data),
            "current_index": session_data.get("current_index", 0),
            "total_concepts": session_data.get("total_concepts", len(concepts)),
            "status": session_data.get("status", "in_progress"),
            "created_at": session_data.get("created_at", datetime.now().isoformat()),
            "updated_at": session_data.get("updated_at", datetime.now().isoformat()),
            "_bkt": bkt,
            # 恢复随会话持久化的 quiz 缓存（teaching_cache 列），否则判卷会退化到默认值
            "_quiz_cache": dict(session_data.get("teaching_cache", {}) or {}),
        }

        self._sessions[session_id] = session

        return {
            "session_id": session_id,
            "concepts": session["concepts"],
            "mastery": session["mastery"],
            "current_index": session["current_index"],
            "total_concepts": session["total_concepts"],
            "status": session["status"],
            "topic": session["topic"],
            "level": session["level"],
        }

    # ============================================================
    # Convenience aliases — 与 server.py 现有调用兼容
    # ============================================================

    def teach(self, session_id: str) -> dict:
        """teach_concept 的别名（兼容 server.py）。"""
        return self.teach_concept(session_id)

    def answer(self, session_id: str, concept_id: str, answer: str) -> dict:
        """evaluate_answer 的别名（兼容 server.py）。"""
        return self.evaluate_answer(session_id, concept_id, answer)

    def get_state(self, session_id: str) -> dict:
        """get_session_state 的别名（兼容 server.py）。"""
        return self.get_session_state(session_id)

    # ============================================================
    # Internal helpers
    # ============================================================

    def _persist(self, session: dict) -> None:
        """把会话公开数据落库（剥离 _bkt/_quiz_cache 瞬态对象）。

        V3 重写 tutor_engine 时丢失了旧版的 save_session 调用，导致
        /api/report、/api/tutor/sessions 等读库端点永远查不到会话；
        2026-12-21 接回。持久化失败不阻断教学主流程（内存态仍在）。
        """
        try:
            public = {k: v for k, v in session.items() if not k.startswith("_")}
            # quiz 缓存随会话持久化（存入 teaching_cache 列）：否则 resume 后判卷
            # 会退化到缓存未命中，进而被默认值接管（2026-12-22 判卷错位 bug 的根因之一）
            public["teaching_cache"] = session.get("_quiz_cache", {})
            save_session(public)
        except Exception:
            pass

    def _resolve_session(self, session_or_id: str | dict) -> dict | None:
        """从 session_id 或 session dict 解析出 session 对象。"""
        if isinstance(session_or_id, dict):
            sid = session_or_id.get("session_id")
            if sid and sid in self._sessions:
                return self._sessions[sid]
            # 如果是外部传入的 session dict，注册一下
            if sid:
                self._sessions[sid] = session_or_id
                return session_or_id
            return None
        return self._sessions.get(session_or_id)

    def _public_session(self, session: dict) -> dict:
        """返回会话的公开信息 dict（不含内部字段）。"""
        return {
            "session_id": session["session_id"],
            "topic": session["topic"],
            "level": session["level"],
            "user_id": session["user_id"],
            "concepts": session["concepts"],
            "mastery": dict(session["mastery"]),
            "syllabus": session["syllabus"],
            "current_index": session["current_index"],
            "total_concepts": session["total_concepts"],
            "status": session["status"],
        }

    def _extract_concepts(self, topic: str, level: str, syllabus: str) -> list[dict]:
        """从大纲中提取知识点列表（使用 LLM 结构化解析）。"""
        llm = get_llm()
        level_desc = LEVEL_DESCRIPTIONS.get(level, LEVEL_DESCRIPTIONS["beginner"])

        messages = [
            SystemMessage(content="""你是一位课程设计师。从给定的教学大纲中提取核心知识点列表。

要求：
1. 提取 5-10 个最重要的知识点
2. 每个知识点要有：name（名称）、description（一句话描述）、concept_id（英文标识符，如 basic_syntax）
3. 知识点按学习顺序排列，有逻辑递进关系
4. 输出严格的 JSON 格式，不要有其他文字
5. JSON 格式：{"concepts": [{"concept_id": "...", "name": "...", "description": "..."}, ...]}
"""),
            HumanMessage(content=f"""主题：{topic}
学习水平：{level}
水平说明：{level_desc}

教学大纲：
{syllabus}

请提取核心知识点列表，输出 JSON。"""),
        ]

        try:
            response = llm.invoke(messages)
            content = response.content.strip()
            # 清理可能的 markdown 代码块标记
            if content.startswith("```"):
                content = content.strip("`")
                if content.startswith("json"):
                    content = content[4:]
                content = content.strip()

            data = json.loads(content)
            concepts = data.get("concepts", [])

            if not concepts:
                raise ValueError("未提取到知识点")

            # 补全 dependency_ids（简单按顺序依赖）
            for i, c in enumerate(concepts):
                if "dependency_ids" not in c:
                    c["dependency_ids"] = [concepts[i - 1]["concept_id"]] if i > 0 else []

            return concepts
        except (json.JSONDecodeError, ValueError, KeyError):
            # 解析失败时回退到简单规则提取
            return self._fallback_extract_concepts(topic, syllabus)

    def _fallback_extract_concepts(self, topic: str, syllabus: str) -> list[dict]:
        """解析失败时的降级方案：从大纲中简单提取章节标题作为知识点。"""
        import re

        concepts = []
        lines = syllabus.split("\n")
        for line in lines:
            line = line.strip()
            # 匹配 # 开头的标题
            match = re.match(r"^#{1,3}\s*(.+)", line)
            if match:
                title = match.group(1).strip()
                # 去掉序号前缀
                title = re.sub(r"^[第\d\s章节课时一二三四五六七八九十\d\.、]+", "", title).strip()
                if title and len(title) > 2:
                    cid = re.sub(r"[^\w]", "_", title.lower())[:30]
                    if not cid:
                        cid = f"concept_{len(concepts)}"
                    concepts.append({
                        "concept_id": cid,
                        "name": title,
                        "description": f"{topic}中的{title}",
                        "dependency_ids": [concepts[-1]["concept_id"]] if concepts else [],
                    })
            if len(concepts) >= 10:
                break

        if not concepts:
            concepts = [
                {"concept_id": "intro", "name": f"{topic}入门",
                 "description": f"{topic}的基本概念介绍", "dependency_ids": []},
                {"concept_id": "advanced", "name": f"{topic}进阶",
                 "description": f"{topic}的深入理解", "dependency_ids": ["intro"]},
            ]

        return concepts

    def _generate_quiz(self, topic: str, level: str,
                       concept_name: str, concept_desc: str) -> dict:
        """调用 LLM 生成教学讲解 + 一道选择题。"""
        llm = get_llm()
        level_desc = LEVEL_DESCRIPTIONS.get(level, LEVEL_DESCRIPTIONS["beginner"])

        messages = [
            SystemMessage(content="""你是一位耐心的导师。为指定知识点生成教学讲解和一道选择题。

要求：
1. explanation: 用通俗易懂的语言讲解这个知识点（150-300字），包含生活例子或类比
2. question: 一道单选题，测试对这个知识点的理解
3. choices: 4个选项（A, B, C, D），每个选项都是完整句子
4. correct_answer: 正确答案的字母（A/B/C/D）
5. answer_explanation: 为什么正确答案是对的（50-100字）
6. hint: 解题提示（不直接给答案）

输出严格 JSON 格式，不要有其他文字。
JSON格式：
{"explanation": "...", "question": "...", "choices": ["A选项", "B选项", "C选项", "D选项"], "correct_answer": "A", "answer_explanation": "...", "hint": "..."}
"""),
            HumanMessage(content=f"""主题：{topic}
知识点：{concept_name}
知识点描述：{concept_desc}
学习水平：{level}
水平说明：{level_desc}

请生成教学讲解和一道选择题，输出 JSON。"""),
        ]

        try:
            response = llm.invoke(messages)
            content = response.content.strip()
            # 清理 markdown 代码块
            if content.startswith("```"):
                content = content.strip("`")
                if content.startswith("json"):
                    content = content[4:]
                content = content.strip()

            data = json.loads(content)
            # 确保字段完整
            data.setdefault("explanation", "")
            data.setdefault("question", "")
            data.setdefault("choices", ["", "", "", ""])
            data.setdefault("correct_answer", "A")
            data.setdefault("answer_explanation", "")
            data.setdefault("hint", "")
            return data
        except (json.JSONDecodeError, KeyError):
            # 降级：生成默认题目
            return {
                "explanation": f"{concept_name}是{topic}中的重要知识点。{concept_desc}",
                "question": f"以下关于{concept_name}的说法，正确的是？",
                "choices": [
                    f"{concept_name}的正确定义",
                    f"{concept_name}的错误理解A",
                    f"{concept_name}的错误理解B",
                    f"{concept_name}的错误理解C",
                ],
                "correct_answer": "A",
                "answer_explanation": f"选项A正确描述了{concept_name}的定义。",
                "hint": "回想一下这个概念的基本定义。",
            }

    def _decide_next_action(self, session: dict, concept_id: str,
                            is_correct: bool) -> str:
        """根据答题结果和掌握度决定下一步动作。"""
        bkt = session["_bkt"]
        mastery = bkt.get_mastery(concept_id)

        idx = session["current_index"]
        total = len(session["concepts"])

        # 如果已是最后一个概念且已掌握，完成
        if idx >= total - 1 and mastery >= 0.8:
            return "completed"

        # 如果已掌握，继续下一个
        if mastery >= 0.8:
            return "continue"

        # 如果答对但还没掌握，继续前进（会在后续复习）
        if is_correct:
            return "continue"

        # 如果答错且掌握度低，可以重试或继续
        if mastery < 0.5:
            return "retry"  # 建议重试

        return "continue"


# Singleton instance
engine = TutorEngine()
