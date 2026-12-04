# 图片处理节点（MdImgNode）

> 图片处理与 MinIO 上传节点：
>
> 知识库导入流程中的图片处理节点（MdImgNode），该节点负责处理 Markdown 文档中的本地图片，包括生成图片摘要、上传至 MinIO 对象存储、替换链接等功能

## 1. 节点说明

### 1.1 节点位置

<img src="imgs/23知识库导入图片处理与minio上传（节点在流程中的位置）.jpg" style="zoom:50%;" />

### 1.2 节点作用

对PdfToMdNode节点处理生成的md文档中的图片进行处理：

- 调用VLM生成图片摘要（描述）
- 将MD文档中的图片上传图片至服务器，获取图片在服务器中的访问路径URL
- 替换：
  - 原始：`![](本地路径)`
  - 目标：`![摘要](URL)`

### 1.3 处理步骤

- 读取PdfToMdNode节点处理生成的md文档内容
- 扫描并提取图片信息
- 生成图片摘要
- 将图片上传到服务器并获取链接
- 将图片摘要及链接写入到md文档
- 输出md文件

<img src="imgs/26知识库导入图片与minio上传节点整体流程图.jpg" style="zoom: 100%;" />

### 1.4 数据流转

<img src="imgs/27知识库导入图片与minio上传节点数据流转状态图.jpg" style="zoom:50%;" />

### 1.5 核心技术点

1. **MinIO 对象存储**：理解对象存储的概念及 MinIO Python SDK 的使用

2. **多模态模型调用**：学会使用 VLM（Vision-Language Model）生成图片描述

3. **图片上下文提取**：基于 Markdown 语义结构提取图片的上下文信息

   <img src="imgs/28知识库导入图片处理与minio上传图片上下文提取流程图.jpg" style="zoom:50%;" />

4. **正则表达式**：掌握 Markdown 图片语法的匹配与替换

5. **速率限制**：理解并实现 API 调用的 Rate Limiting 机制

### 1.6 涉及工程文件

```
knowledge/
├── processor/import_process/nodes/
│   └── md_img_node.py           # 图片处理节点（本章重点）

```

## 2. 核心技术概念

### 2.1 MinIO 对象存储

**MinIO** 是一个高性能的分布式对象存储系统，兼容 Amazon S3 API。

**核心概念：**

| 概念        | 说明                 | 类比       |
| ----------- | -------------------- | ---------- |
| Bucket      | 存储桶，顶级容器     | 文件夹     |
| Object      | 对象，存储的基本单元 | 文件       |
| Object Name | 对象名称，包含路径   | 文件路径   |
| Endpoint    | MinIO 服务地址       | 服务器地址 |

**Python SDK 基本用法：**

```python
from minio import Minio

# 初始化客户端
client = Minio(
    "localhost:9000",           # MinIO 服务地址
    access_key="minioadmin",    # 访问密钥
    secret_key="minioadmin",    # 秘密密钥
    secure=False                # 是否使用 HTTPS
)

# 检查/创建 Bucket
if not client.bucket_exists("my-bucket"):
    client.make_bucket("my-bucket")

# 上传文件
client.fput_object(
    "my-bucket",                # Bucket 名称
    "images/photo.jpg",         # Object 名称（含路径）
    "/local/path/photo.jpg",    # 本地文件路径
    content_type="image/jpeg"   # MIME 类型
)

# 构建访问 URL
url = f"http://localhost:9000/my-bucket/images/photo.jpg"
```

### 2.2 Vision-Language Model (VLM)

**VLM（视觉-语言模型）** 是能够同时处理图像和文本的多模态大模型。

**工作原理：**

<img src="imgs/24知识库导入图片与minio上传（vlm流程）.jpg" style="zoom:50%;" />

**API 调用示例（OpenAI 兼容格式）：**

```python
from openai import OpenAI
import base64

# 初始化客户端
client = OpenAI(
    api_key="your-api-key",
    base_url="https://api.example.com/v1"
)

# 图片转 Base64
with open("image.jpg", "rb") as f:
    base64_image = base64.b64encode(f.read()).decode("utf-8")

# 调用 VLM
response = client.chat.completions.create(
    model="qwen-vl-plus",  # 视觉模型
    messages=[
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": "请描述这张图片的内容"
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{base64_image}"
                    }
                }
            ]
        }
    ],
    max_tokens=100
)

summary = response.choices[0].message.content
```

### 2.3 Markdown 图片语法

**标准图片语法：**

```markdown
![alt文本](图片路径)

# 示例
![万用表正面图](images/image_0.png)
![](./images/photo.jpg)
```

**正则表达式匹配：**

```python
import re

md_content = "这是一段文字 ![图片描述](images/photo.jpg) 后面的文字"

# 匹配所有图片
pattern = r"!\[(.*?)\]\((.*?)\)"
matches = re.findall(pattern, md_content)
# [('图片描述', 'images/photo.jpg')]

# 匹配特定图片文件名
image_filename = "photo.jpg"
specific_pattern = r"!\[.*?\]\(.*?" + re.escape(image_filename) + r".*?\)"
# 注意：使用 re.escape() 转义文件名中的特殊字符
```

### 2.4 客户端封装说明

```
knowledge/
└── utils/
      └── client
            └──ai_clients.py
            └──client_base.py
            └──storage_clients.py
```

#### 2.4.1 client_base.py

> 客户端管理器基类

```python
import os
import logging
import threading
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class BaseClientManager:
    """
    客户端管理器基类，提供：
        - _require_env()：环境变量校验
        - _get_or_create()：双重检查锁模板方法

    子类只需要关注「怎么创建客户端」，不用重复写锁逻辑。
    """

    @staticmethod
    def _require_env(key: str) -> str:
        """读取必需的环境变量，缺失时立即抛异常。"""
        value = os.getenv(key)
        if not value:
            raise EnvironmentError(f"缺少必需的环境变量: {key}")
        return value

    @classmethod
    def _get_or_create(cls, attr_name: str, lock: threading.Lock, factory):
        """
        双重检查锁的通用模板。
        Args:
            attr_name: 类属性名（如 "_minio_client"）
            lock: 对应的线程锁
            factory: 无参工厂函数，返回客户端实例

        Returns:
            缓存的或新创建的客户端实例
        """
        # 第一次检查（无锁，快速路径）
        instance = getattr(cls, attr_name, None)
        if instance is not None:
            return instance

        with lock:
            # 第二次检查（持锁，防并发重复创建）
            instance = getattr(cls, attr_name, None)
            if instance is not None:
                return instance

            instance = factory()
            setattr(cls, attr_name, instance)
            return instance
```



#### 2.4.2 ai_clients.py

> 封装AI大模型客户端

```python
import threading
from typing import Optional
from dotenv import load_dotenv

from langchain_openai import ChatOpenAI
from openai import OpenAI
from pymilvus.model.hybrid import BGEM3EmbeddingFunction
from FlagEmbedding import FlagReranker
from knowledge.utils.client.client_base import BaseClientManager, logger

load_dotenv()


class AIClients(BaseClientManager):
    """AI 模型类客户端"""

    _openai_client: Optional[OpenAI] = None
    _openai_lock = threading.Lock()

    _openai_llm_response_text_client: Optional[ChatOpenAI] = None
    _openai_llm_response_text_lock = threading.Lock()

    _openai_llm_response_json_client: Optional[ChatOpenAI] = None
    _openai_llm_response_json_lock = threading.Lock()

    _bge_m3_client: Optional[BGEM3EmbeddingFunction] = None
    _bge_m3_lock = threading.Lock()

    _bge_rerank_client: Optional[FlagReranker] = None
    _bge_rerank_lock = threading.Lock()

    # ── VLM ──
    @classmethod
    def get_vlm_client(cls) -> OpenAI:
        return cls._get_or_create("_openai_client", cls._openai_lock, cls._create_vlm_client)

    @classmethod
    def _create_vlm_client(cls) -> OpenAI:
        try:
            api_key = cls._require_env("OPENAI_API_KEY")
            base_url = cls._require_env("OPENAI_API_BASE")

            client = OpenAI(api_key=api_key, base_url=base_url)
            logger.info(f"OpenAI 客户端初始化成功 (base_url={base_url})")

            return client

        except EnvironmentError:
            raise
        except Exception as e:
            logger.error(f"OpenAI 客户端创建失败: {e}")
            raise ConnectionError(f"OpenAI 连接失败: {e}") from e

    # ── LLM ──
    @classmethod
    def get_llm_client(cls, response_format: bool = True) -> ChatOpenAI:
        if response_format:
            return cls._get_or_create("_openai_llm_json_client", cls._openai_llm_response_json_lock,
                                      lambda: cls._create_llm_client(response_format))
        else:
            return cls._get_or_create("_openai_llm_text_client", cls._openai_llm_response_text_lock,
                                      lambda: cls._create_llm_client(response_format))

    # ── LLM ──
    @classmethod
    def _create_llm_client(cls, response_format) -> ChatOpenAI:
        try:
            api_key = cls._require_env("OPENAI_API_KEY")
            base_url = cls._require_env("OPENAI_API_BASE")
            model_name = cls._require_env('LLM_DEFAULT_MODEL')

            model_kwargs = {}
            if response_format:
                model_kwargs['response_format'] = {"type": "json_object"}

            llm_client = ChatOpenAI(
                model_name=model_name,
                temperature=0,
                openai_api_key=api_key,
                openai_api_base=base_url,
                model_kwargs=model_kwargs
            )
            logger.info(f"OpenAI LLM 客户端初始化成功")
            return llm_client

        except EnvironmentError:
            raise
        except Exception as e:
            raise ConnectionError(f"OpenAI 连接失败: {e}") from e

    # ── BGE-M3嵌入模型客户端 ──
    @classmethod
    def get_bge_m3_client(cls):
        return cls._get_or_create("_bge_m3_client", cls._bge_m3_lock, cls._create_bge_m3_client)

    @classmethod
    def _create_bge_m3_client(cls):
        """
        创建bge_m3 客户端
        Returns:
        """

        try:
            # 1. 获取环境变量
            model_name = cls._require_env('BGE_M3_PATH')
            device = cls._require_env('BGE_DEVICE')
            fp16_str = cls._require_env('BGE_FP16')

            fp16 = fp16_str.lower() in ("true", "1")
            # 2. 创建
            bge_m3_ef = BGEM3EmbeddingFunction(
                model_name=model_name,
                device=device,
                use_fp16=fp16
            )
            return bge_m3_ef
        except EnvironmentError as e:
            raise

        except Exception as e:
            raise ConnectionError(f"BGE_M3嵌入模型客户端创建失败: {e}") from e

    # ── BGE-重排序模型客户端 ──
    @classmethod
    def get_bge_rerank_client(cls):
        return cls._get_or_create("_bge_rerank_client",
                                  cls._bge_rerank_lock,
                                  cls._create_bge_rerank_client)

    @classmethod
    def _create_bge_rerank_client(cls):
        """
        创建bge_m3 重排序模型客户端
        Returns:
        """

        try:
            # 1. 获取环境变量
            model_name_or_path = cls._require_env('BGE_RERANKER_LARGE')
            device = cls._require_env('BGE_DEVICE')
            fp16_str = cls._require_env('BGE_FP16')
            fp16 = fp16_str.lower() in ("true", "1")

            # 2. 创建
            reranker = FlagReranker(
                model_name_or_path=model_name_or_path,
                device=device,
                use_fp16=fp16
            )

            return reranker
        except EnvironmentError as e:
            raise

        except Exception as e:
            raise ConnectionError(f"BGE-M3重排序模型客户端创建失败: {e}") from e


if __name__ == '__main__':
    print(AIClients.get_vlm_client())
```



#### 2.4.3 storage_clients.py

> 封装存储客户端

```python
import threading
from typing import Optional
import logging

logger = logging.getLogger(__name__)

from minio import Minio
from pymilvus import MilvusClient
from pymongo import MongoClient
from pymongo.database import Database
from dotenv import load_dotenv
from knowledge.utils.client.client_base import BaseClientManager

load_dotenv()


class StorageClients(BaseClientManager):
    """存储类客户端：MinIO、Milvus"""

    _minio_client: Optional[Minio] = None
    _minio_lock = threading.Lock()

    _milvus_client: Optional[MilvusClient] = None
    _milvus_lock = threading.Lock()

    _mongo_db: Optional[Database] = None
    _mongo_lock = threading.Lock()

    # ── MinIO ──

    @classmethod
    def get_minio_client(cls) -> Minio:
        return cls._get_or_create("_minio_client", cls._minio_lock, cls._create_minio_client)

    @classmethod
    def _create_minio_client(cls) -> Minio:
        try:
            endpoint = cls._require_env("MINIO_ENDPOINT")
            access_key = cls._require_env("MINIO_ACCESS_KEY")
            secret_key = cls._require_env("MINIO_SECRET_KEY")
            bucket_name = cls._require_env("MINIO_BUCKET_NAME")

            client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=False)

            if not client.bucket_exists(bucket_name):
                client.make_bucket(bucket_name)
                logger.info(f"MinIO bucket '{bucket_name}' 已自动创建")
            else:
                logger.info(f"MinIO bucket '{bucket_name}' 已存在")

            logger.info(f"MinIO 客户端初始化成功 (endpoint={endpoint})")
            return client

        except EnvironmentError:
            raise
        except Exception as e:
            logger.error(f"MinIO 客户端创建失败: {e}")
            raise ConnectionError(f"MinIO 连接失败: {e}") from e

    # ── Milvus ──
    @classmethod
    def get_milvus_client(cls) -> MilvusClient:
        return cls._get_or_create("_milvus_client", cls._milvus_lock, cls._create_milvus_client)

    @classmethod
    def _create_milvus_client(cls) -> MilvusClient:
        try:

            milvus_uri = cls._require_env('MILVUS_URL')

            milvus_client = MilvusClient(uri=milvus_uri)

            return milvus_client

        except EnvironmentError:
            raise
        except Exception as e:
            logger.error(f"Milvus 客户端创建失败: {e}")
            raise ConnectionError(f"Milvus 连接失败: {e}") from e

    # ── MongoDB ──

    @classmethod
    def get_mongo_db(cls) -> Database:
        return cls._get_or_create("_mongo_db", cls._mongo_lock, cls._create_mongo_db)

    @classmethod
    def _create_mongo_db(cls) -> Database:
        try:
            mongo_url = cls._require_env("MONGO_URL")
            db_name = cls._require_env("MONGO_DB_NAME")

            # 1. 实例化客户端
            client = MongoClient(mongo_url)

            # 2. 根据客户端获取数据库对象
            db = client[db_name]

            logger.info(f"MongoDB 客户端初始化成功 (db={db_name})")

            # 3. 返回数据库对象
            return db
        except EnvironmentError:
            raise
        except Exception as e:
            logger.error(f"MongoDB 客户端创建失败: {e}")
            raise ConnectionError(f"MongoDB 连接失败: {e}") from e


if __name__ == '__main__':
    print(StorageClients.get_milvus_client())
```



### 2.5 Rate Limiting（速率限制）

**概念：** 限制一段时间内的 API 请求次数，避免触发服务端限流。

**滑动窗口算法：**

<img src="imgs/25知识库导入图片与minio上传滑动 窗口算法.jpg" style="zoom:50%;" />

**Python 实现（使用 deque）：**

```python
from collections import deque
import time

def enforce_rate_limit(
    request_timestamps: deque,  # 存储请求时间戳
    max_requests: int,          # 最大请求数
    window_seconds: int = 60    # 时间窗口（秒）
):
    current_time = time.time()

    # 移除窗口外的旧时间戳
    while request_timestamps and 
          current_time - request_timestamps[0] >= window_seconds:
        request_timestamps.popleft()

    # 如果达到上限，等待
    if len(request_timestamps) >= max_requests:
        sleep_time = window_seconds - (current_time - request_timestamps[0])
        if sleep_time > 0:
            time.sleep(sleep_time)

    # 记录本次请求
    request_timestamps.append(time.time())
```

**为什么使用 deque？**

| 数据结构 | 左侧移除 | 右侧添加 | 适用场景      |
| -------- | -------- | -------- | ------------- |
| `list`   | O(n)     | O(1)     | 随机访问      |
| `deque`  | O(1)     | O(1)     | 队列/滑动窗口 |

### 2.6 Base64 编码

**概念：** 将二进制数据编码为 ASCII 字符串，常用于在文本协议中传输二进制数据。

```python
import base64

# 编码
with open("image.png", "rb") as f:
    binary_data = f.read()
    base64_string = base64.b64encode(binary_data).decode("utf-8")

# 解码
binary_data = base64.b64decode(base64_string)
```

**在 VLM 中的应用：**

```
原始图片 (二进制)
    │
    ▼ base64.b64encode()
Base64 字符串: "iVBORw0KGgoAAAANSUhEUgAA..."
    │
    ▼ 拼接为 Data URL
"data:image/jpeg;base64,iVBORw0KGgoAAAANSUhEUgAA..."
    │
    ▼ 作为 API 请求的一部分发送
VLM 模型处理
```



## 3. 图片处理业务流程

### 3.1 节点业务流程分析

- 读取并解析 Markdown 文档中的图片引用
- 利用 VLM 为每张图片生成语义化的中文摘要
- 将本地图片上传至 MinIO 对象存储
- 替换 Markdown 中的本地路径为远程 URL
- 生成处理后的新 Markdown 文件

#### 3.3.1 节点输入与输出

**输入：**

- `md_path`：Markdown 文件路径
- `images` 目录：与 Markdown 文件同级的图片目录

**输出：**

- `md_content`：处理后的 Markdown 内容
- `md_path`：新生成的 Markdown 文件路径

**依赖：**

- MinIO 对象存储服务
- VLM 多模态大模型 API
- OpenAI Python SDK

**边界条件：**

| 场景                 | 处理方式                    |
| -------------------- | --------------------------- |
| `md_path` 为空       | 抛出 `ImageProcessingError` |
| `images` 目录不存在  | 跳过图片处理，直接返回      |
| 图片未在 MD 中被引用 | 跳过该图片                  |
| VLM 调用失败         | 使用默认描述 "图片描述"     |
| MinIO 上传失败       | 记录警告，跳过该图片        |
| 达到 API 速率限制    | 自动等待后重试              |

#### 3.3.2 节点实现流程

![image-20260531233542336](imgs/image-20260531233542336.png)



### 3.2 节点实现步骤

在`knowledge/processor/import_process/nodes`创建`md_img_node.py`python文件，创建节点类`MdImgNode`，并声明节点名称，重写process方法：

```python
from knowledge.processor.import_process.base import BaseNode
from knowledge.processor.import_process.state import ImportGraphState


class MdImgNode(BaseNode):

    name = "md_img_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        pass
```



#### Step1—获取md文档的图片目录及文档内容

> 根据上一个节点处理后的state对象中的 md_path 文档路径：
>
> - 获取md文档的Path对象
> - 读取文档内容
> - 获取md文档的图片目录Path对象
>
> 将以上三个信息以三元组形式返回

- process方法：

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # Step 1: 获取 Markdown 内容和相关路径
      md_content, md_path_obj, images_dir_obj = self._get_md_content_and_path(state)
      
      # 将Markdown 内容更新到 state 的md_content 字段中
      state["md_content"] = md_content
      
      # 如果没有 images 目录，说明无需处理图片，此节点结束，直接返回state
      if not images_dir_obj.exists():
          self.logger.info("未找到 images 目录，跳过图片处理流程。")
          return state
  ```

- 定义`_get_md_content_and_path`方法，从state中获取md文档路径，读取文档内容，返回：

  - md文档内容字符串
  - md文档路径的Path对象
  - md文档图片目录的Path对象

  ```python
  def _get_md_content_and_path(self, state: ImportGraphState) -> Tuple[str, Path, Path]:
      # 1.从state中获取md文档路径
      md_file_path_str = state.get("md_path", "")
      if not md_file_path_str:
          raise StateFieldError(
              node_name=self.name, 
              field_name="md_path", 
              message="未找到md_path字段"
          )
      # 2.读取md文件内容
      md_path_obj = Path(md_file_path_str)
      try:
          with open(md_path_obj, "r", encoding="utf-8") as f:
              md_content = f.read()
      except IOError as e:
          raise ImageProcessingError(
              f"无法读取文件 {md_path_obj}: {e}",
              node_name=self.name
          )
      # 3.获取md文档的图片目录  （图片目录位于 md 文件同级目录下images）
      images_dir_obj = md_path_obj.parent / "images"
      # 4.返回md文件内容、md文件路径Path对象、图片目录Path对象
      return md_content, md_path_obj, images_dir_obj
  ```
  
  - with ... as f: - 使用上下文管理器（with 语句）来安全地处理文件
    自动管理文件的打开和关闭
    即使在读取过程中发生异常，文件也会被正确关闭

#### Step2—扫描、过滤图片并提取上下文

> 扫描并处理图片，返回所有图片的信息：
>
> - image_name 图片名称
> - image_path 图片路径
> - img_context 图片上下文 （图片上下文为包含图片上标题、图片上文、图片下文的三元组数组）

- process方法：

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # Step 1: 获取 Markdown 内容和相关路径
      md_content, md_path_obj, images_dir_obj = self._get_md_content_and_path(state)
      # 将Markdown 内容更新到 state 的md_content 字段中
      state["md_content"] = md_content
      # 如果没有 images 目录，说明无需处理图片，此节点结束，直接返回state
      if not images_dir_obj.exists():
          self.logger.info("未找到 images 目录，跳过图片处理流程。")
          return state
  
      # Step 2: 扫描并过滤md文档中的图片
      img_info_list = self._scan_and_filter_images(images_dir_obj, md_content)
      # 如果没有扫描到有效图片，则结束处理，直接返回state
      if not img_info_list:
          self.logger.info("未找到图片，跳过图片处理流程。")
          return state
  ```

##### Step2.1—扫描并过滤图片

- 定义`_scan_and_filter_images`方法，过滤图片目录中的图片信息，同时提取图片的上下文，将图片名称、图片路径、图片上下文打包成一个元组，将多个图片元组存储在列表中并返回。

  ```python
  def _scan_and_filter_images(self, img_dir:Path, md_content:str)->List[Tuple[str,str,Tuple[str,str,str]]]:
      """
      扫描并处理图片
      返回所有图片的信息（image_name,image_path,上下文）
      获取上下文策略（上文）：
          1. 获取与当前图片最近的一标题，定位位置
          2. 从图片位置的上一行开始往上找，一直找到标题位置
          3. 再按照段落+最大字符数混合策略选择上下文内容
      Args:
          img_dir:      存放md文档的图片的目录
          md_content:     文档内容
      Returns:
          图片信息列表（列表中存储的是包含图片信息的元组）
      """
      # 遍历图片目录中的图片，获取每个图片的名称、路径、上下文
      img_info_list= []   # 图片信息列表
      # 获取图片目录下的所有文件名
      for img_name in os.listdir(img_dir):
          # 获取文件扩展名
          ext = os.path.splitext(img_name)[1]
          # 判断文件扩展名是否为图片，如果不是图片继续遍历下一个文件
          if ext not in self.config.image_extensions:
              continue
          # 如果是图片，则获取图片路径
          img_path = str (img_dir / img_name)
          # 提取图片上下文
          img_context_list = self._extract_img_context(md_content,img_name)
          # 封装图片信息（图片名称、图片路径、上下文）,如果一个图片有多个上下文，则返回第一个
          img_info_list.append((img_name,img_path,img_context_list[0]))
      # 返回图片信息列表
      return img_info_list
  ```

##### Step2.2—提取图片的上下文

- 定义`_extract_img_context`方法用于从md文档内容中提取图片上下文，将每个图片的图片名称、图片上文和图片下文封装成三元组进行返回，因在md文档中可能存在多处引用同一个图片，因此一个图片可能对应多个上下文。

- **获取上下文策略（上文）：**

  - 获取与当前图片最近的一标题，定位位置

  - 从图片位置的上一行开始往上找，一直找到标题位置

  - 再按照段落+最大字符数混合策略选择上下文内容

- **返回的数据结构**：

  - img_context = [(head_title_line_content,img_pre_context,img_post_context),(...)]

    - `head_title_line_content` 图片所在位置上方最近的一个标题
    - `img_pre_context` 图片上文
    - `img_post_context` 图片下文

- **MD文档中查找图片的正则表达式**：

  定义查找图片位置的正则表达式（图片在md文档中的语法结构： `![图片描述](路径/img_name"提示")`）

  ```python
  img_pattern = re.compile(r"!\[.*?\]\(.*?" + re.escape(img_name) + r".*?\)")
  ```

  ```
  正则表达式详解：匹配Markdown图片语法 ![描述](路径/图片名)
  结构分解：
    !\[.*?\]      - 匹配 ![...] 部分，.*? 非贪婪匹配图片描述文本
    \(            - 匹配左圆括号 (
    .*?           - 非贪婪匹配路径前缀（如 images/ 或 ../images/）
    {img_name}    - 动态插入转义后的图片文件名（精确定位目标图片）
    .*?           - 非贪婪匹配路径后缀及可选的提示文本（如 "说明"）
    \)            - 匹配右圆括号 )（必须存在）
  
  示例匹配：
    ![电路图](images/test.jpg)                    → 匹配成功
    ![示意图](path/demo.jpg"RS-12接线图")         → 匹配成功
    ![图1](../images/test.png"说明文字")          → 匹配成功
  
  优势：
    ✅ 兼容有/无提示文本的两种格式
    ✅ 右括号必须存在，确保匹配完整性
    ✅ 通过 re.escape() 安全处理文件名中的特殊字符
  ```

  ```python
  def _extract_img_context(self, md_content:str, img_name:str,max_chars=200)->List[Tuple[str,str,str]]:
      img_context_list = []
      # 1.定义查找图片位置的正则表达式
      img_pattern = re.compile(r"!\[.*?\]\(.*?" + re.escape(img_name) + r".*?\)")
  
      # 2.先按行切分文档，遍历文档的每一行，匹配图片语法，如果匹配成功，则获取图片所在行号
      md_lines = md_content.split('\n')
      for line_index, line in enumerate(md_lines):
          # 如果行没有匹配成功，则继续下一行
          if not img_pattern.search(line):
              continue
          # 获取图片图片所在行号
          img_line_index = line_index
  
          # 3.定义md文档标题行正则表达式
          title_pattern = re.compile(r'^#{1,6}\s+')
  
          # 4.获取图片所在位置的上方标题行索引
          head_title_line_content = "" # 图片所在行上方标题行内容
          head_title_line_index = -1   # 图片所在位置上方第一个标题行索引
          # 匹配成功获取匹配行的索引之后，从此行向上查找最近的md文档标题行
          for index in range(img_line_index - 1, -1, -1):
              if title_pattern.search(md_lines[index]):
                  head_title_line_content = md_lines[index]
                  head_title_line_index = index
                  break
          # 5.截取图片行上方和标题行之间的内容
          pre_content = '\n'.join(md_lines[head_title_line_index + 1:img_line_index])
          img_pre_context = self._extract_context_with_limit(pre_content, max_chars, direction="up")
  
          # 6.获取图片所在位置的下方标题行索引
          next_title_line_index = len(md_lines)
          for index in range(img_line_index + 1, len(md_lines)):
              if title_pattern.search(md_lines[index]):
                  next_title_line_index = index
                  break
          # 7.截取图片行下方和标题行之间的内容
          post_content = '\n'.join(md_lines[img_line_index + 1:next_title_line_index])
          img_post_context = self._extract_context_with_limit(post_content,max_chars,direction="down")
  
          # 8.将图片的上标题、上文和下文构成一个三元组，并添加到img_context列表中
          img_context_list.append((head_title_line_content,img_pre_context,img_post_context))
  
      # 9.容错：如果没有找到图片的上下文，则返回一个空三元组
      if not img_context_list:
          img_context_list.append(("", "", ""))
  
      # 10.返回图片信息列表
      return img_context_list
  ```

  

##### Step2.3—按字符限制提取上下文

> 段落+最大字符数策略提取上下文

- 定义`_extract_context_with_limit`从pre_content和post_content中提起上下文

  ```python
  def _extract_context_with_limit(self, extract_content:str, max_chars:int, direction:str):
      """
      从上下文内容中，截取指定长度的文本
      Args:
          post_content:   上下文内容
          max_chars:  截取长度
          direction:  上下文方向，up表示向上截取，down表示向下截取
  
      Returns:
          返回截取后的文本
      """
      # 1. 将提取的内容按行切分
      lines = extract_content.split('\n')
      final_paragraph = []
      current_paragraph = []
  
      # 2.将连续非空的行合为一个段落
      for line in lines:
          # 去除字符串两端的空白字符
          stripped_line = line.strip()
          # 如果当前行为空行，则将当前段落添加到最终结果中，并创建一个新的段落
          if not stripped_line:
              if current_paragraph:
                  final_paragraph.append('\n'.join(current_paragraph))
                  current_paragraph = []
          else:
              # 如果当前行是图片行，则将当前段落添加到最终结果中，并创建一个新的段落
              if re.match(r"^!\[.*?\]\(.*?\)$", stripped_line):
                  if current_paragraph:
                      final_paragraph.append('\n'.join(current_paragraph))
                      current_paragraph = []
                  continue
              current_paragraph.append(line)
  
      # 3.如果处理最后一行不是空行，也将current_paragraph内容拼接成一个段落，并添加到最终结果中
      if current_paragraph:
          final_paragraph.append('\n'.join(current_paragraph))
  
      # 4.截取max_chars长度的上下文
      # 如果direction为up，则将段落倒序
      if direction == "up":
          final_paragraph.reverse()
  
      # 5.遍历段落
      total_chars = 0
      selected_paragraphs = []
      for para in final_paragraph:
          para_chars = len(para)
          # 判断已选择的段落字符数是否超过max_chars，如果超过则停止添加段落
          if total_chars + para_chars > max_chars and selected_paragraphs:
              break
          selected_paragraphs.append( para)
          total_chars += para_chars
  
      # 如果direction为up，则将最终选择的段落倒序
      if direction == "up":
          selected_paragraphs.reverse()
  
      #  将最终选择的段落拼接成字符串并返回
      return '\n\n'.join(selected_paragraphs)
  ```

  

#### Step3—调用VLM获取图片摘要

> VLM 视觉语言模型

- process方法：

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # Step 1: 获取 Markdown 内容和相关路径
      md_content, md_path_obj, images_dir_obj = self._get_md_content_and_path(state)
      # 将Markdown 内容更新到 state 的md_content 字段中
      state["md_content"] = md_content
      # 如果没有 images 目录，说明无需处理图片，此节点结束，直接返回state
      if not images_dir_obj.exists():
          self.logger.info("未找到 images 目录，跳过图片处理流程。")
          return state
  
      # Step 2: 扫描并过滤md文档中的图片
      img_info_list = self._scan_and_filter_images(images_dir_obj, md_content)
      # 如果没有扫描到有效图片，则结束处理，直接返回state
      if not img_info_list:
          self.logger.info("未找到图片，跳过图片处理流程。")
          return state
  
      # 3.调用用VLM给图片生成图片描述(摘要)
      images_summaries = self._generate_image_summaries(img_info_list)
  ```

##### Step3.1—遍历图片列表

- 定义`_generate_image_summaries`方法，调用千问视觉语言模型（qwen3-vl-flash）生成图片摘要，返回字典结构：{img_name:sumary}

  ```python
  def _generate_image_summaries(self,img_info_list:List[Tuple[str,str,Tuple[str,str,str]]])->Dict[str,Any]:
      """
      调用千问视觉语言模型，生成图片摘要
      """
      self.log_step("Step5","调用千问视觉语言模型，生成图片摘要")
      # 1.定义summaries字典，存储为每张图片生成的摘要信息
      summaries = {}
  
      # 2.构建VLM客户端 （qwen3-vl-flash 视觉语言模型）
      try:
          vlm_client = AIClients.get_vlm_client()
      except Exception as e:
          self.log_error(f"VLM客户端创建失败：{e}")
  
      # 4.遍历图片信息列表，调用VLM，生成图片摘要
      for img_name, img_path, img_context in img_info_list:
          # 4.1 调用VLM生成图片摘要
          sumary = self._get_img_summary(vlm_client,img_name, img_path, img_context)
          # 4.2 将生成的图片摘要添加到summaries字典中
          summaries[img_name] = sumary
      # 5.返回图片摘要列表
      return summaries
  ```

##### Step3.2—调用千问VLM生成图片摘要

- 定义文档导入的提示词模板

  ```python
  # knowledge/prompts/import_prompt.py
  
  # VLM生成图片摘要提示词模版
  IMG_SUMMARY_PROMPT = """任务：为Markdown文档中的图片生成一个简短的中文标题。
  背景信息：
  1. 所属文档标题："{title_content}"
  2. 图片上下文：
     {img_context}
  请结合图片视觉内容和上述上下文信息，用中文简要总结这张图片的内容，
  生成一个精准的中文标题（不要包含"图片"二字）。"""
  ```

- 定义`_get_img_summary`方法，调用千问VLM，根据图片上下文生成摘要

  ```python
      def _get_img_summary(self,client:OpenAI, img_name:str, img_path:str,img_context:Tuple[str,str,str])->str:
          # 1. 解包图片上下文，获取图片标题、图片上文和图片下文
          head_title_line_content,img_pre_context,img_post_context = img_context
  
          # 2. 判断图片上下文信息，如果信息有效则存储到context_params列表中
          context_params = []
          if head_title_line_content:
              context_params.append(f"【图片标题】：{head_title_line_content}")
          if img_pre_context:
              context_params.append(f"【图片前文】：{img_pre_context}")
          if img_post_context:
              context_params.append(f"【图片后文】：{img_post_context}")
  
          # 3. 将context_params中图片上下文参数拼接成字符串
          context_params_str = '\n'.join(context_params)
  
          # 4. 读取图片数据
          try:
              with open(img_path, 'rb') as f:
                  img_data = f.read()
                  # 将读取的图片内容转换成字符串
                  img_data_str = base64.b64encode(img_data).decode("utf-8")
          except Exception as e:
              self.log_error(f"图片{img_name}读取失败：{e}")
  
          # 5. 构建聊天消息
          messages = [
              {
                  "role": "user",
                  "content": [
                      {
                          "type": "text",
                          "text": IMG_SUMMARY_PROMPT.format(
                                      title_content=head_title_line_content,
                                      img_context=context_params_str
                                  )
                      },
                      {
                          "type": "image_url",
                          "image_url": {
                              "url": f"data:image/jpeg;base64,{img_data_str}"
                          },
                      }
                  ]
              }
          ]
  
          # 6.创建聊天完成请求
          completion = client.chat.completions.create(
              model=self.config.vl_model,
              messages=messages
          )
          # 7.返回图片摘要
          return completion.choices[0].message.content.strip()
  ```

  

#### Step4—上传图片并修改图片URL和摘要

> - 将图片上传至Minio，获取图片远程访问URL
> -  替换md文档中的图片url
> - 将vlm生成的摘要替换到md文档图片中

- process方法：

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # Step 1: 获取 Markdown 内容和相关路径
      md_content, md_path_obj, images_dir_obj = self._get_md_content_and_path(state)
      # 将Markdown 内容更新到 state 的md_content 字段中
      state["md_content"] = md_content
      # 如果没有 images 目录，说明无需处理图片，此节点结束，直接返回state
      if not images_dir_obj.exists():
          self.logger.info("未找到 images 目录，跳过图片处理流程。")
          return state
  
      # Step 2: 扫描并过滤md文档中的图片
      img_info_list = self._scan_and_filter_images(images_dir_obj, md_content)
      # 如果没有扫描到有效图片，则结束处理，直接返回state
      if not img_info_list:
          self.logger.info("未找到图片，跳过图片处理流程。")
          return state
  
      # Step3.调用用VLM给图片生成图片描述(摘要)
      images_summaries = self._generate_image_summaries(img_info_list)
  
      # Step4: 上传图片并修改图片URL和描述(摘要)
      new_md_content = self._upload_img_and_update_md_content(
          md_path_obj.stem,
          md_content,
          img_info_list,
          images_summaries
      )
  ```

  

- 定义`_upload_img_and_update_md_content`方法

  ```python
  def _upload_img_and_update_md_content(self, 
                                document_name: str, 
                                md_content: str, 
                                img_info_list: List[Tuple[str, str, Tuple[str, str, str]]],
                                images_summaries: Dict[str, Any]
                            ) -> str:
      """
      1.将图片上传至minio，获取图片在minio中的远程访问url
      2.替换md文档中的图片url
      3.将vlm生成的摘要替换到md文档图片中
      Args:
          document_name: 文档名称
          md_content: md文档内容
          img_info_list: 图片信息列表
          images_summaries: 图片摘要列表
  
      Returns:
          替换了图片url和图片摘要的md文档内容
      """
      # 1.获取minio客户端
      minio_client = StorageClients.get_minio_client()
  
      # 2.遍历图片信息列表，上传图片到minio并获取图片远程URL
      remote_urls = {}
      for img_name, img_path, img_context in img_info_list:
          # 2.1 构建minio对象名: 文档名称/图片名称
          object_name = f"{document_name}/{img_name}"
          try:
              # 2.2 上传图片到minio
              minio_client.fput_object(
                  bucket_name = self.config.minio_bucket, #  存储桶名称
                  object_name = object_name,
                  file_path = img_path
              )
  
              # 2.3 构建图片远程URL
              remote_url = f"{self.config.get_minio_base_url()}/{self.config.minio_bucket}/{object_name}"
              self.logger.info(f"图片{img_name}上传成功，远程URL：{remote_url}")
  
              # 2.4 添加图片远程URL到远程URL列表
              remote_urls[img_name] = remote_url
          except Exception as e:
              self.logger.warning(f"图片{img_name}上传失败：{e}")
              remote_urls[img_name] = ""
      self.logger.info(f"图片上传完成，远程URL列表：{remote_urls}")
  
      # 3. 替换md_content中的图片摘要和图片地址
      new_md_content = md_content
      for img_name, img_summary in images_summaries.items():
          # 3.1 根据图片名称，获取图片远程URL
          img_remote_url = remote_urls.get(img_name, "")
          if not img_remote_url:
              continue
  
          # 3.2 替换图片摘要和图片地址：通过正则查找并替换md中的图片
          replace_pattern = re.compile(r"!\[.*?\]\(.*?" + re.escape(img_name) + r".*?\)")
          new_md_content = replace_pattern.sub(f"![{img_summary}]({img_remote_url})", new_md_content)
  
      # 4. 返回替换后的md_content
      return new_md_content
  ```



#### Step5—处理state并返回

- process方法：

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # Step 1: 获取 Markdown 内容和相关路径
      md_content, md_path_obj, images_dir_obj = self._get_md_content_and_path(state)
      # 将Markdown 内容更新到 state 的md_content 字段中
      state["md_content"] = md_content
      # 如果没有 images 目录，说明无需处理图片，此节点结束，直接返回state
      if not images_dir_obj.exists():
          self.logger.info("未找到 images 目录，跳过图片处理流程。")
          return state
  
      # Step 2: 扫描并过滤md文档中的图片
      img_info_list = self._scan_and_filter_images(images_dir_obj, md_content)
      # 如果没有扫描到有效图片，则结束处理，直接返回state
      if not img_info_list:
          self.logger.info("未找到图片，跳过图片处理流程。")
          return state
  
      # Step3.调用用VLM给图片生成图片描述(摘要)
      images_summaries = self._generate_image_summaries(img_info_list)
  
      # Step4: 上传图片并修改图片URL和描述(摘要)
      new_md_content = self._upload_img_and_update_md_content(
          md_path_obj.stem,
          md_content,
          img_info_list,
          images_summaries
      )
  
      # Step5: 更新state的md_content并返回state
      state["md_content"] = new_md_content
      return state
  ```

#### Step6—VLM调用限流（可选）

- 定义`_enforce_rate_limit`方法，实现限流逻辑

  ```python
  def _enforce_rate_limit(
          self,
          request_timestamps: Deque[float],
          max_requests: int,
          window_seconds: int = 60
  ):
      """
      强制执行 API 请求速率限制。
      Args:
          request_timestamps (Deque[float]): 请求时间戳队列。
          max_requests (int): 窗口内最大请求数。
          window_seconds (int, optional): 时间窗口大小（秒）。
      """
      current_time = time.time()
  
      # 移除窗口外的时间戳
      while request_timestamps and current_time - request_timestamps[0] >= window_seconds:
          request_timestamps.popleft()
  
      # 达到上限则等待
      if len(request_timestamps) >= max_requests:
          sleep_duration = window_seconds - (current_time - request_timestamps[0])
          if sleep_duration > 0:
              self.logger.info(f"达到速率限制，暂停 {sleep_duration:.2f} 秒...")
              time.sleep(sleep_duration)
  
          current_time = time.time()
          while request_timestamps and \
                  current_time - request_timestamps[0] >= window_seconds:
              request_timestamps.popleft()
      request_timestamps.append(current_time)
  ```

  💡 `核心逻辑解析`：

  - **双端队列 (Deque)**：使用 popleft() 的效率比普通列表 pop(0) 高得多，适合频繁处理头部数据的场景。
  - **精确等待**：不是简单地等待固定的 60 秒，而是计算 window_seconds - (当前时间 - 最早请求时间)。这意味着如果你在第 59 秒达到了限制，它只会让你等 1 秒，而不是 60 秒，极大地提高了处理效率。
  - **二次清理**：在 time.sleep 之后再次执行 while 循环是为了防止在休眠期间有多个请求同时过期，确保队列状态的绝对准确。

- 在vlm调用时进行限流

  | VLM模型调用限流                                              |
  | ------------------------------------------------------------ |
  | ![image-20260521020047042](imgs/image-20260521020047042.png) |

  ![image-20260521021108608](imgs/image-20260521021108608.png)

## 4. 完整参考代码

```python
import base64
import os
import re
import time
from collections import deque

from openai import OpenAI
from pathlib import Path
from typing import Tuple, List, Dict, Any, Deque

from knowledge.processor.import_process.base import BaseNode, setup_logging
from knowledge.processor.import_process.exceptions import StateFieldError, ImageProcessingError
from knowledge.processor.import_process.state import ImportGraphState
from knowledge.prompts.import_prompt import IMG_SUMMARY_PROMPT
from knowledge.utils.client.ai_clients import AIClients
from knowledge.utils.client.storage_clients import StorageClients


class MdImgNode(BaseNode):
    name = "md_img_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        # Step 1: 获取 Markdown 内容和相关路径
        md_content, md_path_obj, images_dir_obj = self._get_md_content_and_path(state)
        # 将Markdown 内容更新到 state 的md_content 字段中
        state["md_content"] = md_content
        # 如果没有 images 目录，说明无需处理图片，此节点结束，直接返回state
        if not images_dir_obj.exists():
            self.logger.info("未找到 images 目录，跳过图片处理流程。")
            return state

        # Step 2: 扫描并过滤md文档中的图片
        img_info_list = self._scan_and_filter_images(images_dir_obj, md_content)
        # 如果没有扫描到有效图片，则结束处理，直接返回state
        if not img_info_list:
            self.logger.info("未找到图片，跳过图片处理流程。")
            return state

        # Step3.调用用VLM给图片生成图片描述(摘要)
        images_summaries = self._generate_image_summaries(img_info_list)

        # Step4: 上传图片并修改图片URL和描述(摘要)
        new_md_content = self._upload_img_and_update_md_content(
            md_path_obj.stem,
            md_content,
            img_info_list,
            images_summaries
        )

        # Step5: 更新state的md_content并返回state
        state["md_content"] = new_md_content
        return state

    def _get_md_content_and_path(self, state: ImportGraphState) -> Tuple[str, Path, Path]:
        # 1.从state中获取md文档路径
        md_file_path_str = state.get("md_path", "")
        if not md_file_path_str:
            raise StateFieldError(node_name=self.name, field_name="md_path", message="未找到md_path字段")
        # 2.读取md文件内容
        md_path_obj = Path(md_file_path_str)
        try:
            with open(md_path_obj, "r", encoding="utf-8") as f:
                md_content = f.read()
        except IOError as e:
            raise ImageProcessingError(
                f"无法读取文件 {md_path_obj}: {e}",
                node_name=self.name
            )
        # 3.获取md文档的图片目录  （图片目录位于 md 文件同级目录下images）
        images_dir_obj = md_path_obj.parent / "images"
        # 4.返回md文件内容、md文件路径Path对象、图片目录Path对象
        return md_content, md_path_obj, images_dir_obj

    def _scan_and_filter_images(self, img_dir: Path, md_content: str) -> List[Tuple[str, str, Tuple[str, str, str]]]:
        """
        扫描并处理图片
        返回所有图片的信息（image_name,image_path,上下文）
        获取上下文策略（上文）：
            1. 获取与当前图片最近的一标题，定位位置
            2. 从图片位置的上一行开始往上找，一直找到标题位置
            3. 再按照段落+最大字符数混合策略选择上下文内容
        Args:
            img_dir:      存放md文档的图片的目录
            md_content:     文档内容
        Returns:
            图片信息列表（列表中存储的是包含图片信息的元组）
        """
        # 遍历图片目录中的图片，获取每个图片的名称、路径、上下文
        img_info_list = []  # 图片信息列表
        # 获取图片目录下的所有文件名
        for img_name in os.listdir(img_dir):
            # 获取文件扩展名
            ext = os.path.splitext(img_name)[1]
            # 判断文件扩展名是否为图片，如果不是图片继续遍历下一个文件
            if ext not in self.config.image_extensions:
                continue
            # 如果是图片，则获取图片路径
            img_path = str(img_dir / img_name)
            # 提取图片上下文
            img_context_list = self._extract_img_context(md_content, img_name)
            # 封装图片信息（图片名称、图片路径、上下文）,如果一个图片有多个上下文，则返回第一个
            img_info_list.append((img_name, img_path, img_context_list[0]))
        # 返回图片信息列表
        return img_info_list

    def _extract_img_context(self, md_content: str, img_name: str, max_chars=200) -> List[Tuple[str, str, str]]:
        img_context_list = []
        # 1.定义查找图片位置的正则表达式
        img_pattern = re.compile(r"!\[.*?\]\(.*?" + re.escape(img_name) + r".*?\)")

        # 2.先按行切分文档，遍历文档的每一行，匹配图片语法，如果匹配成功，则获取图片所在行号
        md_lines = md_content.split('\n')
        for line_index, line in enumerate(md_lines):
            # 如果行没有匹配成功，则继续下一行
            if not img_pattern.search(line):
                continue
            # 获取图片图片所在行号
            img_line_index = line_index

            # 3.定义md文档标题行正则表达式
            title_pattern = re.compile(r'^#{1,6}\s+')

            # 4.获取图片所在位置的上方标题行索引
            head_title_line_content = ""  # 图片所在行上方标题行内容
            head_title_line_index = -1  # 图片所在位置上方第一个标题行索引
            # 匹配成功获取匹配行的索引之后，从此行向上查找最近的md文档标题行
            for index in range(img_line_index - 1, -1, -1):
                if title_pattern.search(md_lines[index]):
                    head_title_line_content = md_lines[index]
                    head_title_line_index = index
                    break
            # 5.截取图片行上方和标题行之间的内容
            pre_content = '\n'.join(md_lines[head_title_line_index + 1:img_line_index])
            img_pre_context = self._extract_context_with_limit(pre_content, max_chars, direction="up")

            # 6.获取图片所在位置的下方标题行索引
            next_title_line_index = len(md_lines)
            for index in range(img_line_index + 1, len(md_lines)):
                if title_pattern.search(md_lines[index]):
                    next_title_line_index = index
                    break
            # 7.截取图片行下方和标题行之间的内容
            post_content = '\n'.join(md_lines[img_line_index + 1:next_title_line_index])
            img_post_context = self._extract_context_with_limit(post_content, max_chars, direction="down")

            # 8.将图片的上标题、上文和下文构成一个三元组，并添加到img_context列表中
            img_context_list.append((head_title_line_content, img_pre_context, img_post_context))

        # 9.容错：如果没有找到图片的上下文，则返回一个空三元组
        if not img_context_list:
            img_context_list.append(("", "", ""))

        # 10.返回图片信息列表
        return img_context_list

    def _extract_context_with_limit(self, extract_content: str, max_chars: int, direction: str):
        """
        从上下文内容中，截取指定长度的文本
        Args:
            post_content:   上下文内容
            max_chars:  截取长度
            direction:  上下文方向，up表示向上截取，down表示向下截取

        Returns:
            返回截取后的文本
        """
        # 1. 将提取的内容按行切分
        lines = extract_content.split('\n')
        final_paragraph = []
        current_paragraph = []

        # 2.将连续非空的行合为一个段落
        for line in lines:
            # 去除字符串两端的空白字符
            stripped_line = line.strip()
            # 如果当前行为空行，则将当前段落添加到最终结果中，并创建一个新的段落
            if not stripped_line:
                if current_paragraph:
                    final_paragraph.append('\n'.join(current_paragraph))
                    current_paragraph = []
            else:
                # 如果当前行是图片行，则将当前段落添加到最终结果中，并创建一个新的段落
                if re.match(r"^!\[.*?\]\(.*?\)$", stripped_line):
                    if current_paragraph:
                        final_paragraph.append('\n'.join(current_paragraph))
                        current_paragraph = []
                    continue
                current_paragraph.append(line)

        # 3.如果处理最后一行不是空行，也将current_paragraph内容拼接成一个段落，并添加到最终结果中
        if current_paragraph:
            final_paragraph.append('\n'.join(current_paragraph))

        # 4.截取max_chars长度的上下文
        # 如果direction为up，则将段落倒序
        if direction == "up":
            final_paragraph.reverse()

        # 5.遍历段落
        total_chars = 0
        selected_paragraphs = []
        for para in final_paragraph:
            para_chars = len(para)
            # 判断已选择的段落字符数是否超过max_chars，如果超过则停止添加段落
            if total_chars + para_chars > max_chars and selected_paragraphs:
                break
            selected_paragraphs.append(para)
            total_chars += para_chars

        # 如果direction为up，则将最终选择的段落倒序
        if direction == "up":
            selected_paragraphs.reverse()

        #  将最终选择的段落拼接成字符串并返回
        return '\n\n'.join(selected_paragraphs)

    def _generate_image_summaries(self, img_info_list: List[Tuple[str, str, Tuple[str, str, str]]]) -> Dict[str, Any]:
        """
        调用千问视觉语言模型，生成图片摘要
        """
        self.log_step("Step5", "调用千问视觉语言模型，生成图片摘要")
        # 1.定义summaries字典，存储为每张图片生成的摘要信息
        summaries = {}
        # 【可选，速率限制】定义请求时间戳队列，用于进行速率限制
        # from typing import Deque
        # from collections import deque
        request_timestamps: Deque[float] = deque()
        # 2.构建VLM客户端 （qwen3-vl-flash 视觉语言模型）
        try:
            vlm_client = AIClients.get_vlm_client()
        except Exception as e:
            self.log_error(f"VLM客户端创建失败：{e}")

        # 4.遍历图片信息列表，调用VLM，生成图片摘要
        for img_name, img_path, img_context in img_info_list:
            # 【可选，速率限制】调用_enforce_rate_limit进行应用速率限制 （可选）
            self._enforce_rate_limit(request_timestamps, self.config.requests_per_minute)
            # 4.2 调用VLM生成图片摘要
            sumary = self._get_img_summary(vlm_client, img_name, img_path, img_context)
            # 4.3 将生成的图片摘要添加到summaries字典中
            summaries[img_name] = sumary
        # 5.返回图片摘要列表
        return summaries

    def _get_img_summary(self, client: OpenAI, img_name: str, img_path: str, img_context: Tuple[str, str, str]) -> str:
        """
            from openai import OpenAI
        """
        # 1. 解包图片上下文，获取图片标题、图片上文和图片下文
        head_title_line_content, img_pre_context, img_post_context = img_context

        # 2. 判断图片上下文信息，如果信息有效则存储到context_params列表中
        context_params = []
        if head_title_line_content:
            context_params.append(f"【图片标题】：{head_title_line_content}")
        if img_pre_context:
            context_params.append(f"【图片前文】：{img_pre_context}")
        if img_post_context:
            context_params.append(f"【图片后文】：{img_post_context}")

        # 3. 将context_params中图片上下文参数拼接成字符串
        context_params_str = '\n'.join(context_params)

        # 4. 读取图片数据
        try:
            with open(img_path, 'rb') as f:
                img_data = f.read()
                # 将读取的图片内容转换成字符串
                img_data_str = base64.b64encode(img_data).decode("utf-8")
        except Exception as e:
            self.log_error(f"图片{img_name}读取失败：{e}")

        # 5. 构建聊天消息
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": IMG_SUMMARY_PROMPT.format(
                            title_content=head_title_line_content,
                            img_context=context_params_str
                        )
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{img_data_str}"
                        },
                    }
                ]
            }
        ]

        # 6.创建聊天完成请求
        completion = client.chat.completions.create(
            model=self.config.vl_model,
            messages=messages
        )
        # 7.返回图片摘要
        return completion.choices[0].message.content.strip()

    def _upload_img_and_update_md_content(self, document_name: str, md_content: str, img_info_list: List[Tuple[str, str, Tuple[str, str, str]]],
                                          images_summaries: Dict[str, Any]) -> str:
        """
        1.将图片上传至minio，获取图片在minio中的远程访问url
        2.替换md文档中的图片url
        3.将vlm生成的摘要替换到md文档图片中
        Args:
            document_name: 文档名称
            md_content: md文档内容
            img_info_list: 图片信息列表
            images_summaries: 图片摘要列表

        Returns:
            替换了图片url和图片摘要的md文档内容
        """
        # 1.获取minio客户端
        minio_client = StorageClients.get_minio_client()

        # 2.遍历图片信息列表，上传图片到minio并获取图片远程URL
        remote_urls = {}
        for img_name, img_path, img_context in img_info_list:
            # 2.1 构建minio对象名: 文档名称/图片名称
            object_name = f"{document_name}/{img_name}"
            try:
                # 2.2 上传图片到minio
                minio_client.fput_object(
                    bucket_name = self.config.minio_bucket, #  存储桶名称
                    object_name = object_name,
                    file_path = img_path
                )

                # 2.3 构建图片远程URL
                remote_url = f"{self.config.get_minio_base_url()}/{self.config.minio_bucket}/{object_name}"
                self.logger.info(f"图片{img_name}上传成功，远程URL：{remote_url}")

                # 2.4 添加图片远程URL到远程URL列表
                remote_urls[img_name] = remote_url
            except Exception as e:
                self.logger.warning(f"图片{img_name}上传失败：{e}")
                remote_urls[img_name] = ""
        self.logger.info(f"图片上传完成，远程URL列表：{remote_urls}")

        # 3. 替换md_content中的图片摘要和图片地址
        new_md_content = md_content
        for img_name, img_summary in images_summaries.items():
            # 3.1 根据图片名称，获取图片远程URL
            img_remote_url = remote_urls.get(img_name, "")
            if not img_remote_url:
                continue

            # 3.2 替换图片摘要和图片地址：通过正则查找并替换md中的图片
            replace_pattern = re.compile(r"!\[.*?\]\(.*?" + re.escape(img_name) + r".*?\)")
            new_md_content = replace_pattern.sub(f"![{img_summary}]({img_remote_url})", new_md_content)

        # 4. 返回替换后的md_content
        return new_md_content


    def _enforce_rate_limit(
            self,
            request_timestamps: Deque[float],
            max_requests: int,
            window_seconds: int = 60
    ):
        """
        强制执行 API 请求速率限制。
        Args:
            request_timestamps (Deque[float]): 请求时间戳队列。
            max_requests (int): 窗口内最大请求数。
            window_seconds (int, optional): 时间窗口大小（秒）。
        """
        current_time = time.time()

        # 移除窗口外的时间戳
        while request_timestamps and current_time - request_timestamps[0] >= window_seconds:
            request_timestamps.popleft()

        # 达到上限则等待
        if len(request_timestamps) >= max_requests:
            sleep_duration = window_seconds - (current_time - request_timestamps[0])
            if sleep_duration > 0:
                self.logger.info(f"达到速率限制，暂停 {sleep_duration:.2f} 秒...")
                time.sleep(sleep_duration)

            current_time = time.time()
            while request_timestamps and \
                    current_time - request_timestamps[0] >= window_seconds:
                request_timestamps.popleft()
        request_timestamps.append(current_time)


if __name__ == '__main__':
    # 1. 开启日志
    setup_logging()

    # 2. 构建处理图片节点的状态
    img_state = {
        "md_path": r"F:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir\万用表RS-12的使用\auto\万用表RS-12的使用.md"
    }

    # 3. 处理 md 图片节点
    processed_img_result = MdImgNode().process(img_state)

    # 4. 打印结果
    import json

    processed_img_result_str = json.dumps(
        processed_img_result,
        indent=4,
        ensure_ascii=False
    )

    print(processed_img_result_str)

```

**关键设计点：**

1. **职责分离**
   - 每个私有方法负责单一职责
   - 便于单独测试和维护

2. **优雅的降级处理**
   - VLM 调用失败时返回默认描述
   - MinIO 未初始化时使用 mock URL
   - images 目录不存在时跳过处理

3. **上下文感知的图片描述**
   - 利用 Markdown 语义结构提取上下文
   - 章节标题 + 上文 + 下文三元组
   - 帮助 VLM 生成更准确的描述

4. **速率限制机制**
   - 滑动窗口算法
   - 使用 deque 高效管理时间戳

## 5. 测试运行

### 5.1 运行 MdImgNode 测试

```bash
if __name__ == '__main__':
    # 1. 开启日志
    setup_logging()

    # 2. 构建处理图片节点的状态
    img_state = {
        "md_path": r"F:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir\万用表RS-12的使用\auto\万用表RS-12的使用.md"
    }

    # 3. 处理 md 图片节点
    processed_img_result = MdImgNode().process(img_state)

    # 4. 打印结果
    import json

    processed_img_result_str = json.dumps(
        processed_img_result,
        indent=4,
        ensure_ascii=False
    )
    print(processed_img_result_str)
```



## 6. 关键设计总结

### 6.1 节点功能概览

| 功能模块       | 说明                   |
| -------------- | ---------------------- |
| **MD 解析**    | 读取文件、提取图片引用 |
| **上下文提取** | 基于 Markdown 语义结构 |
| **VLM 调用**   | 多模态模型生成图片描述 |
| **MinIO 上传** | 对象存储持久化         |
| **链接替换**   | 正则表达式批量替换     |
| **速率限制**   | 滑动窗口算法           |

### 6.2 设计要点

1. **语义感知的上下文提取**
   - 不是简单的字符截取
   - 基于 Markdown 标题结构
   - 保持段落完整性

2. **优雅的错误处理**
   - 每个步骤都有降级方案
   - 单张图片失败不影响整体流程

3. **可配置的速率限制**
   - 避免触发 API 限流
   - 配置驱动，易于调整

4. **MinIO 集成**
   - 单例模式客户端
   - 自动创建 Bucket
   - 构造可访问的 URL

## 7. 主图构建

> main_graph.py

- main_graph.py

  ```python
  import json
  import logging
  
  from langgraph.graph import  StateGraph
  
  from knowledge.processor.import_process.base import setup_logging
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
      # 3. 添加边
      graph.add_edge("__start__", "entry_node")
      graph.add_conditional_edges("entry_node", import_router, {
          "pdf_to_md_node": "pdf_to_md_node",
          "md_img_node": "md_img_node",
          "__end__": "__end__"
      })
      graph.add_edge("pdf_to_md_node", "md_img_node")
      graph.add_edge("md_img_node", "__end__")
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

- 输出结构图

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
                           ...+------------+ ....                
                      .....          .           ....            
                  ....                .              ....        
               ...                    .                  ....    
  +----------------+                 ..                      ... 
  | pdf_to_md_node |               ..                          . 
  +----------------+             ..                            . 
                 **            ..                              . 
                   **        ..                                . 
                     **    ..                                  . 
                 +-------------+                             ... 
                 | md_img_node |                         ....    
                 +-------------+                     ....        
                              ***                ....            
                                 *           ....                
                                  **      ...                    
                                +---------+                      
                                | __end__ |                      
                                +---------+                      
  =======================[图结构-end]=======================
  ```

  