# MCP网络搜索节点

## 1. MCP工具调用

### 1.1 MCP 协议是什么？

**MCP（Model Context Protocol）** 是一种标准化协议，用于 AI 模型与外部工具/服务之间的通信。

<img src="imgs/77.MCP协议架构.jpg" style="zoom:50%;" />

### 1.2 MCP 连接模式

MCP 支持三种连接模式，本项目使用 **Streamable HTTP** 模式（MCP 官方推荐）：

#### 2.1 三种模式概览

<img src="imgs/三种模式概览.jpg" style="zoom:50%;" />

#### 2.2 SSE 模式

**SSE（Server-Sent Events）** 是一种基于 HTTP 的单向推送技术，服务端可以持续向客户端推送事件。

<img src="imgs/SSE 模式.jpg" style="zoom:50%;" />

```
通道1：SSE 长连接（只能接收，不能发送）
  客户端 ──GET /sse──→ 服务端
  之后这条连接就变成了"单行道"：
  服务端 ──推送事件──→ 客户端  ✓
  客户端 ──发送请求──→ 服务端  ✗  ← SSE 协议不支持反向发送

通道2：普通 HTTP POST（用来发送请求）
  客户端 ──POST /messages──→ 服务端  ✓
  这是另一个独立的 HTTP 请求，和 SSE 连接没有关系

特点：
├── 需要两个通道：SSE 长连接（接收） + HTTP POST（发送）
├── 连接建立后一直保持，服务端可随时推送
└── 广泛支持，大多数 MCP 服务端都兼容
```

```python
# SSE 模式客户端
from agents.mcp import MCPServerSse

async with MCPServerSse(
    name="search_mcp",
    params={
        "url": "https://dashscope.aliyuncs.com/api/v1/mcps/WebSearch/mcp",
        "headers": {"Authorization": "your-api-key"},
    },
    client_session_timeout_seconds=300,
    cache_tools_list=True,
) as client:
    result = await client.call_tool(...)
```

#### 2.3 Streamable HTTP 模式

> MCP 官方推荐

**Streamable HTTP** 是 MCP 协议 最新推出的标准，用标准的 HTTP POST 请求替代 SSE 的双通道设计。

<img src="imgs/Streamable HTTP 模式（MCP 官方推荐）.jpg" style="zoom:50%;" />

```
普通请求（数据量小）：
  客户端 ──POST──→ 服务端
  客户端 ←── 200 OK ──── 服务端
              │
              └→ 普通 JSON 响应，一次性返回
              Content-Type: application/json


大数据量请求（自动切换流式）：
  客户端 ──POST──→ 服务端
  客户端 ←── 200 OK ──── 服务端
              │
              └→ SSE 流式响应，分块逐步推送
              Content-Type: text/event-stream
              data: {"chunk": 1, ...}
              data: {"chunk": 2, ...}
              data: {"chunk": 3, ...}


所以叫 Streamable（可流式的）而不是 Streaming（流式的）：
  Streaming HTTP   = 永远是流式       （不是这个）
  Streamable HTTP  = 需要时才流式      （是这个）
  
  小数据 → 普通 JSON 响应（快）
  大数据 → 自动切换 SSE 流式（不会超时、不会内存爆炸）
  
这也是它比纯 SSE 模式更灵活的地方：SSE 模式不管数据大小都维持长连接推送，而 Streamable HTTP 在简单场景下就是普通的请求-响应，只在需要时才"升级"为流式  
  
```

```python
# Streamable HTTP 模式客户端（本项目使用）
from agents.mcp import MCPServerStreamableHttp

async with MCPServerStreamableHttp(
    name="search_mcp",
    params={
        "url": "https://dashscope.aliyuncs.com/api/v1/mcps/WebSearch/mcp",
        "headers": {"Authorization": "your-api-key"},
        "timeout": 300,
        "terminate_on_close": True,
    },
    max_retry_attempts=2,
    cache_tools_list=True,
) as client:
    result = await client.call_tool(...)
```

#### 2.4 三种模式详细对比

| 对比维度   | stdio            | SSE                  | Streamable HTTP           |
| ---------- | ---------------- | -------------------- | ------------------------- |
| 通信方式   | 标准输入 / 输出  | SSE 长连接 + POST    | 纯 HTTP POST              |
| 连接模型   | 本地进程管道     | 持久长连接           | 无状态请求 - 响应         |
| 适用场景   | 本地工具 / CLI   | 远程服务（当前主流） | 云原生 / Serverless       |
| 基础设施   | 无需网络         | 需要保持长连接       | 标准 HTTP 即可            |
| 负载均衡   | 不涉及           | 困难（有状态连接）   | 容易（无状态）            |
| 服务端支持 | 所有本地工具     | 大多数平台支持       | 新平台逐步支持中          |
| 官方推荐   | 本地场景         | 兼容性好             | ✅ 官方推荐新标准          |
| Python 类  | `MCPServerStdio` | `MCPServerSse`       | `MCPServerStreamableHttp` |

#### 2.5 本项目为什么用 Streamable HTTP？

```
选择依据：
  1. MCP 官方推荐的新标准，更简洁高效
  2. 灵积平台的 MCP 服务端支持 Streamable HTTP
  3. 无需维持长连接，每次请求独立，更稳定
  4. 适合无状态部署，方便未来扩展

注意事项：
  不是所有 MCP 服务端都支持 Streamable HTTP
  如果遇到 405 Method Not Allowed → 说明该服务端只支持 SSE
  此时需要将 MCPServerStreamableHttp 换为 MCPServerSse
  两种模式的 async with 写法和 call_tool 调用完全一致，只需换类名
```

### 1.3 Python 异步编程基础

网络搜索涉及 I/O 等待，使用异步编程可以提高效率：

```python
# 同步方式（阻塞）
def sync_search(query):
    result = call_api(query)  # 等待期间线程被阻塞
    return result

# 异步方式（非阻塞）
async def async_search(query):
    result = await call_api(query)  # 等待期间可执行其他任务
    return result

# 在同步代码中调用异步函数
result = asyncio.run(async_search(query))
```

**关键概念：**

- `async def`：定义异步函数（协程），返回的是协程对象而非直接结果
- `await`：等待异步操作完成，只能在 `async def` 内部使用
- `asyncio.run()`：在同步环境中运行异步代码（会阻塞当前线程直到协程完成）

**`asyncio.run()` 的本质**：

```
两种调用异步方法的方式：

方式一：调用方也是 async，直接 await（async 链条向上传染）
  async def process():
      result = await self._execute_web_mcp_search(query)

方式二：调用方是同步的，用 asyncio.run() 桥接（本项目使用）
  def process():
      result = asyncio.run(self._execute_web_mcp_search(query))

  asyncio.run() = "临时创建异步环境，把协程丢进去跑完，把结果拿出来给同步世界"
  对 process() 来说，这一行和调用普通同步函数没有区别——必须等结果回来才往下走
```

### 1.4 上下文管理器管理 MCP 连接

MCP 客户端支持 `async with` 上下文管理器，可以自动管理连接的建立和关闭：

```python
# ❌ 旧版：手动管理连接（容易忘记 cleanup）
mcp_client = MCPServerSse(...)
try:
    await mcp_client.connect()       # 手动建立连接
    result = await mcp_client.call_tool(...)
finally:
    await mcp_client.cleanup()       # 手动关闭连接（容易忘写）

# ✅ 新版：上下文管理器自动管理（本项目使用）
async with MCPServerStreamableHttp(...) as client:
    result = await client.call_tool(...)
# 退出 with 块时自动关闭连接，即使中间抛异常也会执行

# 底层等价于：
# __aenter__()  → 自动调用 connect()
# __aexit__()   → 自动调用 cleanup()
```



## 2. MCP服务平台介绍

>- 灵积服务平台 https://bailian.console.aliyun.com/cn-beijing?tab=app#/mcp-market
>
>- 魔搭服务平台 https://modelscope.cn/mcp

- 开通MCP工具服务

  ![image-20260524230049157](imgs/image-20260524230049157.png)

- 获取

  ![image-20260524230121463](imgs/image-20260524230121463.png)



## 3. openai_agent_sdk使用

> https://openai.github.io/openai-agents-python/mcp/

- 安装`openai-agents`

- 导入必要模块：

  ```python
  from agents.mcp import MCPServerStreamableHttp
  from mcp.types import CallToolResult,ContentBlock
  ```

- 调用步骤：

  - 定义MCP客户端
  - 连接MCP服务器
  - 调用mcp工具获取调用结果
  - 处理调用结果
  - 关闭连接

### 调用示例1：

```python
async def _call_mcp(self, rewritten_query:str) -> List[Dict[str,Any]]:
    web_search_results = []
    # 1 定义MCP客户端
    mcp_server = MCPServerStreamableHttp(
        name="联网搜索",
        params={
            "url": self._config.mcp_dashscope_base_url,
            "headers": {"Authorization": f"Bearer {self._config.openai_api_key}"},
            "timeout": 60,
        },
        cache_tools_list=True,
        max_retry_attempts=3,
    )
    try:
        # 2 连接MCP服务器
        await mcp_server.connect()
        # 3 调用mcp工具
        call_tool_result: CallToolResult = await mcp_server.call_tool(
            tool_name="bailian_web_search",
            arguments={
                "query": rewritten_query,
                "count": 5,
                "timeout": 60,
            }
        )
        # 获取工具调用结果中的内容块,内容块可能是多种类型：
        # ContentBlock = TextContent | ImageContent | AudioContent | ResourceLink | EmbeddedResource
        content_blocks: List[ContentBlock] = call_tool_result.content
        content_block = content_blocks[0]
        # 遍历内容块，根据类型进行处理
        if content_block and content_block.type == "text":
            content_obj = json.loads(content_block.text)
            pages = content_obj.get("pages", [])
            for page in pages:
                web_search_results.append({
                    "snippet": page.get("snippet", ""),
                    "title": page.get("title", ""),
                    "url": page.get("url", "")
                })
        return web_search_results
    finally:
        await mcp_server.cleanup()
```



### 调用示例2：

> `class MCPServerStreamableHttp(_MCPServerWithClientSession)`  MCPServerStreamableHttp继承了_MCPServerWithClientSession，具有**上下文管理器的能力**，基于以下方式调用可以不用关注连接创建和关闭。

```python
async def _call_mcp(self, rewritten_query: str) -> List[Dict[str,Any]]:
    async with MCPServerStreamableHttp(
            name="联网搜索",
            params={
                "url": self._config.mcp_dashscope_base_url,
                "headers": {"Authorization": f"Bearer {self._config.openai_api_key}"},
                "timeout": 60,
            },
            cache_tools_list=True,
            max_retry_attempts=3,
    ) as mcp_server:
        # 调用mcp工具
        call_tool_result: CallToolResult= await mcp_server.call_tool(
            tool_name="bailian_web_search",
            arguments={
                "query": rewritten_query,
                "count": 5,
                "timeout": 60,
            }
        )
        # 获取工具调用结果中的内容块,内容块可能是多种类型：
        # ContentBlock = TextContent | ImageContent | AudioContent | ResourceLink | EmbeddedResource
        content_blocks:List[ContentBlock] = call_tool_result.content
        content_block = content_blocks[0]
        # 遍历内容块，根据类型进行处理
        web_search_results = []
        if content_block and content_block.type == "text":
            content_obj = json.loads(content_block.text)
            pages = content_obj.get("pages", [])
            for page in pages:
                web_search_results.append({
                    "snippet": page.get("snippet", ""),
                    "title": page.get("title", ""),
                    "url": page.get("url", "")
                })
        return web_search_results
```



## 4. 网络搜索节点说明

### 4.1 为什么需要网络搜索？

本地知识库有以下局限性：

| 局限性   | 说明                                       |
| -------- | ------------------------------------------ |
| 时效性   | 知识库内容可能过时，无法回答最新问题       |
| 覆盖面   | 知识库只包含已导入的文档，无法覆盖所有领域 |
| 边界问题 | 用户可能提出超出知识库范围的问题           |

网络搜索作为"兜底"机制，可以：

- 补充知识库未覆盖的内容
- 提供最新的时效性信息
- 增加答案的多样性和可信度

### 4.2 节点在流程中的位置

![image-20260610152329424](imgs/image-20260610152329424.png)

### 4.3 节点输入输出

<img src="imgs/79.节点输入和输出.jpg" style="zoom: 67%;" />



## 5. 网络搜索节点处理流程

### 5.1 节点处理步骤

```
1.参数校验
2.通过MCP进行网络搜索
3.如果有搜索结果则设置到state状态对象中
4.返回state
```

### 5.2 技术依赖

- MCP 协议的基本概念与工作原理
- SSE 与 Streamable HTTP 连接模式的区别与选择
- Python 异步编程（async/await）在节点中的应用
- `async with` 上下文管理器自动管理 MCP 连接
- 如何将外部搜索服务集成到 LangGraph 工作流

### 5.3 实现流程图

<img src="imgs/80.完整流程.jpg" style="zoom:67%;" />



### 5.4 具体实现步骤

创建节点：

```python
from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.state import QueryGraphState


class WebMcpSearchNode(BaseNode):

    name = "web_mcp_search_node"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        pass
    
```



#### Step1—参数校验

从状态中获取必要的参数并校验：

```python
def process(self, state: QueryGraphState) -> QueryGraphState:
    # 1.参数校验
    rewritten_query = state.get("rewritten_query")
    if not rewritten_query:
        raise StateFieldError(
            node_name=self.name,
            field_name="rewritten_query",
            message="rewritten_query 不能为空",
            expected_type=str
        )
```

**注意：**使用 `rewritten_query` 而非 `original_query`，因为重写后的查询更适合搜索



#### Step2—调用MCP工具进行网络搜索

process方法：参数校验完成后，调用_call_mcp方法实现基于mcp工具的网络检索

```python
def process(self, state: QueryGraphState) -> QueryGraphState:
    # 1.参数校验
    rewritten_query = state.get("rewritten_query")
    if not rewritten_query:
        raise StateFieldError(
            node_name=self.name,
            field_name="rewritten_query",
            message="rewritten_query 不能为空",
            expected_type=str
        )

    # 2.通过MCP进行网络搜索
    web_search_results = asyncio.run(self._call_mcp(rewritten_query))
```

定义`_call_mcp`方法完成网络检索：

```python
async def _call_mcp(self, rewritten_query: str) -> List[Dict[str,Any]]:
    pass
```

##### Step2.1—创建MCP客户端

使用 `async with` 上下文管理器创建客户端，自动管理连接生命周期，自动管理的优势：

- MCP (Model Context Protocol) 连接通常涉及网络会话、HTTP 客户端或底层 Socket 连接。使用 async with 可以确保无论代码执行成功还是抛出异常，资源都能被正确关闭和释放。

- 进入时：自动调用 `__aenter__`，建立与 MCP 服务器的连接、初始化会话或验证认证信息。

- 退出时：自动调用 `__aexit__`，优雅地断开连接、关闭 HTTP 会话（如 aiohttp session），防止出现“连接泄露”导致程序运行久了之后耗尽系统资源。

```python
from agents.mcp import MCPServerStreamableHttp
from mcp.types import CallToolResult,ContentBlock
```

```python
async with MCPServerStreamableHttp(
    name="联网搜索",
    params={
        "url": self._config.mcp_dashscope_base_url,
        "headers": {"Authorization": f"Bearer {self._config.openai_api_key}"},
        "timeout": 60,
    },
    cache_tools_list=True,
    max_retry_attempts=3,
) as mcp_server:
    # 直接使用mcp_server而无需手动管理MCPServerStreamableHttp的生命周期
```

**配置参数说明：**

| 参数                 | 说明                                     |
| -------------------- | ---------------------------------------- |
| `url`                | MCP 服务的 Streamable HTTP 端点地址      |
| `headers`            | HTTP 请求头，传递 API Key 认证信息       |
| `timeout`            | 整个请求的超时时间，避免无限等待         |
| `terminate_on_close` | 关闭连接时是否终止底层 HTTP 连接         |
| `max_retry_attempts` | 网络失败时的最大重试次数，应对网络抖动   |
| `cache_tools_list`   | 是否缓存服务端工具列表，减少重复请求开销 |

##### Step2.2—调用搜索工具

通过 MCP 协议调用搜索工具：

```python
# 调用mcp工具
call_tool_result: CallToolResult = await mcp_server.call_tool(
    tool_name="bailian_web_search",
    arguments={
        "query": rewritten_query,
        "count": 5,
        "timeout": 60,
    }
)
```

**MCP 工具调用流程：**

<img src="imgs/MCP 工具调用流程.jpg" style="zoom:67%;" />

##### Step2.3—解析搜索结果

从 MCP 响应中提取搜索结果，所有MCP工具通过调用返回的统一数据结构为ContentBlock，根据数据类型的不同包括（TextContent | ImageContent | AudioContent | ResourceLink | EmbeddedResource）：

```python
# 获取工具调用结果中的内容块,内容块可能是多种类型：
# ContentBlock = TextContent | ImageContent | AudioContent | ResourceLink | EmbeddedResource
content_blocks:List[ContentBlock] = call_tool_result.content
content_block = content_blocks[0]

# 根据类型进行处理(我们的搜索返回的是TextContent )
web_search_results = []
if content_block and content_block.type == "text":
    content_obj = json.loads(content_block.text)
    pages = content_obj.get("pages", [])
    for page in pages:
        web_search_results.append({
            "snippet": page.get("snippet", ""),
            "title": page.get("title", ""),
            "url": page.get("url", "")
        })

return web_search_results
```

**响应结构示例：**

```json
{
  "pages": [
    {
      "title": "数字万用表使用指南",
      "url": "https://example.com/guide",
      "snippet": "数字万用表测量电压时，首先将旋钮转到V档位..."
    },
    {
      "title": "万用表入门教程",
      "url": "https://example.com/tutorial",
      "snippet": "测量直流电压的步骤如下：1. 选择合适的量程..."
    }
  ]
}
```

#### Step5—更新 state 并返回

```python
# 3.更新 state 并返回
if web_search_results:
    state['web_search_docs'] = web_search_results

return state
```

### 5.5 完整代码实现

```python
import asyncio
import json
from typing import List, Dict, Any

from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.exceptions import StateFieldError
from knowledge.processor.query_process.state import QueryGraphState


class WebMcpSearchNode(BaseNode):

    name = "web_mcp_search_node"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        # 1.参数校验
        rewritten_query = state.get("rewritten_query")
        if not rewritten_query:
            raise StateFieldError(
                node_name=self.name,
                field_name="rewritten_query",
                message="rewritten_query 不能为空",
                expected_type=str
            )

        # 2.通过MCP进行网络搜索
        web_search_results = asyncio.run(self._call_mcp(rewritten_query))
        # 3.更新 state 并返回
        if web_search_results:
            state['web_search_docs'] = web_search_results
        return state

    async def _call_mcp(self, rewritten_query: str) -> List[Dict[str,Any]]:
        from agents.mcp import MCPServerStreamableHttp
        from mcp.types import CallToolResult, ContentBlock
        async with MCPServerStreamableHttp(
                name="联网搜索",
                params={
                    "url": self.config.mcp_dashscope_base_url,
                    "headers": {"Authorization": f"Bearer {self.config.openai_api_key}"},
                    "timeout": 60,
                },
                cache_tools_list=True,
                max_retry_attempts=3,
        ) as mcp_server:
            # 调用mcp工具
            call_tool_result: CallToolResult = await mcp_server.call_tool(
                tool_name="bailian_web_search",
                arguments={
                    "query": rewritten_query,
                    "count": 5,
                    "timeout": 60,
                }
            )
            # 处理响应
            # 获取工具调用结果中的内容块,内容块可能是多种类型：
            # ContentBlock = TextContent | ImageContent | AudioContent | ResourceLink | EmbeddedResource
            content_blocks: List[ContentBlock] = call_tool_result.content
            content_block = content_blocks[0]
            # 遍历内容块，根据类型进行处理
            web_search_results = []
            if content_block and content_block.type == "text":
                content_obj = json.loads(content_block.text)
                pages = content_obj.get("pages", [])
                for page in pages:
                    web_search_results.append({
                        "snippet": page.get("snippet", ""),
                        "title": page.get("title", ""),
                        "url": page.get("url", "")
                    })
            return web_search_results


```

## 6. 测试运行

### 6.1 测试代码

```python
if __name__ == '__main__':
    node = WebMcpSearchNode()
    result= node.process({
        "rewritten_query": "2026.05.24武汉的天气怎么样？"
    })
    json_str = json.dumps(result, ensure_ascii=False, indent=4)
    print(json_str)


```

### 6.2 输出结果

![image-20260524225724671](imgs/image-20260524225724671.png)


