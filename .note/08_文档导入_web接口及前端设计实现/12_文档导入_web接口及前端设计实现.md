# 文件导入web接口及前端实现

## 1.Web交互设计

![image-20260608092202035](imgs/image-20260608092202035.png)

### 1.1 视图层

为用户提供文档导入的界面（Web）：

- 上传文件
- 查看文档导入执行的进度

### 1.2 API层

提供用户请求的接口，实现与用户之间的交互：

- 请求
- 响应

### 1.3 业务逻辑层

处理接口接收的数据，启动导入流程的状态图

### 1.4 Processor层

文档导入流程的各个节点

## 2. 接口设计

### 2.1 文件上传接口

> 上传文件到系统，系统会将文件保存到临时目录并上传到MinIO，然后启动后台导入任务。

**请求方式**  POST

**请求路径**  /upload

**请求参数**

| 参数名 | 类型       | 必填 | 说明                                        |
| :----- | :--------- | :--- | :------------------------------------------ |
| file   | UploadFile | 必填 | 要上传的文件（支持multipart/form-data格式） |

**请求示例**

```
POST /upload Content-Type: multipart/form-data; boundary=----WebKitFormBoundary ------WebKitFormBoundary Content-Disposition: form-data; name="file"; filename="知识库文档.pdf" Content-Type: application/pdf [文件二进制数据] ------WebKitFormBoundary--
```

**响应参数**

| 参数名  | 类型   | 说明                                   |
| :------ | :----- | :------------------------------------- |
| message | string | 响应消息，格式："{文件名}文件上传成功" |
| task_id | string | 任务ID，用于后续查询任务状态           |

**响应示例**

```json
{ 
    "message": "知识库文档.pdf文件上传成功", 
 	"task_id": "550e8400-e29b-41d4-a716-446655440000" 
}
```



### 2.2 查询任务状态

> 查询上传任务的执行情况，包括任务状态、已完成节点列表、正在运行节点列表、各节点耗时等信息。 建议轮询时间间隔：1.5秒以上（性能和实时性之间的平衡）。

**请求方式**  GET 

**请求路径**  /status/{task_id}

**路径参数**

| 参数名  | 类型   | 必填 | 说明                              |
| :------ | :----- | :--- | :-------------------------------- |
| task_id | string | 必填 | 任务ID（从/upload接口响应中获取） |

**请求示例**

```
GET /status/550e8400-e29b-41d4-a716-446655440000
```

**响应参数**

| 参数名       | 类型          | 说明                                         |
| :----------- | :------------ | :------------------------------------------- |
| status       | string        | 任务状态（pending/running/completed/failed） |
| done_list    | array[string] | 已完成节点列表                               |
| running_list | array[string] | 正在运行节点列表                             |
| durations    | object        | 各节点耗时（秒），格式：{"节点名": 耗时}     |

**响应示例**

```json
{ 
    "status": "running", 
    "done_list": [ "MDImgNode", "DocumentSpliterNode" ], 
    "running_list": [ "ItemNameRecognitionNode" ], 
    "durations": { "MDImgNode": 2.5, "DocumentSpliterNode": 1.8} 
}
```

**任务状态说明**

| 状态      | 说明         |
| :-------- | :----------- |
| pending   | 任务待执行   |
| running   | 任务执行中   |
| completed | 任务已完成   |
| failed    | 任务执行失败 |





## 3. 创建API接口

> 基于FastAPI + Uvicorn提供web接口

1. 安装fastapi和uvicorn

   ```
   pip install fastapi
   pip install uvicorn
   ```

2. 在`./knowledge/api`下创建`import_router.py`

3. 在`import_router.py`导入fastapi和uvicorn

   ```python
   import uvicorn
   from fastapi import FastAPI
   ```

4. 创建FastAPI实例，定义文档导入所需的api接口

   ```python
   import uvicorn
   from fastapi import FastAPI
   
   # 1.创建FastAPI
   app = FastAPI(description="掌柜智库—文档导入",version="v1.0")
   
   # 2.定义文件上传API
   @app.post("/upload")
   def upload_file():
       return {"msg": "upload_file!"}
   
   # 3.定义任务状态查询API
   @app.get("/status/{task_id}")
   def get_task_status(task_id:str):
       print(task_id)
       return {"msg": "get_task_status!"}
   
   # 4.启动服务
   if __name__ == "__main__":
       uvicorn.run(
           app=app,
           host="localhost",
           port=8000,
           log_level="info"
       )
   ```

## 4. Pydantic

> Pydantic 是一个强大的 Python 数据验证和设置管理库

导入模块

```python
from pydantic import BaseModel,Field
```

使用示例

```python
from pydantic import BaseModel,Field

class Student(BaseModel):
    name: str = Field(..., title="姓名", description="学生姓名")
    age: int = Field(..., title="年龄", description="学生年龄")
    score: float = Field( default=0.0,title="分数", description="学生分数")
        

# 创建对象
s = Student(name="张三", age=18, score=90.5)
print(s)
print(type(s))
print("~"*80)

# 转换成字典
print(s.model_dump())
print(type(s.model_dump()))
print("~"*80)

# 转换成json
print(s.model_dump_json())
print(type(s.model_dump_json()))
print("~"*80)

# 自动类型转换
s2 = Student(name="张三", age="18", score="90.5")
print(s2.age,type(s2.age))
print(s2.score,type(s2.score))
print("~"*80)

# 类型转换失败，直接报错
# s3 = Student(name="张三", age="abc", score="90.5")

# 缺少必填字段报错
# s4 = Student(age="18", score="90.5")

# 多余字段自动丢弃
s5 = Student(name="张三", age="18", score="90.5", height=180)
print(s5.model_dump())
print("~"*80)

# 字典解包创建对象
data = {
    "name": "张三",
    "age": 18,
    "score": 90.5
}
s6 = Student(**data)
print(s6.model_dump())
print("~"*80)
```

## 5. CORS跨域处理

### 1. 什么是跨域？

先理解一个前提：浏览器地址栏里的地址，就是当前页面的**"源"（Origin）**。页面里的 JS 代码发起请求时，浏览器会拿请求目标的地址和这个"源"做对比。

"源"由三部分组成：

```
http://       127.0.0.1      :8000
──────   ─────       ─────
  协议           域名           端口

这三部分合在一起就是"源"
```

浏览器的规则很简单：

```
协议、域名、端口 三个都一样  →  同源  →  放行，JS 正常拿到响应
任何一个不同               →  跨域  →  拦截，JS 拿不到响应
```

举个具体的例子。假设你在浏览器地址栏打开了 `http://127.0.0.1:8000/import`，页面加载后 JS 代码发起请求

![image-20260605200327323](imgs/image-20260605200327323.png)

| 场景 | 目标地址                                                     | 判断         | 结果           |
| ---- | ------------------------------------------------------------ | ------------ | -------------- |
| 1    | [`http://127.0.0.1:8000/upload`](http://127.0.0.1:8000/upload) | 完全一样     | ✅ **同源放行** |
| 2    | [`http://127.0.0.1:8000/status`](http://127.0.0.1:8000/status) | 完全一样     | ✅ **同源放行** |
| 3    | [`http://localhost:8000/upload`](http://localhost:8000/upload) | **域名不同** | ❌ **跨域拦截** |
| 4    | [`http://127.0.0.1:9000/upload`](http://127.0.0.1:9000/upload) | **端口不同** | ❌ **跨域拦截** |
| 5    | [`https://127.0.0.1:8000/upload`](https://127.0.0.1:8000/upload) | **协议不同** | ❌ **跨域拦截** |

**注意：** `127.0.0.1` 和 `localhost` 虽然指向同一台机器，但浏览器把它们当作不同的域名，也会跨域。



### 2. 跨域是谁在拦截？

很多人以为跨域是服务端拒绝了请求，其实不是。**跨域拦截发生在浏览器端**，服务端根本不知道有跨域这回事：

![image-20260605195946546](imgs/image-20260605195946546.png)

所以跨域问题的本质是：**服务端的响应头里缺少"允许跨域"的标记，浏览器看不到这个标记就不让 JS 读取响应。**

### 3. 当前项目会跨域吗？

**不会。** 因为页面和 API 都在同一个 FastAPI 服务上：

```
浏览器打开:  http://127.0.0.1:8000/import     ← FastAPI 返回 import.html
页面的源:    http://127.0.0.1:8000

JS 请求:     http://127.0.0.1:8000/upload      ← 和源一样 → 同源 ✓
JS 请求:     http://127.0.0.1:8000/status/xxx   ← 和源一样 → 同源 ✓

所有请求都是同源的 → 不存在跨域 → 不需要 CORS 配置也能正常工作
```

那什么时候才会跨域？如果前后端分离部署：

```
【前后端分离 —— 跨域】

前端（VS Code Live Server）:  http://localhost:5500/import.html
后端（FastAPI）:              http://localhost:8000/upload

端口不一样（5500 vs 8000）→ 跨域 → 浏览器拦截
```

### 4. 怎么解决跨域？

通过 FastAPI 的 `CORSMiddleware` 中间件，让服务端的**响应头**带上"允许跨域"的标记。

**默认行为：** `CORSMiddleware` 的默认参数非常保守——几乎什么都不允许。所以你需要显式地启用特定的源、方法或请求头，浏览器才能在跨域上下文中正常工作。

核心配置项：

- **allow_origins — 允许跨域请求的源列表**
  - 类型：`list[str]`
  - 作用：白名单，精确匹配 Origin 头部
  - 示例：`["`[`https://example.org`](https://example.org)`", "`[`http://localhost:5500`](http://localhost:5500)`"]`
  - 用 `["*"]` 表示允许任何源（仅 credentials=False 时可用）

- **allow_origin_regex — 用正则表达式匹配允许的源**
  - 类型：`str | None`
  - 作用：灵活匹配，适合多子域名等场景
  - 示例：`"https://.*\.example\.org"` 匹配所有 example.org 子域名

- **allow_methods — 允许的 HTTP 方法列表**
  - 类型：`list[str]`
  - 默认值：`["GET"]`
  - 用 `["*"]` 允许所有标准方法（GET / POST / PUT / DELETE / OPTIONS 等）
  - 注意：浏览器发预检请求时只问 OPTIONS + 实际方法

- **allow_headers — 允许的请求头列表**
  - 类型：`list[str]`
  - 默认值：`[]`（部分头在简单请求中总是允许，如 Accept / Content-Type 等）
  - 用 `["*"]` 允许所有请求头

- **allow_credentials — 是否允许携带 Cookie / Authorization**
  - 类型：`bool`
  - 默认值：`False`
  - ⚠️ 设为 True 时，前三个参数不能用 `["\*"]`，必须明确指定源



**⚠ 重要约束：`allow_credentials=True` 是不能用通配符 `\*`**

这是浏览器的安全规范，不是 FastAPI 的限制。当需要携带 Cookie 或 Authorization 头时，必须明确列出允许的源、方法和请求头：

导入模块：

```typescript
from fastapi.middleware.cors import CORSMiddleware
```

示例代码：

```python
# ✕ 错误写法：credentials=True 和 * 不能同时用
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # ← 和 credentials=True 冲突
    allow_credentials=True,
    allow_methods=["*"],          # ← 和 credentials=True 冲突
    allow_headers=["*"],          # ← 和 credentials=True 冲突
)

# ✓ 正确写法一：需要 credentials 时，明确指定
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)

# ✓ 正确写法二：不需要 credentials 时，可以用 *
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,      # ← 默认值，可以省略
    allow_methods=["*"],
    allow_headers=["*"],
)
```



加上之后，服务端返回的每个响应都会多几个头：

```
加之前的响应头:
    Content-Type: application/json
    （没有任何跨域相关的头）

  加之后的响应头:
    Content-Type: application/json
    Access-Control-Allow-Origin: *          ← 新增：允许任意源
    Access-Control-Allow-Methods: *         ← 新增：允许任意方法
    Access-Control-Allow-Headers: *         ← 新增：允许任意请求头
```

浏览器看到 `Access-Control-Allow-Origin: *` 就会放行，JS 正常拿到响应数据。

配置前后对比：

<img src="imgs/CORS配置前后对比-1779461741040.jpg" style="zoom:60%;" />



### 5. 当前项目不跨域，为什么还是加上了？

虽然当前不需要，但提前加上是一种**防御性编程**——花 5 行代码，避免未来踩坑：

| 未来可能的场景                                     | 不加 CORS 会怎样                                            |
| -------------------------------------------------- | ----------------------------------------------------------- |
| 开发时用 VS Code Live Server打开 HTML 单独调试前端 | 页面在 5500 端口，后端在 8000，所有请求被拦截，无法调试     |
| 前后端分离部署（前端交给专业前端团队）             | 前端部署 Nginx80 端口，后端占用 8000 端口，用户访问直接报错 |
| 同事 / 第三方系统调用你的 API                      | 外部页面无法正常调用接口                                    |

这几行代码对当前项目没有任何副作用（同源请求不受 CORS 配置影响），但在上述场景发生时可以直接用，不用再回来排查"为什么请求发了但前端拿不到数据"。



## 6. 挂载静态资源

### 1. 创建静态html页面

创建文件导入的静态html页面

```html
<!-- ./knowledge/front/import.html -->

<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>文件导入服务</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 0;
            padding: 20px;
            display: flex;
            justify-content: center;
            min-height: 100vh;
            /* 科技感背景 */
            background-color: #0f172a;
            background-image: radial-gradient(circle at 15% 50%, rgba(56, 189, 248, 0.08) 0%, transparent 50%),
            radial-gradient(circle at 85% 30%, rgba(129, 140, 248, 0.08) 0%, transparent 50%),
            linear-gradient(to right, rgba(255, 255, 255, 0.02) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(255, 255, 255, 0.02) 1px, transparent 1px);
            background-size: 100% 100%, 100% 100%, 40px 40px, 40px 40px;
        }

        .container {
            width: 100%;
            max-width: 800px;
            background: rgba(30, 41, 59, 0.7);
            backdrop-filter: blur(10px);
            -webkit-backdrop-filter: blur(10px);
            padding: 30px;
            border-radius: 16px;
            border: 1px solid rgba(255, 255, 255, 0.1);
            box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.5);
            color: #e2e8f0;
        }

        h1 {
            color: #f8fafc;
            text-align: center;
            margin-bottom: 30px;
            font-weight: 600;
            letter-spacing: 1px;
            text-shadow: 0 0 20px rgba(56, 189, 248, 0.4);
        }

        .upload-area {
            border: 2px dashed rgba(56, 189, 248, 0.4);
            background: rgba(15, 23, 42, 0.4);
            border-radius: 12px;
            padding: 40px;
            text-align: center;
            cursor: pointer;
            transition: all 0.3s ease;
            margin-bottom: 20px;
            position: relative;
            overflow: hidden;
        }

        .upload-area:hover {
            border-color: #38bdf8;
            background: rgba(56, 189, 248, 0.05);
            box-shadow: inset 0 0 20px rgba(56, 189, 248, 0.1);
        }

        .upload-icon {
            font-size: 48px;
            margin-bottom: 15px;
            filter: drop-shadow(0 0 10px rgba(56, 189, 248, 0.5));
        }

        .upload-text {
            color: #94a3b8;
            font-size: 16px;
        }

        .file-input {
            display: none;
        }

        .file-list {
            margin-top: 30px;
            display: flex;
            flex-direction: column;
            gap: 15px;
        }

        .file-item {
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid rgba(255, 255, 255, 0.05);
            border-radius: 12px;
            padding: 20px;
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }

        .file-item:hover {
            transform: translateY(-2px);
            box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.3);
            border-color: rgba(56, 189, 248, 0.3);
        }

        .file-info {
            display: flex;
            flex-direction: column;
            flex: 1;
            margin-right: 20px;
        }

        .file-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 12px;
        }

        .file-name {
            font-weight: 600;
            color: #f1f5f9;
            font-size: 16px;
        }

        .file-size {
            font-size: 13px;
            color: #64748b;
        }

        .status-badge {
            padding: 6px 14px;
            border-radius: 20px;
            font-size: 13px;
            font-weight: 600;
            color: white;
            min-width: 80px;
            text-align: center;
            letter-spacing: 0.5px;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
        }

        .status-uploading {
            background: linear-gradient(135deg, #f59e0b, #d97706);
        }

        .status-processing {
            background: linear-gradient(135deg, #3b82f6, #2563eb);
        }

        .status-completed {
            background: linear-gradient(135deg, #10b981, #059669);
        }

        .status-error {
            background: linear-gradient(135deg, #ef4444, #dc2626);
        }

        .progress-wrapper {
            margin-top: 8px;
            display: none;
        }

        .progress-bar-container {
            width: 100%;
            height: 6px;
            background-color: rgba(15, 23, 42, 0.8);
            border-radius: 3px;
            overflow: hidden;
            box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.5);
            position: relative;
        }

        .progress-bar {
            height: 100%;
            width: 0%;
            border-radius: 3px;
            transition: width 0.4s cubic-bezier(0.4, 0, 0.2, 1), background-color 0.4s;
            position: relative;
            overflow: hidden;
        }

        .progress-bar::after {
            content: "";
            position: absolute;
            top: 0;
            left: 0;
            bottom: 0;
            right: 0;
            background: linear-gradient(
                    90deg,
                    rgba(255, 255, 255, 0) 0%,
                    rgba(255, 255, 255, 0.2) 50%,
                    rgba(255, 255, 255, 0) 100%
            );
            animation: shimmer 2s infinite;
        }

        @keyframes shimmer {
            0% {
                transform: translateX(-100%);
            }
            100% {
                transform: translateX(100%);
            }
        }

        .progress-text {
            font-size: 12px;
            color: #94a3b8;
            margin-top: 6px;
            text-align: right;
            font-variant-numeric: tabular-nums;
        }

        .log-details {
            margin-top: 15px;
            font-size: 13px;
            color: #cbd5e1;
            background: linear-gradient(135deg, rgba(15, 23, 42, 0.6), rgba(30, 41, 59, 0.4));
            border-radius: 12px;
            padding: 16px 18px;
            border: 1px solid rgba(56, 189, 248, 0.1);
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.03);
        }

        .log-details summary {
            cursor: pointer;
            user-select: none;
            color: #e2e8f0;
            outline: none;
            display: flex;
            align-items: center;
            font-weight: 600;
            font-size: 13px;
            letter-spacing: 0.3px;
            padding-bottom: 10px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.06);
        }

        .log-details[open] summary {
            margin-bottom: 4px;
        }

        .log-details summary:hover {
            color: #38bdf8;
        }

        .log-details summary::marker {
            color: #475569;
        }

        .log-list {
            margin: 8px 0 0 0;
            padding: 0 0 0 20px;
            list-style: none;
            max-height: 200px;
            overflow-y: auto;
            position: relative;
        }

        /* 时间线竖线 */
        .log-list::before {
            content: "";
            position: absolute;
            left: 7px;
            top: 8px;
            bottom: 8px;
            width: 2px;
            background: linear-gradient(180deg, rgba(56, 189, 248, 0.3), rgba(16, 185, 129, 0.3));
            border-radius: 1px;
        }

        .log-list::-webkit-scrollbar {
            width: 6px;
        }

        .log-list::-webkit-scrollbar-track {
            background: rgba(0, 0, 0, 0.1);
            border-radius: 3px;
        }

        .log-list::-webkit-scrollbar-thumb {
            background: rgba(255, 255, 255, 0.1);
            border-radius: 3px;
        }

        .log-list::-webkit-scrollbar-thumb:hover {
            background: rgba(255, 255, 255, 0.2);
        }

        .log-list li {
            margin: 0;
            padding: 10px 12px;
            line-height: 1.5;
            display: flex;
            align-items: center;
            position: relative;
            border-radius: 8px;
            transition: background 0.2s ease;
        }

        .log-list li:hover {
            background: rgba(255, 255, 255, 0.03);
        }

        /* 时间线节点圆点 */
        .log-list li::before {
            content: "";
            position: absolute;
            left: -17px;
            width: 10px;
            height: 10px;
            border-radius: 50%;
            border: 2px solid #334155;
            background: #1e293b;
            box-shadow: 0 0 0 3px rgba(15, 23, 42, 0.8);
            z-index: 1;
        }

        .log-done {
            color: #d1fae5;
        }

        .log-done::before {
            background: #10b981 !important;
            border-color: #10b981 !important;
            box-shadow: 0 0 8px rgba(16, 185, 129, 0.4), 0 0 0 3px rgba(15, 23, 42, 0.8) !important;
        }

        .log-duration {
            margin-left: auto;
            font-size: 12px;
            color: #67e8f9;
            background: rgba(56, 189, 248, 0.08);
            border: 1px solid rgba(56, 189, 248, 0.2);
            padding: 2px 12px;
            border-radius: 12px;
            white-space: nowrap;
            font-weight: 600;
            letter-spacing: 0.5px;
            font-variant-numeric: tabular-nums;
            flex-shrink: 0;
        }

        .log-running {
            color: #bae6fd;
            animation: pulseText 2s infinite;
        }

        .log-running::before {
            background: #3b82f6 !important;
            border-color: #3b82f6 !important;
            box-shadow: 0 0 8px rgba(59, 130, 246, 0.5), 0 0 0 3px rgba(15, 23, 42, 0.8) !important;
            animation: pulseNode 2s infinite !important;
        }

        @keyframes pulseText {
            0%, 100% {
                opacity: 1;
            }
            50% {
                opacity: 0.7;
            }
        }

        @keyframes pulseNode {
            0%, 100% {
                box-shadow: 0 0 8px rgba(59, 130, 246, 0.5), 0 0 0 3px rgba(15, 23, 42, 0.8);
            }
            50% {
                box-shadow: 0 0 14px rgba(59, 130, 246, 0.8), 0 0 0 3px rgba(15, 23, 42, 0.8);
            }
        }

        @keyframes spin {
            100% {
                transform: rotate(360deg);
            }
        }
    </style>
</head>
<body>

<div class="container">
    <h1>📄 知识库文件导入</h1>

    <div class="upload-area" id="dropZone" onclick="document.getElementById('fileInput').click()">
        <div class="upload-icon">☁️</div>
        <div class="upload-text">点击或拖拽文件到此处 (PDF/MD)</div>
        <input type="file" id="fileInput" class="file-input"  accept=".pdf,.md">
    </div>

    <div id="fileList" class="file-list">
    </div>
</div>


</body>
</html>
```



### 2. 定义静态资源路径

```python
# ./knowledge/core/paths.py

import os

# 项目根目录
KNOWLEDGE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# 本地文件存储基础目录
LOCAL_BASE_DIR = os.path.join(KNOWLEDGE_ROOT, "temp_data")

# 前端页面静态资源目录
FRONT_PAGE_DIR = os.path.join(KNOWLEDGE_ROOT, "front")

def get_local_base_dir() -> str:
    """获取本地文件存储基础目录"""
    return LOCAL_BASE_DIR

def get_front_page_dir() -> str:
    """获取前端静态页面目录"""
    return FRONT_PAGE_DIR
```

### 3. 挂载静态资源

> 在FastAP挂载静态资源路径

- 导入模块

```typescript
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
```

- 挂载静态资源

```python
# ./knowledge/api/import_router.py

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from knowledge.core.paths import get_front_page_dir

# 1. 创建FastAPI
app = FastAPI(description="",version="v1.0")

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
    app.mount("/front",StaticFiles(directory=static_resource_page_dir))

# ...
```

### 4. 测试静态资源访问

![image-20260509143640636](imgs/image-20260509143640636-1779461713649.png)

## 5. 文件导入接口实现

> FastAPI开发手册： https://fastapi.tiangolo.com/zh/tutorial/

### 5.1 FastAPI依赖项注入

> api接口进行业务处理需要调用service中定义的业务方法，因此需要在api接口中获得service实例对业务方法进行调用。
>
> FastAPI提供了依赖项注入规范：https://fastapi.tiangolo.com/zh/advanced/advanced-dependencies/

1. 创建Service业务类（业务方法暂时省略）

   ```python
   # knowledge/service/upload_service.py
   
   class UploadService:
       """
       处理文件上传的逻辑
       """
   ```

2. 定义依赖项方法

   ```python
   # knowledge/core/deps.py
   
   from functools import cache, lru_cache
   
   from knowledge.services.upload_service import UploadService
   
   #@cache  # 缓存注解（对返回的实例对象进行缓存,可能会出现OOM）
   #@lru_cache # 引入缓存淘汰算法（最近最少使用）
   # LRU(Least Recently Used最近最少使用)是一种经典的缓存淘汰算法
   # 核心思想是：当缓存满了的时候，优先删除最久没有被访问过的数据。
   @lru_cache
   def get_upload_service():
       return UploadService()
   ```

3. 接口通过高级依赖项注入

   ```python
   @app.post("/upload")
   def upload_file(
           file: UploadFile,  # 接收前端提交的文件
           upload_service: UploadService = Depends(get_upload_service) # 注入UploadService实例
   ):
       # ...
       return {"msg":"welcome!"}
   ```

   

### 5.2 定义接口响应数据模型

> api接口接收请求后需要进行想用，定义响应数据模型规范响应数据结构

1. 定义响应数据模型

   ```python
   # knowledge/schema/upload_schema.py
   
   from typing import List, Dict
   from pydantic import BaseModel, Field
   
   class UploadResponse(BaseModel):
       """文件上传响应 —— POST /upload 返回"""
       message: str = Field(..., description="响应消息")
       task_id: str = Field(..., description="任务ID")
   
   class TaskStatusResponse(BaseModel):
       """任务状态响应 —— GET /status/{task_id} 返回"""
       status: str = Field(..., description="任务状态")
       done_list: List[str] = Field(..., description="已完成节点列表")
       running_list: List[str] = Field(..., description="正在运行节点列表")
       durations: Dict[str, float] = Field(default={}, description="各节点耗时(秒)")
   ```

   

2. api接口绑定响应数据模型

   ```python
   @app.post("/upload",response_model=UploadResponse)
   def upload_file(file: UploadFile,
                   upload_service: UploadService = Depends(get_upload_service)
   ):
       # ...
       return UploadResponse(
           message=f"｛file.filename｝文件上传成功",
           task_id=""
       )
   
   
   @app.get("/status/{task_id}",response_model=TaskStatusResponse)
   def get_task_status(task_id:str,
                       upload_service: UploadService = Depends(get_upload_service)
   ):
       # ...
       return TaskStatusResponse(
           status="",
           done_list=[],
           running_list=[],
           durations={}
       )
   ```

   

### 5.3 FastAPI运行后台任务

> 用户上传文件提交到/upload接口后，/upload接口需要完成以下三个步骤：
>
> - 将上传的文件写入到临时目录并写入到远程MinIO
>
> - 运行文件导入图谱
>
> - 返回上传后的响应
>
> 【文件导入图谱】是一个很耗时的步骤，如果等待执行完成再给用户响应，则用户会进入“超长”等待中，因此针对耗时的步骤，可以启动后台任务来执行。
>
> FastAPI提供了后台任务能力：https://fastapi.tiangolo.com/zh/tutorial/background-tasks/

1. 在UploadService定义运行文件导入图谱的函数

   ```python
   import json
   import logging
   from typing import Tuple
   from fastapi import UploadFile
   
   
   class UploadService:
       """
       处理文件上传的逻辑
       """
   
       def process_upload_file(self,file: UploadFile)->Tuple[str,str,str]:
           """
           1.保存文件到本地临时目录
           2.保存文件到远程minio
           """
           return
   
   
       def run_import_graph(self,task_id,file_dir,import_file_path):
           """
           运行文件导入图谱
           """
           return
   ```

   

2. 在api接口通过后台任务启动图谱执行 (注入 BackgroundTasks  参数 )

   ```python
   from fastapi import FastAPI,UploadFile,Depends,BackgroundTasks
   ```

   ```python
   @app.post("/upload",response_model=UploadResponse)
   def upload_file(
           file: UploadFile,
           background_tasks:BackgroundTasks,
           upload_service: UploadService = Depends(get_upload_service)
   ):
       """
       上传文件
       Returns:
       """
       # 1.将上传的文件写入到临时目录并写入到远程MinIO
       task_id, file_dir, import_file_path = upload_service.process_upload_file(file)
   
       # 2.运行文件导入图谱
       background_tasks.add_task(
           upload_service.run_import_graph,
           task_id,file_dir,import_file_path
       )
   
       # 3.返回上传后的响应
       return UploadResponse(
           message=f"｛file.filename｝文件上传成功",
           task_id=""
       )
   ```

   

### 5.3 文件导入业务实现

1. 在`UploadService`类的`process_upload_file`方法中，编写上传图片处理业务逻辑如下

   - 使用uuid生成task_id  ( 取出前8个随机数 )
   - 生成临时目录路径：临时目录/日期
   - 将文件保存到服务器本地临时目录（临时中转）
   - 将文件保存到Minio，进行持久存储
   - 将task_id,file_dir,import_file_path进行返回

   ```python
       def process_upload_file(self,file: UploadFile)->Tuple[str,str,str]:
           # 1. 使用uuid生成task_id  ( 取出前8个随机数 )
           task_id = uuid.uuid4().hex[:8]
           
           # 2. 生成临时目录路径：临时目录/日期
           base_dir = self.get_base_dir()
           file_dir = os.path.join(base_dir, task_id)
           
           # 3. 将文件保存到服务器本地临时目录，临时中转
           import_file_path = self.save_upload_file_to_local(file,file_dir)
           
           # 4. 将文件保存到Minio，进行持久存储
           remote_url = self.save_upload_file_to_minio(import_file_path,file.filename)
           
           # 5. 将task_id,file_dir,import_file_path进行返回
           return task_id,file_dir,import_file_path
   ```

2. 定义`save_upload_file_to_local`方法保存图片到本地临时目录

   ```python
       def save_upload_file_to_local(self, file: UploadFile, file_dir: str) -> str:
           # 创建目录
           os.makedirs(file_dir, exist_ok=True)
           # 写入文件
           import_file_path = os.path.join(file_dir, file.filename)
           try:
               with open(import_file_path, "wb") as f:
                   # f.write(file.file.read())
                   # 优化：使用shutil.copyfileobj()方法, 可以提高性能
                   shutil.copyfileobj(file.file, f)
           except IOError as e:
               raise FileProcessingError(f"{file.filename}保存到临时目录失败: {e}")
           # 返回保存后的文件路径
           return import_file_path
   ```

3. 定义`save_upload_file_to_minio`方法保存图片到minio

   ```python
       def save_upload_file_to_minio(self, import_file_path:str, filename:str):
           # 1.获取minio客户端
           minio_client = StorageClients.get_minio_client()
           if not minio_client:
               logger.error("获取Minio客户端失败")
               return
           # 2 上传文件到Minio
           config = get_config()
           minio_bucket = os.getenv("MINIO_BUCKET_NAME")
           object_name = f"origin_files/{datetime.now().strftime("%Y%m%d")}/{filename}"
           try:
               minio_client.fput_object(
                   bucket_name=minio_bucket,
                   object_name=object_name,
                   file_path=import_file_path
               )
           except Exception as e:
               logger.error(f"上传文件到Minio失败: {e}")
               return
           # 2.3 构建图片远程URL
           remote_url = f"{config.get_minio_base_url()}/{minio_bucket}/{object_name}"
           logger.info(f"文件{filename}上传成功，远程URL：{remote_url}")
           return remote_url
   ```

   

4. 启动**文档导入**图谱

   ```python
   class UploadService:
       """
       处理文件上传的逻辑
       """
       
       # ....
   
   
       def run_import_graph(self,task_id,file_dir,import_file_path):
           # 开启日志
           setup_logging(logging.DEBUG)
           # 创建state
           state = {
               "task_id" : task_id,
               "file_dir" : file_dir,
               "import_file_path" : import_file_path
           }
           # 获取状态图
           graph_app = create_import_graph()
           # 运行状态图
           try:
               for event in graph_app.stream(state):
                   for node_name, node_output in event.items():
                       logger.info(f"{node_name}节点输出：{node_output}")
           except Exception as e:
               logger.error(f"任务{task_id}执行失败: {e}")
   
   ```

   

## 6. 任务节点追踪接口实现

### 6.1 task_util.py

- 在`knowledge/utils`创建`task_util.py`

  ```python
  from typing import Dict, List
  from collections import defaultdict
  
  # ─── 内存态任务追踪 ───
  # 存放正在运行的节点信息
  _tasks_running_list: Dict[str, List[str]] = defaultdict(list)
  # 存放已经完成的节点信息
  _tasks_done_list: Dict[str, List[str]] = defaultdict(list)
  # 存放节点耗时信息
  _tasks_duration: Dict[str, Dict[str, float]] = defaultdict(dict)
  # 存放任务总体运行状态
  _tasks_status: Dict[str, str] = {}
  
  # _tasks_result: Dict[str, Dict[str, str]] = defaultdict(dict)
  
  # ─── 任务状态常量 ───
  TASK_STATUS_PROCESSING = "processing"
  TASK_STATUS_COMPLETED = "completed"
  TASK_STATUS_FAILED = "failed"
  
  # ─── 节点英文名 → 中文展示名 ───
  _NODE_NAME_TO_CN: Dict[str, str] = {
      "upload_file": "上传文件",
      "entry_node": "检查文件",
      "pdf_to_md_node": "PDF转Markdown",
      "md_img_node": "Markdown图片处理",
      "document_spliter_node": "文档切分",
      "item_name_recognition_node": "主体名称识别",
      "embedding_chunks_node": "向量生成",
      "milvus_import_node": "导入向量数据库",
      "__end__": "处理完成",
  }
  
  def _to_cn(node_name: str) -> str:
      return _NODE_NAME_TO_CN.get(node_name, node_name)
  
  
  def add_running_task(task_id: str, node_name: str) -> None:
      """将节点加入运行列表（去重）"""
      running = _tasks_running_list[task_id]
      if node_name not in running:
          running.append(node_name)
  
  
  def get_running_task_list(task_id:str)->List[str]:
      return [ _to_cn(n) for n in _tasks_running_list.get(task_id, [])]
  
  
  def add_done_task(task_id: str, node_name: str) -> None:
      """将节点从运行列表移到完成列表"""
      if node_name in _tasks_running_list[task_id]:
          _tasks_running_list[task_id].remove(node_name)
      done = _tasks_done_list[task_id]
      if node_name not in done:
          done.append(node_name)
  
  
  def get_done_task_list(task_id:str)->List[str]:
      return [ _to_cn(n) for n in _tasks_done_list.get(task_id, [])]
  
  
  def update_task_status(task_id: str, status_name: str) -> None:
      # 1. 更新指定任务的总体运行状态（如 processing 等）
      _tasks_status[task_id] = status_name
  
  
  def get_task_status(task_id:str)->str:
      return _tasks_status.get(task_id, "")
  
  
  def add_node_duration(task_id: str, node_name: str, duration: float) -> None:
      """记录节点耗时（秒），key 使用中文名"""
      cn_name = _to_cn(node_name)
      _tasks_duration[task_id][cn_name] = round(duration, 2)
  
  
  def get_node_durations(task_id:str)->Dict[str, float]:
      """获取所有节点的耗时"""
      return _tasks_duration.get(task_id, {})
  
  
  def get_task_info(task_id: str) -> Dict[str, any]:
      """获取任务全局信息（供 /status 接口使用）"""
      return {
          "status": get_task_status(task_id),
          "running_list": get_running_task_list(task_id),
          "done_list": get_done_task_list(task_id),
          "durations": get_node_durations(task_id),
      }
  
  ```

  

### 6.2 查询任务信息接口

- import_router.py

  ```python
  @app.get("/status/{task_id}",response_model=TaskStatusResponse)
  def get_task_status(task_id:str):
      """
      查询上传任务的执行情况
      轮询时间间隔（1.5s+）：是性能和实时性之间的平衡
      """
      task_info = get_task_info(task_id=task_id)
      return TaskStatusResponse(**task_info)
  ```

  

### 6.3 记录任务信息

#### 6.3.1 UploadService

任务开始时，修改任务状态为“processing”；所有节点执行结束时，修改任务状态为“completed”；如果节点执行过程中出现异常，修改任务状态为“failed”

![image-20260522214608880](imgs/image-20260522214608880.png)

```python
# import ...

from knowledge.utils.task_util import update_task_status,TASK_STATUS_PROCESSING,  TASK_STATUS_COMPLETED, TASK_STATUS_FAILED



class UploadService:
    """
    处理文件上传的逻辑
    """

    # ...


    def run_import_graph(self,task_id,file_dir,import_file_path):
        # 开启日志
        setup_logging(logging.DEBUG)

        # 更新任务状态为 processing
        update_task_status(task_id,TASK_STATUS_PROCESSING)

        # 创建state
        state = {
            "task_id" : task_id,
            "file_dir" : file_dir,
            "import_file_path" : import_file_path
        }
        # 获取状态图
        graph_app = create_import_graph()
        try:
            # 运行状态图
            for event in graph_app.stream(state):
                for node_name, node_output in event.items():
                    logger.info(f"{node_name}节点输出：{node_output}")

            # 更新任务状态为 completed
            update_task_status(task_id, TASK_STATUS_COMPLETED)
        except Exception as e:
            logger.error(f"任务{task_id}执行失败: {e}")
            # 更新任务状态为 failed
            update_task_status(task_id, TASK_STATUS_FAILED)

```

#### 6.3.2 BaseNode

在base.py中修改任务中每个节点的执行状态

![image-20260522220927181](imgs/image-20260522220927181.png)

```python
class BaseNode(ABC):
    
    #...
    
	def __call__(self, state: T) -> T:
        
        task_id = state.get("task_id","")
        self.logger.info(f"--- {self.name} 开始 ---")
        add_running_task(task_id, self.name)

        try:
            start_time = time.time()
            result = self.process(state)
            end_time = time.time()

            add_done_task(task_id, self.name)
            add_node_duration(task_id, self.name, end_time - start_time)
           
            self.logger.info(f"--- {self.name} 完成 ---")
            return result
        except ImportProcessError:
            # 已经是自定义异常，直接抛出
            raise
        except Exception as e:
            self.logger.error(f"{self.name} 执行失败: {e}")
            raise ImportProcessError(
                message=str(e),
                node_name=self.name,
                cause=e
            )
     # ....
```

#### 6.3.3 UploadService

在upload_service.py中，将文件保存到本地临时目录及上传到minio也作为一个“”节点进行状态记录

![image-20260522221221697](imgs/image-20260522221221697.png)

```python
from knowledge.utils.task_util import TASK_STATUS_PROCESSING, update_task_status, TASK_STATUS_COMPLETED, TASK_STATUS_FAILED, add_running_task, add_done_task


class UploadService:
    """
    处理文件上传的逻辑
    """

    # ....

    def process_upload_file(self,file: UploadFile)->Tuple[str,str,str]:
        node_name = "upload_file"
        # 使用uuid生成task_id  ( 取出前8个随机数 )
        task_id = uuid.uuid4().hex[:8]
        
        add_running_task(task_id, node_name)
        
        # 生成临时目录路径：临时目录/日期
        base_dir = self.get_base_dir()
        file_dir = os.path.join(base_dir, task_id)
        # 将文件保存到服务器本地临时目录，临时中转
        import_file_path = self.save_upload_file_to_local(file,file_dir)
        # 将文件保存到Minio，进行持久存储
        remote_url = self.save_upload_file_to_minio(import_file_path,file.filename)
        # 将task_id,file_dir,import_file_path进行返回
        
        add_done_task(task_id,node_name)
        return task_id,file_dir,import_file_path
```



## 7. 运行测试

- http://localhost:8000/front/import.html

![image-20260509235118608](imgs/image-20260509235118608-1779461713649.png)



![image-20260510000525153](imgs/image-20260510000525153-1779461713649.png)



![image-20260510000944520](imgs/image-20260510000944520-1779461713649.png)

