# -*-coding:utf-8 -*-
from typing import List, Tuple

from processor.query_process import config
from processor.query_process.base import BaseNode
from processor.query_process.exceptions import StateFieldError
from processor.query_process.state import QueryGraphState
from utils import embedding_util, milvus_util
from utils.client.ai_clients import AIClients
from utils.client.storage_clients import StorageClients


class HybridVectorSearchNode(BaseNode):
    name = "hybrid_vector_search_node"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        # 校验参数
        item_names, rewritten_query = self._validate_state(state)

        milvus_client = StorageClients.get_milvus_client()
        bge_m3_client = AIClients.get_bge_m3_client()

        # 创建混合搜索请求(带过滤条件)
        query_vectors = embedding_util.generate_bge_m3_hybrid_vectors(bge_m3_client, [rewritten_query])
        hybrid_search_requests = milvus_util.create_hybrid_search_requests(
            dense_vector=query_vectors["dense"][0],
            sparse_vector=query_vectors["sparse"][0],
            expr="item_name in {item_names}",
            expr_params={"item_names": item_names})
        # 执行混合搜索
        hybrid_search_results = milvus_util.execute_hybrid_search_query(
            milvus_client=milvus_client,
            collection_name=config.get_config().chunks_collection,
            search_requests=hybrid_search_requests,
            ranker_weights=(0.5, 0.5),
            output_fields=["chunk_id", "content", "item_name"]
        )

        # 处理搜索结果
        if not hybrid_search_results or not hybrid_search_results[0]:
            return state
        state["embedding_chunks"] = hybrid_search_results[0]
        # 8.返回处理后的state
        return state

    def _validate_state(self, state: QueryGraphState) -> Tuple[List[str], str]:
        # 1.从state中获取item_names和rewritten_query
        item_names = state.get("item_names")
        rewritten_query = state.get("rewritten_query")
        # 2.校验item_names
        if not item_names or not isinstance(item_names, list):
            raise StateFieldError(
                node_name=self.name,
                field_name="item_names",
                expected_type=list
            )
        # 3.校验rewritten_query
        if not rewritten_query or not isinstance(rewritten_query, str):
            raise StateFieldError(
                node_name=self.name,
                field_name="rewritten_query",
                expected_type=str
            )
        # 4.返回
        return item_names, rewritten_query
