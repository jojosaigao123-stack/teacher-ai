# 多 Agent 编排指南

## 一、Agent 编排的核心问题

构建类似飞象老师的产品，一次"生成教学动画"任务需要多个 AI 能力协作：

```
信息确认 → 课程规划 → 图片生成 → 音频生成 → 代码生成 → 资源组装 → 自动分类
```

核心问题是：
1. **如何定义每个 Agent 的输入/输出边界？**
2. **如何管理 Agent 之间传递的状态？**
3. **如何处理分支（信息不足时循环确认）和并行（图片/音频/代码同时生成）？**
4. **失败了怎么重试？中断了怎么恢复？**

---

## 二、三种方案详细对比

### 2.1 方案 A：Dify 可视化工作流

**定位**：零代码 / 低代码，快速验证

**工作方式**：在 Web 画布上拖拽节点 → 连线 → 配置参数 → 发布

```
适用阶段：MVP 验证（2-4周）
上手时间：1-2 天
代码量：几乎为零
```

**Dify 工作流节点类型**：

| 节点类型 | 作用 | 对应到教育场景 |
|---------|------|-------------|
| LLM | 调用大模型 | 课程规划、代码生成 |
| 知识检索 | 查询知识库 | 检索相关教案和题目 |
| 条件分支 | if/else 路由 | 信息是否完整？选择哪条管线？ |
| 代码执行 | 运行 Python/JS | 调用 Neo4j、处理数据 |
| HTTP 请求 | 调用外部 API | 文生图 API、TTS API |
| 变量聚合 | 合并多路结果 | 合并图片+音频+代码 |
| 回复 | 输出给用户 | 返回最终结果 |

**Dify 方案的教学动画工作流设计**：

```
开始
  │
  ▼
[LLM: 意图识别] ──→ 判断任务类型
  │
  ▼
[条件分支] ──→ 教学动画 / 教案 / 命题
  │
  ▼
[LLM: 信息确认] ──→ 检查是否缺少关键参数
  │
  ▼
[条件分支] ──→ 信息完整？
  │  否 → [回复: 请补充信息] → 等待用户输入 → 循环
  │  是 ↓
  ▼
[知识检索] ──→ 查询知识库获取相关教案/课标
  │
  ▼
[LLM: 课程规划] ──→ 生成动画设计方案
  │
  ▼
[LLM: 代码生成] ──→ 生成 HTML 代码
  │
  ▼
[回复: 输出结果]
```

**限制**：
- 不支持真正的并行节点（图片/音频/代码不能同时生成）
- Human-in-the-loop（信息确认循环）的实现不够灵活
- 复杂的状态管理需要写代码插件
- 适合验证"核心流程能不能跑通"，不适合生产环境

**部署命令**：

```bash
git clone https://github.com/langgenius/dify.git
cd dify/docker
cp .env.example .env
docker compose up -d
# 访问 http://localhost/install
```

---

### 2.2 方案 B：LangGraph 图编排

**定位**：代码级控制，带状态管理和可观测性

**工作方式**：用 Python 代码定义状态图（State Graph），每个节点是一个函数

```
适用阶段：正式开发（4-8周）
上手时间：1-2 周
代码量：中等
```

**完整的教学动画 LangGraph 实现**：

```python
from typing import TypedDict, Literal, Annotated
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
import operator

# ==================== 1. 定义状态 ====================

class AnimationState(TypedDict):
    # 用户输入
    user_query: str
    user_id: str

    # 信息确认阶段
    confirmed_params: dict          # {"subject": "数学", "grade": "高一", ...}
    missing_params: list[str]       # ["publisher"]
    confirm_attempts: int           # 确认尝试次数

    # 用户画像（从记忆系统加载）
    user_profile: dict

    # 知识检索结果
    knowledge_context: dict         # 知识图谱查询结果
    rag_results: list[dict]         # 向量检索结果

    # 课程规划
    lesson_plan: dict               # 动画设计方案

    # 生成结果
    generated_images: list[dict]    # [{"url": "...", "prompt": "..."}]
    generated_audio: list[dict]     # [{"url": "...", "step": 0}]
    generated_code: str             # HTML 代码

    # 最终输出
    final_html: str                 # 组装后的完整 HTML
    classification: dict            # {"subject": "化学", "grade": "高一", ...}

    # 错误处理
    errors: Annotated[list[str], operator.add]  # 累加式错误收集
    messages: Annotated[list[dict], operator.add]  # 对话历史


# ==================== 2. 定义节点函数 ====================

async def load_memory(state: AnimationState) -> dict:
    """加载用户记忆"""
    user_id = state["user_id"]
    profile = profile_manager.get_profile(user_id)
    memories = semantic_memory.recall(user_id, state["user_query"], top_k=3)

    # 用画像预填已知参数
    pre_filled = {}
    if profile.subjects:
        pre_filled["subject"] = profile.subjects[0]
    if profile.grade:
        pre_filled["grade"] = profile.grade
    if profile.publisher:
        pre_filled["publisher"] = profile.publisher

    return {
        "user_profile": asdict(profile),
        "confirmed_params": pre_filled,
    }


async def check_info_completeness(state: AnimationState) -> dict:
    """检查信息是否完整，确定缺失字段"""
    required = ["subject", "grade", "publisher", "topic"]
    confirmed = state.get("confirmed_params", {})
    missing = [f for f in required if f not in confirmed or not confirmed[f]]

    return {"missing_params": missing}


async def ask_for_info(state: AnimationState) -> dict:
    """生成信息确认消息"""
    missing = state["missing_params"]
    attempts = state.get("confirm_attempts", 0)

    field_labels = {
        "subject": "学科（如：数学、化学）",
        "grade": "年级（如：高一、七年级）",
        "publisher": "教材版本（如：人教版2024、北师大版）",
        "topic": "具体知识点或章节",
    }

    if attempts >= 2:
        # 超过2次未回答，用默认值
        defaults = {"subject": "数学", "publisher": "人教版2024"}
        return {
            "confirmed_params": {**state["confirmed_params"], **defaults},
            "missing_params": [],
            "confirm_attempts": attempts + 1,
        }

    prompt_parts = ["为了生成更精准的教学动画，请确认以下信息："]
    for i, field in enumerate(missing, 1):
        prompt_parts.append(f"{i}. {field_labels.get(field, field)}")

    return {
        "messages": [{"role": "assistant", "content": "\n".join(prompt_parts)}],
        "confirm_attempts": attempts + 1,
    }


async def search_knowledge(state: AnimationState) -> dict:
    """知识图谱查询 + 向量检索"""
    params = state["confirmed_params"]
    topic = params.get("topic", state["user_query"])

    # 知识图谱精确查询
    kg_result = await neo4j_query(
        subject=params.get("subject"),
        keyword=topic,
    )

    # 向量语义检索
    rag_result = await vector_search(
        query=topic,
        filters={"subject": params.get("subject")},
        top_k=5,
    )

    return {
        "knowledge_context": kg_result,
        "rag_results": rag_result,
    }


async def plan_lesson(state: AnimationState) -> dict:
    """LLM 生成课程设计方案"""
    context = build_planning_context(state)

    plan = await llm_client.chat(
        messages=[
            {"role": "system", "content": "你是资深教研员，请设计教学动画方案。"},
            {"role": "user", "content": context},
        ],
        response_format={"type": "json_object"},
    )

    return {"lesson_plan": json.loads(plan)}


async def generate_images(state: AnimationState) -> dict:
    """并行生成所有教学图片"""
    plan = state["lesson_plan"]
    image_prompts = plan.get("image_prompts", [])

    import asyncio
    tasks = [call_image_api(prompt) for prompt in image_prompts]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    images = []
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            state["errors"].append(f"图片生成失败: {image_prompts[i]}")
        else:
            images.append(result)

    return {"generated_images": images}


async def generate_audio(state: AnimationState) -> dict:
    """并行生成讲解音频"""
    plan = state["lesson_plan"]
    audio_scripts = plan.get("audio_scripts", [])

    import asyncio
    tasks = [call_tts_api(script) for script in audio_scripts]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    audios = []
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            state["errors"].append(f"音频生成失败: step {i}")
        else:
            audios.append({"url": result, "step": i})

    return {"generated_audio": audios}


async def generate_code(state: AnimationState) -> dict:
    """LLM 生成交互式 HTML 代码"""
    plan = state["lesson_plan"]
    images = state.get("generated_images", [])
    audios = state.get("generated_audio", [])

    code_prompt = build_code_generation_prompt(plan, images, audios)

    code = await llm_client.chat(
        messages=[
            {"role": "system", "content": CODE_GEN_SYSTEM_PROMPT},
            {"role": "user", "content": code_prompt},
        ],
        temperature=0.2,
    )

    return {"generated_code": code}


async def assemble_output(state: AnimationState) -> dict:
    """组装最终 HTML（外层容器 + 内层教学内容）"""
    inner_html = state["generated_code"]

    # 上传资源到 CDN
    cdn_url = await upload_to_cdn(inner_html)

    # 包装外层容器（水印、埋点、重定向）
    final_html = wrap_with_container(
        inner_html=inner_html,
        cdn_url=cdn_url,
        chat_id=state.get("task_id", ""),
    )

    return {"final_html": final_html}


async def classify_content(state: AnimationState) -> dict:
    """自动分类：学科、年级、章节"""
    classification = await llm_client.chat(
        messages=[{
            "role": "user",
            "content": f"请为以下教学内容分类，输出JSON格式"
                       f"(subject, publisher, grade, chapter):\n"
                       f"{state['lesson_plan'].get('title', '')}",
        }],
        response_format={"type": "json_object"},
    )
    return {"classification": json.loads(classification)}


# ==================== 3. 定义路由函数 ====================

def should_ask_or_proceed(state: AnimationState) -> Literal["ask_info", "search"]:
    """条件路由：信息完整则检索，否则询问"""
    if state.get("missing_params"):
        return "ask_info"
    return "search"


# ==================== 4. 构建图 ====================

def build_animation_graph() -> StateGraph:
    graph = StateGraph(AnimationState)

    # 添加节点
    graph.add_node("load_memory", load_memory)
    graph.add_node("check_info", check_info_completeness)
    graph.add_node("ask_info", ask_for_info)
    graph.add_node("search_knowledge", search_knowledge)
    graph.add_node("plan_lesson", plan_lesson)
    graph.add_node("generate_images", generate_images)
    graph.add_node("generate_audio", generate_audio)
    graph.add_node("generate_code", generate_code)
    graph.add_node("assemble", assemble_output)
    graph.add_node("classify", classify_content)

    # 定义边
    graph.set_entry_point("load_memory")
    graph.add_edge("load_memory", "check_info")

    # 条件路由：信息是否完整
    graph.add_conditional_edges(
        "check_info",
        should_ask_or_proceed,
        {
            "ask_info": "ask_info",
            "search": "search_knowledge",
        },
    )

    # 信息确认后重新检查
    graph.add_edge("ask_info", "check_info")

    # 主流程
    graph.add_edge("search_knowledge", "plan_lesson")

    # 并行生成（LangGraph 中通过 fan-out 实现）
    graph.add_edge("plan_lesson", "generate_images")
    graph.add_edge("plan_lesson", "generate_audio")
    graph.add_edge("plan_lesson", "generate_code")

    # 汇聚
    graph.add_edge("generate_images", "assemble")
    graph.add_edge("generate_audio", "assemble")
    graph.add_edge("generate_code", "assemble")

    graph.add_edge("assemble", "classify")
    graph.add_edge("classify", END)

    return graph.compile(checkpointer=MemorySaver())


# ==================== 5. 运行 ====================

async def run_animation_pipeline(user_query: str, user_id: str):
    graph = build_animation_graph()

    initial_state = {
        "user_query": user_query,
        "user_id": user_id,
        "confirmed_params": {},
        "missing_params": [],
        "confirm_attempts": 0,
        "errors": [],
        "messages": [],
    }

    config = {"configurable": {"thread_id": f"animation_{user_id}"}}

    result = await graph.ainvoke(initial_state, config)
    return result
```

**LangGraph 优势总结**：
- `MemorySaver` → 断点恢复（任务中断可从上次状态继续）
- `add_conditional_edges` → 条件路由（信息不足则循环）
- `Annotated[list, operator.add]` → 累加式状态（错误不会被覆盖）
- 接入 LangSmith → 每步可视化追踪

**限制**：
- 真正的并行 fan-out/fan-in 需要 LangGraph 0.5+ 的 `Send` API，配置较复杂
- 学习曲线陡峭
- 调试复杂图时仍然不直观

---

### 2.3 方案 C：自定义 Pipeline

**定位**：完全自主可控，生产环境最终形态

**工作方式**：用纯 Python 实现 Pipeline + Step 抽象

```
适用阶段：生产优化（8-16周）
上手时间：取决于团队经验
代码量：较多，但每行都可控
```

**核心框架实现**：

```python
import asyncio
import uuid
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class StepResult:
    status: StepStatus
    data: dict = field(default_factory=dict)
    error: str = None
    duration_ms: int = 0


class BaseStep(ABC):
    """所有 Step 的基类"""

    name: str = "unnamed_step"
    max_retries: int = 2
    timeout_seconds: int = 120

    @abstractmethod
    async def execute(self, state: dict) -> dict:
        """执行步骤，返回要合并到 state 的数据"""
        ...

    async def should_skip(self, state: dict) -> bool:
        """是否跳过此步骤"""
        return False

    async def on_error(self, state: dict, error: Exception) -> dict:
        """错误处理钩子"""
        return {"errors": state.get("errors", []) + [f"{self.name}: {str(error)}"]}

    async def run(self, state: dict) -> StepResult:
        """带重试和超时的执行包装"""
        if await self.should_skip(state):
            return StepResult(status=StepStatus.SKIPPED)

        start = datetime.now()
        last_error = None

        for attempt in range(self.max_retries + 1):
            try:
                result_data = await asyncio.wait_for(
                    self.execute(state),
                    timeout=self.timeout_seconds,
                )
                duration = int((datetime.now() - start).total_seconds() * 1000)
                logger.info(f"Step [{self.name}] completed in {duration}ms")
                return StepResult(
                    status=StepStatus.COMPLETED,
                    data=result_data,
                    duration_ms=duration,
                )
            except Exception as e:
                last_error = e
                logger.warning(
                    f"Step [{self.name}] attempt {attempt+1} failed: {e}"
                )
                if attempt < self.max_retries:
                    await asyncio.sleep(2 ** attempt)  # 指数退避

        error_data = await self.on_error(state, last_error)
        return StepResult(
            status=StepStatus.FAILED,
            data=error_data,
            error=str(last_error),
        )


class ParallelStep(BaseStep):
    """并行执行多个子步骤"""

    def __init__(self, steps: list[BaseStep]):
        self.steps = steps
        self.name = f"parallel({','.join(s.name for s in steps)})"

    async def execute(self, state: dict) -> dict:
        tasks = [step.run(state) for step in self.steps]
        results = await asyncio.gather(*tasks)

        merged = {}
        for result in results:
            if result.data:
                merged.update(result.data)
        return merged


class ConditionalLoop(BaseStep):
    """条件循环：重复执行直到条件满足"""

    def __init__(self, step: BaseStep,
                 condition_fn,  # (state) -> bool，返回 True 表示继续循环
                 max_iterations: int = 5):
        self.step = step
        self.condition_fn = condition_fn
        self.max_iterations = max_iterations
        self.name = f"loop({step.name})"

    async def execute(self, state: dict) -> dict:
        merged = {}
        for i in range(self.max_iterations):
            if not self.condition_fn({**state, **merged}):
                break
            result = await self.step.run({**state, **merged})
            if result.data:
                merged.update(result.data)
        return merged


class Pipeline:
    """按顺序执行一组 Step，并管理状态"""

    def __init__(self, name: str, steps: list[BaseStep]):
        self.name = name
        self.steps = steps

    async def run(self, initial_state: dict) -> dict:
        state = {**initial_state}
        state["_pipeline"] = self.name
        state["_run_id"] = str(uuid.uuid4())
        state["_step_results"] = []

        logger.info(f"Pipeline [{self.name}] started, run_id={state['_run_id']}")

        for step in self.steps:
            result = await step.run(state)

            state["_step_results"].append({
                "step": step.name,
                "status": result.status.value,
                "duration_ms": result.duration_ms,
                "error": result.error,
            })

            if result.data:
                state.update(result.data)

            # 遇到致命错误则中止
            if result.status == StepStatus.FAILED:
                if not self._is_recoverable(step):
                    logger.error(f"Pipeline [{self.name}] aborted at [{step.name}]")
                    state["_status"] = "failed"
                    return state

        state["_status"] = "completed"
        logger.info(f"Pipeline [{self.name}] completed")
        return state

    def _is_recoverable(self, step: BaseStep) -> bool:
        """图片/音频生成失败不致命，代码生成失败则中止"""
        return step.name in ("generate_images", "generate_audio")
```

**使用自定义 Pipeline 实现教学动画生成**：

```python
class InfoConfirmStep(BaseStep):
    name = "info_confirm"

    async def execute(self, state: dict) -> dict:
        profile = state.get("user_profile", {})
        query = state["user_query"]

        # 用 LLM 分析 query，提取已有参数
        extraction = await llm_extract_params(query, profile)
        confirmed = extraction.get("params", {})
        missing = extraction.get("missing", [])

        return {"confirmed_params": confirmed, "missing_params": missing}


class KnowledgeSearchStep(BaseStep):
    name = "knowledge_search"

    async def execute(self, state: dict) -> dict:
        params = state["confirmed_params"]
        kg_result = await neo4j_query(params)
        rag_result = await vector_search(params)
        return {
            "knowledge_context": kg_result,
            "rag_results": rag_result,
        }


class PlanningStep(BaseStep):
    name = "planning"

    async def execute(self, state: dict) -> dict:
        plan = await llm_plan_lesson(state)
        return {"lesson_plan": plan}


class ImageGenStep(BaseStep):
    name = "generate_images"
    timeout_seconds = 180  # 图片生成可能较慢

    async def execute(self, state: dict) -> dict:
        prompts = state["lesson_plan"].get("image_prompts", [])
        images = await batch_generate_images(prompts)
        return {"generated_images": images}


class TTSGenStep(BaseStep):
    name = "generate_audio"
    timeout_seconds = 120

    async def execute(self, state: dict) -> dict:
        scripts = state["lesson_plan"].get("audio_scripts", [])
        audios = await batch_generate_tts(scripts)
        return {"generated_audio": audios}


class CodeGenStep(BaseStep):
    name = "generate_code"

    async def execute(self, state: dict) -> dict:
        code = await llm_generate_html(state)
        return {"generated_code": code}


class AssemblyStep(BaseStep):
    name = "assemble"

    async def execute(self, state: dict) -> dict:
        html = assemble_html(
            code=state["generated_code"],
            images=state.get("generated_images", []),
            audios=state.get("generated_audio", []),
        )
        cdn_url = await upload_to_cdn(html)
        return {"final_html": html, "cdn_url": cdn_url}


class ClassificationStep(BaseStep):
    name = "classify"

    async def execute(self, state: dict) -> dict:
        classification = await llm_classify(state["lesson_plan"])
        return {"classification": classification}


# 组装 Pipeline
animation_pipeline = Pipeline(
    name="教学动画生成",
    steps=[
        InfoConfirmStep(),
        ConditionalLoop(
            step=InfoConfirmStep(),
            condition_fn=lambda s: bool(s.get("missing_params")),
            max_iterations=3,
        ),
        KnowledgeSearchStep(),
        PlanningStep(),
        ParallelStep([
            ImageGenStep(),
            TTSGenStep(),
            CodeGenStep(),
        ]),
        AssemblyStep(),
        ClassificationStep(),
    ],
)

# 运行
async def handle_animation_request(user_query: str, user_id: str):
    profile = profile_manager.get_profile(user_id)
    memories = semantic_memory.recall(user_id, user_query)

    result = await animation_pipeline.run({
        "user_query": user_query,
        "user_id": user_id,
        "user_profile": asdict(profile),
        "semantic_memories": memories,
    })

    # 更新记忆
    await on_conversation_end(user_id, result)

    return result
```

---

## 三、方案选型决策树

```
你的情况是什么？
│
├── 还在验证想法，不确定用户要什么
│   └── → 方案 A: Dify（零代码，1周出原型）
│
├── 流程已确定，需要加入复杂逻辑
│   ├── 团队熟悉 Python + LangChain 生态
│   │   └── → 方案 B: LangGraph
│   └── 团队更熟悉其他语言/框架
│       └── → 方案 C: 自定义 Pipeline
│
├── 上生产，需要极致性能和可控性
│   └── → 方案 C: 自定义 Pipeline
│
└── 不确定
    └── → 阶段1: Dify → 阶段2: LangGraph → 阶段3: 自定义
```

---

## 四、三种方案维度对比

| 维度 | Dify | LangGraph | 自定义 Pipeline |
|------|------|-----------|---------------|
| **上手速度** | 1-2 天 | 1-2 周 | 2-4 周 |
| **代码量** | 几乎无 | 中等 (500-1000行) | 较多 (1500-3000行) |
| **状态管理** | 内置（有限） | 内置（强大） | 需自建 |
| **条件路由** | 拖拽配置 | `add_conditional_edges` | `ConditionalLoop` 类 |
| **并行执行** | 不支持 | 支持（Send API） | `ParallelStep` + `asyncio.gather` |
| **断点恢复** | 不支持 | `MemorySaver` / `SqliteSaver` | 需自建（Redis + 状态快照） |
| **可观测性** | 内置面板 | LangSmith | 需接入 OpenTelemetry |
| **Human-in-the-loop** | 有限支持 | `interrupt_before` / `interrupt_after` | 需自建 |
| **部署复杂度** | Docker 一键 | 代码部署 | 代码部署 |
| **框架锁定风险** | 中 | 中（LangChain 生态） | 无 |
| **适合团队规模** | 1-3 人 | 3-8 人 | 5-15 人 |

---

## 五、关键设计原则（三种方案通用）

### 5.1 状态是一等公民

所有 Agent 共享一个 State 字典。每个 Agent 只读自己需要的字段，只写自己负责的字段。

```python
# 好的做法：每个 Step 声明自己的输入/输出
class PlanningStep(BaseStep):
    """
    输入: confirmed_params, knowledge_context, rag_results, user_profile
    输出: lesson_plan
    """
    async def execute(self, state: dict) -> dict:
        # 只读取自己需要的
        params = state["confirmed_params"]
        context = state["knowledge_context"]
        # 只返回自己负责的
        return {"lesson_plan": plan}
```

### 5.2 每个 Agent 可独立测试

```python
# 测试 PlanningStep 时，不需要真的跑前面的步骤
async def test_planning_step():
    step = PlanningStep()
    mock_state = {
        "confirmed_params": {"subject": "数学", "topic": "诱导公式"},
        "knowledge_context": {"standard_level": "理解"},
        "rag_results": [],
        "user_profile": {"grade": "高一"},
    }
    result = await step.run(mock_state)
    assert result.status == StepStatus.COMPLETED
    assert "lesson_plan" in result.data
```

### 5.3 幂等性

任何步骤失败后从上一步重新执行，不会产生副作用。

```python
class ImageGenStep(BaseStep):
    async def execute(self, state: dict) -> dict:
        prompts = state["lesson_plan"]["image_prompts"]
        already_generated = state.get("generated_images", [])

        # 只生成还没有的图片（幂等）
        remaining = [p for p in prompts
                     if p not in [img["prompt"] for img in already_generated]]

        new_images = await batch_generate_images(remaining)
        return {"generated_images": already_generated + new_images}
```

### 5.4 可观测性

```python
import time
import structlog

logger = structlog.get_logger()

class ObservableStep(BaseStep):
    """带可观测性的 Step 包装"""

    async def run(self, state: dict) -> StepResult:
        start = time.time()
        logger.info("step.start", step=self.name,
                    run_id=state.get("_run_id"))

        result = await super().run(state)

        logger.info("step.complete",
                    step=self.name,
                    status=result.status.value,
                    duration_ms=result.duration_ms,
                    error=result.error,
                    run_id=state.get("_run_id"))

        # 上报到监控系统（如 Prometheus / OpenTelemetry）
        metrics.step_duration.observe(
            result.duration_ms / 1000,
            labels={"step": self.name, "status": result.status.value},
        )

        return result
```

---

## 六、渐进式演进路径

```
  时间线        技术方案         目标                    产出
──────────────────────────────────────────────────────────
  第1-4周       Dify MVP        验证核心流程            能生成基本的教学HTML
                                收集用户反馈            确认用户真正需要什么
──────────────────────────────────────────────────────────
  第5-12周      LangGraph       完整功能实现            并行图片/音频/代码生成
                                状态管理+条件路由        信息确认循环、错误重试
                                接入记忆系统            用户画像+语义记忆
──────────────────────────────────────────────────────────
  第13-24周     自定义Pipeline   生产环境优化            性能优化、成本控制
                                多管线（动画/教案/命题）  统一的 Pipeline 抽象
                                完善监控和运维           日志、告警、灰度发布
──────────────────────────────────────────────────────────
```

每个阶段的**退出标准**：
- Dify → LangGraph：当你明确知道需要哪些 Agent、每个 Agent 的输入输出是什么
- LangGraph → 自定义：当 LangGraph 的限制成为瓶颈（性能、定制化、多语言）
