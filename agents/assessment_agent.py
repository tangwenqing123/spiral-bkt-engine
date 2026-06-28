"""
Assessment Agent

Generates quiz questions for concepts.
"""
from __future__ import annotations
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from agents.base_agent import BaseAgent, AgentContext


def _get_llm():
    """Create LLM instance from .env (DeepSeek via OpenAI-compatible API)."""
    base_dir = Path(__file__).resolve().parent.parent
    load_dotenv(base_dir / ".env", override=True)

    api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    model = os.getenv("LLM_MODEL", "deepseek-v4-flash")

    if not api_key:
        raise ValueError("API key not found. Set LLM_API_KEY, OPENAI_API_KEY, or DEEPSEEK_API_KEY in .env")

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=0.7,
    )


class AssessmentAgent(BaseAgent):
    """评估 Agent：生成选择题题目、选项、正确答案、提示"""

    name = "assessment"
    description = "生成概念的单选题题目、选项、正确答案、提示"

    def __init__(self):
        self._llm = None

    def _get_llm(self):
        if self._llm is None:
            self._llm = _get_llm()
        return self._llm

    async def process(self, context: AgentContext) -> AgentContext:
        req = context.request_type

        if req == "assess":
            await self._generate_assessment(context)
        else:
            context.agent_results[self.name] = {
                "error": f"Unknown request type: {req}"
            }

        return context

    async def _generate_assessment(self, context: AgentContext) -> None:
        """Generate a quiz question for a concept."""
        concept = context.input_data.get("concept", {})
        level = context.input_data.get("level", "beginner")

        concept_name = concept.get("name", "")
        concept_desc = concept.get("description", "")

        llm = self._get_llm()

        prompt = f"""用户正在学习主题，学习水平：{level}

当前需要出题的知识点：{concept_name}
知识点描述：{concept_desc}

请生成一道单选题（question），考察学生对这个概念的理解：
1. 四个选项（choices）：A、B、C、D
2. 正确答案（correct_answer）：A/B/C/D
3. 提示（hint）：如果答错，给出的提示

请用JSON格式返回：
{{
    "question": "问题内容",
    "choices": ["A. 选项1", "B. 选项2", "C. 选项3", "D. 选项4"],
    "correct_answer": "A",
    "hint": "提示内容"
}}

只返回JSON，不要其他内容。"""

        messages = [
            SystemMessage(content="你是一位考试出题专家，擅长设计不同难度梯度的选择题。你的题目能准确考察学生对概念的理解程度，选项设计巧妙，干扰项具有迷惑性。"),
            HumanMessage(content=prompt)
        ]

        try:
            response = llm.invoke(messages)
            content = response.content.strip()

            # Extract JSON
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]

            import json
            result = json.loads(content)
        except Exception:
            # Fallback
            result = {
                "question": f"关于{concept_name}，以下说法正确的是？",
                "choices": ["A. 正确", "B. 错误", "C. 不确定", "D. 以上都不对"],
                "correct_answer": "A",
                "hint": "仔细回想刚才学的内容。"
            }

        # Add concept name
        result["concept_name"] = concept_name

        context.agent_results[self.name] = result
