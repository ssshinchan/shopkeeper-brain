# -*-coding:utf-8 -*-
from typing import Tuple

from pymilvus import MilvusClient, DataType

from processor.import_process.base import BaseNode
from processor.import_process.exceptions import StateFieldError
from processor.import_process.state import ImportGraphState
from utils.client.ai_clients import AIClients
from utils.client.storage_clients import StorageClients
from utils.embedding_util import generate_bge_m3_hybrid_vectors


class ItemNameRecognitionNode(BaseNode):
    name = "item_name_recognition_node"

    # 商品名提示词模版
    _ITEM_NAME_SYSTEM_PROMPT = """你是一个专门用于信息抽取的 AI 专家。
你的唯一任务是从用户提供的文档片段中，精准提取出该文档所描述的【核心商品名称/设备名称】。

【提取规则】
1. 完整性：尽可能提取出包含“品牌 + 系列/型号 + 核心设备品类”的完整技术名称。
   - 示例 1（测试仪器）：优利德 UT890D+ 真有效值数字万用表
   - 示例 2（电子设备）：泰克 MSO2000B 系列混合信号示波器
   - 示例 3（工控硬件）：西门子 SIMATIC S7-1200 可编程控制器
   - 示例 4（IT 与网络）：思科 Catalyst 9300 系列企业级交换机
2. 降级策略：如果上下文中缺少品牌或型号，请提取最核心的品类名称即可（如：数字万用表）。
3. 纯净输出：你是一个接口，绝对不要输出任何多余的解释、问候语、前缀或标点符号。
4. 防护机制：如果提供的上下文中完全无法识别出任何具体的商品、设备或产品，请严格输出单词：UNKNOWN
"""

    # 用户提示词模板：用于注入动态变量
    _ITEM_NAME_USER_PROMPT = """请分析以下文档信息，并严格按照规则提取商品名称：

【文档标题】
{file_title}

【文档内容切片】
{context}

商品名称："""

    def process(self, state: ImportGraphState) -> ImportGraphState:
        file_title, chunks = self._validate_state(state)
        context = self._build_llm_context(chunks)
        item_name = self._recognize_item_name_by_llm(file_title, context)

        dense_vector, sparse_vector = self._vectorize_item_name(item_name)
        self._store_to_milvus(file_title, item_name, dense_vector, sparse_vector)

        for chunk in chunks:
            chunk["item_name"] = item_name

        state["item_name"] = item_name

        return state

    def _store_to_milvus(self, file_title: str, item_name: str, dense_vector: list, sparse_vector: list):
        milvus_client = StorageClients.get_milvus_client()

        if not milvus_client.has_collection(self.config.item_name_collection):
            self._create_item_name_collection(milvus_client, self.config.item_name_collection)

        result = milvus_client.insert(
            collection_name=self.config.item_name_collection,
            data=[
                {
                    "file_title": file_title,
                    "item_name": item_name,
                    "dense_vector": dense_vector,
                    "sparse_vector": sparse_vector
                }
            ]
        )

        self.logger.info(f"商品名向量存储成功: {file_title} -> {item_name}, 插入结果: {result}")

        return result

    def _create_item_name_collection(self, milvus_client: MilvusClient, collection_name: str):
        schema = (milvus_client.create_schema()
                  .add_field("id", datatype=DataType.INT64, is_primary=True, auto_id=True)
                  .add_field("file_title", datatype=DataType.VARCHAR, max_length=256)
                  .add_field("item_name", datatype=DataType.VARCHAR, max_length=256)
                  .add_field("dense_vector", datatype=DataType.FLOAT_VECTOR, dim=1024)
                  .add_field("sparse_vector", datatype=DataType.SPARSE_FLOAT_VECTOR))

        index_params = milvus_client.prepare_index_params()
        index_params.add_index(
            field_name="dense_vector",  # 建立索引的字段
            index_name="dense_vector_index",  # 索引名称
            index_type="AUTOINDEX",  # 索引类型  https://milvus.io/docs/zh/hnsw.md
            metric_type="COSINE",  # 向量度量类型(L2/IP/COSINE)，Milvus计算出来的稠密向量已经进行了归一化处理，所以这里使用COSINE和IP效果一样
        )
        index_params.add_index(
            field_name="sparse_vector",
            index_name="sparse_vector_index",
            index_type="SPARSE_INVERTED_INDEX",
            metric_type="IP",  # IP 和 BM25
        )

        milvus_client.create_collection(
            collection_name=collection_name,
            schema=schema,
            index_params=index_params
        )

        self.logger.info(f"Milvus collection '{collection_name}' created successfully with schema and index.")

    def _vectorize_item_name(self, item_name: str) -> Tuple[list, list]:
        """
            调用BGE-M3文本嵌入模型对商品名称进行向量化

        Args:
            item_name: str 商品名称

        Returns:
            Tuple[list, list]: 返回两个列表，第一个是密集向量，第二个是稀疏向量
        """
        bge_m3_client = AIClients.get_bge_m3_client()
        result = generate_bge_m3_hybrid_vectors(model=bge_m3_client, embedding_documents=[item_name])

        return result["dense"][0], result["sparse"][0]

    def _recognize_item_name_by_llm(self, file_title: str, context: str) -> str:
        try:
            client = AIClients.get_llm_client()

            result = client.invoke(
                [{"role": "system", "content": ItemNameRecognitionNode._ITEM_NAME_SYSTEM_PROMPT},
                 {"role": "user",
                  "content": ItemNameRecognitionNode._ITEM_NAME_USER_PROMPT.format(file_title=file_title,
                                                                                   context=context)}]
            ).content.strip()

            return result if result != "UNKNOWN" else file_title
        except Exception as e:
            self.logger.error(f"{file_title}商品名识别失败: {e}")
            return file_title

    def _build_llm_context(self, chunks: list) -> str:
        final_contexts = []
        total_length = 0

        for chunk in chunks[:self.config.item_name_chunk_k]:
            slice_content = f"[切片] - {chunk.get('chunk_content', '')}"
            if total_length + len(slice_content) <= self.config.item_name_chunk_size:
                final_contexts.append(slice_content)
                total_length += len(slice_content)

        return "\n".join(final_contexts)

    def _validate_state(self, state: ImportGraphState) -> Tuple[str, list]:
        file_title = state.get("file_title")
        chunks = state.get("chunks")

        if not file_title:
            raise StateFieldError(
                node_name=self.name,
                field_name="file_title",
                expected_type=str
            )

        if not chunks or not isinstance(chunks, list):
            raise StateFieldError(
                node_name=self.name,
                field_name="chunks",
                expected_type=list
            )

        return file_title, chunks
