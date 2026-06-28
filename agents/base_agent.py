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
