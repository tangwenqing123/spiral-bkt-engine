from __future__ import annotations
from typing import Any
from agents.base_agent import BaseAgent, AgentContext
from bkt_engine import BKTTracker


class KnowledgeTrackerAgent(BaseAgent):
    """知识追踪 Agent：BKT 状态管理 + 掌握度计算 + 路径推荐"""

    name = "knowledge_tracker"
    description = "管理每个概念的BKT掌握度，推荐下一学习步骤"

    def __init__(self):
        self._trackers: dict[str, BKTTracker] = {}  # {session_id: tracker}

    def _get_tracker(self, session_id: str) -> BKTTracker:
        if session_id not in self._trackers:
            self._trackers[session_id] = BKTTracker()
        return self._trackers[session_id]

    async def process(self, context: AgentContext) -> AgentContext:
        req = context.request_type
        sid = context.session_id
        tracker = self._get_tracker(sid)

        if req == "init_concepts":
            concepts = context.input_data.get("concepts", [])
            p_init = context.input_data.get("P_init")
            for c in concepts:
                if p_init is not None:
                    tracker.init_concept(c["concept_id"], {"P_init": p_init})
                else:
                    tracker.init_concept(c["concept_id"])
            context.agent_results[self.name] = {
                "mastery": tracker.get_all_mastery(),
                "concept_count": len(concepts),
            }

        elif req == "update_mastery":
            concept_id = context.input_data["concept_id"]
            is_correct = context.input_data["is_correct"]
            params = context.input_data.get("params")
            if params is not None:
                new_mastery = tracker.update(concept_id, is_correct, params)
            else:
                new_mastery = tracker.update(concept_id, is_correct)
            is_mastered = tracker.is_mastered(concept_id)

            total_concepts = len(context.state.get("concepts", []))
            current_index = context.state.get("current_index", 0)
            recommended_action = "continue"

            if is_mastered or new_mastery >= 0.8:
                if current_index + 1 < total_concepts:
                    recommended_action = "next"
                else:
                    recommended_action = "completed"

            context.agent_results[self.name] = {
                "concept_id": concept_id,
                "new_mastery": new_mastery,
                "is_mastered": is_mastered,
                "recommended_action": recommended_action,
                "all_mastery": tracker.get_all_mastery(),
            }

        elif req == "get_state":
            context.agent_results[self.name] = {
                "mastery": tracker.get_all_mastery(),
                "all_mastery": tracker.get_all_mastery(),
            }

        elif req == "restore":
            saved_mastery = context.input_data.get("mastery", {})
            if not isinstance(saved_mastery, dict):
                saved_mastery = {}
            concepts = context.input_data.get("concepts", [])
            for c in concepts:
                cid = c["concept_id"]
                tracker.init_concept(cid)
                if cid in saved_mastery:
                    tracker._mastery[cid] = saved_mastery[cid]
            context.agent_results[self.name] = {
                "mastery": tracker.get_all_mastery(),
            }

        elif req == "reset":
            if sid in self._trackers:
                self._trackers[sid].reset()
            context.agent_results[self.name] = {"status": "reset"}

        return context
