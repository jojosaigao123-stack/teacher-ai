# 教育知识图谱搭建指南

## 一、核心概念：知识图谱 vs 知识库

| 维度 | 知识库 (Knowledge Base) | 知识图谱 (Knowledge Graph) |
|------|----------------------|------------------------|
| 数据形态 | 非结构化文档（PDF、Word、文本） | 结构化三元组（实体-关系-实体） |
| 存储 | 向量数据库（Milvus / Qdrant） | 图数据库（Neo4j / NebulaGraph） |
| 检索方式 | Embedding 语义相似度 | Cypher 图查询 + 路径推理 |
| 适合场景 | "帮我找一个关于光合作用的优秀教案" | "人教版2024高一必修一5.3节的课标要求" |
| 精确度 | 模糊匹配，有幻觉风险 | 精确定位，零幻觉 |

**教育 AI 产品两者都需要**：
- 知识图谱 → 精确定位教材章节、知识点关系、课标要求
- 知识库 → 语义检索相关教案、题目、教学案例

---

## 二、四层数据模型

```
┌─────────────────────────────────────────────────────┐
│  第四层：资源关联                                        │
│  知识点 → 题目 / 教案 / 课件 / 视频                      │
│  存储：关系数据库(元数据) + 向量数据库(Embedding)            │
├─────────────────────────────────────────────────────┤
│  第三层：课标映射                                        │
│  知识点 → 课标要求等级 + 核心素养目标                      │
│  存储：知识点节点属性（挂载在 Neo4j 节点上）                 │
├─────────────────────────────────────────────────────┤
│  第二层：知识点网络                                       │
│  知识点节点 + 前置/后续/包含/关联 关系边                    │
│  存储：Neo4j 图数据库                                    │
├─────────────────────────────────────────────────────┤
│  第一层：教材目录树                                       │
│  出版社 → 学段 → 年级 → 册别 → 章 → 节                   │
│  存储：PostgreSQL 关系数据库                              │
└─────────────────────────────────────────────────────┘
```

---

## 三、第一层：教材目录树

### 3.1 数据库表设计（PostgreSQL）

```sql
-- 出版社表
CREATE TABLE publishers (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(50) NOT NULL,   -- '人教版', '北师大版', '沪教版'
    short_name  VARCHAR(20) NOT NULL    -- 'PEP', 'BNU', 'SH'
);

-- 教材版本表
CREATE TABLE textbooks (
    id              SERIAL PRIMARY KEY,
    publisher_id    INT REFERENCES publishers(id),
    subject         VARCHAR(20) NOT NULL,   -- '数学', '物理', '化学'
    stage           VARCHAR(10) NOT NULL,   -- '小学', '初中', '高中'
    grade           VARCHAR(10) NOT NULL,   -- '高一', '高二', '七年级'
    volume          VARCHAR(20) NOT NULL,   -- '必修第一册', '选择性必修第一册'
    edition_year    INT NOT NULL,           -- 2024
    UNIQUE(publisher_id, subject, stage, grade, volume, edition_year)
);

-- 目录树表（自引用树形结构）
CREATE TABLE curriculum_tree (
    id          SERIAL PRIMARY KEY,
    textbook_id INT REFERENCES textbooks(id),
    parent_id   INT REFERENCES curriculum_tree(id),  -- NULL 表示根节点
    level       INT NOT NULL,           -- 1=篇/编, 2=章, 3=节, 4=小节
    sort_order  INT NOT NULL,           -- 同级排序
    title       VARCHAR(200) NOT NULL,  -- '第五章 三角函数'
    code        VARCHAR(20),            -- '5.3' 章节编号
    page_start  INT,                    -- 教材起始页码
    page_end    INT                     -- 教材结束页码
);

-- 索引
CREATE INDEX idx_curriculum_textbook ON curriculum_tree(textbook_id);
CREATE INDEX idx_curriculum_parent ON curriculum_tree(parent_id);
```

### 3.2 示例数据

```sql
-- 插入出版社
INSERT INTO publishers (name, short_name) VALUES ('人民教育出版社', 'PEP');

-- 插入教材
INSERT INTO textbooks (publisher_id, subject, stage, grade, volume, edition_year)
VALUES (1, '数学', '高中', '高一', '必修第一册', 2024);

-- 插入目录树
INSERT INTO curriculum_tree (textbook_id, parent_id, level, sort_order, title, code) VALUES
(1, NULL, 1, 5, '第五章 三角函数', '5'),
(1, 1,    2, 1, '5.1 任意角和弧度制', '5.1'),
(1, 1,    2, 2, '5.2 三角函数的概念', '5.2'),
(1, 1,    2, 3, '5.3 诱导公式', '5.3'),
(1, 1,    2, 4, '5.4 三角函数的图像与性质', '5.4'),
(1, 1,    2, 5, '5.5 三角恒等变换', '5.5');
```

### 3.3 常用查询

```sql
-- 查询某教材的完整目录树
WITH RECURSIVE tree AS (
    SELECT id, parent_id, level, sort_order, title, code, 0 AS depth
    FROM curriculum_tree
    WHERE textbook_id = 1 AND parent_id IS NULL
    UNION ALL
    SELECT c.id, c.parent_id, c.level, c.sort_order, c.title, c.code, t.depth + 1
    FROM curriculum_tree c
    JOIN tree t ON c.parent_id = t.id
)
SELECT * FROM tree ORDER BY depth, sort_order;

-- 模糊搜索章节（用户输入"诱导公式"时定位）
SELECT t.name AS publisher, tb.grade, tb.volume, ct.code, ct.title
FROM curriculum_tree ct
JOIN textbooks tb ON ct.textbook_id = tb.id
JOIN publishers t ON tb.publisher_id = t.id
WHERE ct.title ILIKE '%诱导公式%';
```

### 3.4 MVP 数据量估算

| 范围 | 数量 |
|------|------|
| 出版社 | 3 个（人教版、北师大版、沪教版） |
| 学科 | 先做 1 个（数学） |
| 年级 | 6 个（高中3年 × 上下册） |
| 目录节点 | 约 50-80 个/册 × 6 = 300-500 个 |
| 人工录入耗时 | 约 2-3 天 |

---

## 四、第二层：知识点网络

### 4.1 Neo4j 节点和关系设计

```cypher
// ========== 节点类型 ==========

// 知识点节点
CREATE (k:KnowledgePoint {
    id: 'kp_trig_definition',
    name: '三角函数的定义',
    subject: '数学',
    difficulty: 3,                    // 难度 1-5
    description: '利用单位圆定义任意角的正弦、余弦、正切函数',
    curriculum_section_id: 4,         // 关联到 PostgreSQL 的 curriculum_tree.id
    standard_level: '理解',            // 课标要求：了解/理解/掌握
    core_competency: '逻辑推理,数学运算'  // 核心素养目标
})

// 学科领域节点（用于分类）
CREATE (d:Domain {
    name: '三角函数',
    subject: '数学',
    stage: '高中'
})

// ========== 关系类型 ==========

// 前置知识：学 B 之前必须先学 A
// A -[:PREREQUISITE_OF]-> B 表示 A 是 B 的前置
CREATE (a:KnowledgePoint {name: '弧度制'})
       -[:PREREQUISITE_OF {weight: 0.9}]->
       (b:KnowledgePoint {name: '三角函数的定义'})

// 包含关系：大知识点包含小知识点
CREATE (a:KnowledgePoint {name: '三角函数'})
       -[:CONTAINS]->
       (b:KnowledgePoint {name: '诱导公式'})

// 教学顺序：在教材中 A 排在 B 前面
CREATE (a:KnowledgePoint {name: '三角函数的定义'})
       -[:NEXT_IN_SEQUENCE]->
       (b:KnowledgePoint {name: '诱导公式'})

// 跨学科关联
CREATE (a:KnowledgePoint {name: '三角函数的图像'})
       -[:RELATED_TO {context: '简谐运动的数学模型'}]->
       (b:KnowledgePoint {name: '简谐运动', subject: '物理'})

// 所属领域
CREATE (a:KnowledgePoint {name: '诱导公式'})
       -[:BELONGS_TO]->
       (d:Domain {name: '三角函数'})
```

### 4.2 常用图查询

```cypher
// 1. 查询某知识点的所有前置知识（递归）
MATCH path = (pre:KnowledgePoint)-[:PREREQUISITE_OF*1..5]->(target:KnowledgePoint {name: '诱导公式'})
RETURN nodes(path), relationships(path)

// 2. 查询某章节下的所有知识点
MATCH (k:KnowledgePoint)
WHERE k.curriculum_section_id IN [3, 4, 5, 6, 7]  // 5.1-5.5 的 section ids
RETURN k.name, k.difficulty, k.standard_level
ORDER BY k.curriculum_section_id

// 3. 查询两个知识点之间的关系路径
MATCH path = shortestPath(
    (a:KnowledgePoint {name: '弧度制'})-[*]-(b:KnowledgePoint {name: '三角恒等变换'})
)
RETURN path

// 4. 推荐关联知识点（用于教案的"拓展延伸"部分）
MATCH (k:KnowledgePoint {name: '诱导公式'})-[:RELATED_TO|PREREQUISITE_OF|NEXT_IN_SEQUENCE]-(related)
RETURN related.name, related.subject, type(r) AS relation
LIMIT 10

// 5. 查询某知识点的课标要求
MATCH (k:KnowledgePoint {name: '三角函数的定义'})
RETURN k.name, k.standard_level, k.core_competency, k.difficulty
```

### 4.3 知识点数据量估算

| 学科 | 知识点数量（高中） | 关系数量 |
|------|----------------|---------|
| 数学 | 300-500 | 1000-2000 |
| 物理 | 200-400 | 800-1500 |
| 化学 | 200-350 | 700-1200 |
| 全学科 | 1500-3000 | 5000-10000 |

---

## 五、第三层：课标映射

课标数据直接作为知识点节点的属性存储，无需独立表。

### 5.1 课标等级定义

```python
STANDARD_LEVELS = {
    "了解": {
        "description": "能从具体实例中知道或举例说明对象的有关特征",
        "bloom_level": "记忆/理解",
        "teaching_depth": "概念介绍，无需深入推导",
    },
    "理解": {
        "description": "能在理解的基础上,把对象用于新的情境",
        "bloom_level": "应用/分析",
        "teaching_depth": "需要讲清原理，配合例题",
    },
    "掌握": {
        "description": "能综合运用知识，灵活、合理地选择方法解决问题",
        "bloom_level": "综合/评价",
        "teaching_depth": "需要大量练习和变式训练",
    },
}
```

### 5.2 在教案生成中的应用

当 AI 生成教案时，根据课标等级动态调整内容：

```python
def build_teaching_context(knowledge_point: dict) -> str:
    """根据课标等级构建教学指导上下文"""
    level = knowledge_point["standard_level"]

    if level == "了解":
        return f"""
        课标要求：了解级别
        教学建议：
        - 以直观案例引入，不需要严格推导
        - 让学生能识别和描述即可
        - 课堂练习以判断题、选择题为主
        - 建议课时：0.5-1 课时
        """
    elif level == "理解":
        return f"""
        课标要求：理解级别
        教学建议：
        - 需要讲清知识的来龙去脉
        - 配合 2-3 道典型例题
        - 学生应能独立运用公式/定理解题
        - 建议课时：1-2 课时
        """
    elif level == "掌握":
        return f"""
        课标要求：掌握级别（高考重点）
        教学建议：
        - 需要系统讲解，包含完整推导过程
        - 配合分层练习（基础→提高→拓展）
        - 强调变式训练和综合应用
        - 建议课时：2-3 课时
        """
```

---

## 六、第四层：资源关联

### 6.1 题目库设计（PostgreSQL + 向量数据库）

```sql
-- 题目表（结构化元数据）
CREATE TABLE questions (
    id              SERIAL PRIMARY KEY,
    content         TEXT NOT NULL,           -- 题目正文（支持 LaTeX）
    answer          TEXT,                    -- 标准答案
    explanation     TEXT,                    -- 解析
    question_type   VARCHAR(20) NOT NULL,    -- '选择', '填空', '解答'
    difficulty      INT CHECK (difficulty BETWEEN 1 AND 5),
    source          VARCHAR(100),            -- '2024年全国高考I卷'
    source_year     INT,
    created_at      TIMESTAMP DEFAULT NOW()
);

-- 题目-知识点关联表（多对多）
CREATE TABLE question_knowledge_points (
    question_id         INT REFERENCES questions(id),
    knowledge_point_id  VARCHAR(50) NOT NULL,    -- 对应 Neo4j 中的 kp id
    is_primary          BOOLEAN DEFAULT TRUE,    -- 是否主要考查点
    PRIMARY KEY (question_id, knowledge_point_id)
);
```

### 6.2 向量检索（用于语义搜索题目/教案）

```python
from sentence_transformers import SentenceTransformer

model = SentenceTransformer('BAAI/bge-large-zh-v1.5')

def index_question(question: dict, milvus_collection):
    """将题目 embedding 后存入向量数据库"""
    text = f"{question['content']} {question['explanation']}"
    embedding = model.encode(text)

    milvus_collection.insert([{
        "id": question["id"],
        "embedding": embedding.tolist(),
        "question_type": question["question_type"],
        "difficulty": question["difficulty"],
        "source_year": question["source_year"],
    }])

def search_similar_questions(query: str, milvus_collection,
                             filters: dict = None, top_k: int = 10):
    """混合检索：向量相似度 + 结构化过滤"""
    embedding = model.encode(query)

    filter_expr = ""
    if filters:
        conditions = []
        if "difficulty" in filters:
            conditions.append(f"difficulty == {filters['difficulty']}")
        if "question_type" in filters:
            conditions.append(f'question_type == "{filters["question_type"]}"')
        if "source_year" in filters:
            conditions.append(f"source_year >= {filters['source_year']}")
        filter_expr = " and ".join(conditions)

    results = milvus_collection.search(
        data=[embedding.tolist()],
        anns_field="embedding",
        param={"metric_type": "COSINE", "params": {"nprobe": 10}},
        limit=top_k,
        expr=filter_expr if filter_expr else None,
        output_fields=["id", "question_type", "difficulty"],
    )
    return results
```

---

## 七、知识图谱构建 Pipeline

从原始教材到可查询的知识图谱，完整的自动化流程：

### 7.1 流程概览

```
教材 PDF ──→ OCR ──→ 原始文本 ──→ LLM 抽取 ──→ 候选三元组
                                                    │
                                             人工审核/修正
                                                    │
                                              写入 Neo4j
                                                    │
课标文件 ──→ 结构化解析 ──→ 课标要求 ────→ 关联到知识点节点
                                                    │
题库 PDF ──→ 解析入库 ──→ Embedding ──→ 向量数据库
           └──→ 知识点标注 ────────────→ 关联到知识点节点
```

### 7.2 LLM 辅助知识抽取（核心代码）

```python
import json
from openai import OpenAI

client = OpenAI()  # 或 DeepSeek

EXTRACTION_PROMPT = """你是一个资深教育领域知识工程师。
请从以下教材章节内容中抽取结构化知识数据。

## 任务
1. 抽取所有知识点（实体）
2. 抽取知识点之间的关系
3. 标注每个知识点的课标建议等级

## 输出格式（严格JSON）
{
  "knowledge_points": [
    {
      "id": "kp_xxx",
      "name": "知识点名称",
      "description": "一句话描述",
      "difficulty": 3,
      "standard_level": "理解"
    }
  ],
  "relations": [
    {
      "source": "kp_xxx",
      "target": "kp_yyy",
      "type": "PREREQUISITE_OF | CONTAINS | RELATED_TO | NEXT_IN_SEQUENCE",
      "weight": 0.8
    }
  ]
}

## 关系类型说明
- PREREQUISITE_OF: source 是 target 的前置知识
- CONTAINS: source 包含 target（大知识点包含小知识点）
- RELATED_TO: 两者有关联但无严格依赖
- NEXT_IN_SEQUENCE: 教材中 source 排在 target 前面

## 教材内容
章节：{section_title}
所属教材：{textbook_info}

---
{content}
---
"""

def extract_knowledge(section_title: str, content: str,
                      textbook_info: str) -> dict:
    """用 LLM 从教材文本中抽取知识点和关系"""
    prompt = EXTRACTION_PROMPT.format(
        section_title=section_title,
        textbook_info=textbook_info,
        content=content,
    )

    response = client.chat.completions.create(
        model="deepseek-chat",  # 或 gpt-4o
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,  # 低温度保证稳定性
        response_format={"type": "json_object"},
    )

    return json.loads(response.choices[0].message.content)


def write_to_neo4j(extracted: dict, driver):
    """将抽取结果写入 Neo4j"""
    with driver.session() as session:
        # 写入知识点节点
        for kp in extracted["knowledge_points"]:
            session.run("""
                MERGE (k:KnowledgePoint {id: $id})
                SET k.name = $name,
                    k.description = $description,
                    k.difficulty = $difficulty,
                    k.standard_level = $standard_level
            """, kp)

        # 写入关系
        for rel in extracted["relations"]:
            rel_type = rel["type"]
            session.run(f"""
                MATCH (a:KnowledgePoint {{id: $source}})
                MATCH (b:KnowledgePoint {{id: $target}})
                MERGE (a)-[r:{rel_type}]->(b)
                SET r.weight = $weight
            """, rel)


# 使用示例
if __name__ == "__main__":
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver("bolt://localhost:7687",
                                  auth=("neo4j", "password"))

    # 抽取
    result = extract_knowledge(
        section_title="5.3 诱导公式",
        textbook_info="人教版2024 高中数学 必修第一册",
        content="在上一节中，我们学习了任意角的三角函数的定义...",
    )

    # 人工审核（实际生产中应有 UI 界面）
    print(json.dumps(result, ensure_ascii=False, indent=2))
    input("请审核以上结果，按回车确认写入 Neo4j...")

    # 写入
    write_to_neo4j(result, driver)
    print("写入完成")
```

### 7.3 质量保证策略

```python
def validate_extraction(extracted: dict) -> list[str]:
    """校验抽取结果的质量"""
    errors = []

    kp_ids = {kp["id"] for kp in extracted["knowledge_points"]}

    # 检查 1: 知识点不能为空
    if not extracted["knowledge_points"]:
        errors.append("未抽取到任何知识点")

    # 检查 2: 关系引用的知识点必须存在
    for rel in extracted["relations"]:
        if rel["source"] not in kp_ids:
            errors.append(f"关系引用了不存在的知识点: {rel['source']}")
        if rel["target"] not in kp_ids:
            errors.append(f"关系引用了不存在的知识点: {rel['target']}")

    # 检查 3: 难度必须在范围内
    for kp in extracted["knowledge_points"]:
        if not 1 <= kp.get("difficulty", 0) <= 5:
            errors.append(f"知识点 {kp['name']} 的难度值异常: {kp.get('difficulty')}")

    # 检查 4: 课标等级必须合法
    valid_levels = {"了解", "理解", "掌握"}
    for kp in extracted["knowledge_points"]:
        if kp.get("standard_level") not in valid_levels:
            errors.append(f"知识点 {kp['name']} 的课标等级不合法: {kp.get('standard_level')}")

    # 检查 5: 不能有自环关系
    for rel in extracted["relations"]:
        if rel["source"] == rel["target"]:
            errors.append(f"发现自环关系: {rel['source']}")

    return errors
```

---

## 八、混合检索实现

当用户输入 prompt 后，系统同时进行知识图谱精确查询和向量语义检索：

```python
async def hybrid_search(user_query: str, user_profile: dict) -> dict:
    """
    混合检索：知识图谱 + 向量数据库
    返回结构化上下文供 LLM 使用
    """

    # 第一步：从用户画像获取约束条件
    publisher = user_profile.get("publisher", "人教版")
    grade = user_profile.get("grade")
    subject = user_profile.get("subjects", ["数学"])[0]

    # 第二步：知识图谱精确检索
    # 定位到具体章节和知识点
    kg_result = neo4j_query("""
        MATCH (k:KnowledgePoint)
        WHERE k.subject = $subject
          AND k.name CONTAINS $keyword
        OPTIONAL MATCH (k)-[:PREREQUISITE_OF]->(pre:KnowledgePoint)
        OPTIONAL MATCH (k)-[:NEXT_IN_SEQUENCE]->(next:KnowledgePoint)
        RETURN k, collect(DISTINCT pre) AS prerequisites,
               collect(DISTINCT next) AS next_topics
    """, subject=subject, keyword=extract_keyword(user_query))

    # 获取课标要求
    standard_info = kg_result["k"]["standard_level"]
    prerequisites = [p["name"] for p in kg_result["prerequisites"]]
    next_topics = [n["name"] for n in kg_result["next_topics"]]

    # 第三步：向量语义检索相关教案/题目
    similar_plans = await vector_search(
        query=user_query,
        collection="lesson_plans",
        filters={"subject": subject},
        top_k=3,
    )
    similar_questions = await vector_search(
        query=user_query,
        collection="questions",
        filters={"subject": subject, "difficulty_max": 4},
        top_k=5,
    )

    # 第四步：组装上下文
    return {
        "knowledge_point": kg_result["k"],
        "standard_level": standard_info,
        "prerequisites": prerequisites,
        "next_topics": next_topics,
        "reference_plans": similar_plans,
        "reference_questions": similar_questions,
        "textbook_section": get_section_from_pg(
            publisher, grade, kg_result["k"]["curriculum_section_id"]
        ),
    }
```

---

## 九、技术选型和部署

| 组件 | 推荐方案 | 备选方案 | Docker 镜像 |
|------|---------|---------|------------|
| 教材目录树 | PostgreSQL 16 | MySQL 8 | `postgres:16-alpine` |
| 知识点网络 | Neo4j 5 Community | NebulaGraph | `neo4j:5-community` |
| 向量检索 | Milvus 2.4 | pgvector 扩展 | `milvusdb/milvus:v2.4.0` |
| Embedding | BAAI/bge-large-zh-v1.5 | text-embedding-3-small | 自部署或 API |
| 知识抽取 | DeepSeek Chat | GPT-4o | API 调用 |

最小开发环境的 `docker-compose.yml` 片段：

```yaml
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: teacher_ai
      POSTGRES_PASSWORD: dev_password
    ports: ["5432:5432"]
    volumes: ["pgdata:/var/lib/postgresql/data"]

  neo4j:
    image: neo4j:5-community
    environment:
      NEO4J_AUTH: neo4j/dev_password
    ports: ["7474:7474", "7687:7687"]
    volumes: ["neo4jdata:/data"]

volumes:
  pgdata:
  neo4jdata:
```
