# -*-coding:utf-8 -*-
"""
Milvus导入节点模块
负责将处理好的文档块及其向量导入到Milvus向量数据库中
"""

from dataclasses import dataclass
from typing import List, Dict, Any, Sequence

from pymilvus import MilvusClient, DataType

from processor.import_process.base import BaseNode
from processor.import_process.exceptions import StateFieldError
from processor.import_process.state import ImportGraphState
from utils.client.storage_clients import StorageClients


class MilvusImportNode(BaseNode):
    """
    Milvus导入节点
    负责将文档块及其向量数据导入到Milvus向量数据库
    """

    name = "milvus_import_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        """
        处理Milvus数据导入逻辑

        Args:
            state (ImportGraphState): 导入图状态对象

        Returns:
            ImportGraphState: 更新后的导入图状态对象
        """
        chunks = self._validate_state(state)
        milvus_client = StorageClients.get_milvus_client()
        self.create_chunk_collection(milvus_client, self.config.chunks_collection)
        chunks = _MilvusInserter(milvus_client, self.config.chunks_collection).insert_chunks(chunks)

    def create_chunk_collection(self, milvus_client: MilvusClient, collection_name: str):
        """
        创建块集合

        Args:
            milvus_client (MilvusClient): Milvus客户端
            collection_name (str): 集合名称
        """
        if milvus_client.has_collection(collection_name):
            return

        schema = _MilvusSchemaBuilder.build_schema(milvus_client)
        index_params = _MilvusSchemaBuilder.build_index_params(milvus_client)

        milvus_client.create_collection(
            collection_name=collection_name,
            schema=schema,
            index_params=index_params
        )

    def _validate_state(self, state: ImportGraphState) -> List[Dict[str, Any]]:
        """
        验证状态数据

        Args:
            state (ImportGraphState): 状态对象

        Returns:
            List[Dict[str, Any]]: 验证后的块列表

        Raises:
            StateFieldError: 当块数据缺失或无效时抛出
        """
        # 1.从state中获取chunks并校验
        chunks = state.get("chunks")
        if not chunks or not isinstance(chunks, list):
            raise StateFieldError(
                node_name=self.name,
                field_name="chunks",
                expected_type=list
            )
        # 2.对chunks中每个chunk进行校验
        for chunk in chunks:
            if not chunk or not isinstance(chunk, dict):
                raise StateFieldError(
                    node_name=self.name,
                    field_name="chunk",
                    message=f"chunk 类型不是字典类型，实际类型为 {type(chunk).__name__}",
                    expected_type=dict
                )
        # 3.返回chunks
        return chunks


class _MilvusInserter:
    def __init__(self, milvus_client: MilvusClient, collection_name: str):
        self.milvus_client = milvus_client
        self.collection_name = collection_name

    def insert_chunks(self, chunks: List[Dict[str, Any]]):
        result = self.milvus_client.insert(self.collection_name, chunks)
        chunk_ids: list = result.get("ids")
        for chunk, chunk_id in zip(chunks, chunk_ids):
            chunk["chunk_id"] = chunk_id
        return chunks


@dataclass
class _SCALAR_FIELD_SPC:
    """
    封装创建Milvus的集合约束的标量字段信息
    """
    field_name: str
    datatype: str
    max_length: int | None = None


class _MilvusSchemaBuilder:
    _SCALAR_FIELDS: Sequence[_SCALAR_FIELD_SPC] = (
        _SCALAR_FIELD_SPC(field_name="content", datatype=DataType.VARCHAR, max_length=65535),
        _SCALAR_FIELD_SPC(field_name="title", datatype=DataType.VARCHAR, max_length=65535),
        _SCALAR_FIELD_SPC(field_name="parent_title", datatype=DataType.VARCHAR, max_length=65535),
        _SCALAR_FIELD_SPC(field_name="file_title", datatype=DataType.VARCHAR, max_length=65535),
        _SCALAR_FIELD_SPC(field_name="item_name", datatype=DataType.VARCHAR, max_length=65535),
    )

    @staticmethod
    def build_schema(milvus_client: MilvusClient):
        schema = milvus_client.create_schema(enable_dynamic_field=True)
        schema.add_field(field_name="chunk_id", datatype=DataType.INT64, is_primary=True, auto_id=True)
        schema.add_field(field_name="dense_vector", datatype=DataType.FLOAT_VECTOR, dim=1024)
        schema.add_field(field_name="sparse_vector", datatype=DataType.SPARSE_FLOAT_VECTOR)

        for scalar_field in _MilvusSchemaBuilder._SCALAR_FIELDS:
            kwargs: dict = {
                "field_name": scalar_field.field_name,
                "datatype": scalar_field.datatype,
                "max_length": scalar_field.max_length
            }
            schema.add_field(**kwargs)

        return schema

    @staticmethod
    def build_index_params(milvus_client: MilvusClient):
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

        return index_params
