# 用户记忆系统设计指南

## 一、为什么教育场景特别需要记忆

教育 AI 产品中，老师的核心信息（学科、年级、教材版本、学情）是**跨会话恒定的**。
如果每次对话都要重新问"你教什么学科？用哪个版本教材？"，体验会极差。

好的记忆系统应该做到：
1. **第一次问了就记住**：教材版本、学段、教学偏好等只问一次
2. **随时间演化**：老师升到高二了，自动更新画像
3. **上下文相关**：上次生成了三角函数的动画，这次做诱导公式时能关联
4. **分级置信**：用户明确说的信息（高置信）vs AI推测的信息（低置信，需确认）

---

## 二、三层记忆架构

```
┌─────────────────────────────────────────────────────────┐
│                    新对话开始                               │
│                        │                                  │
│    ┌──────────────────┼──────────────────┐               │
│    ▼                  ▼                  ▼               │
│ ┌──────────┐  ┌───────────────┐  ┌──────────────┐       │
│ │ 短期记忆   │  │ 长期记忆-画像   │  │ 长期记忆-语义  │       │
│ │          │  │              │  │             │       │
│ │ 当前对话   │  │ 结构化字段     │  │ 非结构化事实   │       │
│ │ 最近5-10轮 │  │ 学科/年级/版本  │  │ "学生几何差"   │       │
│ │          │  │ 偏好/班级人数   │  │ "上次做了xx"   │       │
│ │ Redis     │  │ PostgreSQL    │  │ 向量DB/Mem0   │       │
│ │ TTL:2小时  │  │ 永久          │  │ 永久+衰减     │       │
│ └────┬─────┘  └───────┬───────┘  └──────┬───────┘       │
│      │                │                  │               │
│      └────────────────┼──────────────────┘               │
│                       ▼                                  │
│              ┌─────────────────┐                         │
│              │ System Prompt    │                         │
│              │ 组装注入 LLM      │                         │
│              └─────────────────┘                         │
│                       │                                  │
│                       ▼                                  │
│              ┌─────────────────┐                         │
│              │ 对话进行中...      │                         │
│              └────────┬────────┘                         │
│                       │                                  │
│                       ▼                                  │
│              ┌─────────────────┐                         │
│              │ 对话结束 → 提炼    │                         │
│              │ 更新画像 + 存语义   │                         │
│              └─────────────────┘                         │
└─────────────────────────────────────────────────────────┘

另有：
┌─────────────┐
│ 工作记忆      │  当前任务的中间状态
│ Redis/State  │  如"已确认学段=高一，还缺教材版本"
│ 任务结束销毁   │
└─────────────┘
```

---

## 三、短期记忆（对话上下文）

### 3.1 设计方案

最简单的一层，就是当前会话的聊天历史。

```python
import redis
import json
from datetime import timedelta

r = redis.Redis(host='localhost', port=6379, db=0)

class ShortTermMemory:
    """短期记忆：管理当前会话的对话历史"""

    MAX_TURNS = 10          # 最多保留 10 轮对话
    TTL = timedelta(hours=2) # 2小时无活动自动过期

    def __init__(self, user_id: str, session_id: str):
        self.key = f"stm:{user_id}:{session_id}"

    def add_message(self, role: str, content: str):
        """添加一条消息"""
        messages = self.get_messages()
        messages.append({"role": role, "content": content})

        # 滑动窗口：超过 MAX_TURNS 则裁剪
        if len(messages) > self.MAX_TURNS * 2:  # 每轮 user+assistant = 2条
            messages = messages[-(self.MAX_TURNS * 2):]

        r.setex(self.key, self.TTL, json.dumps(messages, ensure_ascii=False))

    def get_messages(self) -> list[dict]:
        """获取当前会话的所有消息"""
        data = r.get(self.key)
        return json.loads(data) if data else []

    def summarize_and_compress(self, llm_client) -> str:
        """当对话过长时，用 LLM 做摘要压缩"""
        messages = self.get_messages()
        if len(messages) <= 6:
            return None

        old_messages = messages[:-6]  # 保留最近 3 轮完整对话
        summary_prompt = f"""请将以下对话历史压缩为一段简洁的摘要，
保留关键信息（用户需求、已确认的参数、重要决策）：

{json.dumps(old_messages, ensure_ascii=False, indent=2)}"""

        summary = llm_client.chat(summary_prompt)

        # 用摘要替换旧消息
        compressed = [{"role": "system", "content": f"[对话摘要] {summary}"}]
        compressed.extend(messages[-6:])
        r.setex(self.key, self.TTL, json.dumps(compressed, ensure_ascii=False))
        return summary
```

---

## 四、长期记忆 — 用户画像（结构化）

### 4.1 数据库设计

```sql
CREATE TABLE user_profiles (
    user_id         VARCHAR(50) PRIMARY KEY,
    -- 教学基本信息
    subjects        JSONB DEFAULT '[]',         -- ["数学", "物理"]
    stage           VARCHAR(10),                -- '高中'
    grade           VARCHAR(10),                -- '高一'
    publisher       VARCHAR(50),                -- '人教版2024'
    -- 学情信息
    student_level   CHAR(1) DEFAULT 'B',        -- A/B/C
    class_size      INT,
    -- 教学偏好
    teaching_style  VARCHAR(50),                -- '游戏化', '讲练结合', '探究式'
    preferred_duration VARCHAR(20),             -- '1课时', '2课时'
    -- 置信度（每个字段的可信程度）
    confidence      JSONB DEFAULT '{}',
    -- 元数据
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW()
);

-- 记录每次画像变更的审计日志
CREATE TABLE profile_change_log (
    id          SERIAL PRIMARY KEY,
    user_id     VARCHAR(50) REFERENCES user_profiles(user_id),
    field_name  VARCHAR(50) NOT NULL,
    old_value   TEXT,
    new_value   TEXT NOT NULL,
    source      VARCHAR(20) NOT NULL,   -- 'user_explicit', 'ai_inferred', 'admin'
    confidence  FLOAT NOT NULL,
    session_id  VARCHAR(50),
    created_at  TIMESTAMP DEFAULT NOW()
);
```

### 4.2 画像管理器

```python
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime

@dataclass
class UserProfile:
    user_id: str
    subjects: list[str] = field(default_factory=list)
    stage: str = None           # '小学', '初中', '高中'
    grade: str = None           # '高一'
    publisher: str = None       # '人教版2024'
    student_level: str = "B"    # A/B/C
    class_size: int = None
    teaching_style: str = None
    preferred_duration: str = None
    confidence: dict = field(default_factory=dict)

    def get_missing_critical_fields(self) -> list[str]:
        """返回缺失的关键字段（需要向用户确认的）"""
        missing = []
        if not self.subjects:
            missing.append("subjects")
        if not self.stage or not self.grade:
            missing.append("grade")
        if not self.publisher:
            missing.append("publisher")
        return missing

    def get_low_confidence_fields(self, threshold: float = 0.7) -> list[str]:
        """返回置信度低的字段（可能需要再次确认）"""
        return [
            field_name for field_name, conf in self.confidence.items()
            if conf < threshold
        ]

    def to_prompt_text(self) -> str:
        """将画像转换为可注入 system prompt 的文本"""
        parts = []
        if self.subjects:
            parts.append(f"教授学科：{'、'.join(self.subjects)}")
        if self.grade:
            parts.append(f"任教年级：{self.grade}")
        if self.publisher:
            parts.append(f"使用教材：{self.publisher}")
        if self.student_level:
            level_map = {"A": "优秀", "B": "中等", "C": "薄弱"}
            parts.append(f"学生基础：{level_map.get(self.student_level, '中等')}")
        if self.class_size:
            parts.append(f"班级人数：{self.class_size}人")
        if self.teaching_style:
            parts.append(f"教学偏好：{self.teaching_style}")

        if not parts:
            return "暂无用户画像信息"
        return "；".join(parts)


class ProfileManager:
    """用户画像管理器"""

    def __init__(self, db_connection):
        self.db = db_connection

    def get_profile(self, user_id: str) -> UserProfile:
        """从数据库加载用户画像"""
        row = self.db.fetch_one(
            "SELECT * FROM user_profiles WHERE user_id = %s", (user_id,)
        )
        if not row:
            profile = UserProfile(user_id=user_id)
            self._create_profile(profile)
            return profile
        return self._row_to_profile(row)

    def update_from_conversation(self, user_id: str,
                                  conversation: list[dict],
                                  llm_client) -> dict:
        """对话结束后，用 LLM 提炼画像更新"""
        current_profile = self.get_profile(user_id)

        extraction_prompt = f"""分析以下对话，提取用户画像的变化信息。

当前用户画像：
{json.dumps(asdict(current_profile), ensure_ascii=False, indent=2)}

对话历史：
{json.dumps(conversation, ensure_ascii=False, indent=2)}

请输出 JSON 格式的更新指令，只包含需要变更的字段。
如果没有变化，输出空对象 {{}}.
每个变更需标注置信度 (0-1)。

输出格式：
{{
  "updates": {{
    "field_name": {{
      "value": "新值",
      "confidence": 0.95,
      "reason": "用户明确说了xxx"
    }}
  }}
}}

注意：
- 用户明确说出的信息 → confidence >= 0.9
- 从上下文推测的信息 → confidence 0.5-0.8
- 不确定的信息 → 不要输出
"""

        response = llm_client.chat(extraction_prompt, temperature=0.1)
        updates = json.loads(response)

        if updates.get("updates"):
            self._apply_updates(user_id, updates["updates"], current_profile)

        return updates

    def _apply_updates(self, user_id: str, updates: dict,
                       current_profile: UserProfile):
        """应用画像更新，带冲突处理"""
        for field_name, update_info in updates.items():
            new_value = update_info["value"]
            new_confidence = update_info["confidence"]
            old_confidence = current_profile.confidence.get(field_name, 0)

            # 冲突处理：新信息的置信度必须 >= 旧信息才覆盖
            if new_confidence >= old_confidence:
                old_value = getattr(current_profile, field_name, None)

                # 更新数据库
                self.db.execute(f"""
                    UPDATE user_profiles
                    SET {field_name} = %s,
                        confidence = jsonb_set(
                            confidence, '{{{field_name}}}',
                            %s::jsonb
                        ),
                        updated_at = NOW()
                    WHERE user_id = %s
                """, (json.dumps(new_value) if isinstance(new_value, (list, dict))
                      else new_value,
                      str(new_confidence), user_id))

                # 记录变更日志
                self.db.execute("""
                    INSERT INTO profile_change_log
                    (user_id, field_name, old_value, new_value, source, confidence)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (user_id, field_name, str(old_value), str(new_value),
                      "ai_inferred" if new_confidence < 0.9 else "user_explicit",
                      new_confidence))

    def _create_profile(self, profile: UserProfile):
        self.db.execute("""
            INSERT INTO user_profiles (user_id) VALUES (%s)
            ON CONFLICT DO NOTHING
        """, (profile.user_id,))

    def _row_to_profile(self, row: dict) -> UserProfile:
        return UserProfile(
            user_id=row["user_id"],
            subjects=row.get("subjects") or [],
            stage=row.get("stage"),
            grade=row.get("grade"),
            publisher=row.get("publisher"),
            student_level=row.get("student_level", "B"),
            class_size=row.get("class_size"),
            teaching_style=row.get("teaching_style"),
            preferred_duration=row.get("preferred_duration"),
            confidence=row.get("confidence") or {},
        )
```

---

## 五、长期记忆 — 语义记忆（非结构化）

### 5.1 设计思路

结构化画像只能记住固定字段。但教学场景中有大量非结构化的有价值信息：
- "学生对几何证明特别头疼，上次做了半天没搞懂"
- "这个老师喜欢用生活化的例子引入新课"
- "上次生成的三角函数动画，老师觉得步骤太多了"

这些信息用 **Mem0 模式** 处理：提炼 → Embedding → 存储 → 按相关性检索。

### 5.2 实现

```python
from sentence_transformers import SentenceTransformer
from datetime import datetime
import uuid

embedding_model = SentenceTransformer('BAAI/bge-large-zh-v1.5')

class SemanticMemory:
    """语义记忆：存储和检索非结构化的用户事实"""

    def __init__(self, vector_db, llm_client):
        self.vector_db = vector_db  # Milvus / Qdrant 连接
        self.llm = llm_client

    def extract_and_store(self, user_id: str, conversation: list[dict]):
        """从对话中提取值得记住的事实，存入向量数据库"""

        extraction_prompt = f"""从以下对话中提取值得长期记住的用户相关事实。

每条事实应该是：
- 关于用户教学习惯、学生特点、个人偏好的信息
- 关于之前生成内容的反馈
- 不适合用固定字段存储的信息

忽略：
- 纯粹的任务指令（如"帮我生成xx"）
- 已经可以用结构化字段表示的信息（如学科、年级）

输出格式（JSON数组）：
[
  {{
    "fact": "用事实陈述句表达的记忆",
    "category": "student_feedback | teaching_preference | content_feedback | other",
    "importance": 0.8
  }}
]

对话历史：
{json.dumps(conversation, ensure_ascii=False, indent=2)}
"""
        response = self.llm.chat(extraction_prompt, temperature=0.1)
        facts = json.loads(response)

        for fact in facts:
            if fact["importance"] >= 0.5:
                self._store_fact(user_id, fact)

    def _store_fact(self, user_id: str, fact: dict):
        """将单条事实 embedding 后存入向量数据库"""
        embedding = embedding_model.encode(fact["fact"])

        # 检查是否有高度相似的已有记忆（去重/更新）
        existing = self.vector_db.search(
            collection="semantic_memories",
            data=[embedding.tolist()],
            filter=f'user_id == "{user_id}"',
            limit=1,
            output_fields=["id", "fact", "created_at"],
        )

        if existing and existing[0].score > 0.92:
            # 高度相似 → 更新而非新增
            self.vector_db.upsert(
                collection="semantic_memories",
                data=[{
                    "id": existing[0].id,
                    "user_id": user_id,
                    "fact": fact["fact"],  # 用新表述替换
                    "category": fact["category"],
                    "importance": fact["importance"],
                    "embedding": embedding.tolist(),
                    "updated_at": datetime.now().isoformat(),
                }],
            )
        else:
            # 新记忆 → 插入
            self.vector_db.insert(
                collection="semantic_memories",
                data=[{
                    "id": str(uuid.uuid4()),
                    "user_id": user_id,
                    "fact": fact["fact"],
                    "category": fact["category"],
                    "importance": fact["importance"],
                    "embedding": embedding.tolist(),
                    "created_at": datetime.now().isoformat(),
                    "access_count": 0,
                }],
            )

    def recall(self, user_id: str, current_topic: str,
               top_k: int = 5) -> list[dict]:
        """根据当前话题检索相关的历史记忆"""
        query_embedding = embedding_model.encode(current_topic)

        results = self.vector_db.search(
            collection="semantic_memories",
            data=[query_embedding.tolist()],
            filter=f'user_id == "{user_id}"',
            limit=top_k,
            output_fields=["fact", "category", "importance", "created_at"],
        )

        memories = []
        for hit in results:
            if hit.score > 0.5:  # 相关性阈值
                memories.append({
                    "fact": hit.entity.get("fact"),
                    "category": hit.entity.get("category"),
                    "relevance": round(hit.score, 3),
                    "date": hit.entity.get("created_at", ""),
                })

        return memories

    def decay_old_memories(self, user_id: str, days_threshold: int = 90):
        """衰减长期未访问的记忆（降低 importance）"""
        # 查找超过阈值天数未被检索到的记忆
        cutoff = (datetime.now() - timedelta(days=days_threshold)).isoformat()
        self.vector_db.delete(
            collection="semantic_memories",
            filter=f'user_id == "{user_id}" '
                   f'and importance < 0.3 '
                   f'and created_at < "{cutoff}"',
        )
```

---

## 六、工作记忆（任务状态）

### 6.1 设计思路

多步骤任务（如生成教案需要先确认信息）的中间状态。任务完成即销毁。

```python
import json
import redis
from dataclasses import dataclass, field, asdict
from enum import Enum

class TaskStep(str, Enum):
    INFO_CONFIRM = "info_confirm"
    KNOWLEDGE_SEARCH = "knowledge_search"
    PLANNING = "planning"
    GENERATING = "generating"
    REVIEWING = "reviewing"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class TaskState:
    """单次任务的工作记忆"""
    task_id: str
    user_id: str
    task_type: str                          # 'animation', 'lesson_plan', 'question'
    current_step: TaskStep = TaskStep.INFO_CONFIRM
    confirmed_params: dict = field(default_factory=dict)
    missing_params: list = field(default_factory=list)
    intermediate_results: dict = field(default_factory=dict)
    retry_count: int = 0
    error_message: str = None

    def is_info_complete(self) -> bool:
        return len(self.missing_params) == 0

    def advance_to(self, step: TaskStep):
        self.current_step = step

    def record_result(self, key: str, value):
        self.intermediate_results[key] = value


class WorkingMemory:
    """工作记忆管理器"""

    TTL_SECONDS = 3600  # 1小时过期

    def __init__(self, redis_client: redis.Redis):
        self.r = redis_client

    def create_task(self, task_id: str, user_id: str,
                    task_type: str) -> TaskState:
        state = TaskState(
            task_id=task_id,
            user_id=user_id,
            task_type=task_type,
        )
        self._save(state)
        return state

    def get_task(self, task_id: str) -> TaskState | None:
        data = self.r.get(f"task:{task_id}")
        if not data:
            return None
        d = json.loads(data)
        d["current_step"] = TaskStep(d["current_step"])
        return TaskState(**d)

    def update_task(self, state: TaskState):
        self._save(state)

    def delete_task(self, task_id: str):
        self.r.delete(f"task:{task_id}")

    def _save(self, state: TaskState):
        data = asdict(state)
        data["current_step"] = state.current_step.value
        self.r.setex(
            f"task:{state.task_id}",
            self.TTL_SECONDS,
            json.dumps(data, ensure_ascii=False),
        )
```

---

## 七、记忆注入：组装 System Prompt

### 7.1 完整的 Prompt 组装流程

```python
class MemoryAssembler:
    """将所有记忆层组装为 LLM 的 system prompt"""

    BASE_SYSTEM_PROMPT = """你是一位专业的AI教学助手。
你的职责是帮助中小学教师高效备课、制作教学资源。
请根据用户的教学需求，结合已知的用户信息和教学上下文，提供专业、准确的帮助。"""

    def __init__(self, profile_manager: ProfileManager,
                 semantic_memory: SemanticMemory):
        self.profiles = profile_manager
        self.memories = semantic_memory

    def build_system_prompt(self, user_id: str,
                            current_query: str) -> str:
        """构建完整的 system prompt"""
        parts = [self.BASE_SYSTEM_PROMPT]

        # 1. 注入用户画像
        profile = self.profiles.get_profile(user_id)
        profile_text = profile.to_prompt_text()
        if profile_text != "暂无用户画像信息":
            parts.append(f"\n[用户画像]\n{profile_text}")

        # 2. 注入相关的语义记忆
        memories = self.memories.recall(
            user_id=user_id,
            current_topic=current_query,
            top_k=3,
        )
        if memories:
            memory_lines = []
            for m in memories:
                date_str = m["date"][:10] if m["date"] else "未知时间"
                memory_lines.append(f"- [{date_str}] {m['fact']}")
            parts.append(f"\n[历史记忆]\n" + "\n".join(memory_lines))

        # 3. 注入提示（根据缺失信息生成）
        missing = profile.get_missing_critical_fields()
        low_conf = profile.get_low_confidence_fields()
        if missing:
            parts.append(
                f"\n[注意] 用户尚未提供以下关键信息，如需要请主动询问："
                f"{', '.join(missing)}"
            )
        if low_conf:
            parts.append(
                f"\n[注意] 以下信息置信度较低，有机会时请确认："
                f"{', '.join(low_conf)}"
            )

        return "\n".join(parts)

    def build_messages(self, user_id: str, session_id: str,
                       current_query: str,
                       stm: ShortTermMemory) -> list[dict]:
        """构建完整的 messages 数组"""
        system_prompt = self.build_system_prompt(user_id, current_query)

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(stm.get_messages())
        messages.append({"role": "user", "content": current_query})

        return messages
```

### 7.2 实际效果示例

**场景**：一位老师第三次使用系统

组装后的 system prompt：

```
你是一位专业的AI教学助手。
你的职责是帮助中小学教师高效备课、制作教学资源。

[用户画像]
教授学科：数学；任教年级：高一；使用教材：人教版2024；
学生基础：中等；班级人数：45人；教学偏好：游戏化

[历史记忆]
- [2026-02-15] 用户反馈学生对三角函数图像变换理解困难，希望用动画演示
- [2026-03-01] 上次生成的"三角函数定义"教学动画，用户觉得交互步骤太多，建议精简
- [2026-03-04] 用户提到班里有5个数学竞赛生，需要考虑分层教学
```

此时用户输入 "帮我做一个诱导公式的教案"，AI 不需要再问学科、年级、教材版本，
直接知道是"人教版2024高一数学"，并且会参考历史反馈"步骤不要太多""考虑分层教学"。

---

## 八、对话结束后的记忆更新流程

```python
async def on_conversation_end(user_id: str, session_id: str,
                               stm: ShortTermMemory,
                               profile_manager: ProfileManager,
                               semantic_memory: SemanticMemory,
                               llm_client):
    """对话结束时触发记忆更新"""
    conversation = stm.get_messages()

    if len(conversation) < 2:
        return  # 太短的对话不值得提炼

    # 并行执行两种记忆更新
    import asyncio
    await asyncio.gather(
        # 更新结构化画像
        asyncio.to_thread(
            profile_manager.update_from_conversation,
            user_id, conversation, llm_client,
        ),
        # 提取语义记忆
        asyncio.to_thread(
            semantic_memory.extract_and_store,
            user_id, conversation,
        ),
    )
```

---

## 九、技术选型总结

| 记忆层 | 存储方案 | 数据格式 | 生命周期 | 更新时机 |
|-------|---------|---------|---------|---------|
| 短期记忆 | Redis | JSON messages | 单次会话 (TTL 2h) | 每条消息实时写入 |
| 用户画像 | PostgreSQL | 结构化行 | 永久 | 对话结束后 LLM 提炼 |
| 语义记忆 | 向量数据库 (Milvus) | Embedding + 文本 | 永久，可衰减 | 对话结束后 LLM 提炼 |
| 工作记忆 | Redis | JSON state | 任务完成即销毁 | 任务每一步更新 |
| 记忆提取 | LLM API | - | - | 对话结束时调用 |

### 关于 Mem0

如果不想自己实现语义记忆层，可以直接使用 [Mem0](https://github.com/mem0ai/mem0)（开源）：

```python
from mem0 import Memory

m = Memory()

# 添加记忆
m.add("用户反馈学生对几何证明理解困难", user_id="teacher_001")

# 检索相关记忆
results = m.search("几何教学", user_id="teacher_001")

# 获取所有记忆
all_memories = m.get_all(user_id="teacher_001")
```

Mem0 内部自动处理了 Embedding、去重、更新、冲突解决，适合 MVP 快速集成。
生产环境需要更细粒度的控制时，再切换到自建方案。
