# 文档切分节点（DocumentSplitNode）

## 1. RAG文档切割的必要性

> 在构建面向具体业务场景的知识库问答大脑时，文档切片（Chunking）往往决定了整体架构的智商下限。初期的误区在于，认为只需把完整的 PDF 或 Markdown 暴力灌入向量数据库即可。但在工业级应用中，精细的文本切分是不可或缺的基石。

五个核心维度，深度解析切片策略在工程中的绝对必要性：

### 1.1 检索精度维度

>  目的：对抗“语义稀释”效应

* **物理限制**：Embedding 模型（如 BGE-M3）通常会将输入文本映射为一个固定维度的稠密向量（如 768 维或 1024 维）。
* **语义稀释灾难**：如果直接把包含复杂技术细节的万字长文映射为单一向量，文章中具体的方法论、代码片段或特定规则的特征，会被庞杂的宏观语义完全淹没（即所谓的“大海捞针”困境）。
* **切片收益**：通过切分，我们将大文本打碎成聚焦的“语义原子”。当用户提问非常具体的细节时，拥有单一、高浓度语义的 Chunk 能够在向量空间中被极高概率地精准命中。

### 1.2 经济与性能维度

> 目的：突破 Token与算力成本控制

* **上下文瓶颈**：尽管当前的主流大模型支持 128K 甚至更长的上下文，但将海量原文档全部塞入 Prompt，会导致首字生成时间（TTFT）呈指数级上升，产生严重的交互延迟。
* **财务黑洞**：商业大模型的 API 严格按 Token 计费。工业级系统每天面对海量并发，每次都携带冗长且无关的背景上下文，是不可接受的资源浪费。
* **切片收益**：切片后，RAG 系统只需挑选召回得分最高的 Top-K（如 3-5 个最相关的分片）喂给大模型。这不仅将系统响应压缩至毫秒级，更将大模型推理的 Token 成本降低了几个数量级。

### 1.3 生成质量维度

> 目的：提升信噪比与物理抑制“幻觉”

* **迷失在中间 (Lost in the Middle)**：当 LLM 处理超长上下文时，对文本开头和结尾的注意力较高，但极易遗忘或混淆中间地带的关键信息。
* **信息干扰**：如果在询问“如何取消订单”时，检索系统带回了包含“创建订单”、“退货退款”的整章内容，冗余信息极易诱导模型张冠李戴，产生事实性幻觉。
* **切片收益**：精准的结构化切片物理隔绝了不相关的干扰信息。投喂给 LLM 的上下文变成了高纯度“干货”，极大提升了最终答案的逻辑严密性和准确率。

### 1.4 数据治理与溯源维度

> 目的：元数据挂载的前提

* **信息孤岛陷阱**：单纯的按字数（Token）暴力切分会导致上下文割裂，这也是通常为什么我们需要引入基于 Markdown 标题树（Heading Tree）的智能切分。
* **切片收益**：切片不仅是“切”，更是“装”。切分过程让我们能够为每一个 Chunk 打上极其详细的元数据标签（如 `file_title`, `parent_title`, `current_title`）。这不仅使得知识图谱的构建成为可能，也让系统能够在生成答案时附带极其精准的文件溯源引用，满足高信赖度场景的审计要求。

### 1.5 混合架构维度

> 目的：多路召回（Hybrid Search）的要求

* **单纯向量检索的盲区**：向量检索擅长处理“模糊语义泛化”，但在遭遇专有名词、商品编号、等特定代码片段的精确匹配时，效果极差。
* **切片收益**：切片后，每一个标准化的 Chunk 可以兵分两路：一路被向量化存入 Milvus 提供语义召回，另一路被提取关键词甚至实体存入知识图谱或 ElasticSearch 提供精确召回。没有细粒度的切分基座，混合检索（Dense + Sparse）加重排序（Reranking）的工业级标准漏斗便无从谈起。

| 全方位图解分析                                               |
| ------------------------------------------------------------ |
| <img src="imgs/工业级RAG做切分的原因.jpg" style="zoom: 33%;" /> |

##  2. 节点说明

> 详细介绍知识库导入流程中的文档切分节点（DocumentSplitNode），该节点负责将 Markdown 文档按标题结构切分为语义完整的文本块（Chunks），支持超长章节的二次切分和短内容的智能合并。融合了原生层级追踪与 LangChain 递归切分算法。

### 2.1 节点位置

<img src="imgs/1节点在流程中的位置.jpg" style="zoom:50%;" />

### 2.2 节点作用

- 按 Markdown 标题结构将文档切分为语义完整的文本块
- 为每个 chunk 追踪其父级标题（parent_title），便于同宗同源合并 
- 控制每个文本块的长度在合理范围内（不超过 max_length）
- 避免产生过短的碎片化文本块（小于 min_length 时合并）
- 保留标题与正文的结构关系，便于后续检索和展示

### 2.3 处理步骤





<img src="imgs/2文档切割整体流程.png" style="zoom:50%;" />

### 2.4 数据流转

<img src="imgs/3数据流转图.jpg" style="zoom:50%;" />

### 2.5 核心技术点

1. **文档切分原理**：理解 RAG 系统中文档分块的重要性和策略
2. **Markdown 解析**：学会使用正则表达式解析 Markdown 标题结构
3. **代码围栏检测**：避免将代码块中的 `#` 误识别为标题
4. **层级追踪机制**：掌握 parent_title 的向上追溯算法
5. **LangChain 递归切分**：理解 RecursiveCharacterTextSplitter 的优雅降级策略
6. **智能合并**：学会合并过短的相邻片段以提高检索质量

### 2.6 涉及工程文件

```
knowledge/processor/import_process/nodes/
└── document_split_node.py    # 文档切分节点
```

### 2.7 切分策略示意图

<img src="imgs/4切分策略示意.jpg" style="zoom:50%;" />



## 3. 核心技术概念

### 3.1 文档切分策略

**RAG（检索增强生成）** 系统的核心流程：

**切分的重要性：**

| 切分粒度 | 优点               | 缺点                     |
| -------- | ------------------ | ------------------------ |
| **太大** | 上下文完整         | 检索不精确，噪声多       |
| **太小** | 检索精确           | 上下文碎片化，语义不完整 |
| **适中** | 平衡精确度和完整性 | 需要智能切分策略         |

**本节点的切分策略：**

- 按 Markdown 标题自然切分（保持语义完整）
- 层级追踪机制（为每个 chunk 发放 parent_title 身份证）
- 超长章节二次切分（引入 LangChain 递归切分）
- 过短片段合并（基于 parent_title 同宗同源合并）

### 3.2 Markdown 标题语法

**标题层级：**

```markdown
# 一级标题 (H1)
## 二级标题 (H2)
### 三级标题 (H3)
#### 四级标题 (H4)
##### 五级标题 (H5)
###### 六级标题 (H6)
```

**正则表达式匹配（带捕获组）：**

```python
import re

# 匹配 1-6 级标题，并捕获层级和标题内容
heading_re = re.compile(r"^\s*(#{1,6})\s+(.+)")

# 示例
line = "## 1.1 概述"
match = heading_re.match(line)
if match:
    level = len(match.group(1))   # 2 (井号数量即层级)
    title_text = match.group(2)   # "1.1 概述"
```

**正则解析：**

```
^\s*(#{1,6})\s+(.+)
│ │  │       │   │
│ │  │       │   └── (.+) : 捕获组2 - 标题文本
│ │  │       └── \s+ : 至少一个空白字符
│ │  └── (#{1,6}) : 捕获组1 - 1到6个 # 符号
│ └── \s* : 零个或多个前导空白
└── ^ : 行首
```

### 3.3 代码围栏检测

**问题：** 代码块内的 `#` 不应被识别为标题

```markdown
## 真正的标题

下面是一段 Python 代码：

​```python
# 这是注释，不是标题
def foo():
    pass
​```
```

**解决方案：** 使用状态机追踪代码围栏

```python
in_fence = False  # 是否在代码块内

for line in lines:
    # 检测代码围栏边界（``` 或 ~~~）
    if line.strip().startswith("```") or line.strip().startswith("~~~"):
        in_fence = not in_fence  # 切换状态

    # 只有不在代码块内时才识别标题
    match = heading_re.match(line) if not in_fence else None
```

**状态转换图：**

```
           ┌────────────────┐
           │   in_fence     │
           │   = False      │
           └───────┬────────┘
                   │
        遇到 ``` ──┼── 遇到 ```
                   │
           ┌───────▼────────┐
           │   in_fence     │
           │   = True       │
           └────────────────┘
```

### 3.4 层级追踪机制（优化）

**问题：** 如何为每个切分后的 chunk 找到它的"父标题"？

**解决方案：** 使用 hierarchy 数组记录每一级标题的最新足迹

```python
# 核心魔法：记录 1-6 级标题的最新足迹（索引0不用）
hierarchy = [""] * 7  # ["", "", "", "", "", "", ""]

# 当遇到新标题时
level = len(match.group(1))  # 获取当前标题级别
current_title = line.strip()
hierarchy[level] = current_title  # 登记当前层级

# 重点：出现新的上级标题，其下属的子标题足迹全清空
for i in range(level + 1, 7):
    hierarchy[i] = ""

# 向上寻找最近的"长辈"作为 parent_title
parent_title = ""
for lvl in range(current_level - 1, 0, -1):
    if hierarchy[lvl]:  # 检查该位置是否有真长辈
        parent_title = hierarchy[lvl]
        break
```

**示例演示：**

```
文档内容：
# 产品概述           → hierarchy: ["", "# 产品概述", "", "", "", "", ""]
                      → parent_title: "# 产品概述" (自己当家长)

## 功能介绍          → hierarchy: ["", "# 产品概述", "## 功能介绍", "", "", "", ""]
                      → parent_title: "# 产品概述"

### 基础功能         → hierarchy: ["", "# 产品概述", "## 功能介绍", "### 基础功能", "", "", ""]
                      → parent_title: "## 功能介绍"

## 技术规格          → hierarchy: ["", "# 产品概述", "## 技术规格", "", "", "", ""]
                      → parent_title: "# 产品概述"
                      （注意：### 基础功能 被清空了！）
```

### 3.5 LangChain 递归切分器（优化）

**引入原因：** 手动按段落/句子切分代码复杂，RecursiveCharacterTextSplitter 提供优雅降级策略。

```python
from langchain_text_splitters import RecursiveCharacterTextSplitter

splitter = RecursiveCharacterTextSplitter(
    chunk_size=available,
    chunk_overlap=0,
    # 优雅降级策略：优先按双换行切，再按单换行，最后按标点和空格
    separators=["\n\n", "\n", "。", "！", "？", "；", ".", "!", "?", ";", " "]
)

pieces = splitter.split_text(body)
```

**降级切分顺序：**

```
1. "\n\n" - 双换行（段落边界）
2. "\n"   - 单换行
3. "。！？；" - 中文句子结束标点
4. ".!?;" - 英文句子结束标点
5. " "    - 空格（最后手段）
```

## 4. 文档切分业务流程

### 4.1 节点业务流程分析

#### 4.1.1 节点输入与输出

**输入：**

- `md_content`：Markdown 文档内容
- `file_title`：文件标题（用于标记来源）

**输出：**

- `chunks`：切分后的文本块列表，每个 chunk 包含：
  - `title`：章节标题
  - `content`：完整内容（标题 + 正文）
  - `file_title`：来源文件标题
  - `parent_title`：父标题（层级追踪产生，用于合并判断）
  - `part`（可选）：片段编号（二次切分时产生）

**配置参数：**

- `max_content_length`：单个 chunk 的最大字符数（默认 500）
- `min_content_length`：触发合并的最小字符数（默认 100）

**边界条件：**

| 场景              | 处理方式                                                     |
| ----------------- | ------------------------------------------------------------ |
| `md_content` 为空 | 抛出 `DocumentSplitError`                                    |
| 全文无标题        | 整体作为一个 chunk，标题设为 "无标题"，parent_title 为 file_title |
| 章节超长          | 使用 LangChain RecursiveCharacterTextSplitter 二次切分       |
| 章节过短          | 与下一个同 parent_title 的章节合并                           |
| 代码块内有 `#`    | 不识别为标题（代码围栏检测）                                 |



#### 4.1.2 节点实现流程

![image-20260601194342658](imgs/image-20260601194342658.png)

### 4.2 节点实现步骤

在`knowledge/processor/import_process/nodes`创建`document_spliter_node.py`python文件，创建节点类`DocumentSpliterNode`，并声明节点名称，重写process方法：

```python
from knowledge.processor.import_process.base import BaseNode, T
from knowledge.processor.import_process.state import ImportGraphState

class DocumentSpliterNode(BaseNode):
    
    name = "document_spliter_node"
    
    def process(self, state: ImportGraphState) -> ImportGraphState:
        pass
```

#### Step1—验证state参数

> 此节点对md文档内容进行切分和合并处理，需要验证md_content及file_title

- process方法

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # 1.验证state参数，并获取md文档内容、文件标题
      md_content, file_title= self._validate_state(state)
  ```

- 定义`_validate_state`方法，对state的md_content及file_title进行校验并返回

  ```python
  def _validate_state(self, state: ImportGraphState) -> Tuple[str, str]:
      # 1.获取md文档内容，如果存在，则进行统一换行符处理
      md_content = state.get("md_content")
      if md_content:
          md_content = md_content.replace("\r\n", "\n").replace("\r", "\n")
      else:
          raise ValidationError("md文档内容不存在", self.name)
  
      # 2.获取文件标题
      file_title = state.get("file_title")
  
      # 3.返回文档内容、标题
      return md_content, file_title
  ```



#### Step2—对文档内容进行切分

> 对md文档内容`md_content`按照标题进行切分，切分成多个块

- process方法：

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # 1.验证state参数，并获取md文档内容、文件标题
      md_content, file_title= self._validate_state(state)
  
      # 2. 根据标题将md文档内容切割成多个section
      sections = self._split_by_headings(md_content, file_title)
  ```

- 定义`_split_by_headings`方法，实现对文档内容的按标题切分逻辑

  - 返回字典结构列表，每个字典就是切割的一个section，结构如下：

  ```
  {
  	"file_title":"",
      "parent_title":""
      "title":"",
      "body":"正文内容"
  }
  ```

  ```python
  def _split_by_headings(self, md_content: str, file_title: str) -> List[Dict]:
      # 1.定义所需业务变量 及封装section的闭包函数
      sections: List[dict] = []
      in_fence = False            # 标记是否在代码围栏中
      body_lines = []             # 用于收集按一个标题切分的section的内容行
      current_title_level = 0     # 当前标题的层级 1~6
      current_title = ""          # 遍历的当前标题
      hierarchy = [""] * 7        # 用于保存标题层级，索引0~6：索引1~6存储1~6级标题
  
      # 定义闭包函数，用于将标题行前面的内容封装为section,将section添加到列表中
      def _get_section() -> Dict:
          body_content = "\n".join(body_lines)
          if body_content or current_title:
              # 获取标题
              title = current_title if current_title else file_title
              # 获取父标题
              parent_title = ""
              for i in range(current_title_level - 1, 0, -1):
                  if hierarchy[i]:
                      parent_title = hierarchy[i]
                      break
              if not parent_title:
                  parent_title = current_title if current_title else file_title
  
              # 如果body中包含表格，则对表格进行处理
              if "<table>" in body_content:
                  self.logger.info('检测到表格并进行处理...')
                  body_content = MarkdownTableLinearizer.process(body_content)
  
              # 封装 section
              sections.append({
                  "file_title": file_title,
                  "parent_title": parent_title,
                  "title": title,
                  "body": body_content
              })
  
      # 2.定义正则表达式寻找md文档标题（包含两个捕获组：标题级别，标题内容）
      title_pattern = re.compile(r"^\s*(#{1,6})\s+(.+)")
  
      # 3.按行切分文档内容
      content_lines = md_content.split("\n")
  
      # 4.遍历md文档内容行，收集以标题切分的块（section）
      for content_line in content_lines:
          # 4.1 判断是否存在代码块围栏
          if content_line.strip().startswith("```") or content_line.strip().startswith("~~~"):
              in_fence = not in_fence
  
          #  4.2 匹配标题行：标题行以 # 开头，要跳过代码块围栏中的注释
          match = title_pattern.match(content_line) if not in_fence else None
  
          # 4.3 如果匹配到标题行，则将标题行前面的内容封装为section,将section添加到列表中
          if match:
              # 表示当前行是标题行，将标题行前面的内容封装为section,将section添加到列表中
              _get_section()
  
              # 获取当前标题是几级标题,将标题保存到hierarchy中（使用标题的级别作为索引）
              current_title_level = len(match.group(1))
              current_title = content_line  # 标题携带前面的#号
              hierarchy[current_title_level] = current_title
  
              # 清空hierarchy中当前标题之后的标题
              for i in range(current_title_level + 1, len(hierarchy)):
                  hierarchy[i] = ""
  
              # 清空 body_lines
              body_lines = []
          else:
              body_lines.append(content_line)
  
      # 5.将最后一个section添加到列表中
      _get_section()
  
      # 6.返回文档列表和是否有标题的bool值
      return sections
  ```

#### Step3—对切分块进行拆分和合并

- process方法：

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # 1.验证state参数，并获取md文档内容、文件标题
      md_content, file_title= self._validate_state(state)
  
      # 2. 根据标题将md文档内容切割成多个section
      sections = self._split_by_headings(md_content, file_title)
  
      # 3. 对sections进行处理(切分&合并)
      final_sections = self._split_and_merge_sections(sections)
  ```

- 定义`_split_and_merge_sections`方法，对第二步按标题切分出来的sections进行拆分和合并处理：

  - 对长度超出设置的每个块的最大长度的section进行二次切分处理
  - 对同一个标题下多个长度小于设置的每个块的最小长度的section进行合并处理

  ````python
  def _split_and_merge_sections(self, sections: List[dict]) -> List[dict]:
      # 1.切分sections
      current_sections = self._split_long_sections(sections)
  
      # 2.合并sections
      final_sections = self._merge_short_sections(current_sections)
  
      # 3.返回切分合并后的sections
      return final_sections
  ````

##### Step3.1—二次切分处理

- 定义`_split_long_sections`方法，对长度超出设置的每个块的最大长度的section进行二次切分处理

  - 使用langchain提供的RecursiveCharacterTextSplitter递归字符文本切分器进行切分，需要安装langchain_text_splitters 

    `pip install langchain_text_splitters `

    官网文档参考 https://docs.langchain.com/oss/python/integrations/splitters

  ```python
  def _split_long_sections(self, sections: List[dict]) -> List[dict]:
      self.log_step("Step3-1", "对文档进行切分")
      max_content_length = self.config.max_content_length
      # 1.定义current_sections列表，存放切分后的section
      current_sections = []
      # 2.遍历sections列表，对内容长度超过max_content_length的section进行切分
      for section in sections:
          # 2.1 获取section对象的属性
          file_title = section.get("file_title")
          parent_title = section.get("parent_title")
          title = section.get("title")
          body = section.get("body")
          # 2.2 获取section的内容总长度（内容=title+body）
          total_len = len(title + "\n\n" + body)
          # 2.3 如果section的长度超过max_content_length，则进行切分
          if total_len > max_content_length:
              # a.定义langchain提供的RecursiveCharacterTextSplitter递归字符文本切分器
              # langchain的切分器进行切分（TextSpliter/TokenSpliter/LengthSpliter/RecursiveCharacterTextSplitter）
              text_splitter = RecursiveCharacterTextSplitter(
                  chunk_size=max_content_length - len(title + "\n\n"),
                  chunk_overlap=0,
                  separators=["\n\n", "\n", "。", "！", "？", ".", "!", "?", " ", ""],
                  keep_separator=False  # 切分后的内容是否保留分隔符
              )
              # b.使用切分器对body进行切分
              texts = text_splitter.split_text(body)
              # c.如果未执行切分，直接将section添加到current_sections中
              if len(texts) <= 1:
                  current_sections.append(section)
              # d.如果执行了切分，将切分后的每个文本封都封装成一个section
              else:
                  for index, text in enumerate(texts):
                      current_sections.append({
                          "file_title": file_title,
                          "parent_title": parent_title,
                          "title": title,
                          "body": text,
                          "part": f"{index + 1}"  # 分段编号
                      })
          # 2.4 如果未执行切分，将section添加到current_sections中
          else:
              current_sections.append(section)
      # 3.返回切分后的current_sections列表
      return current_sections
  
  ```

##### Step3.2—合并处理

- 定义`_merge_short_sections`方法，对同一个标题下多个长度小于设置的每个块的最小长度的section进行合并处理

  ```python
  def _merge_short_sections(self, sections: List[dict]) -> List[dict]:
      """
      贪心累加算法：判断连续的两个section是否为同源（副标题相同），如果同源且上一个section的body长度还不到最小值，则让上面一个section吃掉下一个section
      Args:
          current_sections:
          min_content_length:
  
      Returns:
      """
      min_content_length = self.config.min_content_length
  
      # 1.判断上一步处理完的sections是否为空，若为空则返回空列表
      if not sections:
          return []
  
      # 2.使用贪心累加算法对同源的section进行合并
      # 2.1 定义final_sections列表，存放合并后的section
      final_sections = []
      # 2.2 定义current_section变量，存放第一个section
      current_section = sections[0]
  
      # 2.3 从第二个开始依次遍历sections，采用贪心累加算法进行section合并
      for i in range(1, len(sections)):
          next_section = sections[i]
          # 判断当前section和下一个section是否为同源
          # 如果同源且当前section的body长度小于最小长度，则将下一个section的body添加到当前section的body中
          if current_section["parent_title"] == next_section["parent_title"] and len(
                  current_section["body"]) < min_content_length:
              # 合并 section的body
              current_section["body"] = f"{current_section.get("body", "")}\n\n{next_section.get("body", "")}"
              # 标题回退为父标题
              current_section["title"] = current_section.get("parent_title", current_section.get("title", ""))
              # 更新 part 编号
              if "part" in next_section:
                  current_section["part"] = next_section["part"]
          # 如果不是同源，或者当前section的body长度不小于最小长度
          else:
              # 则将当前current_section添加到final_sections中
              final_sections.append(current_section)
              # 且current_section更新为下一个section
              current_section = next_section
      # 2.4 添加最后一个section
      final_sections.append(current_section)
  
      # 3.为相同的父标题的多个section进行part编号
      part_counter = {}
      result = []
      for section in final_sections:
          if "part" in section:
              parent_title = section.get("parent_title")
              part_counter[parent_title] = part_counter.get(parent_title, 0) + 1
              section["part"] = f"{part_counter[parent_title]}"
          result.append(section)
  
      # 4.返回处理后的section列表
      return result
  ```

#### Step4—组装chunks

- process方法：

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # 1.验证state参数，并获取md文档内容、文件标题
      md_content, file_title= self._validate_state(state)
  
      # 2. 根据标题将md文档内容切割成多个section
      sections = self._split_by_headings(md_content, file_title)
  
      # 3. 对sections进行处理(切分&合并)
      final_sections = self._split_and_merge_sections(sections)
  
      # 4.组装chunks
      chunks = self._assmbel_chunks(final_sections)
  
      # 5.将切分、合并并组装好的chunks更新到state
      state['chunks'] = chunks
  
      # 6.日志统计（可选）
      self._log_summary(md_content, chunks)
  
      # 7.备份（可选）
      self._backup_chunks(state, chunks)
  
      # 8.返回处理后的state
      return state
  ```

  

- 定义`_assmbel_chunks`将最终的section列表组长成预定义chunks结构

  ```python
  def _assmbel_chunks(self, final_sections: List[dict]) -> List[dict]:
      chunks = []
      for section in final_sections:
          # 1.遍历section列表，获取section的四个属性
          file_title = section.get("file_title")
          parent_title = section.get("parent_title")
          title = section.get("title")
          body = section.get("body")
          # 2.拼接 content：content=title+"\n\n"+body
          content = f"{title}\n\n{body}"
          # 3.组装 chunk
          chunk = {
              "file_title": file_title,
              "parent_title": parent_title,
              "title": title,
              "content": content
          }
          # 4.判断是否有part，如果有part，则添加到chunk中
          if "part" in section:
              chunk["part"] = section.get("part")
          # 5.将组装的chunk添加到chuncks中
          chunks.append(chunk)
      return chunks
  ```

#### Step5—更新state并返回

- process方法:

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # 1.验证state参数，并获取md文档内容、文件标题
      md_content, file_title= self._validate_state(state)
  
      # 2. 根据标题将md文档内容切割成多个section
      sections = self._split_by_headings(md_content, file_title)
  
      # 3. 对sections进行处理(切分&合并)
      final_sections = self._split_and_merge_sections(sections)
  
      # 4.组装chunks
      chunks = self._assmbel_chunks(final_sections)
  
      # 5.将切分、合并并组装好的chunks更新到state
      state['chunks'] = chunks
      return state
  ```



#### Step6-日志与备份【可选】

- process方法：在更新state之后返回state之前，增加日志统计和备份的调用，如下：

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # 1.验证state参数，并获取md文档内容、文件标题
      md_content, file_title= self._validate_state(state)
  
      # 2. 根据标题将md文档内容切割成多个section
      sections = self._split_by_headings(md_content, file_title)
  
      # 3. 对sections进行处理(切分&合并)
      final_sections = self._split_and_merge_sections(sections)
  
      # 4.组装chunks
      chunks = self._assmbel_chunks(final_sections)
  
      # 5.将切分、合并并组装好的chunks更新到state
      state['chunks'] = chunks
  
      # 6.日志统计（可选）
      self._log_summary(md_content, chunks)
  
      # 7.备份（可选）
      self._backup_chunks(state, chunks)
  
      return state
  ```

- 定义`_log_summary`方法进行日志统计

  **功能描述：**
  输出切分统计信息，便于调试和监控。

  **输出内容：**

  - 原文档行数
  - 最终切分章节数
  - 最大切片长度
  - 前 5 个章节标题预览

  代码如下：

  ```python
  def _log_summary(self, raw_content, sections):
      lines_count = raw_content.count("\n") + 1
      self.logger.info(f"原文档行数: {lines_count}")
      self.logger.info(f"最终切分章节数: {len(sections)}")
      self.logger.info(f"最大切片长度: {self.config.max_content_length}")
  
      if sections:
          self.logger.info("章节预览:")
          for i, sec in enumerate(sections[:5]):
              title = sec.get("title", "")[:50]
              self.logger.info(f"  {i + 1}. {title}...")
          if len(sections) > 5:
              self.logger.info(f"  ... 还有 {len(sections) - 5} 个章节")
  ```

- 定义`_backup_chunks`方法，进行chunks的备份，代码如下：

  ```python
  def _backup_chunks(self, state, sections):
      self.log_step("step_7", "备份切片")
      # 优先使用 file_dir，兼容 local_dir
      local_dir = state.get("file_dir", state.get("local_dir", ""))
      if not local_dir:
          self.logger.debug("未设置 file_dir/local_dir，跳过备份")
          return
  
      try:
          os.makedirs(local_dir, exist_ok=True)
          output_path = os.path.join(local_dir, "chunks.json")
          with open(output_path, "w", encoding="utf-8") as f:
              json.dump(sections, f, ensure_ascii=False, indent=4)
          self.logger.info(f"已备份到: {output_path}")
      except Exception as e:
          self.logger.warning(f"备份失败: {e}")
  ```

  

## 5. 完整代码实现

```python
import json
import re
import os
from typing import Tuple, List, Dict
from langchain_text_splitters import RecursiveCharacterTextSplitter

from knowledge.processor.import_process.base import BaseNode, setup_logging
from knowledge.processor.import_process.config import get_config
from knowledge.processor.import_process.exceptions import ValidationError
from knowledge.processor.import_process.state import ImportGraphState
from knowledge.utils.markdown_utils import MarkdownTableLinearizer
class DocumentSpliterNode(BaseNode):

    name = "document_spliter_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        # 1.验证state参数，并获取md文档内容、文件标题
        md_content, file_title= self._validate_state(state)

        # 2. 根据标题将md文档内容切割成多个section
        sections = self._split_by_headings(md_content, file_title)

        # 3. 对sections进行处理(切分&合并)
        final_sections = self._split_and_merge_sections(sections)

        # 4.组装chunks
        chunks = self._assmbel_chunks(final_sections)

        # 5.将切分、合并并组装好的chunks更新到state
        state['chunks'] = chunks

        # 6.日志统计（可选）
        self._log_summary(md_content, chunks)

        # 7.备份（可选）
        self._backup_chunks(state, chunks)

        # 8.返回处理后的state
        return state

    def _validate_state(self, state: ImportGraphState) -> Tuple[str, str]:
        # 1.获取md文档内容，如果存在，则进行统一换行符处理
        md_content = state.get("md_content")
        if md_content:
            md_content = md_content.replace("\r\n", "\n").replace("\r", "\n")
        else:
            raise ValidationError("md文档内容不存在", self.name)

        # 2.获取文件标题
        file_title = state.get("file_title")

        # 3.返回文档内容、标题
        return md_content, file_title

    def _split_by_headings(self, md_content: str, file_title: str) -> List[Dict]:
        """
        根据md文档标题进行文档切分
        Args:
            md_content:  md文档内容
            file_title: md文件标题
        Returns:
            List[Dict]:
            {
                "file_title":"",
                "parent_title":""
                "title":"",
                "body":"正文内容",
            }
        """
        # 1.定义所需业务变量 及封装section的闭包函数
        sections: List[dict] = []
        in_fence = False            # 标记是否在代码围栏中
        body_lines = []             # 用于收集按一个标题切分的section的内容行
        current_title_level = 0     # 当前标题的层级 1~6
        current_title = ""          # 遍历的当前标题
        hierarchy = [""] * 7        # 用于保存标题层级，索引0~6：索引1~6存储1~6级标题

        # 定义闭包函数，用于将标题行前面的内容封装为section,将section添加到列表中
        def _get_section() -> Dict:
            body_content = "\n".join(body_lines)
            if body_content or current_title:
                # 获取标题
                title = current_title if current_title else file_title
                # 获取父标题
                parent_title = ""
                for i in range(current_title_level - 1, 0, -1):
                    if hierarchy[i]:
                        parent_title = hierarchy[i]
                        break
                if not parent_title:
                    parent_title = current_title if current_title else file_title

                # 如果body中包含表格，则对表格进行处理
                if "<table>" in body_content:
                    self.logger.info('检测到表格并进行处理...')
                    body_content = MarkdownTableLinearizer.process(body_content)

                # 封装 section
                sections.append({
                    "file_title": file_title,
                    "parent_title": parent_title,
                    "title": title,
                    "body": body_content
                })

        # 2.定义正则表达式寻找md文档标题（包含两个捕获组：标题级别，标题内容）
        title_pattern = re.compile(r"^\s*(#{1,6})\s+(.+)")

        # 3.按行切分文档内容
        content_lines = md_content.split("\n")

        # 4.遍历md文档内容行，收集以标题切分的块（section）
        for content_line in content_lines:
            # 4.1 判断是否存在代码块围栏
            if content_line.strip().startswith("```") or content_line.strip().startswith("~~~"):
                in_fence = not in_fence

            #  4.2 匹配标题行：标题行以 # 开头，要跳过代码块围栏中的注释
            match = title_pattern.match(content_line) if not in_fence else None

            # 4.3 如果匹配到标题行，则将标题行前面的内容封装为section,将section添加到列表中
            if match:
                # 表示当前行是标题行，将标题行前面的内容封装为section,将section添加到列表中
                _get_section()

                # 获取当前标题是几级标题,将标题保存到hierarchy中（使用标题的级别作为索引）
                current_title_level = len(match.group(1))
                current_title = content_line  # 标题携带前面的#号
                hierarchy[current_title_level] = current_title

                # 清空hierarchy中当前标题之后的标题
                for i in range(current_title_level + 1, len(hierarchy)):
                    hierarchy[i] = ""

                # 清空 body_lines
                body_lines = []
            else:
                body_lines.append(content_line)

        # 5.将最后一个section添加到列表中
        _get_section()

        # 6.返回文档列表和是否有标题的bool值
        return sections

    def _split_and_merge_sections(self, sections: List[dict]) -> List[dict]:
        """
        对文档进行切分和合并
        Args:
            sections: 文档列表
            max_content_length: 文档切片最大长度 (每个section中的 title+body 的长度不超过 max_content_length)
            min_content_length: 文档切片最小长度

        Returns:
            List[dict]:
                {
                    "file_title":"",
                    "parent_title":""
                    "title":"",
                    "body":"正文内容",
                }
        """
        # 1.切分sections
        current_sections = self._split_long_sections(sections)

        # 2.合并sections
        final_sections = self._merge_short_sections(current_sections)

        # 3.返回切分合并后的sections
        return final_sections

    def _split_long_sections(self, sections: List[dict]) -> List[dict]:
        self.log_step("Step3-1", "对文档进行切分")
        max_content_length = self.config.max_content_length
        # 1.定义current_sections列表，存放切分后的section
        current_sections = []
        # 2.遍历sections列表，对内容长度超过max_content_length的section进行切分
        for section in sections:
            # 2.1 获取section对象的属性
            file_title = section.get("file_title")
            parent_title = section.get("parent_title")
            title = section.get("title")
            body = section.get("body")
            # 2.2 获取section的内容总长度（内容=title+body）
            total_len = len(title + "\n\n" + body)
            # 2.3 如果section的长度超过max_content_length，则进行切分
            if total_len > max_content_length:
                # a.定义langchain提供的RecursiveCharacterTextSplitter递归字符文本切分器
                # langchain的切分器进行切分（TextSpliter/TokenSpliter/LengthSpliter/RecursiveCharacterTextSplitter）
                text_splitter = RecursiveCharacterTextSplitter(
                    chunk_size=max_content_length - len(title + "\n\n"),
                    chunk_overlap=0,
                    separators=["\n\n", "\n", "。", "！", "？", ".", "!", "?", " ", ""],
                    keep_separator=False  # 切分后的内容是否保留分隔符
                )
                # b.使用切分器对body进行切分
                texts = text_splitter.split_text(body)
                # c.如果未执行切分，直接将section添加到current_sections中
                if len(texts) <= 1:
                    current_sections.append(section)
                # d.如果执行了切分，将切分后的每个文本封都封装成一个section
                else:
                    for index, text in enumerate(texts):
                        current_sections.append({
                            "file_title": file_title,
                            "parent_title": parent_title,
                            "title": title,
                            "body": text,
                            "part": f"{index + 1}"  # 分段编号
                        })
            # 2.4 如果未执行切分，将section添加到current_sections中
            else:
                current_sections.append(section)
        # 3.返回切分后的current_sections列表
        return current_sections

    def _merge_short_sections(self, sections: List[dict]) -> List[dict]:
        """
        贪心累加算法：判断连续的两个section是否为同源（副标题相同），如果同源且上一个section的body长度还不到最小值，则让上面一个section吃掉下一个section
        Args:
            current_sections:
            min_content_length:

        Returns:
        """
        min_content_length = self.config.min_content_length

        # 1.判断上一步处理完的sections是否为空，若为空则返回空列表
        if not sections:
            return []

        # 2.使用贪心累加算法对同源的section进行合并
        # 2.1 定义final_sections列表，存放合并后的section
        final_sections = []
        # 2.2 定义current_section变量，存放第一个section
        current_section = sections[0]

        # 2.3 从第二个开始依次遍历sections，采用贪心累加算法进行section合并
        for i in range(1, len(sections)):
            next_section = sections[i]
            # 判断当前section和下一个section是否为同源
            # 如果同源且当前section的body长度小于最小长度，则将下一个section的body添加到当前section的body中
            if current_section["parent_title"] == next_section["parent_title"] and len(
                    current_section["body"]) < min_content_length:
                # 合并 section的body
                current_section["body"] = f"{current_section.get("body", "")}\n\n{next_section.get("body", "")}"
                # 标题回退为父标题
                current_section["title"] = current_section.get("parent_title", current_section.get("title", ""))
                # 更新 part 编号
                if "part" in next_section:
                    current_section["part"] = next_section["part"]
            # 如果不是同源，或者当前section的body长度不小于最小长度
            else:
                # 则将当前current_section添加到final_sections中
                final_sections.append(current_section)
                # 且current_section更新为下一个section
                current_section = next_section
        # 2.4 添加最后一个section
        final_sections.append(current_section)

        # 3.为相同的父标题的多个section进行part编号
        part_counter = {}
        result = []
        for section in final_sections:
            if "part" in section:
                parent_title = section.get("parent_title")
                part_counter[parent_title] = part_counter.get(parent_title, 0) + 1
                section["part"] = f"{part_counter[parent_title]}"
            result.append(section)

        # 4.返回处理后的section列表
        return result

    def _assmbel_chunks(self, final_sections: List[dict]) -> List[dict]:
        """
        组装chunk
        Args:
            final_sections:

        Returns:
            List[dict]:
                {
                    "file_title":"",
                    "parent_title":""
                    "title":"",
                    "content":"",
                }
        """
        self.log_step("Step4", "组装chunk")
        chunks = []
        for section in final_sections:
            # 1.遍历section列表，获取section的四个属性
            file_title = section.get("file_title")
            parent_title = section.get("parent_title")
            title = section.get("title")
            body = section.get("body")
            # 2.拼接 content：content=title+"\n\n"+body
            content = f"{title}\n\n{body}"
            # 3.组装 chunk
            chunk = {
                "file_title": file_title,
                "parent_title": parent_title,
                "title": title,
                "content": content
            }
            # 4.判断是否有part，如果有part，则添加到chunk中
            if "part" in section:
                chunk["part"] = section.get("part")
            # 5.将组装的chunk添加到chuncks中
            chunks.append(chunk)
        return chunks

    def _log_summary(self, raw_content, sections):
        self.log_step("step_6", "输出统计")

        lines_count = raw_content.count("\n") + 1
        self.logger.info(f"原文档行数: {lines_count}")
        self.logger.info(f"最终切分章节数: {len(sections)}")
        self.logger.info(f"最大切片长度: {self.config.max_content_length}")

        if sections:
            self.logger.info("章节预览:")
            for i, sec in enumerate(sections[:5]):
                title = sec.get("title", "")[:50]
                self.logger.info(f"  {i + 1}. {title}...")
            if len(sections) > 5:
                self.logger.info(f"  ... 还有 {len(sections) - 5} 个章节")

    def _backup_chunks(self, state, sections):
        self.log_step("step_7", "备份切片")
        # 优先使用 file_dir，兼容 local_dir
        local_dir = state.get("file_dir", state.get("local_dir", ""))
        if not local_dir:
            self.logger.debug("未设置 file_dir/local_dir，跳过备份")
            return

        try:
            os.makedirs(local_dir, exist_ok=True)
            output_path = os.path.join(local_dir, "chunks.json")
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(sections, f, ensure_ascii=False, indent=2)
            self.logger.info(f"已备份到: {output_path}")
        except Exception as e:
            self.logger.warning(f"备份失败: {e}")

```

## 6. 测试运行

- 测试代码：

  ```python
  if __name__ == "__main__":
      setup_logging()
      document_spliter_node = DocumentSpliterNode()
      file_path = r"F:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir\万用表RS-12的使用\auto\万用表RS-12的使用.md"
      with open(file_path, "r", encoding="utf-8") as f:
          md_content = f.read()
  
      state = document_spliter_node.process({
          "md_content": md_content,
          "file_title": "万用表RS-12的使用",
          "file_dir": r"F:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir"
      })
  
      print(state)
  ```

  

## 7. 关键设计总结

### 7.1 层级追踪的核心价值

| 场景           | 无层级追踪     | 有层级追踪             |
| -------------- | -------------- | ---------------------- |
| 短章节合并     | 可能跨章节混合 | 仅合并同宗同源内容     |
| 二次切分后溯源 | 无法追溯原标题 | 通过 parent_title 定位 |
| 语义边界       | 边界模糊       | 边界清晰               |

### 7.2 LangChain 递归切分的优势

| 特性       | 手动实现              | LangChain           |
| ---------- | --------------------- | ------------------- |
| 代码复杂度 | 高（段落+句子双循环） | 低（一行调用）      |
| 降级策略   | 需手动编写            | 内置多级 separators |
| 边界处理   | 易出 Bug              | 稳定可靠            |
| 可维护性   | 差                    | 好                  |

### 7.3 输出字段说明

| 字段           | 类型 | 说明                           |
| -------------- | ---- | ------------------------------ |
| `title`        | str  | 章节标题（可能带 `-N` 后缀）   |
| `content`      | str  | 完整内容（title + body）       |
| `file_title`   | str  | 来源文件标题                   |
| `parent_title` | str  | 父级标题（用于合并判断和溯源） |
| `part`         | int  | 片段编号（仅二次切分产生）     |

## 8. 主图构建

```python
import json
import logging

from langgraph.graph import  StateGraph

from knowledge.processor.import_process.base import setup_logging
from knowledge.processor.import_process.nodes.document_spliter_node import DocumentSpliterNode
from knowledge.processor.import_process.nodes.entry_node import EntryNode
from knowledge.processor.import_process.nodes.md_img_node import MdImgNode
from knowledge.processor.import_process.nodes.pdf_to_md_node import PdfToMdNode
from knowledge.processor.import_process.state import ImportGraphState, create_default_state

def import_router(state:ImportGraphState):
    if state.get("is_pdf_read_enabled"):
        return "pdf_to_md_node"
    elif state.get("is_md_read_enabled"):
        return "md_img_node"
    return "__end__"

def create_import_graph()-> StateGraph:
    # 1. 定义状态图
    graph = StateGraph(ImportGraphState)
    # 2. 添加节点
    graph.add_node("entry_node", EntryNode())
    graph.add_node("pdf_to_md_node", PdfToMdNode())
    graph.add_node("md_img_node", MdImgNode())
    graph.add_node("document_spliter_node", DocumentSpliterNode())
    # 3. 添加边
    graph.add_edge("__start__", "entry_node")
    graph.add_conditional_edges("entry_node", import_router, {
        "pdf_to_md_node": "pdf_to_md_node",
        "md_img_node": "md_img_node",
        "__end__": "__end__"
    })
    graph.add_edge("pdf_to_md_node", "md_img_node")
    graph.add_edge("md_img_node", "document_spliter_node")
    graph.add_edge("document_spliter_node", "__end__")
    # 4.编译状态图
    return graph.compile()


if __name__ == "__main__":
    # 开启日志
    setup_logging(logging.DEBUG)

    # 创建状态图
    graph = create_import_graph()

    # 创建状态
    state = create_default_state()
    state['import_file_path'] = r"F:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir\万用表RS-12的使用.pdf"
    state['file_dir'] = r"F:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir"

    # 执行状态图，打印最终结果
    res = graph.invoke(state)
    json_str = json.dumps(res, ensure_ascii=False, indent=4)
    print(json_str)

    # for res in graph.stream (state, stream_mode=['values']):
    #     print(res)

    # 打印图结构
    print("=======================[图结构-start]=======================")
    graph.get_graph().print_ascii()
    print("=======================[图结构-end]=======================")
```

图结构：

```
=======================[图结构-start]=======================
                                +-----------+                      
                                | __start__ |                      
                                +-----------+                      
                                      *                            
                                      *                            
                                      *                            
                               +------------+                      
                               | entry_node |.                     
                          .....+------------+ ....                 
                      ....           .            .....            
                 .....               .                 ....        
              ...                   .                      ....    
+----------------+                 ..                          ... 
| pdf_to_md_node |               ..                              . 
+----------------+             ..                                . 
               **            ..                                  . 
                 **        ..                                    . 
                   **    ..                                      . 
               +-------------+                                   . 
               | md_img_node |                                   . 
               +-------------+                                   . 
                       *                                         . 
                       *                                         . 
                       *                                         . 
          +-----------------------+                            ... 
          | document_spliter_node |                        ....    
          +-----------------------+                    ....        
                              **                  .....            
                                ***           ....                 
                                   **      ...                     
                                 +---------+                       
                                 | __end__ |                       
                                 +---------+                       
=======================[图结构-end]=======================
```

