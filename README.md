# Shopkeeper Brain 项目环境指南

## 项目概述

Shopkeeper Brain 是一个基于知识处理的智能系统，主要用于商品知识库的构建和查询。系统整合了多种AI模型和数据存储技术，实现了从文档导入、内容解析、向量化存储到语义查询的完整流程。

## 技术栈

### 核心框架
- **FastAPI**: 用于构建Web API
- **LangChain**: 用于构建语言模型应用
- **LangGraph**: 用于工作流编排
- **Uvicorn**: ASGI服务器

### AI模型
- **大语言模型 (LLM)**: 支持多种模型，当前默认使用`gpt-6.1-terra`
- **嵌入模型**: BGE-M3 用于文本向量化
- **重排序模型**: BGE-Reranker-Large 用于结果重排序
- **视觉语言模型 (VLM)**: 用于图像内容理解

### 数据存储
- **向量数据库**: Milvus 用于存储和检索向量化数据
- **文档数据库**: MongoDB 用于存储元数据和任务信息
- **图数据库**: Neo4j 用于知识图谱存储
- **对象存储**: MinIO 用于存储原始文件和处理后的文档

### 其他依赖
- **PDF解析**: MinerU 用于高质量PDF解析
- **前端**: 静态文件服务提供简单的前端界面

## 环境配置

### 系统要求
- Python 3.10+
- CUDA 11.8+ (如需GPU加速)
- Docker (推荐用于部署依赖服务)

### 快速开始

1. **克隆项目**
   ```bash
   git clone <repository-url>
   cd shopkeeper_brain
   ```

2. **创建虚拟环境**
   ```bash
   cd knowledge
   python -m venv .venv
   source .venv/bin/activate  # Linux/Mac
   # 或
   .venv\Scripts\activate     # Windows
   ```

3. **安装依赖**
   ```bash
   pip install -r requirements.txt
   ```

4. **配置环境变量**
   复制 `.env.example` 文件为 `.env` 并根据实际情况修改配置：
   ```bash
   cp example.env .env
   ```
   
   主要配置项包括：
   - LLM API密钥和地址
   - 嵌入模型路径
   - 数据库连接信息
   - 存储服务配置

5. **启动依赖服务**
   
   使用Docker启动所需的服务：
   
   **Milvus向量数据库**
   ```bash
   docker run -d --name milvus-standalone --security-opt seccomp:unconfined -e ETCD_USE_EMBED=true -e ETCD_CONFIG_PATH=/milvus/configs/embedEtcd.yaml -e COMMON_STORAGETYPE=local -v $(pwd)/volumes/milvus:/var/lib/milvus -p 19530:19530 -p 9091:9091 -p 2379:2379 milvusdb/milvus:v2.4.9
   ```
   
   **MongoDB文档数据库**
   ```bash
   docker run -d --name mongodb -p 27017:27017 -e MONGO_INITDB_ROOT_USERNAME=admin -e MONGO_INITDB_ROOT_PASSWORD=123456 mongo:latest
   ```
   
   **MinIO对象存储**
   ```bash
   docker run -d --name minio -p 9000:9000 -p 9001:9001 -e MINIO_ROOT_USER=minioadmin -e MINIO_ROOT_PASSWORD=minioadmin minio/minio server /data --console-address ":9001"
   ```
   
   **Neo4j图数据库**
   ```bash
   docker run -d --name neo4j -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/neo4j123456 neo4j:latest
   ```

6. **下载模型文件**
   
   项目需要以下模型文件，请确保它们已下载并放置在指定路径：
   - BGE-M3模型: 配置在 `BGE_M3_PATH`
   - BGE-Reranker-Large模型: 配置在 `BGE_RERANKER_LARGE`

7. **启动服务**
   ```bash
   python api/import_router.py
   ```
   
   服务将在 `http://localhost:8000` 启动

## 项目结构

```
knowledge/
├── api/                 # API路由定义
├── core/                # 核心配置和依赖
├── front/               # 前端静态文件
├── model/               # 模型文件存储目录
├── processor/           # 文档处理流程
│   ├── import_process/  # 导入处理流程
│   └── query_process/   # 查询处理流程
├── prompts/             # 提示词模板
├── schema/              # 数据模型定义
├── services/            # 业务逻辑服务
├── test/                # 测试代码
└── utils/               # 工具类函数
    ├── client/          # 各种客户端封装
    └── ...
```

## 开发指南

### 代码规范
- 遵循PEP8编码规范
- 使用类型注解提高代码可读性
- 函数和类应包含适当的文档字符串

### 测试
- 单元测试位于 `test/` 目录下
- 使用pytest进行测试运行

### 贡献流程
1. Fork项目
2. 创建功能分支
3. 提交更改
4. 发起Pull Request

## 故障排除

### 常见问题

1. **模型加载失败**
   - 检查模型文件路径是否正确
   - 确认模型文件完整性
   - 检查设备配置(CPU/GPU)

2. **数据库连接失败**
   - 检查数据库服务是否正常运行
   - 验证连接配置是否正确
   - 确认防火墙设置

3. **依赖安装失败**
   - 更新pip到最新版本
   - 检查Python版本兼容性
   - 尝试使用国内镜像源安装

### 日志查看
日志文件默认存储在项目根目录下的 `logs/` 文件夹中，可根据需要调整日志级别。

## 许可证

请查看项目根目录下的 LICENSE 文件获取详细信息。