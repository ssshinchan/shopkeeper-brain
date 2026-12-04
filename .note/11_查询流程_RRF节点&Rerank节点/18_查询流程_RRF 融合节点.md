# 查询流程— RRF 融合节点

## 1. RRF融合算法  

### 1.1 为什么需要融合排序？ 

在多路检索阶段，我们并行执行了多路检索：

<img src="imgs/84.为什么需要rrf融合-1779646220005.jpg" style="zoom:67%;" />

**融合的核心价值：**

1. **去重**：同一文档可能在多路中被召回
2. **共识放大**：多路都命中的文档应该排在前面
3. **互补性**：不同检索方式捕获不同语义维度的相关性

### 1.2 RRF 算法原理

**Reciprocal Rank Fusion（倒数排名融合）** 是一种经典的排名融合算法。

#### 核心公式

$$
RRF\_score(d) = \sum_{i=1}^{n} \frac{weight_i}{k + rank_i(d)}
$$

**参数说明：**

| 参数      | 说明                                      |
| --------- | ----------------------------------------- |
| d         | 待评分的文档                              |
| n         | 检索路数                                  |
| weight_i  | 第 i 路的权重                             |
| rank_i(d) | 文档 d 在第 i 路中的排名位置（从 1 开始） |
| k         | 平滑常数（通常取 60）                     |

#### 直观理解

```
假设有文档 A，在两路检索中的排名为：

路径           排名      贡献分数 (k=60, weight=1.0)
─────────────────────────────────────────────────────
向量检索       	1        1.0/(60+1) = 0.0164
HyDE 检索       3        1.0/(60+3) = 0.0159
─────────────────────────────────────────────────────
                         总分 = 0.0323
```

**RRF 的优势：**

| 特点           | 说明                            |
| -------------- | ------------------------------- |
| **无需标准化** | 只看排名，不看原始分数          |
| **抗噪声**     | 平滑常数 k 防止头部排名过度主导 |
| **鼓励共识**   | 多路命中的文档得分更高          |
| **惩罚离散**   | 只在少数路径命中的文档得分较低  |

### 1.3 常数 k 的作用（深入理解）

k 值决定了排名差异对得分的影响程度。这是 RRF 算法中最关键的参数。

#### k 值如何影响得分

```
排名位置对得分的影响（k=60）：

排名 1:  1/(60+1)  = 0.0164
排名 2:  1/(60+2)  = 0.0161  (仅下降 1.8%)
排名 10: 1/(60+10) = 0.0143  (下降 13%)
排名 50: 1/(60+50) = 0.0091  (下降 45%)


排名位置对得分的影响（k=10）：
排名 1:  1/(10+1)  = 0.0909
排名 2:  1/(10+2)  = 0.0833  (下降 8.3%)
排名 10: 1/(10+10) = 0.05    (下降 45%)
排名 50: 1/(10+50) = 0.0166  (下降 82%)
```

#### k 值的选择原则

**k 较小（如 10）：头部排名差异影响大，适合高精度场景**

什么情况下选择小 k？

- 你非常信任每一路检索自身的排序质量
- 认为它排第 1 的文档确实比第 2 的好很多
- 希望保留这个排序信号
- 单路检索场景，需要拉开头部差距

**k 较大（如 60）：排名差异影响平滑，适合多路融合**

什么情况下选择大 k？

- 多路融合时，各路的排序标准不同（向量距离 vs HyDE 相似度）
- 单路的排名位置不一定可靠
- 希望把位置差异抹平，让"多路命中"成为主导因素
- 这是更稳定的选择

#### 实践建议

k=60 是经过验证的经典选择，原因：

1. **排名 1 和排名 2 几乎没差别**（才 1.6%）
2. **最终决定总分高低的主要因素**变成了"你被几路检索同时命中"
3. 而不是"你在某一路排第几"

```
多路命中示例（k=60）：

文档 A：向量检索排第 1，HyDE 检索排第 1
  得分 = 1/(60+1) + 1/(60+1) = 0.0328

文档 B：向量检索排第 1，HyDE 检索未命中
  得分 = 1/(60+1) + 0 = 0.0164

文档 A 的得分是文档 B 的 2 倍！
因为 A 被 2 路都命中了，而 B 只被 1 路命中。
```

### 1.4 加权 RRF 与权重设置

#### 权重的意义

不同检索路径的可靠性可能不同，通过权重调节：

```python
search_source = {
    "vector_search_result": (chunks, 1.0),   # 向量检索，权重 1.0
    "hyde_search_result": (chunks, 1.0),     # HyDE 检索，权重 1.0
}
```

#### 权重如何设置？

> 向量检索 vs HyDE 检索进行融合，权重如何设置？

**推荐起点：Vector 1.0，HyDE 1.0（等权）**

两路等权是最稳妥的起点，原因是：

| 检索方式      | 擅长场景                 | 特点                                       |
| ------------- | ------------------------ | ------------------------------------------ |
| **向量检索**  | 语义相似的直接匹配       | 擅长捕捉用户查询和文档之间的直接语义相似性 |
| **HyDE 检索** | 用户表述和文档表述不一致 | 通过假设性文档扩展了查询的语义空间         |

**两者的互补性：**

1. 向量检索：擅长"精准匹配"场景
2. HyDE 检索：擅长"表述差异"场景

**RRF 的核心优势在于"多路都命中的文档排名更高"**，等权让这个机制自然发挥作用。

#### 什么时候调整权重？

```
场景 1：文档库是规范的技术手册，用户提问也比较直接
→ HyDE 生成的假设性文档可能引入噪声
→ 可以适当降低 HyDE 权重（比如 0.8）

场景 2：用户经常用口语化的方式提问，和文档措辞差距大
→ HyDE 的贡献可能更大
→ 可以适当提高 HyDE 权重（比如 1.2）
```

#### 开发建议

1. **先用等权上线**，然后拿一批真实 query 做对比测试
2. **RRF 中权重的影响其实不如 rrf_k 参数那么敏感**——因为 RRF 公式里权重只是一个线性系数，而排名位置的倒数才是主要的打分因子
3. **不必在权重上过度纠结**，把精力放在每一路的召回质量本身更有价值



## 2. 节点说明

### 1.1 节点位置

<img src="imgs/83.节点在流程中的位置-1779646230922.jpg" style="zoom:67%;" />

### 1.2 节点作用

实现一个 RRF 融合节点，将多路检索结果合并为统一的排序列表，为后续重排序提供候选集。

### 1.3 处理步骤

<img src="imgs/85.整体流程图-1779646233747.jpg" style="zoom:67%;" />



### 1.4 核心技术点

1. **理解 RRF 算法原理**：掌握倒数排融合的数学公式与直觉理解
2. **学会多路结果融合**：将向量检索和 HyDE 检索结果合并
3. **理解加权融合策略**：为不同检索路径配置不同权重
4. **理解常数 k 的作用**：深入理解 k 值如何影响排名差异
5. **掌握去重与排序**：相同 chunk_id 的文档合并得分并排序
6. **实现可测试的融合节点**：通过 `if __name__ == "__main__"` 验证节点功能

### 1.5 涉及工程文件

```
knowledge/processor/query_process/
├── nodes/
│   └── rrf_node.py               # RRF 融合节点（本章重点）
├── state.py                       # 状态定义
├── base.py                        # 基类定义
└── config.py                      # 配置参数
```



## 3. RRF 融合业务处理流程

### 3.1 节点业务流程

#### 节点需求

| 需求项       | 说明                              |
| ------------ | --------------------------------- |
| **多源输入** | 支持向量检索、HyDE 检索等多路输入 |
| **格式兼容** | 兼容不同上游节点的输出格式        |
| **加权融合** | 支持为不同路径配置不同权重        |
| **去重合并** | 相同 chunk_id 的文档合并得分      |
| **可配置**   | k 值、最大结果数可配置            |
| **容错**     | 某路为空时不影响整体流程          |

#### 节点输入输出

<img src="imgs/86.节点输入和输出-1779646197663-1779646237528.jpg" style="zoom:67%;" />

#### 节点实现流程

<img src="imgs/87.详细实现步骤-1779646207174.jpg" style="zoom:67%;" />

### 3.2 节点实现步骤

创建**RRFMergeNode**节点：

```python
# knowledge/processor/query_process/nodes/rrf_merge_node.py

from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.state import QueryGraphState


class RRFMergeNode(BaseNode):
    
    name = "rrf_merge_node"
    
    def process(self, state: QueryGraphState) -> QueryGraphState:
        pass
```

#### Step1—检验state

验证state中混合向量检索和HyDE检索两路结果

- process方法：

  ```python
  def process(self, state: QueryGraphState) -> QueryGraphState:
      # 1.获取混合向量检索和HyDE检索两路的结果
      embedding_chunks = state.get("embedding_chunks") or []
      hyde_embedding_chunks = state.get("hyde_embedding_chunks") or []
  
      validated_embedding_chunks = self._validate_search_results(embedding_chunks)
      validated_hyde_embedding_chunks = self._validate_search_results(hyde_embedding_chunks)
  ```

- 定义`_validate_search_results`方法，验证检索结果：

  - 检索结果为字典结构
  - 检索结果中包含entity，且entity也为字典结构
  - 返回entity字典组成的列表

  ```python
  def _validate_search_results(self, chunks: List[Dict[str, Any]])->List[Dict[str, Any]]:
      if not chunks or not isinstance(chunks, list):
          return []
      validated_chunks = []
      for chunk in chunks:
          # 2.1 判断res是否存在且为字典类型
          if not chunk or not isinstance(chunk, dict):
              continue
          # 2.2 获取entity
          entity = chunk.get("entity")
          # 2.3 判断entity是否存在且为字典类型
          if not entity or not isinstance(entity, dict):
              continue
          validated_chunks.append(entity)
      return validated_chunks
  ```

  | 检索结果结构chunks                                           | 验证处理后结构validated_chunks                               |
  | ------------------------------------------------------------ | ------------------------------------------------------------ |
  | ![image-20260525024311966](imgs/image-20260525024311966.png) | ![image-20260525024334303](imgs/image-20260525024334303.png) |



#### Step2—定义各路结果权重

- process方法：

  ```python
  def process(self, state: QueryGraphState) -> QueryGraphState:
      # 1.获取混合向量检索和HyDE检索两路的结果
      embedding_chunks = state.get("embedding_chunks") or []
      hyde_embedding_chunks = state.get("hyde_embedding_chunks") or []
  
      validated_embedding_chunks = self._validate_search_results(embedding_chunks)
      validated_hyde_embedding_chunks = self._validate_search_results(hyde_embedding_chunks)
  
      # 2.定义两路检索结果和对应录的权重映射表
      rrf_inputs = [
          (validated_embedding_chunks, 1.0),
          (validated_hyde_embedding_chunks, 1.0)
      ]
  ```



#### Step3—RRF计算

- process方法

  ```python
  def process(self, state: QueryGraphState) -> QueryGraphState:
      # 1.获取混合向量检索和HyDE检索两路的结果
      embedding_chunks = state.get("embedding_chunks") or []
      hyde_embedding_chunks = state.get("hyde_embedding_chunks") or []
  
      validated_embedding_chunks = self._validate_search_results(embedding_chunks)
      validated_hyde_embedding_chunks = self._validate_search_results(hyde_embedding_chunks)
  
      # 2.定义两路检索结果和对应录的权重映射表
      rrf_inputs = [
          (validated_embedding_chunks, 1.0),
          (validated_hyde_embedding_chunks, 1.0)
      ]
  
      # 3.利用RRF计算两路文档的分数
      rrf_results = self._rrf_merge(rrf_inputs)
  ```

- 定义`_rrf_merge`对两路检索结合进行RRF得分计算，返回结果

  - RRF计算公式：score = weight/(60+排名)
  - 结果格式为：

  ```python
  [
      (chunk_1,score_1),
      (chunk_2,score_2),
      (chunk_3,score_3)
  ]
  ```

  ```python
  def _rrf_merge(self, rrf_inputs: List[Tuple[List[Dict[str, Any]], float]])->List[Tuple[Dict[str, Any], float]]:
      """
      Args:
          rrf_inputs: 输入的文档列表，每个文档是一个字典，包含"chunk_id"和"score"字段
      Returns:
          [(chunk,score),(chunk,score),(chunk,score)]
      """
      rrf_k = self.config.rrf_k
      rrf_max_results = self.config.rrf_max_results
  
      # 1.遍历每一路的搜索结果列表
      chunk_scores = {}  # {"1001":0.0126,"1002":0.0162....}
      chunk_data = {}  # {"1001":entity_1,"1002":entity_2....}
  
      # 2.分别遍历混合检索、HyDE检索的搜索结果，进行RRF计算
      for search_results, weight in rrf_inputs:
  
          # 2.1生成列表中每条搜索结果的RRF分数
          for index, entity in enumerate(search_results):
              chunk_id = entity.get("chunk_id")
              if not chunk_id:
                  continue
              # 计算RRF分数
              i = index + 1
              rrf_score = weight / (rrf_k + i)
  
              # 2.2 将entity的RRF分数添加到chunk_scores字典中 chunk_id:rrf_score
              chunk_scores[chunk_id] = chunk_scores.get(chunk_id, 0.0) + rrf_score
  
              # 2.3 将entity添加到chunk_date字典中 chunk_id:entity
              #     如果chunk_id不存在，则添加chunk_id:entity
              chunk_data.setdefault(chunk_id, entity)
  
      # 3.将chunk_scores和chunk_data进行合并
      rrf_results = []
      for chunk_id, score in chunk_scores.items():
          rrf_results.append((chunk_data.get(chunk_id), score))
  
      # 4.排序
      rrf_results = sorted(rrf_results, key=lambda x: x[1], reverse=True)
  
      # 5.返回
      return rrf_results[:rrf_max_results]
  ```

  

#### Step4—更新状态并返回

- process方法： 4~6

  ```python
  def process(self, state: QueryGraphState) -> QueryGraphState:
      # 1.获取混合向量检索和HyDE检索两路的结果
      embedding_chunks = state.get("embedding_chunks") or []
      hyde_embedding_chunks = state.get("hyde_embedding_chunks") or []
  
      validated_embedding_chunks = self._validate_search_results(embedding_chunks)
      validated_hyde_embedding_chunks = self._validate_search_results(hyde_embedding_chunks)
  
      # 2.定义两路检索结果和对应录的权重映射表
      rrf_inputs = [
          (validated_embedding_chunks, 1.0),
          (validated_hyde_embedding_chunks, 1.0)
      ]
  
      # 3.利用RRF计算两路文档的分数
      rrf_results = self._rrf_merge(rrf_inputs)
      
      # 4.如果rrf_results为空，则返回state
      if not rrf_results:
          return state
  
      # 5.将rrf_results添加到state中
      state['rrf_chunks'] = [chunk for chunk, score in rrf_results]
  
      # 6.返回state
      return state
  ```

  

## 4. 完整参考代码

以下是完整的节点实现代码：

```python
from typing import List, Dict, Any, Tuple

from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.state import QueryGraphState


class RRFMergeNode(BaseNode):

    name = "rrf_merge_node"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        # 1.获取混合向量检索和HyDE检索两路的结果
        embedding_chunks = state.get("embedding_chunks") or []
        hyde_embedding_chunks = state.get("hyde_embedding_chunks") or []

        validated_embedding_chunks = self._validate_search_results(embedding_chunks)
        validated_hyde_embedding_chunks = self._validate_search_results(hyde_embedding_chunks)

        # 2.定义两路检索结果和对应录的权重映射表
        rrf_inputs = [
            (validated_embedding_chunks, 1.0),
            (validated_hyde_embedding_chunks, 1.0)
        ]

        # 3.利用RRF计算两路文档的分数
        rrf_results = self._rrf_merge(rrf_inputs)

        # 4.如果rrf_results为空，则返回state
        if not rrf_results:
            return state

        # 5.将rrf_results添加到state中
        state['rrf_chunks'] = [chunk for chunk, score in rrf_results]

        # 6.返回state
        return state


    def _validate_search_results(self, chunks: List[Dict[str, Any]])->List[Dict[str, Any]]:
        if not chunks or not isinstance(chunks, list):
            return []
        validated_chunks = []
        for chunk in chunks:
            # 2.1 判断res是否存在且为字典类型
            if not chunk or not isinstance(chunk, dict):
                continue
            # 2.2 获取entity
            entity = chunk.get("entity")
            # 2.3 判断entity是否存在且为字典类型
            if not entity or not isinstance(entity, dict):
                continue
            validated_chunks.append(entity)
        return validated_chunks

    def _rrf_merge(self, rrf_inputs: List[Tuple[List[Dict[str, Any]], float]])->List[Tuple[Dict[str, Any], float]]:
        """
        Args:
            rrf_inputs: 输入的文档列表，每个文档是一个字典，包含"chunk_id"和"score"字段
        Returns:
            [(chunk,score),(chunk,score),(chunk,score)]
        """
        rrf_k = self.config.rrf_k
        rrf_max_results = self.config.rrf_max_results

        # 1.遍历每一路的搜索结果列表
        chunk_scores = {}  # {"1001":0.0126,"1002":0.0162....}
        chunk_data = {}  # {"1001":entity_1,"1002":entity_2....}

        # 2.分别遍历混合检索、HyDE检索的搜索结果，进行RRF计算
        for search_results, weight in rrf_inputs:

            # 2.1生成列表中每条搜索结果的RRF分数
            for index, entity in enumerate(search_results):
                chunk_id = entity.get("chunk_id")
                if not chunk_id:
                    continue
                # 计算RRF分数
                i = index + 1
                rrf_score = weight / (rrf_k + i)

                # 2.2 将entity的RRF分数添加到chunk_scores字典中 chunk_id:rrf_score
                chunk_scores[chunk_id] = chunk_scores.get(chunk_id, 0.0) + rrf_score

                # 2.3 将entity添加到chunk_date字典中 chunk_id:entity
                #     如果chunk_id不存在，则添加chunk_id:entity
                chunk_data.setdefault(chunk_id, entity)

        # 3.将chunk_scores和chunk_data进行合并
        rrf_results = []
        for chunk_id, score in chunk_scores.items():
            rrf_results.append((chunk_data.get(chunk_id), score))

        # 4.排序
        rrf_results = sorted(rrf_results, key=lambda x: x[1], reverse=True)

        # 5.返回
        return rrf_results[:rrf_max_results]

```

## 5. 测试运行

### 5.1 测试代码

```bash
if __name__ == '__main__':
    import json
    node = RRFMergeNode()
    state ={
        "embedding_chunks":[
            {"entity":{"chunk_id": 1, "content": "content_1", "item_name": "..."}},
            {"entity":{"chunk_id": 2, "content": "content_2", "item_name": "..."}},
            {"entity":{"chunk_id": 3, "content": "content_3", "item_name": "..."}}
        ],
        "hyde_embedding_chunks":[
            {"entity": {"chunk_id": 2, "content": "content_2", "item_name": "..."}},
            {"entity": {"chunk_id": 4, "content": "content_4", "item_name": "..."}},
            {"entity": {"chunk_id": 1, "content": "content_1", "item_name": "..."}}
        ]
    }
    state = node.process(state)
    json_str = json.dumps(state.get("rrf_chunks"), indent=4, ensure_ascii=False)
    print(json_str)
```

### 5.2 预期输出

![image-20260525031830231](imgs/image-20260525031830231.png)

### 5.3 处理前后对比

| 对比项                  | 处理前   | 处理后           |
| ----------------------- | -------- | ---------------- |
| `embedding_chunks`      | 3 条结果 | 不变             |
| `hyde_embedding_chunks` | 3 条结果 | 不变             |
| `rrf_chunks`            | 不存在   | 4 条去重融合结果 |

**数据结构变化：**

```python
# 处理前
state ={
        "embedding_chunks":[
            {"entity":{"chunk_id": 1, "content": "content_1", "item_name": "..."}},
            {"entity":{"chunk_id": 2, "content": "content_2", "item_name": "..."}},
            {"entity":{"chunk_id": 3, "content": "content_3", "item_name": "..."}}
        ],
        "hyde_embedding_chunks":[
            {"entity": {"chunk_id": 2, "content": "content_2", "item_name": "..."}},
            {"entity": {"chunk_id": 4, "content": "content_4", "item_name": "..."}},
            {"entity": {"chunk_id": 1, "content": "content_1", "item_name": "..."}}
        ]
    }

# 处理后
state = {
    # 原有字段不变...
    "rrf_chunks": [
        {"chunk_id": 2,"content": "content_2","item_name": "..."},
        {"chunk_id": 1,"content": "content_1","item_name": "..."},
        {"chunk_id": 4,"content": "content_4","item_name": "..."},
        {"chunk_id": 3,"content": "content_3","item_name": "..."}
    ]
}
```

---

## 6. 关键设计总结

### 6.1 节点功能概览

<img src="imgs/88.节点功能概览.jpg" style="zoom:67%;" />

### 6.2 节点设计要点

**1. RRF 核心公式实现**

```python
# 公式: score(d) = Σ weight_i / (k + rank_i(d))
chunk_scores[chunk_id] = chunk_scores.get(chunk_id, 0.0) + weight / (_rrf_k + i)
```

关键细节：

- `i` 从 1 开始（不是 0），符合排名语义
- 使用 `get(..., 0.0)` 实现累加
- k 取 60 是经过验证的经典值

**2. 格式兼容处理**

```python
def _normalize_input(self, rrf_input):
    for doc in rrf_input:
        if not isinstance(doc, dict):
            continue
        entity = doc.get('entity')
        if not entity:
            continue
        diff_path_result.append(entity)
    return diff_path_result
```

设计考量：

- 向量检索返回 `{"entity": {...}, "distance": ...}`
- 提取 entity 字段获取统一的文档格式

**3. 去重策略**

```python
# 使用 setdefault 保留首次遇到的文档版本
chunk_data.setdefault(chunk_id, doc)
```

为什么这样设计：

- 同一文档可能在多路中出现
- 不同路径返回的元数据可能略有不同
- 保留第一次遇到的版本，保持结果一致性

**4. 配置从配置类读取**

```python
def __init__(self):
    super().__init__()
    self._top_k = self.config.rrf_max_results
    self._rrf_k = self.config.rrf_k
```

设计优势：

- 参数从配置类读取，支持动态调整
- 便于不同环境使用不同参数

### 6.3 配置参数说明

```python
# knowledge/processor/query_process/config.py

class QueryConfig:
    # RRF 相关配置
    rrf_k: int = 60              # RRF 平滑常数
    rrf_max_results: int = 10    # RRF 融合后最大返回数
```

| 参数              | 默认值 | 说明                                   |
| ----------------- | ------ | -------------------------------------- |
| `rrf_k`           | 60     | RRF 平滑常数，值越大排名差异影响越平滑 |
| `rrf_max_results` | 10     | 融合后返回的最大文档数                 |

### 6.4 权重设置建议

| 场景                    | Vector Search | HyDE Search | 说明                          |
| ----------------------- | ------------- | ----------- | ----------------------------- |
| **默认起点**            | 1.0           | 1.0         | 等权，让 RRF 机制自然发挥作用 |
| **规范文档 + 直接提问** | 1.2           | 0.8         | 向量检索更可靠                |
| **口语化提问**          | 0.8           | 1.2         | HyDE 更擅长理解用户意图       |

**调试建议：** 用真实 query 做对比测试，观察哪一路的召回质量更好，然后微调权重。
