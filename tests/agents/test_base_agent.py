"""测试 BaseAgent 和 AgentContext"""
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from agents.base_agent import AgentContext, BaseAgent


def test_agent_context_creation():
    ctx = AgentContext(session_id="s1", request_type="test")
    assert ctx.session_id == "s1"
    assert ctx.request_type == "test"
    assert ctx.agent_results == {}
    assert ctx.state == {}


def test_agent_context_with_data():
    ctx = AgentContext(
        session_id="s1", request_type="test",
        input_data={"topic": "Python"}, state={"index": 0},
    )
    assert ctx.input_data["topic"] == "Python"
