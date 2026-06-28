# TEMPLATE.md — Virtual AI Tutor

## 参考模板
参考 agents/01-web-research-agent/agent.py 的结构和风格。

## 目标
实现一个虚拟AI导师agent，接收用户想学的主题和学习水平，生成个性化教学大纲并逐步教学。

## 必须保持的模式（不要改）

1. 单文件 agent.py
2. StateGraph 状态机构架
3. TypedDict 定义 State
4. 每个 Node 是一个函数 `def node_name(state: State) -> State`
5. build_graph() 组装节点
6. main() 函数用 argparse
7. if __name__ == "__main__": main()
8. 依赖用 requirements.txt
9. API Key 用 .env 文件
10. README.md 格式完全复制 01 的

## 需要改动的地方（精准定位）

### State 定义（原 search_results → 改成 syllabus）
```python
class TutorState(TypedDict):
    topic: str                    # 用户想学的主题
    level: str                    # beginner/intermediate/advanced
    syllabus: str                 # 生成的大纲
    current_lesson: int           # 当前教学到第几课
    lesson_content: str           # 当前课的内容
    conversation: list            # 对话历史
    messages: Annotated[list, add_messages]
```

### Node 1：syllabus_planner（原 search_web → 改这里）
```
原：search_web → 调Tavily搜索网页
改：syllabus_planner → 调LLM生成教学大纲
    System: "你是教学大纲设计专家。根据用户想学的主题{level}生成大纲。"
    输出格式：5-8个章节，每章含：标题、知识点列表、预估学习时间
```

### Node 2：lesson_generator（原 synthesize_report → 改这里）
```
原：synthesize_report → LLM合成报告
改：lesson_generator → 按大纲第一章生成教学内容
    包含：定义、公式/规则、代码示例（如果适用）、练习题
    输出完标记 <END_OF_TURN>，等待用户反馈再继续下一章
```

### 入口参数（原 --query → 改成 --topic 和 --level）
```
原：python agent.py --query "xxx"
改：python agent.py --topic "线性回归" --level beginner
    --level 可选：beginner / intermediate / advanced
```

## 运行验证
```bash
cp .env.example .env
# 填入你的 API Key（DeepSeek 或 OpenAI）
pip install -r requirements.txt
python agent.py --topic "Python基础" --level beginner
```

## 一句话给Claude Code
> 读 01-web-research-agent/agent.py 的结构。保持单文件、StateGraph、argparse入口完全不变。把 Node 1 改成大纲生成器，Node 2 改成教学器。入口加 --topic 和 --level 参数。
