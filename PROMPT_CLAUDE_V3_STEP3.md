# 给 Claude Code 的指令 — V3 多智能体 Step 3：CurriculumDesignAgent

> 前置条件：Step 1-2 已完成

## 目标

将大纲生成和知识点提取逻辑从 `tutor_engine.py` 和 `agent.py` 中提取为独立的 CurriculumDesignAgent。

## 前置阅读

- `agents/base_agent.py` — BaseAgent 接口
- `agent.py` — 现有 `generate_syllabus()` 函数
- `tutor_engine.py` — 现有 `_parse_concepts()` 和 `start_session()` 方法
- `.env` — LLM 配置

## 设计思路

CurriculumDesignAgent 负责：
1. **大纲生成**：调 LLM 根据 topic + level 生成结构化教学大纲
2. **知识点提取**：调 LLM 从大纲中提取 5-10 个核心知识点
3. **概念依赖分析**：（可选）分析知识点之间的依赖关系

**LLM Mock 方案**：测试中使用 mock 替代真实 LLM 调用，使用 unittest.mock.patch 或 monkeypatch。

## Step 3.1：创建 agents/curriculum_agent.py

```python
from __future__ import annotations
import json
import os
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from agents.base_agent import BaseAgent, AgentContext


class CurriculumDesignAgent(BaseAgent):
    """课程设计 Agent：生成教学大纲 + 提取知识点"""
    
    name = "curriculum"
    description = "根据主题和水平生成教学大纲，提取知识点列表"
    
    LEVEL_DESCRIPTIONS = {
        "beginner": "零基础入门，不需要任何前置知识。用最通俗的语言解释，多举生活例子。",
        "intermediate": "有基础了解，知道基本概念。深入讲解原理和实现细节，提供代码示例。",
        "advanced": "已有扎实基础。讲解高级主题、前沿进展、优化技巧和工程实践。",
    }
    
    def _create_llm(self) -> ChatOpenAI:
        """创建 LLM 实例"""
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        load_dotenv(os.path.join(base_dir, '.env'), override=True)
        return ChatOpenAI(
            model=os.getenv("LLM_MODEL", "deepseek-v4-flash"),
            api_key=os.getenv("DEEPSEEK_API_KEY") or os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1"),
            temperature=0.7,
        )
    
    async def _generate_syllabus(self, topic: str, level: str) -> str:
        """调 LLM 生成教学大纲"""
        llm = self._create_llm()
        level_desc = self.LEVEL_DESCRIPTIONS.get(level, self.LEVEL_DESCRIPTIONS["beginner"])
        
        messages = [
            SystemMessage(content="""你是一位顶级课程设计专家。根据用户想学的主题和学习水平，生成一份结构化的教学大纲。

要求：
1. 输出5-8个章节
2. 每章包含：章节标题、核心知识点列表（3-5个）、预估学习时间
3. 内容必须匹配用户的学习水平
4. 章节之间要有逻辑递进关系
5. 输出格式使用清晰的Markdown

用中文输出。"""),
            HumanMessage(content=f"主题：{topic}\n学习水平：{level}\n水平说明：{level_desc}\n\n请生成教学大纲。"),
        ]
        
        response = llm.invoke(messages)
        return response.content
    
    async def _parse_concepts(self, syllabus: str) -> list[dict]:
        """调 LLM 从大纲中提取知识点"""
        llm = self._create_llm()
        
        prompt = f"""从以下教学大纲中提取5-10个核心知识点/概念。

大纲内容：
{syllabus}

请以JSON数组格式返回，每个元素包含：
- "concept_id": 唯一标识符（用英文小写字母和下划线）
- "name": 概念名称
- "description": 简短描述（20字以内）

只返回JSON数组，不要其他内容。"""

        messages = [
            SystemMessage(content="你是一个教育数据解析专家，擅长从大纲中提取知识点。"),
            HumanMessage(content=prompt),
        ]
        
        response = llm.invoke(messages)
        content = response.content.strip()
        
        # 提取 JSON
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0]
        elif "```" in content:
            content = content.split("```")[1].split("```")[0]
        
        try:
            return json.loads(content)
        except Exception:
            # fallback: 从 Markdown 标题生成
            concepts = []
            lines = syllabus.split("\n")
            for i, line in enumerate(lines):
                if line.strip().startswith(("# ", "## ", "### ")):
                    name = line.strip("# ").strip()
                    if name:
                        concepts.append({
                            "concept_id": f"concept_{i}",
                            "name": name,
                            "description": name[:20],
                        })
            return concepts[:10]
    
    async def process(self, context: AgentContext) -> AgentContext:
        req = context.request_type
        
        if req == "generate_syllabus":
            topic = context.input_data.get("topic", "")
            level = context.input_data.get("level", "beginner")
            
            syllabus = await self._generate_syllabus(topic, level)
            concepts = await self._parse_concepts(syllabus)
            
            context.agent_results[self.name] = {
                "syllabus": syllabus,
                "concepts": concepts,
                "topic": topic,
                "level": level,
            }
        
        elif req == "parse_concepts":
            # 只从已有大纲提取知识点（不走 LLM 生成大纲）
            syllabus = context.input_data.get("syllabus", "")
            concepts = await self._parse_concepts(syllabus)
            context.agent_results[self.name] = {
                "concepts": concepts,
                "syllabus": syllabus,
            }
        
        return context
```

## Step 3.2：写单元测试（mock LLM）

创建 `tests/agents/test_curriculum.py`：

```python
"""测试 CurriculumDesignAgent"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from agents.base_agent import AgentContext
from agents.curriculum_agent import CurriculumDesignAgent


# ===== Mock Syllabus =====
MOCK_SYLLABUS = """
# 第一章：Python基础入门
核心知识点：Python环境安装、第一个程序、基本语法
预估时间：30分钟
"""

MOCK_CONCEPTS_JSON = """[
    {"concept_id": "python_intro", "name": "Python简介", "description": "了解Python是什么"},
    {"concept_id": "install_env", "name": "安装环境", "description": "配置开发环境"},
    {"concept_id": "first_program", "name": "第一个程序", "description": "Hello World"},
    {"concept_id": "variables", "name": "变量", "description": "变量定义和使用"},
    {"concept_id": "data_types", "name": "数据类型", "description": "常见数据类型"}
]
"""


@pytest.fixture
def agent():
    return CurriculumDesignAgent()


@pytest.mark.asyncio
async def test_generate_syllabus(agent):
    """测试大纲生成（mock LLM）"""
    with patch.object(agent, '_generate_syllabus', new_callable=AsyncMock) as mock_syllabus, \
         patch.object(agent, '_parse_concepts', new_callable=AsyncMock) as mock_concepts:
        
        mock_syllabus.return_value = MOCK_SYLLABUS
        mock_concepts.return_value = [
            {"concept_id": "python_intro", "name": "Python简介", "description": "了解Python是什么"},
        ]
        
        ctx = AgentContext(
            session_id="test",
            request_type="generate_syllabus",
            input_data={"topic": "Python基础", "level": "beginner"},
        )
        result = await agent.process(ctx)
        r = result.agent_results["curriculum"]
        
        assert r["topic"] == "Python基础"
        assert r["level"] == "beginner"
        assert "syllabus" in r
        assert len(r["concepts"]) >= 1
        mock_syllabus.assert_called_once_with("Python基础", "beginner")
        mock_concepts.assert_called_once()


@pytest.mark.asyncio
async def test_parse_concepts_only(agent):
    """测试只解析知识点（不走大纲生成）"""
    with patch.object(agent, '_parse_concepts', new_callable=AsyncMock) as mock_concepts:
        mock_concepts.return_value = [
            {"concept_id": "variable", "name": "变量", "description": "变量定义"},
        ]
        
        ctx = AgentContext(
            session_id="test",
            request_type="parse_concepts",
            input_data={"syllabus": MOCK_SYLLABUS},
        )
        result = await agent.process(ctx)
        r = result.agent_results["curriculum"]
        
        assert "concepts" in r
        assert r["syllabus"] == MOCK_SYLLABUS


@pytest.mark.asyncio
async def test_parse_concepts_real_llm_mocked(agent):
    """测试 _parse_concepts 的 JSON 提取逻辑（mock LLM invoke）"""
    # Mock the LLM's invoke method to return a proper response
    mock_response = MagicMock()
    mock_response.content = MOCK_CONCEPTS_JSON
    
    with patch.object(agent, '_create_llm') as mock_llm_factory:
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_response
        mock_llm_factory.return_value = mock_llm
        
        concepts = await agent._parse_concepts(MOCK_SYLLABUS)
        
        assert len(concepts) == 5
        assert concepts[0]["concept_id"] == "python_intro"
        assert concepts[4]["name"] == "数据类型"


@pytest.mark.asyncio
async def test_fallback_parse_when_json_fails(agent):
    """测试 LLM 返回非JSON时 fallback 到 Markdown 解析"""
    mock_response = MagicMock()
    mock_response.content = "抱歉，我无法解析这个大纲。"
    
    with patch.object(agent, '_create_llm') as mock_llm_factory:
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_response
        mock_llm_factory.return_value = mock_llm
        
        concepts = await agent._parse_concepts(MOCK_SYLLABUS)
        
        # fallback 应返回从标题提取的至少一个概念
        assert len(concepts) >= 1


@pytest.mark.asyncio
async def test_request_type_not_recognized(agent):
    """测试未识别的 request_type"""
    ctx = AgentContext(session_id="test", request_type="unknown")
    result = await agent.process(ctx)
    assert "curriculum" not in result.agent_results
```

## 验收标准

1. 新建文件：`agents/curriculum_agent.py`
2. 新建测试：`tests/agents/test_curriculum.py`
3. 运行 `python -m pytest tests/agents/test_curriculum.py -v` 全部 PASS
4. mock 测试不依赖真实 LLM API

## 不能做的

- 不要改 agent.py、bkt_engine.py、tutor_engine.py
- 不要加 pip 依赖
