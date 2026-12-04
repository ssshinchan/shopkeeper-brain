# 查询流程—前端API实现

## 1. 前端接口API设计

### 1.1 查询接口（支持流式和非流式） 

**接口名称**  POST /query - 提交查询请求

**接口描述** 提交查询请求，支持流式输出（SSE）和同步返回两种模式。流式模式下立即返回 task_id，需通过 /stream/{task_id} 获取实时输出；非流式模式下阻塞等待完整结果后返回。

**请求URL** /query

**请求方式** POST

**请求参数**

Content-Type: application/json

| 参数名     | 类型    | 必填 | 默认值 | 说明                                |
| ---------- | ------- | ---- | ------ | ----------------------------------- |
| query      | string  | 是   | -      | 查询内容                            |
| session_id | string  | 否   |        | 会话ID，不传则系统自动生成          |
| is_stream  | boolean | 是   |        | 是否流式返回，true=流式，false=同步 |

**请求示例**

```json
{
  "query": "如何使用万用表测量电压？",
  "session_id": "abc-123-def",
  "is_stream": true
}
```

**响应数据结构**

- 流式模式响应 (is_stream = true)

| 字段名     | 类型   | 说明                    |
| ---------- | ------ | ----------------------- |
| message    | string | 响应消息                |
| session_id | string | 会话ID                  |
| task_id    | string | 任务ID，用于连接 SSE 流 |

- 非流式模式响应 (is_stream = false)

| 字段名     | 类型   | 说明           |
| ---------- | ------ | -------------- |
| message    | string | 响应消息       |
| session_id | string | 会话ID         |
| answer     | string | 生成的完整答案 |

**响应示例**

- 流式模式 (HTTP 200)

```json
{
  "message": "查询请求已经提交",
  "session_id": "abc-123-def",
  "task_id": "a1b2c3d4e5f6"
}
```

- 非流式模式 (HTTP 200)

```json
{
  "message": "查询请求已完成",
  "session_id": "abc-123-def",
  "task_id": "a1b2c3d4e5f6"
  "answer": "使用万用表测量电压的步骤如下：\n1. 将万用表调至电压档位\n2. 连接测试笔\n3. 读取数值"
}
```

**注意事项**

- 1. 流式模式下，需要使用返回的 task_id 连接 /stream/{task_id} 获取实时输出

- 2. 非流式模式下会阻塞等待完整结果后返回，适合简单查询场景

- 3. session_id 首次使用可不传，系统会自动生成并返回

### 1.2 流式输出接口（SSE）

【接口名称】  GET /stream/{task_id} - SSE 流式输出

【接口描述】  通过 Server-Sent Events (SSE) 实时获取查询结果的流式输出。支持三种事件类型：progress（进度）、delta（增量内容）、final（最终结果）。客户端需支持 EventSource 或 SSE 协议。

【请求URL】  /stream/{task_id}

【请求方式】GET

【请求参数】路径参数

| 参数名  | 类型   | 必填 | 说明                       |
| ------- | ------ | ---- | -------------------------- |
| task_id | string | 是   | 任务ID，从 /query 接口获取 |

Headers

- Accept: text/event-stream

请求示例

```bash
curl -N http://localhost:8001/stream/a1b2c3d4e5f6
```

【响应数据结构】  响应格式: text/event-stream (SSE 协议)

| 事件类型 | 说明             | 数据结构                       |
| -------- | ---------------- | ------------------------------ |
| progress | 任务节点进度     | {node: string, status: string} |
| delta    | LLM 流式输出增量 | {content: string}              |
| final    | 最终完整答案     | {answer: string}               |

SSE 消息格式

```plaintext
event: {event_type}
data: {JSON数据}
（空行）
```

【响应示例】 

进度事件

```plaintext
event: progress
data: {"node": "hybrid_vector_search", "status": "processing"}
```

增量事件 (多次推送)

```plaintext
event: delta
data: {"content": "使用万用表"}
```

最终事件

```plaintext
event: final
data: {"answer": "完整的回答内容..."}
```

【注意事项】

- 1. 必须在调用 /query 接口且 is_stream=true 后才能使用

- 2. 客户端需要支持 EventSource 或 SSE 协议

- 3. 连接会自动在任务完成后关闭

- 4. 前端断开连接时，后端会自动清理资源

- 5. 建议使用 JavaScript EventSource API 或类似库进行连接

### 1.3 任务状态查询接口

【接口名称】GET /status/{task_id} - 查询任务状态

【接口描述】查询上传任务或查询任务的执行状态和进度。返回任务当前状态、已完成的节点列表、正在运行的节点列表以及各节点的耗时信息。适用于监控长时间运行的任务进度。

【请求URL】/status/{task_id}

【请求方式】GET

【请求参数】

路径参数

| 参数名  | 类型   | 必填 | 说明   |
| ------- | ------ | ---- | ------ |
| task_id | string | 是   | 任务ID |

请求示例

```bash
curl http://localhost:8001/status/a1b2c3d4e5f6
```

【响应数据结构】

| 字段名       | 类型   | 说明                                         |
| ------------ | ------ | -------------------------------------------- |
| status       | string | 任务状态：processing/completed/failed        |
| done_list    | list   | 已完成的节点列表                             |
| running_list | list   | 正在运行的节点列表                           |
| durations    | dict   | 各节点耗时（秒），key为节点名称，value为耗时 |

任务状态说明

| 状态值     | 说明   |
| ---------- | ------ |
| processing | 处理中 |
| completed  | 已完成 |
| failed     | 失败   |

【响应示例】

处理中状态 (HTTP 200)

```json
{
  "status": "processing",
  "done_list": ["entry_node", "document_spliter"],
  "running_list": ["embedding_chunks"],
  "durations": {
    "entry_node": 0.5,
    "document_spliter": 2.3
  }
}
```

完成状态 (HTTP 200)

```json
{
  "status": "completed",
  "done_list": ["entry_node", "document_spliter", "embedding_chunks", "answer_output"],
  "running_list": [],
  "durations": {
    "entry_node": 0.5,
    "document_spliter": 2.3,
    "embedding_chunks": 1.8,
    "answer_output": 3.2
  }
}
```

【注意事项】

- 1. 建议轮询间隔为 1.5 秒以上，以平衡性能和实时性

- 2. 适用于监控长时间运行的任务进度

- 3. 任务完成后，running_list 将为空数组

- 4. durations 对象仅在节点执行完成后才会包含该节点的耗时

### 1.4 获取历史会话接口

【接口名称】 GET /history/{session_id} - 获取会话历史

【接口描述】获取指定会话的历史聊天记录，包括用户问题和助手回答。记录按时间顺序返回，包含重写后的查询、识别的物品名称等元数据。数据存储在 MongoDB 中。

【请求URL】/history/{session_id}

【请求方式】GET

【请求参数】

路径参数

| 参数名     | 类型   | 必填 | 说明   |
| ---------- | ------ | ---- | ------ |
| session_id | string | 是   | 会话ID |

查询参数

| 参数名 | 类型    | 必填 | 默认值 | 说明             |
| ------ | ------- | ---- | ------ | ---------------- |
| limit  | integer | 否   | 50     | 返回记录数量限制 |

请求示例

```bash
curl http://localhost:8001/history/abc-123-def?limit=20
```

【响应数据结构】

| 字段名     | 类型   | 说明         |
| ---------- | ------ | ------------ |
| session_id | string | 会话ID       |
| items      | array  | 历史记录列表 |

items 数组元素结构

| 字段名          | 类型     | 说明                           |
| --------------- | -------- | ------------------------------ |
| _id             | string   | 记录ID (MongoDB ObjectId)      |
| session_id      | string   | 会话ID                         |
| role            | string   | 角色：user/assistant           |
| text            | string   | 消息内容                       |
| rewritten_query | string   | 重写后的查询（仅用户消息有值） |
| item_names      | string[] | 识别的物品名称列表             |
| ts              | float    | 时间戳（Unix timestamp）       |

【响应示例】

成功响应 (HTTP 200)

```json
{
  "session_id": "abc-123-def",
  "items": [
    {
      "_id": "507f191e810c19729de860ea",
      "session_id": "abc-123-def",
      "role": "user",
      "text": "如何使用万用表？",
      "rewritten_query": "万用表的使用方法",
      "item_names": ["万用表RS-12"],
      "ts": 1716739200.0
    },
    {
      "_id": "507f191e810c19729de860eb",
      "session_id": "abc-123-def",
      "role": "assistant",
      "text": "使用万用表的步骤如下...",
      "rewritten_query": "",
      "item_names": [],
      "ts": 1716739201.0
    }
  ]
}
```

错误响应 (HTTP 500)

```json
{
  "detail": "history error: <错误信息>"
}
```

【注意事项】

- 1. 记录按时间顺序返回

- 2. 包含用户问题和助手回答

- 3. 数据存储在 MongoDB 中

- 4. rewritten_query 仅在用户消息中有值，表示经过重写的查询语句

- 5. item_names 表示从查询中识别出的物品名称列表

### 1.5 清空历史会话接口

【接口名称】DELETE /history/{session_id} - 清空会话历史

【接口描述】删除指定会话的所有历史记录。此操作不可恢复，请谨慎使用。删除的是 MongoDB 中该 session_id 的所有记录，不会影响其他会话的数据。返回删除的记录数量。

【请求URL】/history/{session_id}

【请求方式】DELETE

【请求参数】

路径参数

| 参数名     | 类型   | 必填 | 说明   |
| ---------- | ------ | ---- | ------ |
| session_id | string | 是   | 会话ID |

请求示例

```bash
curl -X DELETE http://localhost:8001/history/abc-123-def
```

【响应数据结构】

| 字段名        | 类型    | 说明           |
| ------------- | ------- | -------------- |
| message       | string  | 操作结果消息   |
| deleted_count | integer | 删除的记录数量 |

【响应示例】

成功响应 (HTTP 200)

```json
{
  "message": "History cleared",
  "deleted_count": 15
}
```

【注意事项】

- 1. 【警告】此操作不可恢复，请谨慎使用

- 2. 删除的是 MongoDB 中该 session_id 的所有记录

- 3. 不会影响其他会话的数据

- 4. 如果会话不存在或删除的记录为 0，deleted_count 将返回 0

- 5. 建议在删除前提示用户确认操作

### 1.6 通用说明

#### 【CORS 配置】

- 允许所有来源访问（allow_origins: ["*"]）

- 允许所有方法和请求头

#### 【静态资源】

- 聊天页面挂载在 /chat 路径下

- 可从该路径访问前端 HTML 文件

#### 【错误处理】

- 所有接口在发生服务器错误时返回相应的 HTTP 状态码和错误信息

- 建议在客户端实现重试机制和错误提示

#### 【最佳实践】

- 会话管理: 首次使用时不传 session_id，系统会自动生成，后续请求携带该 ID

- 流式输出: 推荐使用流式模式以获得更好的用户体验

- 轮询策略: 查询任务状态时，建议间隔 1.5-2 秒

- 错误处理: 实现完善的错误处理和重试机制

- 资源清理: 流式连接使用后会自动清理，无需手动干预

### 1.7 典型使用流程

#### 【流式查询流程】

```mermaid
sequenceDiagram 
    participant Client as 客户端 
    participant Server as 服务端
    Client->>Server: POST /query (is_stream=true)
    Server-->>Client: 返回 task_id
    Client->>Server: GET /stream/{task_id}
    Server-->>Client: event: progress
    Server-->>Client: event: delta (多次)
    Server-->>Client: event: final
    Note over Server: 自动关闭连接
```

1. 客户端发送 POST /query (is_stream=true)

2. 服务端返回 task_id

3. 客户端连接 GET /stream/{task_id}

4. 服务端推送 progress 事件

5. 服务端多次推送 delta 事件（流式内容）

6. 服务端推送 final 事件（最终结果）

7. 服务端自动关闭连接

#### 【非流式查询流程】

```mermaid
sequenceDiagram 
    participant Client as 客户端 
    participant Server as 服务端
    Client->>Server: POST /query (is_stream=false)
    Note over Server: 同步处理查询
    Server-->>Client: 返回完整答案
```



1. 客户端发送 POST /query (is_stream=false)

2. 服务端同步处理查询

3. 服务端返回完整答案

#### 【会话历史管理流程】

```mermaid
sequenceDiagram 
    participant Client as 客户端 
    participant Server as 服务端
    Client->>Server: GET /history/{session_id}
    Server-->>Client: 返回历史记录

    Client->>Server: DELETE /history/{session_id}
    Server-->>Client: 返回删除数量
```

1. 客户端发送 GET /history/{session_id} 获取历史记录

2. 服务端返回历史记录列表

3. 客户端发送 DELETE /history/{session_id} 清空历史

4. 服务端返回删除数量



## 2. 前端接口定义

### 2.1 导入前端页面

- front/chat.html

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1.0" />
  <title>掌柜智库</title>
  <style>
    :root{
      --bg:#0f172a;
      --panel:rgba(30, 41, 59, 0.7);
      --text:#e2e8f0;
      --muted:#94a3b8;
      --brand:#38bdf8;
      --brand2:#818cf8;
      --bubble-user:linear-gradient(135deg, #38bdf8, #818cf8);
      --bubble-bot:rgba(15, 23, 42, 0.6);
      --border:rgba(255, 255, 255, 0.1);
      --shadow:0 25px 50px -12px rgba(0, 0, 0, 0.5);
    }
    *{box-sizing:border-box}
    body{
      margin:0;
      font-family: "Segoe UI", "Microsoft YaHei", system-ui, -apple-system, Arial, sans-serif;
      background-color: #0f172a;
      background-image: radial-gradient(circle at 15% 50%, rgba(56, 189, 248, 0.08) 0%, transparent 50%),
                        radial-gradient(circle at 85% 30%, rgba(129, 140, 248, 0.08) 0%, transparent 50%),
                        linear-gradient(to right, rgba(255, 255, 255, 0.02) 1px, transparent 1px),
                        linear-gradient(to bottom, rgba(255, 255, 255, 0.02) 1px, transparent 1px);
      background-size: 100% 100%, 100% 100%, 40px 40px, 40px 40px;
      color:var(--text);
      height:100vh;
      display:flex;
      justify-content:center;
      align-items:center;
      padding:18px;
    }
    .app{
      width:100%;
      max-width:980px;
      height:min(820px, 92vh);
      background:var(--panel);
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      border:1px solid var(--border);
      border-radius:16px;
      box-shadow:var(--shadow);
      overflow:hidden;
      display:flex;
      flex-direction:column;
    }
    .topbar{
      display:flex;
      align-items:center;
      gap:12px;
      padding:14px 18px;
      border-bottom:1px solid var(--border);
      background:rgba(15, 23, 42, 0.5);
    }
    .brand{
      display:flex;
      align-items:center;
      gap:10px;
      min-width:240px;
    }
    .logo{
      width:36px;height:36px;border-radius:10px;
      background:linear-gradient(135deg, var(--brand), var(--brand2));
      box-shadow:0 0 20px rgba(56, 189, 248, 0.4);
    }
    .title{
      display:flex;
      flex-direction:column;
      line-height:1.1;
    }
    .title strong{font-size:14px}
    .title span{font-size:12px;color:var(--muted);margin-top:3px}
    .top-actions{
      margin-left:auto;
      display:flex;
      gap:10px;
      align-items:center;
    }
    .pill{
      font-size:12px;
      color:var(--muted);
      border:1px solid var(--border);
      padding:6px 10px;
      border-radius:999px;
      background:rgba(15, 23, 42, 0.6);
    }
    .btn{
      border:none;
      background:linear-gradient(135deg, var(--brand), var(--brand2));
      color:#fff;
      padding:8px 12px;
      border-radius:10px;
      font-size:12px;
      cursor:pointer;
    }
    .btn:disabled{opacity:.6;cursor:not-allowed}

    .chat{
      flex:1;
      overflow:auto;
      padding:16px 14px 10px;
      background:rgba(15, 23, 42, 0.3);
    }
    .dayline{
      text-align:center;
      color:var(--muted);
      font-size:12px;
      margin:6px 0 14px;
    }
    .msg{
      display:flex;
      gap:10px;
      margin:10px 0;
      align-items:flex-end;
    }
    .msg.user{justify-content:flex-end}
    /* 关键：只让“消息内容容器”(排除头像)在 flex 中可伸缩，避免被压到“1 个字宽”导致竖排换行 */
    .msg > div:not(.avatar){
      flex:1;
      min-width:0;
    }
    .msg.user > div:not(.avatar){
      display:flex;
      flex-direction:column;
      align-items:flex-end;
    }
    .avatar{
      width:34px;height:34px;border-radius:10px;
      background:rgba(56, 189, 248, 0.15);
      display:flex;align-items:center;justify-content:center;
      font-size:14px;
      color:#94a3b8;
      flex:0 0 auto;
    }
    .avatar.bot{background:linear-gradient(135deg, rgba(56, 189, 248, 0.2), rgba(129, 140, 248, 0.2))}
    .bubble{
      max-width:min(720px, 76%);
      display:inline-block;
      border-radius:14px;
      padding:10px 12px;
      border:1px solid var(--border);
      background:var(--bubble-bot);
      position:relative;
      line-height:1.55;
      font-size:14px;
      white-space:pre-wrap;
      overflow-wrap: break-word;
      color:#e2e8f0;
    }
    .msg.user .bubble{
      background:var(--bubble-user);
      color:#fff;
      border-color:transparent;
    }
    .meta{
      font-size:11px;
      color:var(--muted);
      margin-top:6px;
    }
    .msg.user .meta{color:rgba(255,255,255,.85)}
    details.progress{
      margin-top:8px;
      border:1px dashed rgba(56, 189, 248, 0.3);
      border-radius:12px;
      padding:8px 10px;
      background:rgba(15, 23, 42, 0.4);
    }
    details.progress summary{
      cursor:pointer;
      user-select:none;
      color:var(--muted);
      font-size:12px;
    }
    .progress ul{margin:8px 0 0 18px;padding:0}
    .progress li{margin:4px 0;font-size:12px;color:#94a3b8}

    .answer-images{
      margin-top:10px;
      display:flex;
      flex-direction:column;
      gap:10px;
    }
    .answer-images img{
      display: block;
      max-width: min(100%, 600px);
      max-height: 600px;
      width: auto;
      height: auto;
      border-radius:12px;
      border:1px solid var(--border);
      box-shadow:0 10px 24px rgba(0, 0, 0, 0.3);
      background:rgba(15, 23, 42, 0.6);
    }
    .answer-images a{
      font-size:12px;
      color:var(--muted);
      text-decoration:none;
      word-break:break-all;
    }

    .typing{
      display:inline-flex;gap:6px;align-items:center;
    }
    .dot{
      width:7px;height:7px;border-radius:50%;
      background:#38bdf8;
      animation:bounce 1.2s infinite ease-in-out;
    }
    .dot:nth-child(2){animation-delay:.15s}
    .dot:nth-child(3){animation-delay:.3s}
    @keyframes bounce{
      0%,80%,100%{transform:translateY(0);opacity:.6}
      40%{transform:translateY(-5px);opacity:1}
    }

    .composer{
      border-top:1px solid var(--border);
      padding:12px 14px;
      display:flex;
      gap:10px;
      align-items:flex-end;
      background:rgba(15, 23, 42, 0.5);
    }
    textarea{
      flex:1;
      resize:none;
      min-height:44px;
      max-height:140px;
      padding:10px 12px;
      border-radius:12px;
      border:1px solid var(--border);
      outline:none;
      font-size:14px;
      line-height:1.5;
      background:rgba(15, 23, 42, 0.6);
      color:#e2e8f0;
    }
    textarea:focus{border-color:rgba(56, 189, 248, 0.6); box-shadow:0 0 0 3px rgba(56, 189, 248, 0.15)}
    textarea::placeholder{color:#64748b}
    .send{
      width:88px;
      height:44px;
      border:none;
      border-radius:12px;
      cursor:pointer;
      font-size:14px;
      color:#fff;
      background:linear-gradient(135deg, var(--brand), var(--brand2));
      box-shadow:0 0 15px rgba(56, 189, 248, 0.3);
    }
    .send:disabled{opacity:.6;cursor:not-allowed}
    .hint{
      padding:0 14px 12px;
      color:var(--muted);
      font-size:12px;
      background:transparent;
    }
    .kbd{
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
      border:1px solid var(--border);
      padding:1px 6px;
      border-radius:6px;
      background:rgba(15, 23, 42, 0.6);
      color:#94a3b8;
    }
  </style>
</head>
<body>
  <div class="app">
    <div class="topbar">
      <div class="brand">
        <div class="logo"></div>
        <div class="title">
          <strong>掌柜智库</strong>
          <span id="subTitle">在线 · 可查询知识库与联网信息</span>
        </div>
      </div>
      <div class="top-actions">
        <label style="font-size:12px;display:flex;align-items:center;gap:4px;cursor:pointer;user-select:none;color:var(--muted);margin-right:10px;">
          <input type="checkbox" id="streamToggle" checked> 流式输出
        </label>
        <button class="btn" id="btnClear">清空对话</button>
      </div>
    </div>

    <div class="chat" id="chat">
      <div class="dayline">今天</div>
      <div class="msg bot">
        <div class="avatar bot">问器</div>
        <div>
          <div class="bubble">你好，我是掌柜智库客服。你可以直接提问，我会在“阶段进度”里展示处理过程。</div>
          <div class="meta">提示：可以问“如何使用万用表测量电压？”</div>
        </div>
      </div>
    </div>

    <div class="composer">
      <textarea id="input" placeholder="请输入问题（Enter 发送，Shift+Enter 换行）"></textarea>
      <button class="send" id="send">发送</button>
    </div>
    <div class="hint">快捷键：<span class="kbd">Enter</span> 发送，<span class="kbd">Shift</span>+<span class="kbd">Enter</span> 换行</div>
  </div>

  <script>
    // 默认同源；如你把页面单独打开（file://），可改成 http://127.0.0.1:8001
    const API_BASE = `${location.protocol}//${location.host}`.includes('http') ? `${location.protocol}//${location.host}` : 'http://127.0.0.1:8001';
    const chatEl = document.getElementById('chat');
    const inputEl = document.getElementById('input');
    const sendBtn = document.getElementById('send');
    const btnClear = document.getElementById('btnClear');
    const streamToggle = document.getElementById('streamToggle');

    // Session ID Logic
    let sessionId = localStorage.getItem('kb_session_id');
    if (!sessionId) {
      sessionId = 'sess-' + Math.random().toString(36).slice(2) + Date.now().toString(36);
      localStorage.setItem('kb_session_id', sessionId);
    }

    function scrollToBottom(){
      chatEl.scrollTop = chatEl.scrollHeight;
    }
    function nowTime(){
      const d = new Date();
      return d.toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'});
    }
    function formatTime(ts){
      if(!ts) return nowTime();
      const d = new Date(Number(ts) * 1000);
      if(Number.isNaN(d.getTime())) return nowTime();
      return d.toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'});
    }
    function escapeHtml(str){
      return String(str)
        .replaceAll('&','&amp;')
        .replaceAll('<','&lt;')
        .replaceAll('>','&gt;')
        .replaceAll('"','&quot;')
        .replaceAll("'","&#039;");
    }

    function isImageUrl(url){
      // 增加宽松度，有些 url 可能后面跟了奇怪的参数
      // 只要包含 .jpg .png 等扩展名，且后面是 ? # 或 结束，或者被某些标点截断前
      // 简单判断：路径部分以图片后缀结尾
      try {
        const u = new URL(url);
        return /\.(png|jpe?g|gif|webp|bmp|svg)$/i.test(u.pathname);
      } catch (e) {
        // 如果 new URL 失败（比如相对路径或非法字符），退回正则匹配
        return /\.(png|jpe?g|gif|webp|bmp|svg)(\?|#|$)/i.test(url || '');
      }
    }

    function normalizeUrl(rawUrl){
      const s = String(rawUrl || '').trim();
      if(!s) return '';
      // 尽量保留原始 URL，但把空格编码，避免 img src 失败
      return s.replace(/\s/g, '%20');
    }

    function dedupeKeepOrder(arr){
      const seen = new Set();
      const out = [];
      for(const x of (Array.isArray(arr) ? arr : [])){
        const v = String(x || '');
        if(!v) continue;
        if(seen.has(v)) continue;
        seen.add(v);
        out.push(v);
      }
      return out;
    }

    function extractUrlsLoose(text){
      const s = String(text || '');
      // 简单正则提取：匹配 http/https 开头，直到遇到空白字符
      // [^\s] 包含中文、特殊符号等，直到遇到换行或空格
      const regex = /(https?:\/\/[^\s]+)/g;
      const matches = s.match(regex) || [];
      const urls = [];

      // 去除首尾标点
      const trimTailPunct = (u) => String(u || '').replace(/[)\]}'">，。,;；\]】）＞]+$/g, '');
      const trimHeadPunct = (u) => String(u || '').replace(/^[<([{'"]+|^[＜（【\[]+/g, '');

      for(const m of matches){
        let u = trimHeadPunct(trimTailPunct(m));
        // 简单清洗可能混入的结尾
        if(u) urls.push(u);
      }
      return dedupeKeepOrder(urls);
    }

    function parseImagesFromTextLoosely(text){
      const urls = extractUrlsLoose(text).filter(isImageUrl);
      return dedupeKeepOrder(urls);
    }

    function findLastImageMarkerIndex(raw){
      const s = String(raw || '');
      // 支持多种写法：【图片】、【 图片 】、[图片]、[ 图片 ]
      const re = /【\s*图片\s*】|\[\s*图片\s*\]/g;
      let m;
      let lastIdx = -1;
      let lastLen = 0;
      while((m = re.exec(s)) !== null){
        lastIdx = m.index;
        lastLen = m[0].length;
      }
      return { idx: lastIdx, len: lastLen };
    }

    function parseAnswerAndImages(text){
      const raw = String(text || '');
      const { idx, len } = findLastImageMarkerIndex(raw);
      if(idx === -1) return { text: raw, images: [] };

      const before = raw.slice(0, idx).trimEnd();
      const after = raw.slice(idx + len).trim();
      const urls = [];

      // 优先按“每行一个 URL”的方式解析，允许 URL 中包含空格
      const lines = after.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
      for(const line of lines){
        if(line.startsWith('http://') || line.startsWith('https://')){
          urls.push(line);
        }else{
          // 兼容同一行包含多个 URL 的情况
          const matches = extractUrlsLoose(line);
          for(const u of matches){
            urls.push(u);
          }
        }
      }

      // 去重保序 + 过滤图片链接
      const seen = new Set();
      const images = [];
      for(const u of urls){
        const normalized = normalizeUrl(u);
        if(!isImageUrl(normalized)) continue;
        if(seen.has(normalized)) continue;
        seen.add(normalized);
        images.push(normalized);
      }
      return { text: before, images };
    }

    function shouldShowImagesByAnswer(answerText){
      const t = String(answerText || '');
      // 常见“需要看图/见图/如下图”的表述
      const keywords = [
        '如图', '如下图', '见图', '见下图', '下图', '上图',
        '图片', '示意图', '结构图', '外观', '接线图', '电路图', '原理图', '安装图', '尺寸图', '截图'
      ];
      return keywords.some(k => t.includes(k));
    }

    function renderAnswerWithImages(containerEl, answerText, candidateImageUrls){
      const { text, images: imagesFromBlock } = parseAnswerAndImages(answerText);
      const candidates = Array.isArray(candidateImageUrls)
        ? candidateImageUrls.map(normalizeUrl).filter(isImageUrl)
        : [];
      const hasBlockImages = imagesFromBlock && imagesFromBlock.length > 0;

      // 使用宽松提取
      const looseImages = extractUrlsLoose(answerText).map(normalizeUrl).filter(isImageUrl);

      // 只要后端给了候选图片，就展示（避免答案没写“如图”但用户仍需要看图）
      // 或者从文本里提取到了图片 URL
      const shouldShow = hasBlockImages || (candidates.length > 0) || (looseImages.length > 0);

      // 优先级：Block 显式标记 > 后端候选 > 文本宽松提取
      // 注意：这里做个并集可能更好，防止漏掉
      const allImages = new Set([
          ...(hasBlockImages ? imagesFromBlock : []),
          ...candidates,
          ...looseImages
      ]);
      const images = Array.from(allImages);

      containerEl.textContent = '';

      if((text || '').trim().length > 0){
        const textEl = document.createElement('div');
        textEl.className = 'answer-text';
        textEl.textContent = text;
        containerEl.appendChild(textEl);
      }else{
        const textEl = document.createElement('div');
        textEl.className = 'answer-text';
        textEl.textContent = '（已完成，但未返回答案）';
        containerEl.appendChild(textEl);
      }

      if(images && images.length > 0){
        const imgWrap = document.createElement('div');
        imgWrap.className = 'answer-images';
        for(const url of images){
          const safeUrl = normalizeUrl(url);
          const img = document.createElement('img');
          img.loading = 'lazy';
          img.src = safeUrl;
          img.alt = '参考图片';
          img.referrerPolicy = 'no-referrer';
          img.addEventListener('error', () => {
            img.style.display = 'none';
          });
          imgWrap.appendChild(img);

          const link = document.createElement('a');
          link.href = safeUrl;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          link.textContent = url;
          imgWrap.appendChild(link);
        }
        containerEl.appendChild(imgWrap);
      }
    }

    function addUserMsg(text){
      const html = `
        <div class="msg user">
          <div>
            <div class="bubble">${escapeHtml(text)}</div>
            <div class="meta">${nowTime()}</div>
          </div>
          <div class="avatar">我</div>
        </div>
      `;
      chatEl.insertAdjacentHTML('beforeend', html);
      scrollToBottom();
    }

    function addUserMsgWithTime(text, ts){
      const html = `
        <div class="msg user">
          <div>
            <div class="bubble">${escapeHtml(text)}</div>
            <div class="meta">${formatTime(ts)}</div>
          </div>
          <div class="avatar">我</div>
        </div>
      `;
      chatEl.insertAdjacentHTML('beforeend', html);
      scrollToBottom();
    }

    function addBotMsgWithTime(text, ts, imageUrls){
      const id = 'bot-his-' + Math.random().toString(36).slice(2);
      const html = `
        <div class="msg bot" id="${id}">
          <div class="avatar bot">问器</div>
          <div>
            <div class="bubble"><div class="answer"></div></div>
            <div class="meta">${formatTime(ts)}</div>
          </div>
        </div>
      `;
      chatEl.insertAdjacentHTML('beforeend', html);
      const el = document.getElementById(id);
      if(el){
        const answerEl = el.querySelector('.answer');
        renderAnswerWithImages(answerEl, text || '', imageUrls || []);
      }
      scrollToBottom();
    }

    function addBotMsgSkeleton(){
      const id = 'bot-' + Math.random().toString(36).slice(2);
      const html = `
        <div class="msg bot" id="${id}">
          <div class="avatar bot">问器</div>
          <div style="min-width: 180px;">
            <div class="bubble">
              <span class="typing"><span class="dot"></span><span class="dot"></span><span class="dot"></span></span>
              <details class="progress" open>
                <summary>阶段进度（等待中）</summary>
                <ul></ul>
              </details>
            </div>
            <div class="meta">${nowTime()}</div>
          </div>
        </div>
      `;
      chatEl.insertAdjacentHTML('beforeend', html);
      scrollToBottom();
      return document.getElementById(id);
    }

    function renderProgress(botMsgEl, doneList, runningList, status){
      const details = botMsgEl.querySelector('details.progress');
      const summary = details.querySelector('summary');
      const ul = details.querySelector('ul');
      const done = Array.isArray(doneList) ? doneList : [];
      const running = Array.isArray(runningList) ? runningList : [];
      const totalDone = done.length;
      const totalRun = running.length;

      const statusMap = {
        'processing': '处理中',
        'completed': '已完成',
        'failed': '失败',
        'pending': '等待中',
      };
      const displayStatus = statusMap[status] || status || 'unknown';

      summary.textContent = `阶段进度（已完成${totalDone}，进行中${totalRun}，状态：${displayStatus}）`;

      const lines = [
        ...done.map(x => `✅ ${x}`),
        ...running.map(x => `⏳ ${x}`)
      ];
      ul.innerHTML = '';
      if(lines.length === 0){
        ul.insertAdjacentHTML('beforeend', '<li>暂无进度</li>');
      }else{
        for(const line of lines){
          ul.insertAdjacentHTML('beforeend', `<li>${escapeHtml(line)}</li>`);
        }
      }
    }

    function finalizeBotAnswer(botMsgEl, answer, error, imageUrls){
      const bubble = botMsgEl.querySelector('.bubble');
      const progress = botMsgEl.querySelector('details.progress');
      const err = (error || '').trim();

      if(err){
        const progressEl = progress ? progress : null;
        if(progressEl) {
            progressEl.remove();
            progressEl.removeAttribute('open');
        }
        bubble.textContent = '';
        const errEl = document.createElement('div');
        errEl.className = 'answer';
        errEl.textContent = `抱歉，本次处理失败：\n${err}`;
        bubble.appendChild(errEl);
        if(progressEl) bubble.appendChild(progressEl);
        return;
      }

      const progressEl = progress ? progress : null;
      if(progressEl) {
        progressEl.remove();
        progressEl.removeAttribute('open'); // 完成后自动收起
      }
      bubble.textContent = '';
      const answerEl = document.createElement('div');
      answerEl.className = 'answer';
      bubble.appendChild(answerEl);
      renderAnswerWithImages(answerEl, answer || '', imageUrls || []);
      if(progressEl) bubble.appendChild(progressEl);
    }

    async function loadHistory(){
      try{
        const res = await fetch(`${API_BASE}/history/${sessionId}`);
        if(!res.ok) return;
        const data = await res.json();
        const items = Array.isArray(data.items) ? data.items : [];
        if(items.length === 0) return;
        // 保留首条欢迎消息，其余先清空再渲染历史
        const nodes = Array.from(chatEl.querySelectorAll('.msg'));
        for(let i=1;i<nodes.length;i++) nodes[i].remove();
        for(const item of items){
          if(item.role === 'user'){
            addUserMsgWithTime(item.text || '', item.ts);
          }else{
            addBotMsgWithTime(item.text || '', item.ts, item.image_urls || []);
          }
        }
        scrollToBottom();
      }catch(_){}
    }

    async function submitQuery(text){
      const isStream = streamToggle.checked;
      const res = await fetch(`${API_BASE}/query`, {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({
          query: text,
          session_id: sessionId,
          is_stream: isStream
        })
      });
      if(!res.ok){
        const msg = await res.text();
        throw new Error(msg || '请求失败');
      }
      return await res.json();
    }

    async function poll(taskId, botMsgEl){
      const typing = botMsgEl.querySelector('.typing');
      const interval = setInterval(async () => {
        try{
          const res = await fetch(`${API_BASE}/status/${taskId}`);
          const data = await res.json();
          renderProgress(botMsgEl, data.done_list, data.running_list, data.status);

          if(data.status === 'completed'){
            if(typing) typing.remove();
            finalizeBotAnswer(botMsgEl, data.answer, data.error, data.image_urls || []);
            clearInterval(interval);
            sendBtn.disabled = false;
          }else if(data.status === 'failed'){
            if(typing) typing.remove();
            finalizeBotAnswer(botMsgEl, data.answer, data.error || 'failed', data.image_urls || []);
            clearInterval(interval);
            sendBtn.disabled = false;
          }
        }catch(e){
          // 轮询错误不立刻终止，让用户稍后重试
        }
      }, 1200);
    }

    async function onSend(){
      console.log('[perf] A onSend start', performance.now());
      const text = (inputEl.value || '').trim();
      if(!text) return;
      inputEl.value = '';
      addUserMsg(text);
      const botMsgEl = addBotMsgSkeleton();
      sendBtn.disabled = true;

      try{
        const isStream = streamToggle.checked;
        console.log('[perf] B submitQuery start', performance.now(), { isStream });
        const data = await submitQuery(text);
        console.log('[perf] B submitQuery end', performance.now(), data);

        // 渲染初始状态
        renderProgress(botMsgEl, [], [], 'pending');

        if (!isStream) {
          // 非流式：直接拿到结果
          // data: { session_id, answer, done_list, error, message }
          renderProgress(botMsgEl, data.done_list || [], [], 'completed');
          finalizeBotAnswer(botMsgEl, data.answer, data.error, data.image_urls || []);
          sendBtn.disabled = false;
          return;
        }

        // 流式：SSE
        const { task_id } = data;

        const bubble = botMsgEl.querySelector('.bubble');
        let answerEl = bubble.querySelector('.answer');
        if(!answerEl){
          answerEl = document.createElement('div');
          answerEl.className = 'answer';
          bubble.insertBefore(answerEl, bubble.firstChild);
        }

        const es = new EventSource(`${API_BASE}/stream/${task_id}`);
        console.log('[perf] C EventSource created', performance.now(), { task_id });
        let rawAnswerText = '';

        es.addEventListener('progress', (e) => {
          try{
            const d = JSON.parse(e.data || '{}');
            renderProgress(botMsgEl, d.done_list, d.running_list, d.status);
            // 当进度状态已完成时，提前结束“...”等待态
            if(d && d.status === 'completed'){
              const typing = botMsgEl.querySelector('.typing');
              if(typing) typing.remove();
              // 防止后端未发送 final 导致按钮一直禁用
              sendBtn.disabled = false;
            }
          }catch(_){}
        });

        es.addEventListener('delta', (e) => {
          try{
            const d = JSON.parse(e.data || '{}');
            const delta = d.delta || '';
            if(delta){
              rawAnswerText += delta;
              // 即使后端未发送 final，也尽可能在流式过程中渲染图片
              renderAnswerWithImages(answerEl, rawAnswerText, []);
              scrollToBottom();
            }
          }catch(_){}
        });

        // ★ 抽取公共方法：收到 final/final_answer 时，强制刷新进度 + 渲染答案
        function handleFinalEvent(e) {
          const typing = botMsgEl.querySelector('.typing');
          if(typing) typing.remove();

          // ★ 关键修复：强制把所有"进行中 ⏳"的节点标记为"已完成 ✅"
          // 原因：最后一条 progress 事件可能还没到就被 final 抢先了，
          // 导致"生成答案"等节点永远卡在 ⏳ 状态不变绿
          const details = botMsgEl.querySelector('details.progress');
          if(details){
            const ul = details.querySelector('ul');
            if(ul){
              const lis = ul.querySelectorAll('li');
              lis.forEach(li => {
                if(li.textContent.includes('⏳')){
                  li.textContent = li.textContent.replace('⏳', '✅');
                }
              });
            }
            // 更新 summary：全部完成
            const summary = details.querySelector('summary');
            if(summary){
              const totalDone = details.querySelectorAll('li').length;
              summary.textContent = `阶段进度（已完成${totalDone}，进行中0，状态：已完成）`;
            }
            // 收起进度条
            details.removeAttribute('open');
          }

          try{
            const d = JSON.parse(e.data || '{}');
            // 优先使用 final 包里的完整 answer，否则回退到流式拼接的文本
            const finalText = (d && typeof d.answer === 'string' && d.answer.trim().length > 0) ? d.answer : (rawAnswerText || answerEl.textContent || '');
            renderAnswerWithImages(answerEl, finalText, d.image_urls || []);
          }catch(_){}
          es.close();
          sendBtn.disabled = false;
        }

        es.addEventListener('final', handleFinalEvent);
        es.addEventListener('final_answer', handleFinalEvent);

        es.addEventListener('error', (e) => {
          const typing = botMsgEl.querySelector('.typing');
          if(typing) typing.remove();
          // 收起进度条
          const progress = botMsgEl.querySelector('details.progress');
          if(progress) progress.removeAttribute('open');

          try{
            const msg = e && e.data ? (JSON.parse(e.data).error || 'SSE 连接中断/失败') : 'SSE 连接中断/失败';
            rawAnswerText += `\n\n（错误：${msg}）`;
            renderAnswerWithImages(answerEl, rawAnswerText, []);
          }catch(_){
            rawAnswerText += `\n\n（错误：SSE 连接中断/失败）`;
            renderAnswerWithImages(answerEl, rawAnswerText, []);
          }
          es.close();
          sendBtn.disabled = false;
        });
      }catch(e){
        const bubble = botMsgEl.querySelector('.bubble');
        const progress = botMsgEl.querySelector('details.progress');
        const typing = botMsgEl.querySelector('.typing');
        if(typing) typing.remove();
        bubble.innerHTML = `请求失败：${escapeHtml(e.message || e)}\n\n` + progress.outerHTML;
        sendBtn.disabled = false;
      }
    }

    sendBtn.addEventListener('click', onSend);
    inputEl.addEventListener('keydown', (e) => {
      if(e.key === 'Enter' && !e.shiftKey){
        e.preventDefault();
        onSend();
      }
    });
    btnClear.addEventListener('click', async () => {
      if(!confirm('确定要清空当前会话的历史记录吗？这将无法恢复。')) return;

      try {
        const res = await fetch(`${API_BASE}/history/${sessionId}`, { method: 'DELETE' });
        if(!res.ok) {
           console.error("Failed to clear history backend, status:", res.status);
           alert('服务端清空失败，仅清空本地显示');
        }
      } catch(e) {
        console.error("Failed to clear history backend", e);
        alert('服务端清空失败，仅清空本地显示');
      }

      // 清空除首条欢迎消息外的内容
      const nodes = Array.from(chatEl.querySelectorAll('.msg'));
      for(let i=1;i<nodes.length;i++) nodes[i].remove();
      scrollToBottom();
    });

    loadHistory();
    setTimeout(() => inputEl.focus(), 200);
  </script>
</body>
</html>
```



### 2.2 定义api接口

- 创建`query_router.py`
- 基于**FastAPI**定义api接口

```python
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from knowledge.core.paths import get_front_page_dir

# 1. 创建FastAPI
app = FastAPI(description="", version="v1.0")

# 2. 跨域配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 3. 挂载静态文件
static_resource_page_dir = get_front_page_dir()
if static_resource_page_dir:
    app.mount("/chat", StaticFiles(directory=static_resource_page_dir))


@app.post("/query")
async def query():
    return {"message": "query api"}

@app.get("/stream/{task_id}")
async def stream(task_id:str):
    return {"message": f"stream,task_id={task_id}"}

@app.get("/status/{task_id}")
def get_task_status(task_id:str):
    return {"message": f"status,task_id={task_id}"}

@app.get("/history/{session_id}")
async def get_history(session_id: str, limit: int = 50):
    return {"message": f"history,session_id={session_id},limit={limit}"}

@app.delete("/history/{session_id}")
async def clear_chat_history(session_id: str):
    return {"message": f"clear chat history ,session_id={session_id}"}


if __name__ == "__main__":
    uvicorn.run(
        app=app,
        host="localhost",
        port=8001,
        log_level="info"
    )
```



## 3. 查询接口实现

查询接口业务流程时序图（非流式为例）：

![image-20260526105830272](imgs/image-20260526105830272.png)

### 3.1 QueryService业务实现

- 创建`query_service.py`，定义QueryService类，并完成所需的四个业务方法

  ```python
  import logging
  import uuid
  
  from knowledge.processor.query_process.main_graph import create_query_graph
  from knowledge.processor.query_process.state import QueryGraphState, graph_default_state
  from knowledge.utils.task_util import get_task_result
  
  class QueryService:
      @staticmethod
      def generate_session_id() -> str:
          return str(uuid.uuid4())
  
      @staticmethod
      def generate_task_id() -> str:
          return str(uuid.uuid4().hex[:12])
  
      def run_query_graph(self, session_id: str, task_id: str, query: str, is_stream: bool):
          # 初始化查询流程状态
          state: QueryGraphState = graph_default_state
          state["session_id"] = session_id
          state["task_id"] = task_id
          state["original_query"] = query
          state["is_stream"] = is_stream
          # 创建查询流程状态图
          graph = create_query_graph()
          # 执行查询流程
          try:
              result_state = graph.invoke(state)
          except Exception as e:
              logging.Logger.error(f"查询流程节点运行出现异常：{str(e)}")
  
      def get_task_result(self, task_id: str) -> str:
          return get_task_result(task_id=task_id, key="answer")
  ```

- 在`deps.py`中定义`get_query_service`方法，以获取**QueryService**实例

  ```python
  from functools import lru_cache
  
  from knowledge.services.query_service import QueryService
  from knowledge.services.upload_service import UploadService
  
  
  @lru_cache
  def get_upload_service():
      return UploadService()
  
  @lru_cache
  def get_query_service():
      return QueryService()
  ```

  

### 3.2 查询接口代码实现

- 定义查询流程相关的**Schema**：

  ```python
  # query_schema.py
  
  from typing import List, Dict
  from pydantic import BaseModel, Field
  
  """查询相关 Schema 定义"""
  
  from typing import Optional, List
  from pydantic import BaseModel, Field
  
  
  class QueryRequest(BaseModel):
      query: str = Field(..., description="查询内容")
      session_id: Optional[str] = Field(None, description="会话ID，不传则自动生成")
      is_stream: bool = Field(False, description="是否流式返回")
  
  
  class QueryResponse(BaseModel):
      message: str = Field(..., description="响应消息")
      session_id: str = Field(..., description="会话ID")
      answer: str = Field("", description="生成的答案")
  
  
  class StreamSubmitResponse(BaseModel):
      message: str = Field(..., description="响应消息")
      session_id: str = Field(..., description="会话ID")
      task_id: str = Field(..., description="任务ID，前端用此 ID 建立 SSE 连接")
  
  
  class HistoryItem(BaseModel):
      id: str = Field("", alias="_id")
      session_id: str = ""
      role: str = ""
      text: str = ""
      rewritten_query: str = ""
      item_names: List[str] = Field(default =  list)
      ts: Optional[float] = None
  
  
  class HistoryResponse(BaseModel):
      session_id: str
      items: List[HistoryItem]
  ```

- 接口代码实现：

  - 参数：**QueryRequest**
    - query  查询问题
    - session_id  会话ID
    - is_stream  是否流式输出
  - 处理：
    - 根据是否流式输出进行不同处理逻辑
  - 返回：**Union[StreamSubmitResponse, QueryResponse]**
    - 如果是流式输出，查询接口返回StreamSubmitResponse结构
    - 如果为非流式输出，查询接口则返回QueryResponse结构

  ```python
  @app.post("/query", response_model=Union[StreamSubmitResponse, QueryResponse])
  async def query(
          request: QueryRequest,
          background_tasks: BackgroundTasks,
          query_service: QueryService = Depends(get_query_service)
  ) -> Union[StreamSubmitResponse, QueryResponse]:
      # 1.获取前端请求中的session_id，如果session_id不存在，则生成一个session_id
      session_id = request.session_id
      if not session_id:
          session_id = query_service.generate_session_id()
      # 2.生成任务id
      task_id = query_service.generate_task_id()
  
      # 3.获取前端请求中是否流式输出参数
      is_stream = request.is_stream
      if is_stream:
          # 如果是流式调用，则先创建sse队列
          create_sse_queue(task_id)
  
          # 后台任务启动查询流程
          background_tasks.add_task(
              query_service.run_query_graph,
              session_id=session_id,
              task_id=task_id,
              query=request.query,
              is_stream=is_stream
          )
  
          # 返回结果
          return StreamSubmitResponse(
              message="查询请求已经提交",
              session_id=session_id,
              task_id=task_id
          )
      else:
          # 获取到调用当前async的事件循环对象
          event_loop = asyncio.get_event_loop()
          # 将函数放到事件循环中执行
          func_with_args = partial(
              query_service.run_query_graph,
              session_id,
              task_id,
              request.query,
              is_stream
          )
          await event_loop.run_in_executor(None,func_with_args)
          # 获取运行结果
          answer = query_service.get_task_result(task_id)
  
          return QueryResponse(
              message="查询请求已完成",
              session_id=session_id,
              answer=answer
          )
  ```



## 4. 流式输出接口实现

### 4.1 SSE与HTTP流程

| 非流式与流式                                          | SSE交互时序                                         |
| ----------------------------------------------------- | --------------------------------------------------- |
| <img src="imgs/6.前后端交互.jpg" style="zoom:50%;" /> | <img src="imgs/9.流式模式.jpg" style="zoom:50%;" /> |

**导入侧用轮询，查询侧用 SSE，为什么不统一？** 

导入流程耗时几十秒到几分钟，轮询间隔 1.5 秒足够；查询流程需要 LLM 逐字输出（几十毫秒一个 token），轮询无法满足实时性要求，必须用 SSE 长连接。

**为什么需要两次请求？** 

POST `/query` 是触发任务，GET `/stream/{task_id}` 是建立 SSE 长连接。分开是因为 POST 要立即返回 task_id，前端拿到 task_id 后才能建立 SSE 连接。

### 4.2 SSE 流式推送机制

**SSE (Server-Sent Events)** 是一种服务器向客户端推送数据的技术。

**为什么用 SSE？**

| 对比项     | 轮询               | WebSocket | SSE            |
| ---------- | ------------------ | --------- | -------------- |
| 实现复杂度 | 简单               | 复杂      | **简单**       |
| 服务器推送 | ❌ 需客户端反复请求 | ✅         | ✅              |
| 单向推送   | ❌                  | 双向      | ✅ **够用**     |
| 自动重连   | ❌                  | ❌         | ✅ **原生支持** |

> **一句话**：我们只需要服务器向客户端推送进度和答案，SSE 最简单、浏览器原生支持、自动重连。

#### SSE 事件类型

```python
class SSEEvent:
    PROGRESS = "progress"   # 任务节点进度
    DELTA = "delta"         # LLM 流式输出增量
    FINAL = "final"         # 最终完整答案
```

#### 消息格式

```
event: ready
data: {}

event: progress
data: {"status":"processing","done_list":["确认问题产品"],"running_list":["切片搜索"]}

event: delta
data: {"delta":"根据"}

event: delta
data: {"delta":"参考内容"}

event: delta
data: {"delta":"根据参考内容，万用表测量电压的步骤..."}

event: final
data: {}

event: progress
data: {"status":"completed","done_list":["确认问题产品","切片搜索",...],"running_list":[]}
```



> **为什么 sse_generator 用 `run_in_executor`？** `stream_queue.get` 是阻塞操作，直接在 async 函数中调用会卡死整个 FastAPI 事件循环。`run_in_executor` 把阻塞操作扔到线程池。

> queue.Queue.get() 是一个同步阻塞方法。如果在异步代码中直接调用，会阻塞整个事件循环。
>
> 使用 run_in_executor 把这个阻塞操作放到线程池中执行，避免阻塞事件循环，同时保持异步代码的流畅性。
>
> **为什么设 1 秒超时？** 不设超时则 `get` 无限等待，客户端断开了也检测不到。1 秒超时后回到循环顶部检查 `is_disconnected()`，及时退出。

#### 任务追踪

| 模块            | 职责                              | 依赖                        |
| --------------- | --------------------------------- | --------------------------- |
| `task_utils.py` | 纯状态管理（增删查）              | 无外部依赖                  |
| `sse_utils.py`  | 纯 SSE 队列和推送                 | 无外部依赖                  |
| `BaseNode`      | 编排两者：状态更新 + 判断是否推送 | 依赖 task_utils + sse_utils |

`task_utils` 不知道 SSE 的存在，导入侧完全不受影响。

> **每次推送全量快照而非增量**：`done_list` 和 `running_list` 每次都完整推送，前端直接覆盖渲染。即使中间某条 progress 丢了，下一条也能正确显示。

### 4.3 前端关键代码

**Session ID 管理**：页面加载时生成一次，所有消息复用：

```javascript
let sessionId = localStorage.getItem('kb_session_id');
if (!sessionId) {
    sessionId = 'sess-' + Math.random().toString(36).slice(2) + Date.now().toString(36);
    localStorage.setItem('kb_session_id', sessionId);
}
```

**流式模式 SSE 事件处理**：

```javascript
const { task_id } = data;
const es = new EventSource(`${API_BASE}/stream/${task_id}`);

// progress 事件：更新进度条 + 兜底启用按钮
es.addEventListener('progress', (e) => {
    const d = JSON.parse(e.data || '{}');
    renderProgress(botMsgEl, d.done_list, d.running_list, d.status);
    if (d && d.status === 'completed') {
        sendBtn.disabled = false;  
    }
});

// delta 事件：逐字渲染答案
es.addEventListener('delta', (e) => {
    const d = JSON.parse(e.data || '{}');
    if (d.delta) {
        rawAnswerText += d.delta;
        renderAnswerWithImages(answerEl, rawAnswerText, []);
        scrollToBottom();
    }
});

// final 事件：渲染完整答案 + 关闭连接（正常出口）
es.addEventListener('final', (e) => {
    const d = JSON.parse(e.data || '{}');
    renderAnswerWithImages(answerEl, d.answer || rawAnswerText, d.image_urls || []);
    es.close();               // 关闭 SSE 连接
    sendBtn.disabled = false;  // 启用发送按钮
});
```

### 4.4 SSE接口代码实现

- `query_router.py`

  ```python
  from fastapi.responses import StreamingResponse
  ```

  ```python
  @app.get("/stream/{task_id}")
  async def stream(
          task_id: str,
          request: Request
  ):
      return StreamingResponse(
          content=sse_generator(task_id,request),
          media_type="text/event-stream"
      )
  ```

- `sse_util.py`

  ```python
  def _sse_pack(event: str, data: Dict[str, Any]) -> str:
      """打包 SSE 消息格式"""
      payload = json.dumps(data, ensure_ascii=False)
      return f"event: {event}\ndata: {payload}\n\n"
  
  async def sse_generator(task_id: str, request: Request) -> AsyncGenerator:
      # 1. 根据任务id 获取任务队列对象
      sse_queue = _task_stream.get(task_id)
      # 2. 校验
      if sse_queue is None:
          return
      loop = asyncio.get_event_loop()
      # 3. 让当前线程一直从队列中获取数据
      try:
          while True:
              # 3.1 判断前端sse连接是否关闭（主动探测）--->FastApI:可以感知到：request
              if await request.is_disconnected():
                  return
              try:
                  # 3.2 从队列中获取: 超时时间1s，如果超时为获取队列数据则抛出异常
                  msg = await loop.run_in_executor(None, sse_queue.get, True, 1)
                  # 3.3 获取事件类型
                  event_type = msg.get('event')
                  # 3.4 获取事件数据
                  event_data = msg.get('data')
                  # 3.5 打包返回
                  yield _sse_pack(event_type, event_data)  # 打包并且通过yield返回
              except queue.Empty:
                  logging.info(f"队列为空...请稍等")
                  continue
      except  (ConnectionResetError, BrokenPipeError) as e:
          # 客户端中断 关闭了窗口或者浏览器
          return
      except asyncio.CancelledError:
          # 服务端中断 协程被取消 重新抛出，让外层知道它被成功取消()
          raise
      finally:
          remove_sse_queue(task_id)
  ```

- `base.py` 节点执行过程推送

  | ![image-20260526131546858](imgs/image-20260526131546858.png) |
  | ------------------------------------------------------------ |
  | ![image-20260526131756807](imgs/image-20260526131756807.png) |

  ```python
  """查询流程节点基类
  
  定义统一的节点接口规范，提供通用功能。
  """
  from abc import ABC, abstractmethod
  from typing import TypeVar, Optional
  import logging
  from knowledge.processor.query_process.config import QueryConfig, get_config
  from knowledge.processor.query_process.exceptions import QueryProcessError
  from knowledge.utils.task_util import add_running_task, add_done_task, get_task_status, get_running_task_list, \
      get_done_task_list
  from knowledge.utils.sse_util import push_sse_event, SSEEvent
  
  T = TypeVar("T")  # 泛型状态类型
  
  
  class BaseNode(ABC):
      """查询流程节点基类。
  
      所有节点类都应继承此基类，实现 process 方法。
      基类提供统一的日志、任务追踪和错误处理。
  
      Attributes:
          name: 节点名称，子类应覆盖。
          config: 配置对象。
          logger: 日志记录器。
  
      Example:
          >>> class MyNode(BaseNode):
          ...     name = "my_node"
          ...
          ...     def process(self, state):
          ...         # 实现具体逻辑
          ...         return state
          ...
          >>> # 作为 LangGraph 节点使用
          >>> node = MyNode()
          >>> workflow.add_node("my_node", node)
      """
  
      name: str = "base_node"
  
      def __init__(self, config: Optional[QueryConfig] = None):
          """初始化节点。
  
          Args:
              config: 配置对象，默认使用全局配置。
          """
          self.config = config or get_config()
          self.logger = logging.getLogger(f"query.{self.name}")
  
      def __call__(self, state: T) -> T:
          """节点执行入口。
  
          LangGraph 调用节点时会调用此方法。
          提供统一的日志输出、任务追踪和异常处理。
  
          Args:
              state: 图状态字典。
  
          Returns:
              更新后的状态字典。
  
          Raises:
              QueryProcessError: 节点执行失败时抛出。
          """
          is_stream = state.get('is_stream')
          task_id = state.get('task_id')
          try:
              self.logger.info(f"--- {self.name} 开始 ---")
  
              if task_id:
                  add_running_task(task_id, self.name)  # 当前正准备执行的节点加入
                  # 如果是流式
                  if is_stream:
                      self._push_progress(task_id)
  
              result = self.process(state)
              if task_id:
                  add_done_task(task_id, self.name)  # 当前正准备执行的节点加入
                  # 如果是流式
                  if is_stream:
                      self._push_progress(task_id)
  
              self.logger.info(f"--- {self.name} 完成 ---")
              return result
          except Exception as e:
              self.logger.error(f"{self.name} 执行失败: {e}")
              raise QueryProcessError(
                  message=str(e),
                  node_name=self.name,
                  cause=e
              )
  
      @abstractmethod
      def process(self, state: T) -> T:
          """节点核心处理逻辑。
  
          子类必须实现此方法。
  
          Args:
              state: 图状态字典。
  
          Returns:
              更新后的状态字典。
          """
          pass
  
      def log_step(self, step_name: str, message: str = ""):
          """记录步骤日志。
  
          Args:
              step_name: 步骤名称。
              message: 附加信息。
          """
          log_msg = f"[{step_name}]"
          if message:
              log_msg += f" {message}"
          self.logger.info(log_msg)
  
      def _push_progress(self, task_id):
          """
          推送节点的进度(全量推所有进度)
          """
          push_sse_event(
              task_id=task_id,
              event=SSEEvent.PROGRESS,
              data={
                  "status": get_task_status(task_id),
                  "done_list": get_done_task_list(task_id),
                  "running_list": get_running_task_list(task_id),
              }
          )
  
  def setup_logging(level: int = logging.INFO):
      """配置查询流程日志。
  
      Args:
          level: 日志级别，默认 INFO。
      """
      logging.basicConfig(
          level=level,
          format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
          datefmt='%Y-%m-%d %H:%M:%S'
      )
  ```

  

## 5. 总结

### 5.1 代码构建步骤回顾

| 步骤   | 内容                                                    | 涉及文件                                     |
| ------ | ------------------------------------------------------- | -------------------------------------------- |
| 第一步 | 骨架：主流程 + 提示词组装 + 非流式生成                  | answer_output.py                             |
| 第二步 | +流式生成 + FINAL 推送 + 已有答案处理                   | answer_output.py                             |
| 第三步 | +历史对话格式化 + MongoDB 写入 + item_name_confirm 改造 | answer_output.py + item_name_confirm_node.py |
| 第四步 | Schema + Service + Router + BaseNode + task_utils       | 6 个新文件                                   |

### 5.2 设计要点

1. **职责分离**
   - `item_name_confirm_node` 只读 MongoDB（查历史 + 回填）
   - `answer_output` 统一写 MongoDB（用户问题 + 助手回答）
   - 查询侧架构与导入侧完全对称（Router/Schema/Service/Deps）

2. **SSE 推送三层解耦**
   - `task_utils` 管状态，不知道 SSE 存在
   - `sse_utils` 管推送，不知道任务状态存在
   - `BaseNode` 是唯一知道两者的地方，负责协调

3. **并行节点只返回自己修改的字段**
   - `return state` 会导致多个并行节点同时写共享字段
   - 正确做法是 `return {"my_field": my_value}`

4. **session_id 和 task_id 各司其职**
   - `session_id` 跟随浏览器标签页生命周期，多轮对话共享
   - `task_id` 跟随单次提问生命周期，用完即弃
   - MongoDB 历史用 `session_id` 存，任务状态和 SSE 队列用 `task_id` 管





## 6. 总链路执行流程图

### 6.1 完整系统交互流程

![](imgs/11查询完整流程图.jpg)

### 6.2 关键数据流转

<img src="imgs/12.关键数据流转.jpg" style="zoom:67%;" />

### 6.3 时序图（用户单次查询）

<img src="imgs/13.单次查询完整时序.jpg" style="zoom: 67%;" />

### 6.4 模块职责边界

![](imgs/14.各模块职责边界.jpg)

### 6.5 SSE 事件生命周期

![](imgs/15.sse完整生命周期.jpg)



