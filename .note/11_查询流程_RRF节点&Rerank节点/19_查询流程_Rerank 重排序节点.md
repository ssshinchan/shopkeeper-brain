# 查询流程—Rerank 重排序节点

## 1. ReRanker重排序介绍  

### 1.1 为什么需要重排序？

RRF 融合虽然合并了多路检索结果，但存在局限性：

```
RRF 的局限：
─────────────────────────────────────────────
1. RRF 只看排名不看语义，无法判断文档是否真正回答了问题
2. 网络搜索结果没有经过 RRF，需要和本地结果统一评估
3. RRF 输出可能混杂相关与不相关的文档，需要进一步筛选
```

**为什么网络搜索结果不参与 RRF，而是在 Rerank 阶段才加入？**

RRF 的前提是多路结果之间可以通过 `chunk_id` 去重和投票。二路本地检索（向量、HyDE）查的都是同一个 Milvus 切片库，同一个 `chunk_id` 可能被多路同时命中，RRF 就是靠这个"多路共识"来排序的。而网络搜索结果来自外部网页，每条都是独立的 URL，跟本地切片没有任何重叠，放进 RRF 永远只有单路命中，拿不到多路投票的加分，排名会被压到最后，等于白加。

而 Reranker 不看排名也不看 `chunk_id`，它是把问题和每篇文档拼在一起过 Transformer，逐篇独立打分。不管文档来自本地还是网络，只要内容跟问题相关，就能拿到高分。所以网络搜索结果在 Reranker 阶段加入是合适的，能和本地文档站在同一个评分体系下公平竞争。

一句话总结：**RRF 靠 chunk_id 投票，网络结果没法投；Reranker 靠语义打分，网络结果能参与。**

<img src="imgs/91.为什么需要Rerank.jpg" style="zoom:40%;" />



**重排序的作用：**

- 使用专门的相关性模型进行精排
- 统一评估所有来源的文档（本地 + 网络）
- 过滤低质量文档，提高答案生成质量

### 1.2 双塔模型 vs 交叉编码器

检索系统中有两种主流的文本匹配架构：

#### 1.2.1 双塔模型（Bi-Encoder）

<img src="imgs/92.双塔模型-1781246580347.jpg" style="zoom:40%;" />

**特点：**

- Query 和 Document 独立编码
- Document 向量可预计算存储
- 速度快，适合召回阶段
- 交互信息有限，精度一般

#### 1.2.2 交叉编码器（Cross-Encoder）

<img src="imgs/93.交叉编码.jpg" style="zoom:40%;" />

**特点：**

- Query 和 Document 联合编码
- 充分捕获交互信息
- 精度高，适合精排阶段
- 速度慢，无法预计算

> **为什么叫"交叉"？** 不是因为 Q 和 D 成对输入，而是因为它们在 Transformer 内部的 Attention 层**互相交叉注意**。Q 和 D 被拼成一个序列 `[CLS] Q [SEP] D [SEP]` 一起喂进 Transformer，在每一层 Self-Attention 中，Q 的每个 token 都能 attend 到 D 的每个 token，D 也能 attend 到 Q 的每个 token，Q 和 D 的信息在每一层都在交叉流动。双塔模型中 Q 和 D 各编各的，最后才见面算相似度；交叉编码器中 Q 和 D 从第一层开始就在双向交互，所以精度更高。

> **`[CLS]` 和 `[SEP]` 是什么？** 它们是 BERT 系列模型预定义的特殊标记符。`[CLS]`（Classification）放在序列开头，它对应的输出向量被当作整个序列的"汇总表示"，Reranker 最终的相关性分数就是从这个位置算出来的。`[SEP]`（Separator）是分隔符，告诉模型"这里是两段文本的边界"，模型看到 `[SEP]` 就知道前面是 Q、后面是 D。
>
> ```
> [CLS] 怎么 测 主板 短路 [SEP] 主板 短路 用 蜂鸣 档 测量 [SEP]
> ↑                       ↑                                ↑
> 汇总位                Q和D的分界                        序列结束
> ↓
> 最终从这里输出相关性分数
> ```
>
> 简单理解：`[CLS]` 是"给我一个总分"的占位符，`[SEP]` 是"问题到这里结束，文档从这里开始"的分隔线。

**Reranker 模型就是交叉编码器！** 它把问题和文档拼在一起输入 Transformer，让模型充分理解两者之间的语义关系，输出一个相关性分数。

### 1.3 BGE-Reranker 模型

我们使用的 **BGE-Reranker-Large** 是智源研究院开源的中英双语重排序模型

#### 1.3.1 下载模型

- `.env` 重排序模型的环境变量配置

```properties
# ===============================================
# BGE Embedding Models: BAAI/bge-reranker-large
# ===============================================
# BGE 重排序模型路径
BGE_RERANKER_LARGE=E:\ai_models\modelscope_cache\models\BAAI\bge-reranker-large
# BGE 重排序模型名称
BGE_RERANKER=BAAI/bge-reranker-large
# 重排序模型设备 (cuda:0  /  cpu)
BGE_RERANKER_DEVICE=cuda:0
# 重排序模型半精度 （True/False   1/0）
BGE_RERANKER_FP16=False
```

- 下载bge-reranker 

```python
import os
from dotenv import load_dotenv
from modelscope import snapshot_download

load_dotenv()


local_dir = snapshot_download(
    model_id=os.getenv("BGE_RERANKER", "BAAI/bge-reranker-large"),
    local_dir=os.getenv("BGE_RERANKER_LARGE", r"E:\ai_models\modelscope_cache\models\BAAI\bge-reranker-large")
)

if __name__ == '__main__':
    print(local_dir)
```

#### 1.3.2 模型调用

```python
import os
from dotenv import load_dotenv
from FlagEmbedding import FlagReranker

load_dotenv()

reranker = FlagReranker(
    model_name_or_path=os.getenv("BGE_RERANKER_LARGE"),
    device=os.getenv("BGE_RERANKER_DEVICE"),      # GPU 加速  cuda:0 / cpu
    use_fp16=os.getenv("BGE_RERANKER_FP16")       # 半精度推理
)

if __name__ == '__main__':
    pairs = [
        ["什么是万用表？", "万用表是一种测量电压、电流、电阻的仪器"],
        ["什么是万用表？", "这是一个电表"]
    ]
    scores = reranker.compute_score(pairs)
    print(scores)
    # 输出: [7.895776271820068, 1.8494303226470947]  高分 = 高相关
```

#### 1.3.3 模型特性

| 特性     | 说明                     |
| -------- | ------------------------ |
| 基座模型 | XLM-RoBERTa-Large        |
| 参数量   | 560M                     |
| 输入长度 | 最大 512 tokens          |
| 输出     | 相关性分数（越高越相关） |
| 支持语言 | 中英双语                 |

## 2. 断崖检测算法（深入理解）

### 2.1 为什么要进行断崖检测？

重排序后需要决定保留多少文档。传统做法是固定 TopK，但这不够灵活。

- 可能把得分较低的保留了
- 也可能把得分高的直接剔除了

**固定 TopK=5 的问题：**

```
情况 1：前 3 篇高度相关，后 2 篇噪声
得分: [0.95, 0.92, 0.88, 0.12, 0.08]
                        ↑
                  应该在这里截断

固定取 5 篇就把 2 篇垃圾文档也塞给了 LLM，这些噪声会干扰生成质量。

──────────────────────────────────────────────────────

情况 2：前 7 篇都相关
得分: [0.95, 0.91, 0.87, 0.83, 0.79, 0.75, 0.71]
                                   ↑
                        固定截断会丢失有价值内容

固定取 5 篇就丢掉了 2 篇同样有价值的文档。
```

**断崖检测的核心目的：**

自动决定保留多少篇文档送给 LLM 生成答案，而不是用一个固定的 top_k 一刀切。

### 2.2 断崖检测的思路

**寻找得分"断崖式下跌"的位置，在那里截断。**

```
断崖检测示例：

得分: [  0.95,   0.92,   0.88,   0.12,   0.08]
差值:        0.03     0.04    0.76    0.04
                               ↑
                          断崖！在此截断

结果: 保留前 3 篇
```

```
得分: [  0.95,   0.92,   0.88,   0.56,  0.12,   0.08,]
差值:        0.03     0.04    0.32   0.44    0.04
  

```

- 使用绝对阈值来检测断崖（gap = 10）

  ```
  [	82,		78,		77,		45 ,   33	]
          4        1       32
  ```

  ```
  [  0.95,   0.92,   0.88,   0.56,  0.12,   0.08]
         0.03     0.04    0.32   0.44    0.04
  ```

### 2.3 两个阈值作用

**绝对阈值解决的是：分数量级适中时，识别明显的断崖。**

它用一把固定的尺子（比如 2.0）量跌幅，分数从 6.0 跌到 1.2，差了 4.8，超过 2.0，截断。简单直接，在分数量级和阈值匹配的区间内非常有效。但它的盲区在两头——

高分区天然差距大容易误截

```
[	82,	  78,		77,	 45	]
```

低分区天然差距小容易漏截

```
[	0.8,	0.7,	0.15,	0.10	]
```

**相对阈值解决的是：不管分数在什么量级，都能判断"这一跌算不算严重"。**

它用比例尺（比如 30%）量跌幅。82 跌到 78，才跌了 4.9%，不算断崖。3.3 跌到 1.8，跌了 45%，是断崖。同一个标准在高分区和中分区都能做出正确判断。

简单说，绝对阈值管"跌了多少分"，相对阈值管"跌了百分之多少"。两者配合就是既看绝对跌幅又看相对跌幅，哪个先触发就在哪里截断。

案例：使用相对阈值（ 15%）

```
[	82,		78,		77,		 45 ,    33	]
        4        1       32
       4.8%      1.3%    41.5%   26.6%
```

```
[  0.95,   0.92,   0.88,   0.56,  0.12,   0.08]
       0.03     0.04    0.32   0.44    0.04
       3.15%    4.3%    36.3%
```



### 2.4 断崖检测公式

```python
# 相邻得分差（绝对差距）
abs_gap = current_score - next_score

# 相对下降比例
# 添加 1e - 6（即 1×10 −6，一个非常小的正数）是为了防止 current_score 为 0 时出现除零错误
rel_gap = abs_gap / (abs(current_score) + 1e-6)

# 满足任一条件即为断崖
if abs_gap >= gap_abs or rel_gap >= gap_ratio:
    cutoff_pos = i + 1
```

**参数说明：**

- `gap_abs`：绝对差值阈值（默认 0.5）
- `gap_ratio`：相对比例阈值（默认 0.25）
- `min_top_k`：最少保留数量（默认 3）
- `max_top_k`：最多保留数量（默认 10）
- `min_score`：绝对分数底线阈值（可选，默认 None）

### 2.5 断崖检测的优化

基础版断崖检测存在几个问题及对应优化：

#### 1. 最大断崖检测

**问题：** 基础版找到第一个满足条件的断崖就停止，但可能不是最优位置。

```
问题示例（lower_bound=3）：
得分: [6.0, 5.8, 5.7, 3.2, 3.0, 0.1]
位置:    [1]   [2]   [3]   [4]   [5]   [6]

基础版从位置 3 开始扫描：
位置 3→4: abs_gap = 5.7 - 3.2 = 2.5，满足条件，立即截断

但实际上位置 5→6 的断崖更明显：
位置 5→6: abs_gap = 3.0 - 0.1 = 2.9（更大的断崖！）
```

**优化方案：** 遍历整个扫描范围，找到**跌幅最大**的位置截断。

```python
# 遍历整个扫描范围，找到最大跌幅的位置
max_gap = 0.0
cutoff_pos = upper_bound

for i in range(lower_bound - 1, upper_bound - 1):
    # ... 计算断崖条件 ...

    # 在所有满足断崖条件的位置中，选择跌幅最大的那个
    if should_cut and abs_gap > max_gap:
        max_gap = abs_gap
        cutoff_pos = i + 1
```

#### 2. 绝对分数底线过滤

**问题：** 断崖检测只看相邻差距，不看绝对分数。

```
问题示例：
得分: [0.5, 0.4, 0.3, 0.2]

相邻差距都很小，不会触发断崖，结果全部保留。
但这些文档分数都很低，可能都不相关！
```

**优化方案：** 截断后，再过滤掉分数低于最低阈值的文档。

```python
# 截断后进行绝对分数底线过滤
rerank_min_score = getattr(self.config, 'rerank_min_score', None)
if rerank_min_score is not None:
    filtered_docs = [d for d in cutoff_docs if (d.get("score") or 0) >= rerank_min_score]

    # 但至少保留 lower_bound 篇，避免全部被过滤
    if len(filtered_docs) < lower_bound:
        self.logger.warning(f"绝对分数过滤后仅剩 {len(filtered_docs)} 篇，回退保留前 {lower_bound} 篇")
        cutoff_docs = ranked_docs[:lower_bound]
    else:
        cutoff_docs = filtered_docs
```

**注意：** 至少保留 `lower_bound` 篇，避免极端情况下无结果。

#### 3. rel_gap 稳定性

**问题：** 当分数接近零或为负数时，rel_gap 会失控（最大断崖）。

```
[8,7,6,5,4,3,2,1,0.9...0.2, 0.1,0.001]
                          50%  99%
```

```
问题示例 1（正小数）：
current_score = 0.01, next_score = -0.01
abs_gap = 0.02
rel_gap = 0.02 / 0.01 = 2.0（200%）
→ 会错误地触发截断！

问题示例 2（负数）：
current_score = -5.0, next_score = -10.0
这是一个真正的断崖，应该被检测到。
但如果用 current_score > 1.0 判断，-5.0 > 1.0 = False，不会被检测！
```

**优化方案：** 使用 `abs(current_score) > 1.0` 来判断是否启用 rel_gap。

```python
# 先判断绝对差距
should_cut = False
if abs_gap >= self.config.rerank_gap_abs:
    should_cut = True
# 绝对差距不够时，如果分数绝对值足够大，再看相对差距
elif abs(current_score) > 1.0:  # 使用 abs() 包裹
    rel_gap = abs_gap / (abs(current_score) + 1e-6)
    if rel_gap >= self.config.rerank_gap_ratio:
        should_cut = True
```

**为什么用 abs()？**

```
不加 abs()：elif current_score > 1.0:
  → 负数永远不满足，负数区间的断崖检测失效

加 abs()：elif abs(current_score) > 1.0:
  → 等价于 current_score > 1.0 or current_score < -1.0
  → 正负数区间都能正确检测
```

#### 4. compute_score 单文档防护

**问题：** 部分 reranker 模型在只有一篇文档时返回 `float` 而非 `list`。

```python
# 多篇文档时
reranker.compute_score([(Q, D1), (Q, D2)])  # 返回 [0.95, 0.87]

# 单篇文档时
reranker.compute_score([(Q, D1)])          # 返回 6.255（float！）
```

如果不处理，后续 `zip(merged_multi_docs, rerank_scores)` 会报错。

**优化方案：** 统一处理为 `list`。

```python
# 计算相关性得分
rerank_scores = rerank_model.compute_score(sentence_pairs=query_doc_content_pairs)

# 单文档防护：统一处理为 list
if isinstance(rerank_scores, (float, int)):
    rerank_scores = [rerank_scores]

# 后续可以安全使用 zip
score_doc = [{**doc, "score": score} for doc, score in zip(merged_multi_docs, rerank_scores)]
```

#### 5. 完整逻辑

```python
def _cliff_cutoff(self, ranked_docs):
    """
    断崖检测截断（优化版）：
      - 最大断崖检测（找到跌幅最大的位置）
      - 绝对分数底线过滤（防止全部不相关但分数均匀）
      - rel_gap 稳定性（仅在 |score| > 1.0 时启用）
    """
    if not ranked_docs:
        return []

    upper_bound = min(self.config.rerank_max_top_k, len(ranked_docs))
    lower_bound = min(self.config.rerank_min_top_k, upper_bound)

    # ===== 最大断崖检测 =====
    max_gap = 0.0
    cutoff_pos = upper_bound

    for i in range(lower_bound - 1, upper_bound - 1):
        current_score = ranked_docs[i].get("score")
        next_score = ranked_docs[i + 1].get("score")

        if current_score is None or next_score is None:
            continue

        abs_gap = current_score - next_score

        # ===== rel_gap 稳定性 =====
        should_cut = False
        if abs_gap >= self.config.rerank_gap_abs:
            should_cut = True
        elif abs(current_score) > 1.0:  # 使用 abs()
            rel_gap = abs_gap / (abs(current_score) + 1e-6)
            if rel_gap >= self.config.rerank_gap_ratio:
                should_cut = True

        # 选择跌幅最大的断崖位置
        if should_cut and abs_gap > max_gap:
            max_gap = abs_gap
            cutoff_pos = i + 1

    cutoff_docs = ranked_docs[:cutoff_pos]

    # ===== 绝对分数底线过滤 =====
    rerank_min_score = getattr(self.config, 'rerank_min_score', None)
    if rerank_min_score is not None:
        filtered_docs = [d for d in cutoff_docs if (d.get("score") or 0) >= rerank_min_score]
        if len(filtered_docs) < lower_bound:
            cutoff_docs = ranked_docs[:lower_bound]
        else:
            cutoff_docs = filtered_docs

    return cutoff_docs
```

### 2.6 归一化断崖检测

```
[	82,		78,		77,		 45 ,    33	 , 0.95,   0.92,   0.01]

归一化算法：(score-min)/(max-min)   绝对阈值：0.15

[ 1 ,  0.82,  0.81 , 0.47 , 0.35  , 0.01 , 0.0097 , 0.0093 , 0]
    断崖1          断崖2        断崖3   
```

## 3. 节点说明

### 3.1 节点位置

<img src="imgs/90.节点在流程中的位置.jpg" style="zoom:60%;" />

### 3.2 节点作用

实现一个重排序节点，将 RRF 融合结果和网络搜索结果统一精排，并通过**断崖检测**动态筛选最相关的文档。

### 3.3 处理步骤

<img src="imgs/94.完整流程.jpg" style="zoom:60%;" />



## 4. 重排序业务处理流程

### 4.1 节点业务流程

#### 4.1.1 节点输入输出

<img src="imgs/95.节点输入和输出.jpg" style="zoom:70%;" />

#### 4.1.2 节点实现流程

<img src="imgs/96.完整流程图.jpg" style="zoom:67%;" />

### 4.2 节点实现步骤

创建节点：

```python
# knowledge/processor/query_process/nodes/reranker_node.py

from knowledge.processor.query_process.base import BaseNode, T
from knowledge.processor.query_process.state import QueryGraphState


class ReRankerNode(BaseNode):
    
    name = "reranker_node"
    
    def process(self, state: QueryGraphState) -> QueryGraphState:
        pass
```



#### Step1—获取查询文本

从状态中获取用于重排序的查询文本。

```python
def process(self, state: QueryGraphState) -> QueryGraphState:
    # 1. 获取 query
    user_query = state.get('rewritten_query', '') or state.get('original_query', '')
```

`注意：` 优先使用 rewritten_query，重写后的查询更完整，与文档的匹配效果更好。



#### Step2—合并多源文档

遍历 RRF 融合结果和网络搜索结果，转换为统一格式。

- 统一格式为：

  ```python
  {
      "chunk_id":None,	# 网络结果没有 chunk_id
      "content":doc_content,
      "title":doc_title,
      "url":doc_url,		# 本地结果没有 url
      "source":"web"		# local/web
  }
  ```

- process方法

  ```python
  def process(self, state: QueryGraphState) -> QueryGraphState:
      # 1.获取用户原始查询
      rewritten_query = state.get("rewritten_query") or state.get("original_query")
  
      # 2.合并rrf和mcp两路结果
      # 获取两路搜索结果（ RRF融合结果 和 网络MCP搜索结果）作为reranker的输入
      rerank_inputs = self._collect_rerank_inputs(state)
  ```

- 定义`_collect_rerank_inputs`方法，将RRF融合结果 和 网络MCP搜索结果进行合并，组合为统一格式作为reranker的输入

  ```python
  def _collect_rerank_inputs(self, state:QueryGraphState)->List[Dict[str,Any]]:
      
      results = []
      
      # 1.获取两路搜索结果
      rrf_chunks = state.get("rrf_chunks") or []
      web_search_docs = state.get("web_search_docs") or []
      
      # 2.遍历rrf_chunks，构建统一结构添加到results中
      for chunk in rrf_chunks:
          if not chunk or not isinstance(chunk, dict):
              continue
          chunk_id = chunk.get("chunk_id")
          chunk_content = chunk.get("content","")
          chunk_title = chunk.get("title","")
          # 本地结果没有 url
          results.append({
              "chunk_id":chunk_id,
              "content":chunk_content,
              "title":chunk_title,
              "url":None,
              "source":"local"
          })
      
      # 3.遍历web_search_docs，构建统一结构添加到results中
      for doc in web_search_docs:
          if not doc or not isinstance(doc, dict):
              continue
          doc_content = doc.get("snippet", "")
          doc_title = doc.get("title", "")
          doc_url = doc.get("url", "")
          # 网络结果没有 chunk_id
          results.append({
              "chunk_id":None,
              "content":doc_content,
              "title":doc_title,
              "url":doc_url,
              "source":"web"
          })
      
      return results
  ```





#### Step3—Reranker 计算得分

构建 Query-Document 对，调用 Reranker 模型计算相关性得分。

- process方法

  ```python
  def process(self, state: QueryGraphState) -> QueryGraphState:
      # 1.获取用户原始查询
      rewritten_query = state.get("rewritten_query") or state.get("original_query")
  
      # 2.合并rrf和mcp两路结果
      # 获取两路搜索结果（ RRF融合结果 和 网络MCP搜索结果）作为reranker的输入
      rerank_inputs = self._collect_rerank_inputs(state)
  
      # 3.使用ReRanker进行精排
      reranked_docs = self._rerank(rewritten_query, rerank_inputs)
  ```

- 定义`_rerank`方法，调用`bge-reranker`模型，对多路结果进行精排

  ```python
  def _rerank(self, user_query, rerank_inputs)-> List[Dict[str,Any]]:
      # 1.获取BGE Reranker客户端
      try:
          rerank_client:FlagReranker = AIClients.get_bge_rerank_client()
      except ConnectionError as e:
          self.logger.info("无法连接BGE Reranker服务: %s", e)
          return []
  
      # 2.构建Q-D
      sentence_pairs = [ (user_query,doc.get("content") ) for doc in rerank_inputs]
  
      # 3.使用BGE Reranker进行精排
      scores = rerank_client.compute_score(sentence_pairs)
  
      # 4.将评分结果注入到doc中
      reranked_docs = [ { **doc, "score":scores[i] } for i, doc in enumerate(rerank_inputs)]
  
      # 5.按评分排序
      reranked_docs = sorted(reranked_docs, key=lambda x: x["score"], reverse=True)
  
      return reranked_docs
  ```



#### Step4—断崖检测动态截断

从 min_top_k 位置开始检测得分断崖，动态确定保留数量。

- process方法

  ```python
  def process(self, state: QueryGraphState) -> QueryGraphState:
      # 1.获取用户原始查询
      rewritten_query = state.get("rewritten_query") or state.get("original_query")
  
      # 2.合并rrf和mcp两路结果
      # 获取两路搜索结果（ RRF融合结果 和 网络MCP搜索结果）作为reranker的输入
      rerank_inputs = self._collect_rerank_inputs(state)
  
      # 3.使用ReRanker进行精排
      reranked_docs = self._rerank(rewritten_query, rerank_inputs)
  
      # 4.断崖检测算法
      cutoff_docs = self._cliff_cutoff(reranked_docs)
  ```

##### 双阈值断崖检测

**完整代码片段：**

```python
def _cliff_cutoff(self, ranked_docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    断崖检测截断：
      - 在扫描范围内找到最大跌幅的位置截断
      - 截断后再进行绝对分数底线过滤
      - rel_gap 仅在分数绝对值 > 1.0 时才启用
    """
    if not ranked_docs:
        return []

    upper_bound = min(self.config.rerank_max_top_k, len(ranked_docs))
    lower_bound = min(self.config.rerank_min_top_k, upper_bound)

    # ===== 最大断崖检测 =====
    max_gap = 0.0
    cutoff_pos = upper_bound

    for i in range(lower_bound - 1, upper_bound - 1):
        current_score = ranked_docs[i].get("score")
        next_score = ranked_docs[i + 1].get("score")

        if current_score is None or next_score is None:
            continue

        abs_gap = current_score - next_score

        # ===== rel_gap 稳定性 =====
        should_cut = False
        if abs_gap >= self.config.rerank_gap_abs:
            should_cut = True
        elif abs(current_score) > 1.0:
            rel_gap = abs_gap / (abs(current_score) + 1e-6)
            if rel_gap >= self.config.rerank_gap_ratio:
                should_cut = True

        # 在所有满足断崖条件的位置中，选择跌幅最大的那个
        if should_cut and abs_gap > max_gap:
            max_gap = abs_gap
            cutoff_pos = i + 1
            self.logger.debug(f"断崖检测候选: 位置 {i + 1}, abs_gap={abs_gap:.4f}")

    if cutoff_pos < upper_bound:
        self.logger.info(f"断崖检测: 在位置 {cutoff_pos} 截断, 最大跌幅={max_gap:.4f}")

    cutoff_docs = ranked_docs[:cutoff_pos]

    # ===== 绝对分数底线过滤 =====
    rerank_min_score = getattr(self.config, 'rerank_min_score', None)
    if rerank_min_score is not None:
        filtered_docs = [d for d in cutoff_docs if (d.get("score") or 0) >= rerank_min_score]

        if len(filtered_docs) < lower_bound:
            self.logger.warning(
                f"绝对分数过滤后仅剩 {len(filtered_docs)} 篇 (低于下限 {lower_bound})，"
                f"回退保留前 {lower_bound} 篇"
            )
            cutoff_docs = ranked_docs[:lower_bound]
        else:
            cutoff_docs = filtered_docs

    return cutoff_docs
```

**断崖检测示例：**

```
配置: gap_abs=0.5, gap_ratio=0.25, min_top_k=3, max_top_k=10, min_score=0.5

排序后得分: [6.0, 5.8, 5.7, 3.2, 3.0, 0.1]
位置:        [1]   [2]   [3]   [4]   [5]   [6]

检测过程（从位置 3 开始，找最大断崖）:
  位置 3→4: abs_gap = 5.7 - 3.2 = 2.5 → 候选位置，max_gap=2.5
  位置 4→5: abs_gap = 3.2 - 3.0 = 0.2 → 不满足条件
  位置 5→6: abs_gap = 3.0 - 0.1 = 2.9 → 候选位置，max_gap=2.9（更大！）

最终选择位置 5→6 的断崖，cutoff_pos = 6

绝对分数过滤（min_score=0.5）:
  位置 6 的分数是 0.1 < 0.5，被过滤掉
  最终保留前 5 篇
```

##### 归一化断崖检测

**归一化得分**

```python
def _normalize_scores(self,scores):
    """
    归一化得分
    Returns:
    """
    min_score = min(scores)
    max_score = max(scores)
    normalized_scores = []
    for score in scores:
        # 归一化得分 = （当前分数-最小分数）/ (最大分数-最小分数)
        normalized_score = (score - min_score) / (max_score - min_score) if max_score != min_score else 0
        normalized_scores.append(normalized_score)
    return normalized_scores
```

**断崖检测**

```python
def _cliff_cutoff(self, ranked_docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # 归一化得分
    scores = [doc.get("score") for doc in ranked_docs]
    normalized_scores = self._normalize_scores(scores)

    # 获取断崖位置
    max_bound = min(len(ranked_docs), self.config.rerank_max_top_k)
    max_gap = 0
    cutoff_pos = 0
    for i in range(max_bound - 1):
        current_score = normalized_scores[i]
        next_score = normalized_scores[i + 1]
        gap = current_score - next_score
        # 归一化处理之后定义断崖的绝对阈值设置为0.15（可进行多次压测后优化）
        if gap >= 0.15 and gap > max_gap:
            max_gap = gap
            cutoff_pos = i + 1

    # 设置下边界
    cutoff_pos = max(cutoff_pos,self.config.rerank_min_top_k)
    # 截断
    cutoff_docs = ranked_docs[:cutoff_pos]

    # 返回结果
    return cutoff_docs
```



#### Step5—更新状态并返回

将最终结果写入状态。

- process方法

  ```python
  def process(self, state: QueryGraphState) -> QueryGraphState:
      # 1.获取用户原始查询
      rewritten_query = state.get("rewritten_query") or state.get("original_query")
  
      # 2.合并rrf和mcp两路结果
      # 获取两路搜索结果（ RRF融合结果 和 网络MCP搜索结果）作为reranker的输入
      rerank_inputs = self._collect_rerank_inputs(state)
  
      # 3.使用ReRanker进行精排
      reranked_docs = self._rerank(rewritten_query, rerank_inputs)
  
      # 4.断崖检测算法
      cutoff_docs = self._cliff_cutoff(reranked_docs)
  
      # 5.保存结果,返回state
      state["reranked_docs"] = cutoff_docs
      return state
  ```

  

### 4.3 完整代码实现

```python
from typing import List, Dict, Any
from FlagEmbedding import FlagReranker

from knowledge.processor.query_process.base import BaseNode, T
from knowledge.processor.query_process.state import QueryGraphState
from knowledge.utils.client.ai_clients import AIClients


class ReRankerNode(BaseNode):

    name = "reranker_node"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        # 1.获取用户原始查询
        rewritten_query = state.get("rewritten_query") or state.get("original_query")

        # 2.合并rrf和mcp两路结果
        # 获取两路搜索结果（ RRF融合结果 和 网络MCP搜索结果）作为reranker的输入
        rerank_inputs = self._collect_rerank_inputs(state)

        # 3.使用ReRanker进行精排
        reranked_docs = self._rerank(rewritten_query, rerank_inputs)

        # 4.断崖检测算法
        cutoff_docs = self._cliff_cutoff(reranked_docs)

        # 5.保存结果,返回state
        state["reranked_docs"] = cutoff_docs
        return state


    def _collect_rerank_inputs(self, state:QueryGraphState)->List[Dict[str,Any]]:

        results = []

        # 1.获取两路搜索结果
        rrf_chunks = state.get("rrf_chunks") or []
        web_search_docs = state.get("web_search_docs") or []

        # 2.遍历rrf_chunks，构建统一结构添加到results中
        for chunk in rrf_chunks:
            if not chunk or not isinstance(chunk, dict):
                continue
            chunk_id = chunk.get("chunk_id")
            chunk_content = chunk.get("content","")
            chunk_title = chunk.get("title","")
            # 本地结果没有 url
            results.append({
                "chunk_id":chunk_id,
                "content":chunk_content,
                "title":chunk_title,
                "url":None,
                "source":"local"
            })

        # 3.遍历web_search_docs，构建统一结构添加到results中
        for doc in web_search_docs:
            if not doc or not isinstance(doc, dict):
                continue
            doc_content = doc.get("snippet", "")
            doc_title = doc.get("title", "")
            doc_url = doc.get("url", "")
            # 网络结果没有 chunk_id
            results.append({
                "chunk_id":None,
                "content":doc_content,
                "title":doc_title,
                "url":doc_url,
                "source":"web"
            })

        return results

    def _rerank(self, user_query, rerank_inputs)-> List[Dict[str,Any]]:
        # 1.获取BGE Reranker客户端
        try:
            rerank_client:FlagReranker = AIClients.get_bge_rerank_client()
        except ConnectionError as e:
            self.logger.info("无法连接BGE Reranker服务: %s", e)
            return []

        # 2.构建Q-D
        sentence_pairs = [ (user_query,doc.get("content") ) for doc in rerank_inputs]

        # 3.使用BGE Reranker进行精排
        scores = rerank_client.compute_score(sentence_pairs)

        # 4.将评分结果注入到doc中
        reranked_docs = [ { **doc, "score":scores[i] } for i, doc in enumerate(rerank_inputs)]

        # 5.按评分排序
        reranked_docs = sorted(reranked_docs, key=lambda x: x["score"], reverse=True)

        return reranked_docs

    def _cliff_cutoff(self, ranked_docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        # 归一化得分
        scores = [doc.get("score") for doc in ranked_docs]
        normalized_scores = self._normalize_scores(scores)

        # 获取断崖位置
        max_bound = min(len(ranked_docs), self.config.rerank_max_top_k)
        max_gap = 0
        cutoff_pos = 0
        for i in range(max_bound - 1):
            current_score = normalized_scores[i]
            next_score = normalized_scores[i + 1]
            gap = current_score - next_score
            # 归一化处理之后定义断崖的绝对阈值设置为0.15（可进行多次压测后优化）
            if gap >= 0.15 and gap > max_gap:
                max_gap = gap
                cutoff_pos = i + 1

        # 设置下边界
        cutoff_pos = max(cutoff_pos,self.config.rerank_min_top_k)
        # 截断
        cutoff_docs = ranked_docs[:cutoff_pos]

        # 返回结果
        return cutoff_docs

    def _normalize_scores(self,scores:List[float]):
        """
        归一化得分
        Returns:
        """
        min_score = min(scores)
        max_score = max(scores)
        normalized_scores = []
        for score in scores:
            # 归一化得分 = （当前分数-最小分数）/ (最大分数-最小分数)
            normalized_score = (score - min_score) / (max_score - min_score) if max_score != min_score else 0
            normalized_scores.append(normalized_score)
        return normalized_scores

```

## 5. 测试运行

### 5.1 测试代码

```bash
if __name__ == '__main__':
    import json
    node = ReRankerNode()
    # 构造用于测试的state，包含预设测试数据
    state = {
        "rewritten_query": "怎么测这块主板的短路问题？",
        "rrf_chunks": [
            {
                "chunk_id": "local_1",
                "title": "主板维修手册",
                "content": "主板短路通常表现为通电后风扇转一下就停，可以使用万用表的蜂鸣档测量。"
            },
            {
                "chunk_id": "local_2",
                "title": "闲聊",
                "content": "今天中午去吃猪脚饭吧，这块主板外观很漂亮。"
            },
        ],
        "web_search_docs": [
            {
                "url": "https://example.com/repair",
                "title": "短路查修指南",
                "snippet": "主板通电前先打各主供电电感的对地阻值，阻值偏低就是短路。"
            },
            {
                "url": "https://example.com/news",
                "title": "科技新闻",
                "snippet": "苹果发布新款手机，A系列芯片性能提升20%。"
            },
        ],
    }
    result:QueryGraphState= node.process(state)
    json_result = json.dumps(result, ensure_ascii=False, indent=4)
    print(json_result)
```

### 5.2 预期输出

```

```

### 5.3 处理前后对比

| 对比项       | 处理前                | 处理后              |
| ------------ | --------------------- | ------------------- |
| **文档数量** | 4 篇（rrf 2 + web 2） | 2 篇（断崖截断）    |
| **排序依据** | RRF 位置 / 搜索顺序   | Reranker 相关性得分 |
| **文档格式** | 不统一                | 统一结构            |
| **来源标识** | 无                    | source: local/web   |
| **相关性**   | 混杂相关与不相关      | 仅保留高相关文档    |

**数据结构变化：**

```python
# 处理前
state = {
        "rewritten_query": "怎么测这块主板的短路问题？",
        "rrf_chunks": [
            {
                "chunk_id": "local_1",
                "title": "主板维修手册",
                "content": "主板短路通常表现为通电后风扇转一下就停，可以使用万用表的蜂鸣档测量。"
            },
            {
                "chunk_id": "local_2",
                "title": "闲聊",
                "content": "今天中午去吃猪脚饭吧，这块主板外观很漂亮。"
            },
        ],
        "web_search_docs": [
            {
                "url": "https://example.com/repair",
                "title": "短路查修指南",
                "snippet": "主板通电前先打各主供电电感的对地阻值，阻值偏低就是短路。"
            },
            {
                "url": "https://example.com/news",
                "title": "科技新闻",
                "snippet": "苹果发布新款手机，A系列芯片性能提升20%。"
            },
        ],
    }

# 处理后
state = {
    ...,
    "reranked_docs": [
        {
            "chunk_id": "local_1",
            "content": "主板短路通常表现为通电后风扇转一下就停，可以使用万用表的蜂鸣档测量。",
            "title": "主板维修手册",
            "url": null,
            "source": "local",
            "score": 5.061585903167725
        },
        {
            "chunk_id": null,
            "content": "主板通电前先打各主供电电感的对地阻值，阻值偏低就是短路。",
            "title": "短路查修指南",
            "url": "https://example.com/repair",
            "source": "web",
            "score": 3.96325945854187
        },
        {
            "chunk_id": "local_2",
            "content": "今天中午去吃猪脚饭吧，这块主板外观很漂亮。",
            "title": "闲聊",
            "url": null,
            "source": "local",
            "score": -4.74167013168335
        }
    ]
}
```

## 6. 关键技术总结

### 6.1 节点功能概览

<img src="imgs/97.节点功能概览.jpg" style="zoom:67%;" />

### 6.2 断崖检测四项优化总结

| 优化项                    | 问题                              | 解决方案                                       |
| ------------------------- | --------------------------------- | ---------------------------------------------- |
| **优化1：最大断崖检测**   | 第一个断崖不一定是最优位置        | 遍历整个扫描范围，找到跌幅最大的位置           |
| **优化2：绝对分数底线**   | 全部不相关但分数均匀时无法截断    | 截断后再过滤低分文档，至少保留 lower_bound 篇  |
| **优化3：rel_gap 稳定性** | 小分数/负数时 rel_gap 失控        | 仅在 `abs(current_score) > 1.0` 时启用 rel_gap |
| **优化4：单文档防护**     | 单文档时 compute_score 返回 float | 统一处理为 list                                |

### 6.3 为什么使用 abs(current_score) > 1.0

```python
# 不加 abs() 的问题
elif current_score > 1.0:  # 负数永远不满足！

# 加 abs() 的效果
elif abs(current_score) > 1.0:  # 正负数区间都能正确检测
```

**这在数学上等价于：**

```python
elif current_score > 1.0 or current_score < -1.0:
```

### 6.4 配置参数说明

```python
# knowledge/processor/query_process/config.py

class QueryConfig:
    # Rerank 相关配置
    rerank_max_top_k: int = 10     # 最多保留文档数
    rerank_min_top_k: int = 3      # 最少保留文档数
    rerank_gap_abs: float = 0.5    # 断崖检测绝对阈值
    rerank_gap_ratio: float = 0.25 # 断崖检测相对阈值
    rerank_min_score: float = None # 绝对分数底线（可选）
```

| 参数               | 默认值 | 说明                                 |
| ------------------ | ------ | ------------------------------------ |
| `rerank_max_top_k` | 10     | 最多保留的文档数量                   |
| `rerank_min_top_k` | 3      | 最少保留的文档数量                   |
| `rerank_gap_abs`   | 0.5    | 断崖检测绝对差值阈值                 |
| `rerank_gap_ratio` | 0.25   | 断崖检测相对比例阈值                 |
| `rerank_min_score` | None   | 绝对分数底线，低于此值的文档会被过滤 |
