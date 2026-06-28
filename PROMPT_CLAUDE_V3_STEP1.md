# 给 Claude Code 的指令 — V3 多智能体 Step 1：基础设施

先读 ARCHITECTURE_V3.md 了解整体设计。

## 目标

在项目根目录下创建 `agents/` 包结构，包含：
1. `BaseAgent` 抽象基类
2. `AgentContext` 通信数据类
3. 测试夹具（mock LLM + 测试用 context 工厂）

## 前置确认

读 `bkt_engine.py`、`tutor_engine.py`、`storage.py` 了解现有代码结构。
不要改已有文件。

## Step 1.1：创建 agents/__init__.py

```python
"""
Virtual AI Tutor — Multi-Agent System

Agents work together through an orchestrator. Each agent:
- Inherits from BaseAgent
- Implements process(context) -> context
- Can be tested independently
"""
```

## Step 1.2：创建 agents/base_agent.py

要求：
- 使用 `from __future__ import annotations` + 标准库 + dataclasses
- BaseAgent 是抽象基类（from abc import ABC, abstractmethod）
- AgentContext 是 dataclass

```python
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentContext:
    """统一 Agent 间通信格式"""
    session_id: str
    request_type: str                     # "generate_syllabus" | "teach" | "assess" | ...
    input_data: dict = field(default_factory=dict)
    agent_results: dict[str, Any] = field(default_factory=dict)
    state: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)


class BaseAgent(ABC):
    """所有 Agent 的基类"""
    
    name: str = "base"
    description: str = ""
    
    @abstractmethod
    async def process(self, context: AgentContext) -> AgentContext:
        """处理请求，更新 context.agent_results，返回 context"""
        raise NotImplementedError
    
    def get_capabilities(self) -> list[str]:
        return [self.name]
```

## Step 1.3：创建 tests/agents/ 和 conftest.py

创建目录 `tests/agents/`。

在 `tests/agents/conftest.py` 中提供：

```python
"""测试夹具"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# ^ 确保从项目根导入

import pytest
from agents.base_agent import AgentContext


@pytest.fixture
def sample_context():
    """返回一个基本的测试用 AgentContext"""
    return AgentContext(
        session_id="test-session-001",
        request_type="test",
        input_data={"topic": "Python基础", "level": "beginner"},
        state={"current_index": 0, "concepts": []},
    )
```

## Step 1.4：写单元测试验证

在 `tests/agents/test_base_agent.py`：

```python
"""测试 BaseAgent 和 AgentContext"""
from agents.base_agent import AgentContext, BaseAgent


def test_agent_context_creation():
    ctx = AgentContext(session_id="s1", request_type="test")
    assert ctx.session_id == "s1"
    assert ctx.request_type == "test"
    assert ctx.agent_results == {}
    assert ctx.state == {}


def test_agent_context_with_data():
    ctx = AgentContext(
        session_id="s1",
        request_type="test",
        input_data={"topic": "Python"},
        state={"index": 0},
    )
    assert ctx.input_data["topic"] == "Python"
```

## 验收标准

1. 新创建的文件：
   - `agents/__init__.py`
   - `agents/base_agent.py`
   - `tests/agents/__init__.py`（空的）
   - `tests/agents/conftest.py`
   - `tests/agents/test_base_agent.py`
2. 运行 `python -m pytest tests/agents/test_base_agent.py -v` 全部 PASS

## 不能做的

- 不要改任何已有文件
- 不要加任何 pip 依赖（只用标准库）
- 不要实现具体 Agent（后续步骤）
