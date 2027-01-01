# -*-coding:utf-8 -*-
from typing import Tuple, List

from langchain_core.messages import SystemMessage, HumanMessage

from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.state import QueryGraphState
from processor.query_process import config
from processor.query_process.exceptions import StateFieldError
from prompts.query_prompt import HYDE_USER_PROMPT_TEMPLATE
from utils import embedding_util, milvus_util
from utils.client.ai_clients import AIClients
from utils.client.storage_clients import StorageClients


class HyDeVectorSearchNode(BaseNode):
    name = "hyde_vector_search_node"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        # 1.参数校验
        item_names, rewritten_query = self._validate_state(state)

        # 2.利用LLM生成原始查询的假设性文档
        llm_document = self._generate_hypothesis_document(rewritten_query, item_names)
        if not llm_document:
            self.logger.info(f"LLM 描述结果为空")
            return state

        # 3.根据假设性文档生成向量嵌入（修改后的原始查询+生成的假设性文档）
        bge_m3_client = AIClients.get_bge_m3_client()
        vectors = embedding_util.generate_bge_m3_hybrid_vectors(
            bge_m3_client, [f"{rewritten_query}\n{llm_document}"])

        # 4.获取Milvus客户端
        milvus_client = StorageClients.get_milvus_client()
        # 5.创建混合搜索请求
        search_requests = milvus_util.create_hybrid_search_requests(
            dense_vector=vectors["dense"],
            sparse_vector=vectors["sparse"],
            expr="item_name in {item_names}",
            expr_params={"item_names": item_names})

        # 6.进行混合向量检索
        hybrid_search_results = milvus_util.execute_hybrid_search_query(
            milvus_client=milvus_client,
            collection_name=config.get_config().chunks_collection,
            search_requests=search_requests,
            ranker_weights=(0.5, 0.5),
            norm_score=True,
            limit=5,
            output_fields=["chunk_id", "content", "item_name"]
        )

        # 7.处理搜索结果
        if not hybrid_search_results or not hybrid_search_results[0]:
            return state
        state["hyde_embedding_chunks"] = hybrid_search_results[0]
        # 8.返回处理后的state
        return state

    def _generate_hypothesis_document(self, rewritten_query: str, item_names: List[str]) -> str | None:
        """
        利用LLM生成原始查询的假设性描述
        :param rewritten_query: 改写后的用户查询
        :param item_names: 商品名列表
        :return:
        """
        llm = AIClients.get_llm_client()
        llm_result = llm.invoke([
            SystemMessage(f"您是一位{item_names}的技术文档领域的专家，主要擅长编写技术文档、操作手册、文档规格说明"),
            HumanMessage(
                HYDE_USER_PROMPT_TEMPLATE.format(rewritten_query=rewritten_query, item_names=item_names)
            )
        ])

        if not llm_result or not llm_result.content:
            return None

        return llm_result.content.strip()

    def _validate_state(self, state) -> Tuple[List[str], str]:
        # 1.获取商品名和改写后的用户查询
        item_names = state.get("item_names")
        rewritten_query = state.get("rewritten_query")
        # 2.校验参数
        if not item_names or not isinstance(item_names, list):
            raise StateFieldError(node_name=self.name, field_name="item_names",
                                  message=f"item_names 类型不是列表类型，实际类型为 {type(item_names).__name__}",
                                  expected_type=list)
        if not rewritten_query or not isinstance(rewritten_query, str):
            raise StateFieldError(node_name=self.name, field_name="rewritten_query",
                                  message=f"rewritten_query 类型不是字符串类型，实际类型为 {type(rewritten_query).__name__}",
                                  expected_type=str)
        # 3.返回
        return item_names, rewritten_query
