"""
Curriculum Design Agent

Generates learning syllabus and extracts concepts using LLM.
"""
from __future__ import annotations
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from agents.base_agent import BaseAgent, AgentContext

# Level descriptions
LEVEL_DESCRIPTIONS = {
    "beginner": "零基础入门，不需要任何前置知识。用最通俗的语言解释，多举生活例子。",
    "intermediate": "有基础了解，知道基本概念。深入讲解原理和实现细节，提供代码示例。",
    "advanced": "已有扎实基础。讲解高级主题、前沿进展、优化技巧和工程实践。",
}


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


def _parse_concepts_from_syllabus(syllabus: str) -> list[dict]:
    """Fallback: parse concepts from markdown headings, infer dependencies from chapter order."""
    concepts = []
    chapter_concepts = []
    lines = syllabus.split("\n")

    for i, line in enumerate(lines):
        if line.strip().startswith(("# ", "## ", "### ")):
            name = line.strip("# ").strip()
            if name:
                concept_id = f"concept_{i}"
                concepts.append({
                    "concept_id": concept_id,
                    "name": name,
                    "description": name[:20],
                    "dependency_ids": []
                })
                chapter_concepts.append(concept_id)

    for i, concept in enumerate(concepts):
        if i > 0:
            concept["dependency_ids"] = [chapter_concepts[i-1]]

    return concepts[:10]


class CurriculumDesignAgent(BaseAgent):
    """课程设计 Agent：生成教学大纲 + 提取知识点"""

    name = "curriculum"
    description = "根据主题和水平生成教学大纲，提取核心知识点"

    def __init__(self):
        self._llm = None

    def _get_llm(self):
        if self._llm is None:
            self._llm = _get_llm()
        return self._llm

    async def process(self, context: AgentContext) -> AgentContext:
        req = context.request_type

        if req == "generate_syllabus":
            await self._generate_syllabus(context)
        elif req == "parse_concepts":
            await self._parse_concepts(context)
        else:
            context.agent_results[self.name] = {
                "error": f"Unknown request type: {req}"
            }

        return context

    async def _generate_syllabus(self, context: AgentContext) -> None:
        """Generate syllabus from topic + level, then extract concepts."""
        topic = context.input_data.get("topic", "")
        level = context.input_data.get("level", "beginner")
        level_desc = LEVEL_DESCRIPTIONS.get(level, LEVEL_DESCRIPTIONS["beginner"])

        llm = self._get_llm()

        # Generate syllabus
        messages = [
            SystemMessage(content="""你是一位顶级课程设计专家。根据用户想学的主题和学习水平，生成一份结构化的教学大纲。

要求：
1. 输出5-8个章节
2. 每章包含：章节标题、核心知识点列表（3-5个）、预估学习时间
3. 内容必须匹配用户的学习水平
4. 章节之间要有逻辑递进关系
5. 输出格式使用清晰的Markdown

用中文输出。"""),
            HumanMessage(content=f"主题：{topic}\n学习水平：{level}\n水平说明：{level_desc}\n\n请生成教学大纲。")
        ]

        response = llm.invoke(messages)
        syllabus = response.content.strip()

        # Extract concepts from syllabus
        concepts = await self._extract_concepts(syllabus, llm)

        context.agent_results[self.name] = {
            "syllabus": syllabus,
            "concepts": concepts,
            "topic": topic,
            "level": level,
        }

    async def _parse_concepts(self, context: AgentContext) -> None:
        """Extract concepts from existing syllabus."""
        syllabus = context.input_data.get("syllabus", "")
        llm = self._get_llm()

        concepts = await self._extract_concepts(syllabus, llm)

        context.agent_results[self.name] = {
            "concepts": concepts,
        }

    async def _extract_concepts(self, syllabus: str, llm) -> list[dict]:
        """Extract concepts using LLM, fallback to markdown parsing."""
        prompt = f"""从以下教学大纲中提取5-10个核心知识点/概念。

大纲内容：
{syllabus}

请以JSON数组格式返回，每个元素包含：
- "concept_id": 唯一标识符（用英文小写字母和下划线）
- "name": 概念名称
- "description": 简短描述（20字以内）
- "dependency_ids": 该概念依赖的前置概念ID列表（用英文ID引用，没有依赖则为空数组）

示例：
[
  {{"concept_id": "variable", "name": "变量", "description": "存储数据的容器", "dependency_ids": []}},
  {{"concept_id": "data_type", "name": "数据类型", "description": "数据的分类", "dependency_ids": ["variable"]}},
  {{"concept_id": "function", "name": "函数", "description": "可复用的代码块", "dependency_ids": ["variable", "data_type"]}}
]

只返回JSON数组，不要其他内容。"""

        messages = [
            SystemMessage(content="你是一个教育数据解析专家，擅长从大纲中提取知识点及其依赖关系。"),
            HumanMessage(content=prompt)
        ]

        try:
            response = llm.invoke(messages)
            content = response.content.strip()

            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]

            import json
            concepts = json.loads(content)
            for concept in concepts:
                if "dependency_ids" not in concept:
                    concept["dependency_ids"] = []
            return concepts
        except Exception:
            return _parse_concepts_from_syllabus(syllabus)
