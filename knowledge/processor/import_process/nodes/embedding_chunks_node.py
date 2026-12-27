# -*-coding:utf-8 -*-
"""
块向量化节点模块
负责将文档块转换为向量表示，用于后续的相似性检索
"""

import json
import logging
from typing import List, Dict, Any

from pymilvus.model.hybrid import BGEM3EmbeddingFunction

from processor.import_process.base import BaseNode, setup_logging
from processor.import_process.exceptions import StateFieldError
from processor.import_process.state import ImportGraphState
from utils.client.ai_clients import AIClients
from utils.embedding_util import generate_bge_m3_hybrid_vectors


class EmbeddingChunksNode(BaseNode):
    """
    块向量化节点
    使用BGE-M3模型将文档块转换为稠密和稀疏向量表示
    """

    name = "embedding_chunks_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        """
        处理块向量化逻辑

        Args:
            state (ImportGraphState): 导入图状态对象

        Returns:
            ImportGraphState: 更新后的导入图状态对象
        """
        chunks = self._validate_state(state)
        client = AIClients.get_bge_m3_client()
        dense_vectors, sparse_vectors = self._embedding_chunks(client, chunks)

        for i, chunk in enumerate(chunks):
            chunk["dense_vector"] = dense_vectors[i]
            chunk["sparse_vector"] = sparse_vectors[i]

        return state

    def _embedding_chunks(self, client: BGEM3EmbeddingFunction, chunks: List[Dict[str, Any]]) -> tuple[list, list]:
        """
        批处理生成混合向量嵌入（稠密 + 稀疏）

        Args:
            client: BGE-M3嵌入模型客户端
            chunks: 要生成嵌入的文本块列表，每个块是一个字典，包含至少一个键 "content" 对应文本内容

        Returns:
            tuple[list, list]: 稠密向量列表和稀疏向量列表
        """
        dense_vectors = []
        sparse_vectors = []

        for chunk in range(0, len(chunks), self.config.embedding_batch_size):
            batch_chunks = chunks[chunk:chunk + self.config.embedding_batch_size]
            vectors = generate_bge_m3_hybrid_vectors(client, [chunk["content"] for chunk in batch_chunks])
            dense_vectors += vectors["dense"]
            sparse_vectors += vectors["sparse"]

        return dense_vectors, sparse_vectors

    def _validate_state(self, state: ImportGraphState) -> List[Dict[str, Any]]:
        """
        验证状态中的块数据

        Args:
            state (ImportGraphState): 状态对象

        Returns:
            List[Dict[str, Any]]: 验证后的块列表

        Raises:
            StateFieldError: 当块数据缺失或无效时抛出
        """
        # 1.获取state中的chunks,判断chunks是否为列表
        chunks = state.get("chunks")
        if not chunks or not isinstance(chunks, list):
            raise StateFieldError(
                node_name=self.name,
                field_name="chunks",
                expected_type=list
            )
        # 2.遍历 chunks，判断是否没有给chunk都是字典类型
        for index, chunk in enumerate(chunks):
            if not isinstance(chunk, dict):
                raise StateFieldError(
                    node_name=self.name,
                    field_name="chunks",
                    message=f"[chunk_{index}]不是字典类型",
                    expected_type=dict
                )
        # 3.返回验证后chunks
        return chunks


if __name__ == '__main__':
    setup_logging(logging.DEBUG)
    state = ImportGraphState()
    state["chunks"] = [{"content": f"chunk_{i}"} for i in range(20)]

    node = EmbeddingChunksNode()
    new_state = node.process(state)
    json_str = json.dumps(new_state, indent=4, ensure_ascii=False)
    print(json_str)
