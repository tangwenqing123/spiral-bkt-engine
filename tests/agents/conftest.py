"""测试夹具"""
import sys
import os
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec
import pytest

# 动态添加项目根目录到 Python 路径
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# 尝试导入，失败时使用 importlib 作为后备
try:
    from agents.base_agent import AgentContext
    from agents.teaching_agent import TeachingAgent
    from agents.assessment_agent import AssessmentAgent
    from agents.evaluation_agent import EvaluationAgent
    from agents.orchestrator_agent import OrchestratorAgent
except ModuleNotFoundError:
    # 直接加载模块文件
    base_agent_path = project_root / "agents" / "base_agent.py"
    spec = spec_from_file_location("agents.base_agent", base_agent_path)
    module = module_from_spec(spec)
    sys.modules["agents.base_agent"] = module
    spec.loader.exec_module(module)
    AgentContext = module.AgentContext

    # 加载其他模块
    modules_to_load = [
        "bkt_engine",
        "agents.knowledge_tracker_agent",
        "agents.curriculum_agent",
        "agents.teaching_agent",
        "agents.assessment_agent",
        "agents.evaluation_agent",
        "agents.student_profile_agent",
        "agents.orchestrator_agent",
    ]
    for mod_name in modules_to_load:
        if mod_name in sys.modules:
            continue
        mod_path = project_root / f"{mod_name.replace('.', '/')}.py"
        if mod_path.exists():
            spec = spec_from_file_location(mod_name, mod_path)
            mod = module_from_spec(spec)
            sys.modules[mod_name] = mod
            spec.loader.exec_module(mod)


@pytest.fixture
def sample_context():
    """返回一个基本的测试用 AgentContext"""
    return AgentContext(
        session_id="test-session-001",
        request_type="test",
        input_data={"topic": "Python基础", "level": "beginner"},
        state={"current_index": 0, "concepts": []},
    )
