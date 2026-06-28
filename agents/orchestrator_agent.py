"""
Orchestrator Agent

Coordinates all agents into a complete teaching flow.
"""
from __future__ import annotations
import uuid
from typing import Any

from agents.base_agent import BaseAgent, AgentContext
from agents.curriculum_agent import CurriculumDesignAgent
from agents.teaching_agent import TeachingAgent
from agents.assessment_agent import AssessmentAgent
from agents.evaluation_agent import EvaluationAgent
from agents.knowledge_tracker_agent import KnowledgeTrackerAgent
from agents.student_profile_agent import StudentProfileAgent
import storage


class OrchestratorAgent(BaseAgent):
    """编排 Agent：协调所有 Agent 完成教学流程"""

    name = "orchestrator"
    description = "协调课程设计、教学、评估Agent，完成完整教学流程"

    def __init__(self):
        self._curriculum = CurriculumDesignAgent()
        self._teaching = TeachingAgent()
        self._assessment = AssessmentAgent()
        self._evaluation = EvaluationAgent()
        self._tracker = KnowledgeTrackerAgent()
        self._profile = StudentProfileAgent()
        self._sessions: dict[str, dict] = {}  # {session_id: session_data}

    async def process(self, context: AgentContext) -> AgentContext:
        req = context.request_type

        if req == "start_session":
            await self._start_session(context)
        elif req == "teach":
            await self._teach(context)
        elif req == "answer":
            await self._answer(context)
        elif req == "get_state":
            await self._get_state(context)
        elif req == "restore_session":
            await self._restore_session(context)
        elif req == "analyze_profile":
            await self._analyze_profile(context)
        elif req == "recommend_level":
            await self._recommend_level(context)
        elif req == "get_due_reviews":
            await self._get_due_reviews(context)
        elif req == "get_health":
            await self._get_health(context)
        else:
            context.agent_results[self.name] = {
                "error": f"Unknown request type: {req}"
            }

        return context

    async def _start_session(self, context: AgentContext) -> None:
        """开始新会话：生成大纲 + 初始化知识点 + 初始化追踪器"""
        topic = context.input_data.get("topic", "")
        level = context.input_data.get("level", "beginner")
        user_id = context.input_data.get("user_id", "anonymous")

        storage.create_user(user_id)
        profile = storage.get_profile(user_id) or {}

        # 1. 调用 CurriculumDesignAgent 生成大纲和概念
        curriculum_ctx = AgentContext(
            session_id=context.session_id,
            request_type="generate_syllabus",
            input_data={"topic": topic, "level": level},
        )
        await self._curriculum.process(curriculum_ctx)

        curriculum_result = curriculum_ctx.agent_results.get("curriculum", {})
        syllabus = curriculum_result.get("syllabus", "")
        concepts = curriculum_result.get("concepts", [])

        # 写入知识图谱边：dependency_ids 中的概念是前置概念（source），当前概念是 target
        for concept in concepts:
            concept_id = concept.get("concept_id", "")
            dependency_ids = concept.get("dependency_ids", []) or []
            for dep_id in dependency_ids:
                storage.add_knowledge_edge(topic, dep_id, concept_id)

        # 2. 生成 session_id
        session_id = str(uuid.uuid4())

        # 3. 调用 KnowledgeTrackerAgent 初始化概念（传入画像参数）
        tracker_input = {"concepts": concepts}
        if profile and "suggested_P_init" in profile:
            tracker_input["P_init"] = profile["suggested_P_init"]

        tracker_ctx = AgentContext(
            session_id=session_id,
            request_type="init_concepts",
            input_data=tracker_input,
            state={"current_index": 0, "concepts": concepts},
        )
        await self._tracker.process(tracker_ctx)

        # 4. 保存 session 状态
        self._sessions[session_id] = {
            "session_id": session_id,
            "user_id": user_id,
            "topic": topic,
            "level": level,
            "syllabus": syllabus,
            "concepts": concepts,
            "current_index": 0,
            "status": "in_progress",
            "teaching_cache": {},
        }

        # 获取初始掌握度
        mastery = tracker_ctx.agent_results.get("knowledge_tracker", {}).get("mastery", {})

        # 自动触发学生画像分析
        profile_ctx = AgentContext(
            session_id=session_id,
            request_type="analyze_history",
            input_data={"user_id": user_id},
        )
        await self._profile.process(profile_ctx)
        profile_result = profile_ctx.agent_results.get("student_profile", {})

        context.agent_results[self.name] = {
            "session_id": session_id,
            "concepts": concepts,
            "mastery": mastery,
            "syllabus": syllabus,
            "profile": profile_result,
        }

    async def _teach(self, context: AgentContext) -> None:
        """获取当前概念的教学内容（讲解 + 题目）"""
        session_id = context.input_data.get("session_id", "")

        if session_id not in self._sessions:
            context.agent_results[self.name] = {"error": "Session not found"}
            return

        session = self._sessions[session_id]
        user_id = session.get("user_id", "anonymous")

        if session["status"] == "completed":
            context.agent_results[self.name] = {"error": "Session already completed"}
            return

        # 获取用户画像
        profile = storage.get_profile(user_id) or {}

        # 获取当前概念
        idx = session["current_index"]
        concepts = session["concepts"]

        if idx >= len(concepts):
            session["status"] = "completed"
            context.agent_results[self.name] = {"error": "All concepts completed"}
            return

        current_concept = concepts[idx]

        # 检查是否有到期的复习项（优先复习）
        due_reviews = storage.get_due_reviews(user_id)
        review_concept_id = None
        for review in due_reviews:
            if review["session_id"] == session_id:
                if review["concept_id"] != current_concept["concept_id"]:
                    review_concept_id = review["concept_id"]
                    break

        if review_concept_id:
            for c in concepts:
                if c["concept_id"] == review_concept_id:
                    concept = c
                    break
        else:
            concept = current_concept

        concept_id = concept["concept_id"]

        error_streak = storage.get_error_streak(session_id, concept_id)
        needs_remedial = error_streak >= 3

        mastery_threshold = 0.6 if needs_remedial else 0.8

        if concept_id in session["teaching_cache"]:
            combined = session["teaching_cache"][concept_id]
        else:
            profile_params = {}
            if "suggested_P_init" in profile:
                profile_params["suggested_P_init"] = profile["suggested_P_init"]
            if "suggested_P_learn" in profile:
                profile_params["suggested_P_learn"] = profile["suggested_P_learn"]
            profile_params["mastery_threshold"] = mastery_threshold

            # 1. 调用 TeachingAgent 生成讲解
            teaching_ctx = AgentContext(
                session_id=session_id,
                request_type="teach",
                input_data={"concept": concept, "level": session["level"], "metadata": profile_params},
            )
            await self._teaching.process(teaching_ctx)
            teaching_result = teaching_ctx.agent_results.get("teaching", {})

            # 2. 调用 AssessmentAgent 生成题目
            assessment_ctx = AgentContext(
                session_id=session_id,
                request_type="assess",
                input_data={"concept": concept, "level": session["level"], "metadata": profile_params},
            )
            await self._assessment.process(assessment_ctx)
            assessment_result = assessment_ctx.agent_results.get("assessment", {})

            # 合并结果并缓存
            combined = {
                "explanation": teaching_result.get("explanation", ""),
                "question": assessment_result.get("question", ""),
                "choices": assessment_result.get("choices", []),
                "correct_answer": assessment_result.get("correct_answer", "A"),
                "hint": assessment_result.get("hint", ""),
            }
            session["teaching_cache"][concept_id] = combined

        # 获取当前掌握度
        tracker_ctx = AgentContext(
            session_id=session_id,
            request_type="get_state",
        )
        await self._tracker.process(tracker_ctx)
        mastery = tracker_ctx.agent_results.get("knowledge_tracker", {}).get("mastery", {})

        explanation = combined["explanation"]
        if needs_remedial:
            explanation = "💡 之前答错过，我们再仔细看一下：\n\n" + explanation

        context.agent_results[self.name] = {
            "session_id": session_id,
            "concept_id": concept["concept_id"],
            "concept_name": concept["name"],
            "explanation": explanation,
            "question": combined["question"],
            "choices": combined["choices"],
            "correct_answer": combined["correct_answer"],
            "hint": combined["hint"],
            "mastery": mastery.get(concept["concept_id"], 0.0),  # individual concept mastery
            "all_mastery": mastery,  # full mastery dict
            "current_index": idx,
            "total_concepts": len(concepts),
            "needs_remedial": needs_remedial,
            "error_streak": error_streak,
            "mastery_threshold": mastery_threshold,
            "teaching_cache": session.get("teaching_cache", {}),
        }

    async def _answer(self, context: AgentContext) -> None:
        """提交答案并更新掌握度"""
        session_id = context.input_data.get("session_id", "")
        concept_id = context.input_data.get("concept_id", "")
        user_answer = context.input_data.get("answer", "")

        if session_id not in self._sessions:
            context.agent_results[self.name] = {"error": "Session not found"}
            return

        session = self._sessions[session_id]
        user_id = session.get("user_id", "anonymous")

        # 获取缓存的 teaching 数据
        if concept_id not in session["teaching_cache"]:
            context.agent_results[self.name] = {"error": "Please call teach() first"}
            return

        teaching = session["teaching_cache"][concept_id]
        correct_answer = teaching["correct_answer"]

        # 获取用户画像
        profile = storage.get_profile(user_id) or {}

        # 1. 调用 EvaluationAgent 判卷
        eval_ctx = AgentContext(
            session_id=session_id,
            request_type="evaluate",
            input_data={
                "question": teaching.get("question", ""),
                "correct_answer": correct_answer,
                "user_answer": user_answer,
            },
        )
        await self._evaluation.process(eval_ctx)

        eval_result = eval_ctx.agent_results.get("evaluation", {})
        is_correct = eval_result.get("is_correct", False)

        # 获取更新前的掌握度
        state_before_ctx = AgentContext(session_id=session_id, request_type="get_state")
        await self._tracker.process(state_before_ctx)
        mastery_before = state_before_ctx.agent_results.get("knowledge_tracker", {}).get(
            "mastery", {}
        ).get(concept_id, 0.0)

        # 2. 调用 KnowledgeTrackerAgent 更新掌握度（传入画像参数）
        tracker_input = {"concept_id": concept_id, "is_correct": is_correct}
        if profile and "suggested_P_init" in profile:
            tracker_input["P_init"] = profile["suggested_P_init"]
        if profile and "suggested_P_learn" in profile:
            tracker_input["P_learn"] = profile["suggested_P_learn"]

        tracker_ctx = AgentContext(
            session_id=session_id,
            request_type="update_mastery",
            input_data=tracker_input,
            state={
                "current_index": session["current_index"],
                "concepts": session["concepts"],
            },
        )
        await self._tracker.process(tracker_ctx)

        tracker_result = tracker_ctx.agent_results.get("knowledge_tracker", {})
        new_mastery = tracker_result.get("new_mastery", 0.0)
        is_mastered = tracker_result.get("is_mastered", False)
        recommended_action = tracker_result.get("recommended_action", "continue")

        # 如果掌握或 mastery >= 0.8，推进到下一概念
        if is_mastered or new_mastery >= 0.8:
            session["current_index"] += 1
            if session["current_index"] >= len(session["concepts"]):
                session["status"] = "completed"
                recommended_action = "completed"

        # 3. 记录答题到 SQLite
        await self._record_answer(
            session_id=session_id,
            user_id=user_id,
            concept_id=concept_id,
            question=teaching.get("question", ""),
            correct_answer=correct_answer,
            user_answer=user_answer,
            is_correct=is_correct,
            mastery_before=mastery_before,
            mastery_after=new_mastery,
        )

        # 4. 实时更新用户画像
        profile_ctx = AgentContext(
            session_id=session_id,
            request_type="update_stats",
            input_data={
                "user_id": user_id,
                "session_id": session_id,
                "concept_id": concept_id,
                "is_correct": is_correct,
                "mastery_after": new_mastery,
            },
        )
        await self._profile.process(profile_ctx)

        # 5. 更新间隔复习记录
        concept_name = ""
        for c in session.get("concepts", []):
            if c.get("concept_id") == concept_id:
                concept_name = c.get("name", "")
                break
        storage.after_answer_update_review(
            session_id=session_id,
            concept_id=concept_id,
            concept_name=concept_name,
            is_correct=is_correct,
            user_id=user_id,
        )

        current_error_streak = storage.get_error_streak(session_id, concept_id)

        warning = ""
        if current_error_streak >= 5:
            warning = "⚠️ 连续多次答错，建议暂停休息或换一个主题"

        # 获取更新后的掌握度
        state_ctx = AgentContext(session_id=session_id, request_type="get_state")
        await self._tracker.process(state_ctx)
        all_mastery = state_ctx.agent_results.get("knowledge_tracker", {}).get("mastery", {})

        context.agent_results[self.name] = {
            "session_id": session_id,
            "concept_id": concept_id,
            "correct": is_correct,
            "correct_answer": correct_answer,
            "feedback": eval_result.get("feedback", ""),
            "mastery": new_mastery,
            "is_mastered": is_mastered,
            "recommended_action": recommended_action,
            "current_index": session["current_index"],
            "total_concepts": len(session["concepts"]),
            "all_mastery": all_mastery,
            "warning": warning,
            "error_streak": current_error_streak,
        }

    async def _record_answer(
        self,
        session_id: str,
        user_id: str,
        concept_id: str,
        question: str,
        correct_answer: str,
        user_answer: str,
        is_correct: bool,
        mastery_before: float,
        mastery_after: float,
    ) -> None:
        """记录答题到 SQLite"""
        storage.record_answer({
            "session_id": session_id,
            "user_id": user_id,
            "concept_id": concept_id,
            "question": question,
            "correct_answer": correct_answer,
            "user_answer": user_answer,
            "is_correct": is_correct,
            "mastery_before": mastery_before,
            "mastery_after": mastery_after,
        })

    async def _get_state(self, context: AgentContext) -> None:
        """获取会话状态"""
        session_id = context.input_data.get("session_id", "")

        if session_id not in self._sessions:
            context.agent_results[self.name] = {"error": "Session not found"}
            return

        session = self._sessions[session_id]

        # 获取掌握度
        tracker_ctx = AgentContext(session_id=session_id, request_type="get_state")
        await self._tracker.process(tracker_ctx)
        mastery = tracker_ctx.agent_results.get("knowledge_tracker", {}).get("mastery", {})

        # 构建概念掌握度列表
        concept_mastery = []
        for c in session["concepts"]:
            concept_mastery.append({
                "concept_id": c["concept_id"],
                "name": c["name"],
                "mastery": mastery.get(c["concept_id"], 0.0),
            })

        context.agent_results[self.name] = {
            "session_id": session_id,
            "topic": session["topic"],
            "level": session["level"],
            "status": session["status"],
            "current_index": session["current_index"],
            "total_concepts": len(session["concepts"]),
            "concepts": concept_mastery,
            "mastery": mastery,
        }

    async def _restore_session(self, context: AgentContext) -> None:
        """恢复会话"""
        session_data = context.input_data.get("session_data", {})

        if not session_data:
            context.agent_results[self.name] = {"error": "No session data provided"}
            return

        session_id = session_data.get("session_id")
        if not session_id:
            context.agent_results[self.name] = {"error": "No session_id in data"}
            return

        # 调用 KnowledgeTrackerAgent 恢复状态
        tracker_ctx = AgentContext(
            session_id=session_id,
            request_type="restore",
            input_data={
                "concepts": session_data.get("concepts", []),
                "mastery": session_data.get("mastery", {}),
            },
        )
        await self._tracker.process(tracker_ctx)

        # 恢复 session 状态（包含 teaching_cache）
        existing_cache = session_data.get("teaching_cache", {})
        if not isinstance(existing_cache, dict):
            existing_cache = {}
        self._sessions[session_id] = {
            "session_id": session_id,
            "topic": session_data.get("topic", ""),
            "level": session_data.get("level", "beginner"),
            "syllabus": session_data.get("syllabus", ""),
            "concepts": session_data.get("concepts", []),
            "current_index": session_data.get("current_index", 0),
            "status": session_data.get("status", "in_progress"),
            "teaching_cache": existing_cache,
        }

        mastery = tracker_ctx.agent_results.get("knowledge_tracker", {}).get("mastery", {})

        context.agent_results[self.name] = {
            "session_id": session_id,
            "concepts": session_data.get("concepts", []),
            "mastery": mastery,
            "current_index": session_data.get("current_index", 0),
            "total_concepts": len(session_data.get("concepts", [])),
            "status": session_data.get("status", "in_progress"),
        }

    async def _analyze_profile(self, context: AgentContext) -> None:
        """分析用户学习画像"""
        profile_ctx = AgentContext(session_id=context.session_id, request_type="analyze_history")
        await self._profile.process(profile_ctx)
        profile = profile_ctx.agent_results.get("student_profile", {})

        context.agent_results[self.name] = {
            "session_id": context.session_id,
            "profile": profile,
        }

    async def _recommend_level(self, context: AgentContext) -> None:
        """推荐学习水平"""
        topic = context.input_data.get("topic", "")
        profile_ctx = AgentContext(
            session_id=context.session_id,
            request_type="recommend_level",
            input_data={"topic": topic},
        )
        await self._profile.process(profile_ctx)
        recommendation = profile_ctx.agent_results.get("student_profile", {})

        context.agent_results[self.name] = {
            "session_id": context.session_id,
            "topic": topic,
            "recommended_level": recommendation.get("recommended_level", "beginner"),
            "reason": recommendation.get("reason", ""),
            "avg_mastery": recommendation.get("avg_mastery", 0.0),
        }

    async def _get_due_reviews(self, context: AgentContext) -> None:
        """获取用户所有到期的复习项"""
        user_id = context.input_data.get("user_id", "anonymous")

        due_reviews = storage.get_due_reviews(user_id)

        context.agent_results[self.name] = {
            "user_id": user_id,
            "due_reviews": due_reviews,
            "count": len(due_reviews),
        }

    async def _get_health(self, context: AgentContext) -> None:
        """获取会话健康度报告"""
        session_id = context.input_data.get("session_id", "")
        user_id = context.input_data.get("user_id", "anonymous")

        high_error_concepts = storage.get_high_error_concepts(session_id)
        total_reviews = len(storage.get_pending_reviews(session_id))

        needs_remedial = []
        suggests_pause = []

        for concept in high_error_concepts:
            error_streak = concept.get("error_streak", 0)
            if error_streak >= 5:
                suggests_pause.append(concept)
            elif error_streak >= 3:
                needs_remedial.append(concept)

        high_error_count = len(high_error_concepts)

        if high_error_count == 0:
            health_status = "healthy"
            health_score = 100
            suggestions = ["学习状态良好，继续保持！"]
        elif high_error_count == 1:
            health_status = "warning"
            health_score = 70
            suggestions = ["有概念需要加练，建议复习相关知识点"]
        else:
            health_status = "danger"
            health_score = 40
            suggestions = [
                "多个概念连续答错，建议暂停当前主题",
                "复习基础概念后再继续学习"
            ]

        context.agent_results[self.name] = {
            "session_id": session_id,
            "user_id": user_id,
            "health_status": health_status,
            "health_score": health_score,
            "high_error_count": high_error_count,
            "total_concepts": total_reviews,
            "needs_remedial": needs_remedial,
            "suggests_pause": suggests_pause,
            "suggestions": suggestions,
        }
