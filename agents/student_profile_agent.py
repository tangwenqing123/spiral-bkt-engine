from __future__ import annotations
import json
from pathlib import Path
from typing import Any

from agents.base_agent import BaseAgent, AgentContext
import storage


class StudentProfileAgent(BaseAgent):
    """学生画像 Agent：跨会话学习分析 + 自适应难度推荐"""

    name = "student_profile"
    description = "分析用户历史学习数据，生成学习画像和自适应推荐"

    def __init__(self, sessions_dir: str = "sessions_db"):
        self._sessions_dir = sessions_dir

    async def process(self, context: AgentContext) -> AgentContext:
        req = context.request_type

        if req == "analyze_history":
            await self._analyze_history(context)
        elif req == "update_stats":
            await self._update_stats(context)
        elif req == "recommend_level":
            await self._recommend_level(context)
        elif req == "recommend_adjust":
            await self._recommend_adjust(context)
        elif req == "check_error_rate":
            await self._check_error_rate(context)
        else:
            context.agent_results[self.name] = {
                "error": f"Unknown request type: {req}"
            }

        return context

    async def _update_stats(self, context: AgentContext) -> None:
        user_id = context.input_data.get("user_id", "anonymous")
        session_id = context.input_data.get("session_id", "")
        concept_id = context.input_data.get("concept_id", "")
        is_correct = context.input_data.get("is_correct", False)
        mastery_after = context.input_data.get("mastery_after", 0.0)

        profile = storage.get_profile(user_id) or self._get_default_profile(user_id)

        concept_stats = profile.get("concept_stats", {})
        if concept_id not in concept_stats:
            concept_stats[concept_id] = {"attempts": 0, "correct": 0}

        concept_stats[concept_id]["attempts"] += 1
        if is_correct:
            concept_stats[concept_id]["correct"] += 1

        all_mastery = []
        for stats in concept_stats.values():
            attempts = stats["attempts"]
            correct = stats["correct"]
            if attempts > 0:
                all_mastery.append(min(correct / attempts, 1.0))

        overall_mastery_avg = sum(all_mastery) / len(all_mastery) if all_mastery else 0.0

        if is_correct and mastery_after >= 0.8:
            attempts = concept_stats[concept_id]["attempts"]
            current_speed = profile.get("learning_speed", 2.0)
            profile["learning_speed"] = (current_speed + attempts) / 2

        strong_topics = []
        weak_topics = []
        for cid, stats in concept_stats.items():
            attempts = stats["attempts"]
            correct = stats["correct"]
            mastery = correct / attempts if attempts > 0 else 0.0
            if mastery >= 0.8:
                strong_topics.append({"concept_id": cid, "mastery": mastery})
            elif attempts >= 3 and mastery < 0.5:
                weak_topics.append({"concept_id": cid, "mastery": mastery})

        if overall_mastery_avg > 0.8:
            preferred_level = "advanced"
        elif overall_mastery_avg > 0.5:
            preferred_level = "intermediate"
        else:
            preferred_level = "beginner"

        learning_speed_val = profile.get("learning_speed", 2.0)
        if learning_speed_val <= 1.5:
            suggested_P_init = min(0.45, profile.get("suggested_P_init", 0.3) + 0.05)
        elif learning_speed_val >= 3.0:
            suggested_P_init = max(0.15, profile.get("suggested_P_init", 0.3) - 0.05)
        else:
            suggested_P_init = profile.get("suggested_P_init", 0.3)

        profile_update = {
            "user_id": user_id,
            "total_concepts": len(concept_stats),
            "overall_mastery_avg": overall_mastery_avg,
            "concept_stats": concept_stats,
            "strong_topics": strong_topics,
            "weak_topics": weak_topics,
            "learning_speed": learning_speed_val,
            "suggested_P_init": suggested_P_init,
            "preferred_level": preferred_level,
        }

        storage.update_profile(user_id, profile_update)

        context.agent_results[self.name] = {
            "user_id": user_id,
            "total_concepts": len(concept_stats),
            "overall_mastery_avg": round(overall_mastery_avg, 4),
            "strong_topics": strong_topics,
            "weak_topics": weak_topics,
            "learning_speed": round(learning_speed_val, 2),
            "suggested_P_init": round(suggested_P_init, 2),
            "preferred_level": preferred_level,
        }

    async def _analyze_history(self, context: AgentContext) -> None:
        user_id = context.input_data.get("user_id", "anonymous")
        sessions = storage.list_sessions()
        answers = storage.get_user_answers(user_id, limit=1000)

        if sessions or answers:
            all_mastery = []
            strong_topics = []
            weak_topics = []
            seen_topics = set()
            concept_stats = {}

            for session in sessions:
                seen_topics.add(session.get("topic", "unknown"))

            for answer in answers:
                cid = answer["concept_id"]
                is_correct = answer["is_correct"]
                mastery_after = answer["mastery_after"]

                if cid not in concept_stats:
                    concept_stats[cid] = {"attempts": 0, "correct": 0}
                concept_stats[cid]["attempts"] += 1
                if is_correct:
                    concept_stats[cid]["correct"] += 1

                all_mastery.append(mastery_after)
                if mastery_after >= 0.8:
                    strong_topics.append({"concept_id": cid, "mastery": mastery_after})
                elif mastery_after < 0.5:
                    weak_topics.append({"concept_id": cid, "mastery": mastery_after})

            avg_mastery = sum(all_mastery) / len(all_mastery) if all_mastery else 0.0

            learning_speed = self._calculate_learning_speed(sessions, all_mastery)

            profile_data = {
                "user_id": user_id,
                "total_concepts": len(concept_stats),
                "overall_mastery_avg": avg_mastery,
                "concept_stats": concept_stats,
                "strong_topics": strong_topics,
                "weak_topics": weak_topics,
                "learning_speed": 2.0,
                "suggested_P_init": 0.3,
                "preferred_level": "beginner" if avg_mastery <= 0.5 else "intermediate" if avg_mastery <= 0.8 else "advanced",
            }
            storage.update_profile(user_id, profile_data)

            context.agent_results[self.name] = {
                "topics_count": len(seen_topics),
                "avg_mastery": round(avg_mastery, 4),
                "strong_topics": strong_topics,
                "weak_topics": weak_topics,
                "learning_speed": learning_speed,
                "total_sessions": len(sessions),
            }
        else:
            await self._analyze_history_json(context)

    async def _analyze_history_json(self, context: AgentContext) -> None:
        sessions = self._load_all_sessions_json()

        if not sessions:
            context.agent_results[self.name] = {
                "topics_count": 0,
                "avg_mastery": 0.0,
                "strong_topics": [],
                "weak_topics": [],
                "learning_speed": "unknown",
                "total_sessions": 0,
            }
            return

        all_mastery = []
        strong_topics = []
        weak_topics = []
        seen_topics = set()

        for session in sessions:
            topic = session.get("topic", "unknown")
            seen_topics.add(topic)

            mastery_data = session.get("mastery", {})
            if not isinstance(mastery_data, dict):
                continue
            for concept_id, mastery in mastery_data.items():
                all_mastery.append(mastery)
                if mastery >= 0.8:
                    strong_topics.append({"concept_id": concept_id, "mastery": mastery})
                elif mastery < 0.5:
                    weak_topics.append({"concept_id": concept_id, "mastery": mastery})

        avg_mastery = sum(all_mastery) / len(all_mastery) if all_mastery else 0.0

        learning_speed = self._calculate_learning_speed(sessions, all_mastery)

        context.agent_results[self.name] = {
            "topics_count": len(seen_topics),
            "avg_mastery": round(avg_mastery, 4),
            "strong_topics": strong_topics,
            "weak_topics": weak_topics,
            "learning_speed": learning_speed,
            "total_sessions": len(sessions),
        }

    async def _recommend_level(self, context: AgentContext) -> None:
        topic = context.input_data.get("topic", "")
        user_id = context.input_data.get("user_id", "anonymous")

        profile = storage.get_profile(user_id)
        answers = storage.get_user_answers(user_id, limit=100)

        if profile or answers:
            if profile:
                avg_mastery = profile.get("overall_mastery_avg", 0.0)
                preferred_level = profile.get("preferred_level", "beginner")
                reason = f"根据画像，历史平均掌握度 {round(avg_mastery * 100, 1)}%"
            else:
                avg_mastery = sum(a["mastery_after"] for a in answers) / len(answers)
                preferred_level = "beginner"
                reason = f"历史平均掌握度 {round(avg_mastery * 100, 1)}%"

            if avg_mastery >= 0.8:
                recommended_level = "advanced"
                reason = f"{reason}，建议进阶学习"
            elif avg_mastery >= 0.5:
                recommended_level = "intermediate"
                reason = f"{reason}，建议中级学习"
            else:
                recommended_level = "beginner"
                reason = f"{reason}，建议入门学习"

            context.agent_results[self.name] = {
                "recommended_level": recommended_level,
                "reason": reason,
                "avg_mastery": round(avg_mastery, 4),
            }
        else:
            await self._recommend_level_json(context)

    async def _recommend_level_json(self, context: AgentContext) -> None:
        topic = context.input_data.get("topic", "")
        sessions = self._load_all_sessions_json()

        if not sessions:
            context.agent_results[self.name] = {
                "recommended_level": "beginner",
                "reason": "暂无学习历史，建议从入门开始",
            }
            return

        avg_mastery = self._calculate_avg_mastery(sessions)

        if avg_mastery >= 0.8:
            recommended_level = "advanced"
            reason = f"历史平均掌握度 {round(avg_mastery * 100, 1)}%，建议进阶学习"
        elif avg_mastery >= 0.5:
            recommended_level = "intermediate"
            reason = f"历史平均掌握度 {round(avg_mastery * 100, 1)}%，建议中级学习"
        else:
            recommended_level = "beginner"
            reason = f"历史平均掌握度 {round(avg_mastery * 100, 1)}%，建议入门学习"

        context.agent_results[self.name] = {
            "recommended_level": recommended_level,
            "reason": reason,
            "avg_mastery": round(avg_mastery, 4),
        }

    async def _recommend_adjust(self, context: AgentContext) -> None:
        user_id = context.input_data.get("user_id", "anonymous")

        profile = storage.get_profile(user_id)
        if profile:
            learning_speed = profile.get("learning_speed", 2.0)
            suggested_P_init = profile.get("suggested_P_init", 0.3)

            if learning_speed <= 1.5:
                suggested_P_init = 0.40
                suggested_threshold = 0.90
                reason = f"学习速度快（平均 {learning_speed:.1f} 次尝试掌握），建议提高初始掌握度和掌握阈值"
            elif learning_speed >= 3.0:
                suggested_P_init = 0.20
                suggested_threshold = 0.70
                reason = f"学习速度较慢（平均 {learning_speed:.1f} 次尝试掌握），建议降低初始掌握度和掌握阈值"
            else:
                suggested_P_init = 0.30
                suggested_threshold = 0.80
                reason = f"学习速度正常（平均 {learning_speed:.1f} 次尝试掌握），保持默认参数"

            context.agent_results[self.name] = {
                "suggested_P_init": suggested_P_init,
                "suggested_threshold": suggested_threshold,
                "reason": reason,
                "avg_steps_to_master": round(learning_speed, 2),
            }
        else:
            await self._recommend_adjust_json(context)

    async def _recommend_adjust_json(self, context: AgentContext) -> None:
        sessions = self._load_all_sessions_json()

        if not sessions:
            context.agent_results[self.name] = {
                "suggested_P_init": 0.30,
                "suggested_threshold": 0.80,
                "reason": "暂无学习历史，使用默认参数",
            }
            return

        avg_steps_to_master = self._calculate_avg_steps_to_master(sessions)

        if avg_steps_to_master <= 1:
            suggested_P_init = 0.40
            suggested_threshold = 0.90
            reason = f"平均 {avg_steps_to_master:.1f} 次尝试掌握概念，学习速度快，建议提高初始掌握度和掌握阈值"
        elif avg_steps_to_master >= 3:
            suggested_P_init = 0.20
            suggested_threshold = 0.70
            reason = f"平均 {avg_steps_to_master:.1f} 次尝试掌握概念，学习速度较慢，建议降低初始掌握度和掌握阈值"
        else:
            suggested_P_init = 0.30
            suggested_threshold = 0.80
            reason = f"平均 {avg_steps_to_master:.1f} 次尝试掌握概念，学习速度正常，保持默认参数"

        context.agent_results[self.name] = {
            "suggested_P_init": suggested_P_init,
            "suggested_threshold": suggested_threshold,
            "reason": reason,
            "avg_steps_to_master": round(avg_steps_to_master, 2),
        }

    def _get_default_profile(self, user_id: str) -> dict:
        return {
            "user_id": user_id,
            "total_concepts": 0,
            "overall_mastery_avg": 0.0,
            "concept_stats": {},
            "strong_topics": [],
            "weak_topics": [],
            "learning_speed": 2.0,
            "suggested_P_init": 0.3,
            "suggested_P_learn": 0.2,
            "preferred_level": "beginner",
        }

    def _load_all_sessions_json(self) -> list[dict]:
        sessions = []
        dir_path = Path(self._sessions_dir)

        if not dir_path.exists():
            return sessions

        for file in dir_path.glob("*.json"):
            try:
                with open(file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    sessions.append(data)
            except (json.JSONDecodeError, IOError):
                continue

        return sessions

    def _calculate_avg_mastery(self, sessions: list[dict]) -> float:
        all_mastery = []
        for session in sessions:
            mastery_data = session.get("mastery", {})
            if isinstance(mastery_data, dict):
                all_mastery.extend(mastery_data.values())
        return sum(all_mastery) / len(all_mastery) if all_mastery else 0.0

    def _calculate_avg_steps_to_master(self, sessions: list[dict]) -> float:
        steps_list = []
        for session in sessions:
            mastery_data = session.get("mastery", {})
            if isinstance(mastery_data, dict):
                for mastery in mastery_data.values():
                    steps = self._estimate_steps(mastery)
                    steps_list.append(steps)
        return sum(steps_list) / len(steps_list) if steps_list else 2.0

    def _estimate_steps(self, mastery: float) -> float:
        if mastery >= 0.95:
            return 1.0
        elif mastery >= 0.80:
            return 1.5
        elif mastery >= 0.60:
            return 2.0
        elif mastery >= 0.40:
            return 3.0
        else:
            return 4.0

    def _calculate_learning_speed(self, sessions: list[dict], all_mastery: list[float]) -> str:
        if not all_mastery:
            return "unknown"

        avg_mastery = sum(all_mastery) / len(all_mastery)
        completed_sessions = sum(1 for s in sessions if s.get("status") == "completed")

        if completed_sessions >= 2 and avg_mastery >= 0.85:
            return "fast"
        elif completed_sessions >= 1 and avg_mastery >= 0.65:
            return "normal"
        else:
            return "slow"

    async def _check_error_rate(self, context: AgentContext) -> None:
        session_id = context.input_data.get("session_id", "")
        user_id = context.input_data.get("user_id", "anonymous")

        high_error_concepts = storage.get_high_error_concepts(session_id)

        needs_remedial = []
        suggests_pause = []

        for concept in high_error_concepts:
            error_streak = concept.get("error_streak", 0)
            if error_streak >= 5:
                suggests_pause.append({
                    "concept_id": concept["concept_id"],
                    "concept_name": concept.get("concept_name", ""),
                    "error_streak": error_streak,
                })
            elif error_streak >= 3:
                needs_remedial.append({
                    "concept_id": concept["concept_id"],
                    "concept_name": concept.get("concept_name", ""),
                    "error_streak": error_streak,
                })

        total_concepts = len(storage.get_pending_reviews(session_id))
        high_error_count = len(high_error_concepts)

        if high_error_count == 0:
            health_status = "healthy"
            health_score = 100
        elif high_error_count == 1:
            health_status = "warning"
            health_score = 70
        else:
            health_status = "danger"
            health_score = 40

        context.agent_results[self.name] = {
            "session_id": session_id,
            "user_id": user_id,
            "needs_remedial": needs_remedial,
            "suggests_pause": suggests_pause,
            "health_status": health_status,
            "health_score": health_score,
            "high_error_count": high_error_count,
            "total_concepts": total_concepts,
        }