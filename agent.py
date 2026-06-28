"""
Virtual AI Tutor - Core Engine

Generates personalized learning syllabus and lessons using DeepSeek LLM.

Usage:
    # As CLI
    python agent.py --topic "Python基础" --level beginner

    # As module
    from agent import generate_syllabus, generate_lesson
    syllabus = generate_syllabus("Python基础", "beginner")
    lesson = generate_lesson("Python基础", "beginner", syllabus, 1)
"""

import argparse
import os
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

# Note: load_dotenv is called inside get_llm() to ensure fresh values on each call


# ==================== Level Descriptions ====================

LEVEL_DESCRIPTIONS = {
    "beginner": "零基础入门，不需要任何前置知识。用最通俗的语言解释，多举生活例子。",
    "intermediate": "有基础了解，知道基本概念。深入讲解原理和实现细节，提供代码示例。",
    "advanced": "已有扎实基础。讲解高级主题、前沿进展、优化技巧和工程实践。",
}


# ==================== LLM Setup ====================

def get_llm():
    """Create LLM instance from env (DeepSeek via OpenAI-compatible API)."""
    # Reload env to ensure we have the latest values
    base_dir = os.path.dirname(os.path.abspath(__file__))
    load_dotenv(os.path.join(base_dir, '.env'), override=True)

    # Support multiple env var names - check DEEPSEEK first to avoid system env override
    api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    model = os.getenv("LLM_MODEL", "deepseek-v4-flash")

    if not api_key:
        raise ValueError("API key not found. Set LLM_API_KEY, OPENAI_API_KEY, or DEEPSEEK_API_KEY in .env")

    llm = ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=0.7,
    )
    return llm


# ==================== Public API Functions ====================

def generate_syllabus(topic: str, level: str = "beginner") -> str:
    """
    Generate a learning syllabus for the given topic and level.

    Args:
        topic: The subject to learn (e.g., "Python基础", "线性回归")
        level: Learning level - "beginner", "intermediate", or "advanced"

    Returns:
        Markdown-formatted syllabus string
    """
    llm = get_llm()
    level_desc = LEVEL_DESCRIPTIONS.get(level, LEVEL_DESCRIPTIONS["beginner"])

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


def generate_lesson(topic: str, level: str, syllabus: str, lesson_number: int = 1) -> str:
    """
    Generate detailed lesson content for a specific chapter.

    Args:
        topic: The subject to learn
        level: Learning level
        syllabus: The syllabus from generate_syllabus()
        lesson_number: Which chapter to teach (1-based index)

    Returns:
        Markdown-formatted lesson content string, ending with <END_OF_TURN>
    """
    llm = get_llm()
    level_desc = LEVEL_DESCRIPTIONS.get(level, LEVEL_DESCRIPTIONS["beginner"])

    messages = [
        SystemMessage(content="""你是一位经验丰富的导师。根据教学大纲和当前进度，生成一节完整的教学内容。

要求：
1. 从大纲的第N章开始教学（N由请求指定）
2. 包含：定义解释、核心原理、具体例子、代码示例（如果适用）、练习题
3. 语言要匹配学员水平
4. 每教完一个知识点后停顿，用 <END_OF_TURN> 标记
5. 多用类比和实际生活例子帮助理解

用中文输出。"""),
        HumanMessage(content=f"主题：{topic}\n学习水平：{level}\n水平说明：{level_desc}\n\n大纲：\n{syllabus}\n\n请开始教学第{lesson_number}章的内容。"),
    ]

    response = llm.invoke(messages)
    return response.content


# ==================== CLI Entry Point ====================

def main():
    """CLI entry point for backward compatibility."""
    parser = argparse.ArgumentParser(description="Virtual AI Tutor")
    parser.add_argument("--topic", default="Python基础", help="你想学的主题")
    parser.add_argument(
        "--level",
        default="beginner",
        choices=["beginner", "intermediate", "advanced"],
        help="你的学习水平",
    )
    args = parser.parse_args()

    print(f"\n{'='*60}")
    print("Virtual AI Tutor")
    print(f"{'='*60}")
    print(f"Topic: {args.topic}")
    print(f"Level: {args.level}")
    print(f"{'='*60}\n")

    # Generate syllabus
    print("[1/2] Generating syllabus...")
    syllabus = generate_syllabus(args.topic, args.level)
    print("=" * 60)
    print("[Syllabus]:")
    print("-" * 60)
    print(syllabus)
    print()

    # Generate first lesson
    print("[2/2] Generating first lesson...")
    lesson = generate_lesson(args.topic, args.level, syllabus, 1)
    print("=" * 60)
    print("[Lesson - Chapter 1]:")
    print("-" * 60)
    print(lesson)
    print("\n" + "=" * 60)
    print("[Done!]")


if __name__ == "__main__":
    main()
