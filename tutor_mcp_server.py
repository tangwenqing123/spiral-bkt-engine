# -*- coding: utf-8 -*-
"""
MCP Server — Virtual AI Tutor

暴露教学能力为 MCP 工具，供其他系统（AI书籍内化 / Hermes）调用。

启动：
    python tutor_mcp_server.py
"""

import os
import sys
import json
from pathlib import Path

# 项目根目录
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

# 导入 tutor 核心模块
from agent import generate_syllabus
from tutor_engine import TutorEngine
from storage import save_session, load_session, list_sessions as storage_list_sessions
from bkt_engine import BKTTracker


# ============================================================
# MCP Server
# ============================================================

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("AI Tutor", log_level="WARNING")


# 缓存 engine（MCP 进程内单例）
_engine = None


def get_engine() -> TutorEngine:
    """获取 tutor engine 实例"""
    global _engine
    if _engine is None:
        _engine = TutorEngine()
    return _engine


def _reconstruct_session(session_id: str) -> dict | None:
    """从 storage 恢复 session 到 engine 内存"""
    data = load_session(session_id)
    if not data:
        return None
    engine = get_engine()
    engine.resume_session(data)
    return data


@mcp.tool()
def tutor_start(topic: str, level: str = "beginner") -> str:
    """开始一个新的学习会话

    Args:
        topic: 学习主题（如：Transformer、线性回归）
        level: 学习水平（beginner/intermediate/advanced，默认 beginner）
    """
    engine = get_engine()
    result = engine.start_session(topic, level)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def tutor_teach(session_id: str) -> str:
    """获取当前知识点的教学内容（讲解+题目）

    Args:
        session_id: 会话ID
    """
    data = _reconstruct_session(session_id)
    if not data:
        return json.dumps({"error": "会话不存在"}, ensure_ascii=False)

    engine = get_engine()
    result = engine.teach(session_id)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def tutor_answer(session_id: str, concept_id: str, answer: str) -> str:
    """提交答案并更新掌握度

    Args:
        session_id: 会话ID
        concept_id: 知识点ID
        answer: 用户答案（如 "A"、"B"）
    """
    data = _reconstruct_session(session_id)
    if not data:
        return json.dumps({"error": "会话不存在"}, ensure_ascii=False)

    engine = get_engine()
    result = engine.answer(session_id, concept_id, answer)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def tutor_state(session_id: str) -> str:
    """获取会话状态（掌握度、进度、知识点列表）

    Args:
        session_id: 会话ID
    """
    data = _reconstruct_session(session_id)
    if not data:
        return json.dumps({"error": "会话不存在"}, ensure_ascii=False)

    engine = get_engine()
    result = engine.get_state(session_id)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def tutor_list_sessions() -> str:
    """列出所有已保存的学习会话"""
    sessions = storage_list_sessions()
    return json.dumps(sessions, ensure_ascii=False, indent=2)


@mcp.tool()
def tutor_resume(session_id: str) -> str:
    """恢复一个已保存的学习会话

    Args:
        session_id: 会话ID
    """
    data = load_session(session_id)
    if not data:
        return json.dumps({"error": "会话不存在"}, ensure_ascii=False)

    engine = get_engine()
    result = engine.resume_session(data)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def tutor_generate_syllabus(topic: str, level: str = "beginner") -> str:
    """快速生成教学大纲（不创建会话）

    Args:
        topic: 学习主题
        level: 学习水平（默认为 beginner）
    """
    try:
        syllabus = generate_syllabus(topic, level)
        return syllabus
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run(transport="stdio")
