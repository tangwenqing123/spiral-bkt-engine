# Virtual AI Tutor — 实施文档

## 一句话方案

用 `01-web-research-agent` 的 **单文件LangGraph模式** 实现 EduGPT 的 **教学流程**。

## 参考模板

仓库坐标：`agents/01-web-research-agent/`

| 文件 | 作用 |
|------|------|
| `agent.py` | 单文件Agent，StateGraph模式，search→synthesize两个Node |
| `README.md` | 说明文档格式 |
| `.env.example` | API Key 模板 |
| `requirements.txt` | 依赖 |
| `metadata.yaml` | 元数据 |

## 目标架构

```
用户输入"想学XX" 
  → Node1: syllabus_planner（两个角色扮演Agent讨论→生成大纲）
  → Node2: lesson_generator（按大纲生成第一课内容）
  → [交互循环] Node3: teacher_respond（回答学生问题,逐步教学）
  
架构和01完全一致：StateGraph + 2个Node + 1个交互循环
```

## 给 Claude Code 的指令

对 Claude Code 只说这段话：

```
读 agents/01-web-research-agent/ 的 agent.py。

完全保持它的文件结构、单文件模式、StateGraph 模式、argparse 入口、README 格式。

现在实现一个 Virtual AI Tutor。改三处：
1. State 定义：把 search_results 改成 syllabus（大纲）和 lesson（当前课）
2. Node 1（原 search_web）：改成 syllabus_planner — 接收用户想学的主题，用LLM生成一份教学大纲（含5-8个章节，每个章节含知识点列表）
3. Node 2（原 synthesize_report）：改成 lesson_generator — 根据大纲的第一章，生成详细教学内容（定义+公式+例子+练习题）

入口参数：python agent.py --topic "线性回归" --level beginner/intermediate/advanced

不要改框架结构，不要加多余文件。
```

## 为什么这样就能稳定

| 对比 | 传统方法（你的13文档） | 模板驱动法（这个方案） |
|------|---------------------|--------------------|
| AI看到什么 | 13份长篇描述 | 1份可运行代码+1句话指令 |
| AI任务 | "理解文档→自己设计架构→写代码" | "改模板里的3个函数" |
| 跑偏概率 | 高（理解偏差+设计偏差+实现偏差） | 低（模板固定了骨架，只改内容） |
| 验证方式 | 要通读代码检查 | 直接 python agent.py --topic "xx" 看输出 |
| 可复用性 | 每新项目重写文档 | 每次换模板就行，越来越快 |

## 精髓：你能学到什么

**1. 模式识别（最重要的能力）**
- 看 01-web-research-agent → 认出"StateGraph + Node1→Node2" 是LangGraph通用模式
- 看任何新需求 → 套进这个模式里
- 这就是你能"做出来"的关键：不是从零设计，是**用已有模板去套新需求**

**2. 模版参数化**
- 每次只改三样：State字段、Node逻辑、入口参数
- 其他（导入、图构建、main函数、argparse、README格式）完全不动
- 这叫"关注点分离"——你知道什么该动、什么不该动

**3. 验证思维**
- 写之前先想"怎么验证"：`python agent.py --topic "XX"`
- 每个改造都有明确的测试命令
- AI写的代码好不好，跑一下就知道，不用看代码

## 进阶：以后你怎么自己写

等你用这个模式做完03-pdf-qa-agent、14-social-media-agent、Virtual AI Tutor之后，你会发现：

1. 每个agent的差异只在 State + Node 逻辑 + 入口参数
2. 你能总结出自己的"Agent模板库"
3. 看到新需求 → 立刻匹配最接近的模板 → 改3处 → 跑通

**这就是"掌握"——不是背代码，是建立模式匹配的直觉。**
