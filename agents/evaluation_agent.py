"""
Evaluation Agent

Evaluates user answers with simple string matching.
"""
from __future__ import annotations
from agents.base_agent import BaseAgent, AgentContext


class EvaluationAgent(BaseAgent):
    """评估 Agent：判卷、生成反馈"""

    name = "evaluation"
    description = "判卷并生成个性化反馈"

    async def process(self, context: AgentContext) -> AgentContext:
        req = context.request_type

        if req == "evaluate":
            await self._evaluate_answer(context)
        else:
            context.agent_results[self.name] = {
                "error": f"Unknown request type: {req}"
            }

        return context

    async def _evaluate_answer(self, context: AgentContext) -> None:
        """Evaluate user's answer to a quiz question."""
        correct_answer = context.input_data.get("correct_answer", "")
        user_answer = context.input_data.get("user_answer", "")

        # Simple case-insensitive comparison
        is_correct = user_answer.upper().strip() == correct_answer.upper().strip()

        if is_correct:
            feedback = "回答正确！太棒了！"
        else:
            feedback = f"回答错误。正确答案是 {correct_answer}。"

        context.agent_results[self.name] = {
            "is_correct": is_correct,
            "correct_answer": correct_answer,
            "feedback": feedback,
        }
