# HyDE 假设性文档嵌入节点

> 该节点使用假设性文档嵌入技术，通过 LLM 生成假设答案来增强检索效果。

## 1. HyDE检索介绍

### 1.1 什么是 HyDE？

> https://milvus.io/docs/zh/how_to_enhance_your_rag.md#HyDE-Hypothetical-Document-Embeddings

**HyDE**（Hypothetical Document Embedding）是一种查询增强检索技术：

```
传统检索:
  用户问题 → 向量化 → 检索

HyDE 检索:
  用户问题 → LLM生成假设答案 → 拼接 → 向量化 → 检索
```

**核心思想：** 用户的问题通常是简短的、信息不完整的，而知识库中的文档是详细的、信息丰富的。HyDE 通过生成一个假设性的答案文档，让检索向量更接近目标文档的语义空间。

### 1.2 HyDE 解决了什么问题？

| 问题场景         | 传统检索                       | HyDE 检索                     |
| ---------------- | ------------------------------ | ----------------------------- |
| **问题过于简短** | "怎么换电池" → 向量偏向疑问句  | 生成假设答案 → 向量偏向说明文 |
| **术语表述不同** | 用户说"电量"，文档写"电池容量" | LLM 在假设答案中使用专业术语  |
| **缺少上下文**   | 问题孤立，无背景信息           | LLM 补充相关背景知识          |

### 1.3 HyDE 工作流程图解

![img](imgs/hyde.png)

<img src="imgs/72.hyde工作流程.jpg" style="zoom:67%;" />

### 1.4 HyDE 提示词模板

```python
USER_HYDE_PROMPT_TEMPLATE = """
请根据用户的问题，编写一段技术文档片段作为回答参考。
商品名称：{item_hint}
用户问题：{rewritten_query}

要求：
1. 文档片段应当专业、准确，使用技术文档的正式风格
2. 内容应紧扣用户问题，提供具体操作步骤或技术说明
3. 适当使用专业术语，但避免过于晦涩
4. 篇幅控制在 200-300 字左右
"""
```

**系统提示词动态生成：**

```python
system_prompt = f"您是一位{validate_item_names}的技术文档领域的专家，主要擅长编写技术文档、操作手册、文档规格说明"
```

**设计要点：**

- **专家视角**：根据商品名动态设定专家身份
- **技术文档风格**：引导 LLM 生成类似知识库文档的内容
- **篇幅控制**：200-300 字，避免过长影响向量质量

### 1.5 HyDE vs 普通向量检索

| 特性             | 普通向量检索 | HyDE 检索             |
| ---------------- | ------------ | --------------------- |
| **检索向量来源** | 原始问题     | 问题 + 假设答案       |
| **语义丰富度**   | 较低（问句） | 较高（包含答案要点）  |
| **LLM 调用**     | 无           | 需要 1 次 LLM 调用    |
| **延迟**         | 低           | 稍高（+LLM 生成时间） |
| **召回特点**     | 关键词匹配强 | 语义匹配强            |

**互补关系：**

- 普通检索：捕捉关键词精确匹配的文档
- HyDE 检索：捕捉语义相似但用词不同的文档
- RRF 融合：结合两者优势



## 2. HyDe检索节点说明

### 2.1 整体流程图

<img src="imgs/73.hyde完整检索流程.jpg" style="zoom:67%;" />

### 2.2 数据流转对比

<img src="imgs/74.数据流转对比.jpg" style="zoom:67%;" />

### 2.3 涉及文件

```
knowledge/processor/query_process/
├── nodes/
│   └── hyde_vector_search_node.py        # HyDE 检索节点（重点）
├── state.py                       # 状态定义
├── base.py                        # 基类定义
└── exceptions.py                  # 自定义异常

knowledge/prompts/query/
└── query_prompt.py                # 提示词模板（含 USER_HYDE_PROMPT_TEMPLATE）

knowledge/utils/
├── llm_client_util.py             # LLM 客户端工具
├── bge_m3_embedding_util.py       # BGE-M3 嵌入工具
└── milvus_util.py                 # Milvus 向量数据库工具
```



### 2.4 关键技术点

1. **理解 HyDE 技术原理**：掌握 Hypothetical Document Embedding 的核心思想
2. **学会 LLM 生成假设文档**：使用提示词模板引导 LLM 生成高质量假设答案
3. **掌握查询增强策略**：将原查询与假设文档拼接以提升检索效果
4. **对比普通检索与 HyDE 检索**：理解两种方式的互补性
5. **实现可测试的 HyDE 节点**：通过 `if __name__ == "__main__"` 验证节点功能



## 3. 节点业务处理流程

### 1. 节点处理步骤

```
1.参数校验
2.利用LLM生成原始查询的假设性文档
3.根据假设性文档生成向量嵌入（修改后的原始查询+生成的假设性文档）
4.获取Milvus客户端
5.生成混合向量检索请求
6.进行混合向量检索
7.处理搜索结果
8.返回处理后的state
```

### 2. 技术依赖

| 依赖          | 用途           |
| ------------- | -------------- |
| **LLM**       | 生成假设性文档 |
| **BGE-M3**    | 混合向量生成   |
| **Milvus**    | 向量检索       |
| **LangChain** | LLM 调用封装   |

### 3. 实现步骤

创建`hyde_vector_search_node.py`,创建节点类`HyDeVectorSearchNode`

```python
from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.state import QueryGraphState


class HyDeVectorSearchNode(BaseNode):
    
    name = "hyde_vector_search_node"
    
    def process(self, state: QueryGraphState) -> QueryGraphState:
        pass
```

#### Step1—参数校验

```python
    def process(self, state: QueryGraphState) -> QueryGraphState:
        # 1.参数校验
        item_names, rewritten_query = self._validate_state(state)
```

```python
    def _validate_state(self, state) -> Tuple[List[str], str]:
        # 1.获取商品名和改写后的用户查询
        item_names = state.get("item_names")
        rewritten_query = state.get("rewritten_query")
        # 2.校验参数
        if not item_names or not isinstance(item_names, list):
            raise StateFieldError(node_name=self.name, field_name="item_names",
                                  message=f"item_names 类型不是列表类型，实际类型为 {type(item_names).__name__}",
                                  expected_type=list)
        if not rewritten_query or not isinstance(rewritten_query, str):
            raise StateFieldError(node_name=self.name, field_name="rewritten_query",
                                  message=f"rewritten_query 类型不是字符串类型，实际类型为 {type(rewritten_query).__name__}",
                                  expected_type=str)
        # 3.返回
        return item_names, rewritten_query

```

#### Step2—使用LLM生成原始查询的假设性文档

```python
# 2.利用LLM生成原始查询的假设性文档
llm_document = self._generate_hypothesis_document( rewritten_query,item_names)
if not llm_document:
    self.logger.info(f"LLM 描述结果为空")
    return state
```

```python
# knowledge/prompts/query_prompt.py

HYDE_USER_PROMPT_TEMPLATE = """
请根据用户的问题，编写一段技术文档片段作为回答参考。
商品名称：{item_names}
用户问题：{rewritten_query}

要求：
1. 文档片段应当专业、准确，使用技术文档的正式风格
2. 内容应紧扣用户问题，提供具体操作步骤或技术说明
3. 适当使用专业术语，但避免过于晦涩
4. 篇幅控制在 200-300 字左右
"""
```

```python
    def _generate_hypothesis_document(self, rewritten_query, item_names)->Optional[str]:
        """
        利用LLM生成原始查询的假设性描述
        :param rewritten_query: 改写后的用户查询
        :return:
        """
        # 1.获取LLM客户端
        try:
            llm_client = AIClients.get_llm_client(response_format= False)
        except ConnectionError as e:
            self.logger.info(f"获取LLM客户端失败,原因：{str(e)}")
            return None
        # 2.获取提示词
        system_prompt = f"您是一位{item_names}的技术文档领域的专家，主要擅长编写技术文档、操作手册、文档规格说明"
        user_prompt = HYDE_USER_PROMPT_TEMPLATE.format(item_names=item_names, rewritten_query=rewritten_query)
        # 3.调用LLM
        llm_result = llm_client.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ])

        if not llm_result:
            return  None

        return llm_result.content.strip()
```



#### Step3—根据假设性文档生成向量嵌入

> （修改后的原始查询+生成的假设性文档）

```python
# 3.根据假设性文档生成向量嵌入（修改后的原始查询+生成的假设性文档）
try:
    bge_m3_client = AIClients.get_bge_m3_client()
    bge_m3_vectors = generate_bge_m3_hybrid_vectors(bge_m3_client, 
                                                    [f"{rewritten_query}\n{llm_document}"])
except Exception as e:
    self.logger.error(f"生成向量嵌入失败,原因：{str(e)}")
    return state
```



#### Step4—获取Milvus客户端

```python
# 4.获取Milvus客户端
milvus_client = StorageClients.get_milvus_client()
```



#### Step5—生成混合向量检索请求

```python
# 5.生成混合向量检索请求
search_requests = create_hybrid_search_requests(
    dense_vector=bge_m3_vectors["dense"][0],
    sparse_vector=bge_m3_vectors["sparse"][0],
    expr="item_name in {item_names}",
    expr_params= {"item_names": item_names},
    limit=3
)
```



#### Step6—进行混合向量检索

```python
# 6.进行混合向量检索
hybrid_search_results = execute_hybrid_search_query(
    milvus_client=milvus_client,
    collection_name=get_config().chunks_collection,
    search_requests=search_requests,
    ranker_weights=(0.5, 0.5),
    norm_score=True,
    limit=3,
    output_fields=["chunk_id", "content","item_name"],
    search_params=None
)
```



#### Step7—处理并返回结果

```python
# 7.处理搜索结果
if not hybrid_search_results or not hybrid_search_results[0]:
    return state
state["hyde_embedding_chunks"] = hybrid_search_results[0]
# 8.返回处理后的state
return state
```

### 4. 完整代码

以下是完整的节点实现代码：

```python
from typing import Tuple, List, Optional
from langchain_core.messages import SystemMessage,HumanMessage

from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.exceptions import StateFieldError
from knowledge.processor.query_process.state import QueryGraphState
from knowledge.prompts.query_prompt import HYDE_USER_PROMPT_TEMPLATE
from knowledge.utils.client.ai_clients import AIClients
from knowledge.utils.client.storage_clients import StorageClients
from knowledge.utils.embedding_util import generate_bge_m3_hybrid_vectors
from knowledge.utils.milvus_util import create_hybrid_search_requests, milvus_client, execute_hybrid_search_query


class HyDeVectorSearchNode(BaseNode):

    name = "hyde_vector_search_node"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        # 1.参数校验
        item_names, rewritten_query = self._validate_state(state)

        # 2.利用LLM生成原始查询的假设性文档
        llm_document = self._generate_hypothesis_document( rewritten_query,item_names)
        if not llm_document:
            self.logger.info(f"LLM 描述结果为空")
            return state

        # 3.根据假设性文档生成向量嵌入（修改后的原始查询+生成的假设性文档）
        try:
            bge_m3_client = AIClients.get_bge_m3_client()
            bge_m3_vectors = generate_bge_m3_hybrid_vectors(bge_m3_client, [f"{rewritten_query}\n{llm_document}"])
        except Exception as e:
            self.logger.error(f"生成向量嵌入失败,原因：{str(e)}")
            return state

        # 4.获取Milvus客户端
        milvus_client = StorageClients.get_milvus_client()

        # 5.生成混合向量检索请求
        search_requests = create_hybrid_search_requests(
            dense_vector=bge_m3_vectors["dense"][0],
            sparse_vector=bge_m3_vectors["sparse"][0],
            expr="item_name in {item_names}",
            expr_params= {"item_names": item_names},
            limit=5
        )
        # 6.进行混合向量检索
        hybrid_search_results = execute_hybrid_search_query(
            milvus_client=milvus_client,
            collection_name=get_config().chunks_collection,
            search_requests=search_requests,
            ranker_weights=(0.5, 0.5),
            norm_score=True,
            limit=3,
            output_fields=["chunk_id", "content","item_name"],
            search_params=None
        )
        # 7.处理搜索结果
        if not hybrid_search_results or not hybrid_search_results[0]:
            return state
        state["embedding_chunks"] = hybrid_search_results[0]
        # 8.返回处理后的state
        return state


    def _validate_state(self, state) -> Tuple[List[str], str]:
        # 1.获取商品名和改写后的用户查询
        item_names = state.get("item_names")
        rewritten_query = state.get("rewritten_query")
        # 2.校验参数
        if not item_names or not isinstance(item_names, list):
            raise StateFieldError(node_name=self.name, field_name="item_names",
                                  message=f"item_names 类型不是列表类型，实际类型为 {type(item_names).__name__}",
                                  expected_type=list)
        if not rewritten_query or not isinstance(rewritten_query, str):
            raise StateFieldError(node_name=self.name, field_name="rewritten_query",
                                  message=f"rewritten_query 类型不是字符串类型，实际类型为 {type(rewritten_query).__name__}",
                                  expected_type=str)
        # 3.返回
        return item_names, rewritten_query

    def _generate_hypothesis_document(self, rewritten_query, item_names)->Optional[str]:
        """
        利用LLM生成原始查询的假设性描述
        :param rewritten_query: 改写后的用户查询
        :return:
        """
        # 1.获取LLM客户端
        try:
            llm_client = AIClients.get_llm_client(response_format= False)
        except ConnectionError as e:
            self.logger.info(f"获取LLM客户端失败,原因：{str(e)}")
            return None
        # 2.获取提示词
        system_prompt = f"您是一位{item_names}的技术文档领域的专家，主要擅长编写技术文档、操作手册、文档规格说明"
        user_prompt = HYDE_USER_PROMPT_TEMPLATE.format(item_names=item_names, rewritten_query=rewritten_query)
        # 3.调用LLM
        llm_result = llm_client.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ])

        if not llm_result:
            return  None

        return llm_result.content.strip()

```

## 4. 测试运行

### 1. 运行 HyDE 检索节点测试

```bash
if __name__ == '__main__':
    import json
    state = {
        "rewritten_query": "万用表如何测量电阻",
        "item_names": ["RS PRO RS-12 数字万用表"],
        "embedding_chunks":[]
    }
    vector_search = HyDeVectorSearchNode()
    result = vector_search.process(state)
    for r in result.get('hyde_embedding_chunks'):
        print(json.dumps(r, ensure_ascii=False, indent=2))
```

### 2. 测试输出

![image-20260512204553630](imgs/image-20260512204553630.png)



## 5. 总结

### 1. 节点功能概览

| 功能             | 说明                                        |
| ---------------- | ------------------------------------------- |
| **参数校验**     | 验证 rewritten_query 和 item_names 的有效性 |
| **假设文档生成** | 使用 LLM 生成与问题相关的假设性答案         |
| **查询增强**     | 将原问题与假设文档拼接，丰富语义信息        |
| **混合向量化**   | 使用 BGE-M3 生成稠密和稀疏向量              |
| **过滤检索**     | 根据商品名称精准过滤                        |
| **结果输出**     | 返回检索结果                                |

### 2. 节点设计要点

**1. HyDE 的核心价值**

```
问题: 用户问题简短，与知识库文档表述差异大
解决: 用 LLM 生成假设答案，拉近问题向量与文档向量的距离

用户问题向量 ──────────────────────────────────> 知识库文档向量
     ↑                                                ↑
     └─── 语义鸿沟（表述方式不同） ────────────────────┘

用户问题 + 假设答案向量 ───────────────────────> 知识库文档向量
     ↑                                                ↑
     └─── 语义距离缩短（假设答案使用类似表述） ────────┘
```

**2. 与普通检索的互补性**

```
普通检索: 精确匹配用户问题中的关键词
HyDE 检索: 捕捉语义相似但用词不同的文档

两者通过 RRF 融合，实现优势互补
```

**3. 动态系统提示词**

```python
system_prompt = f"您是一位{validate_item_names}的技术文档领域的专家..."
```

- 根据商品名动态设定专家身份
- 提高假设文档的专业性和相关性

**4. 错误处理策略**

```python
try:
    llm_response = llm_client.invoke([...])
    return llm_response.content.strip()
except Exception as e:
    self.logger.error(f"LLM调用失败:{str(e)}")
    return ""  # 返回空字符串，不影响后续流程
```

- LLM 调用失败时返回空字符串
- 不抛出异常，避免阻塞整个查询流程
- 其他并行检索通道（普通向量、Web）可正常工作

**5. 返回值设计**

```python
return {"hyde_embedding_chunks": reps[0]}
```

- 只返回需要更新的字段
- LangGraph 会自动合并到完整状态中
- 示例：

```python
def process(self, state: QueryGraphState) -> Union[QueryGraphState, Dict[str, Any]]:
    # ......
    # 只更新 hyde_embedding_chunks
    return {"hyde_embedding_chunks": reps[0]}
```

