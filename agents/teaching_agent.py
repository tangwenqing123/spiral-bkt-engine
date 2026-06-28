"""
Teaching Agent

Generates teaching content with explanations and analogies.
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


class TeachingAgent(BaseAgent):
    """教学 Agent：生成概念讲解、生活类比、代码示例"""

    name = "teaching"
    description = "生成概念讲解内容、生活类比、代码示例"

    def __init__(self):
        self._llm = None

    def _get_llm(self):
        if self._llm is None:
            self._llm = _get_llm()
        return self._llm

    async def process(self, context: AgentContext) -> AgentContext:
        req = context.request_type

        if req == "teach":
            await self._generate_teaching(context)
        else:
            context.agent_results[self.name] = {
                "error": f"Unknown request type: {req}"
            }

        return context

    async def _generate_teaching(self, context: AgentContext) -> None:
        """Generate teaching content for a concept."""
        concept = context.input_data.get("concept", {})
        level = context.input_data.get("level", "beginner")

        concept_name = concept.get("name", "")
        concept_desc = concept.get("description", "")

        llm = self._get_llm()

        prompt = f"""用户正在学习主题，学习水平：{level}

当前需要教学的知识点：{concept_name}
知识点描述：{concept_desc}

请生成简短的讲解（explanation）：50-100字，用生活化的例子解释这个概念。
如果适用，可以包含简单的代码示例来帮助理解。

请用JSON格式返回：
{{
    "explanation": "讲解内容，包含生活类比和/或代码示例"
}}

只返回JSON，不要其他内容。"""

        messages = [
            SystemMessage(content="你是一位善于用生活类比解释复杂概念的导师。你擅长用通俗易懂的语言和实际生活中的例子来帮助初学者理解抽象概念。如果合适，也可以给出简单的代码示例。"),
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
                "explanation": f"这是关于{concept_name}的内容。{concept_desc}。简单来说，它就像一个容器，可以存放我们需要的数据。"
            }

        # Add concept name
        result["concept_name"] = concept_name

        context.agent_results[self.name] = result
