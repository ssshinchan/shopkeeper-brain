# -*-coding:utf-8 -*-
"""
商品名称确认节点模块
用于确认和处理用户查询中的商品名称
"""
import logging
from typing import List, Dict, Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from processor.query_process.config import get_config
from processor.query_process.base import BaseNode
from processor.query_process.state import QueryGraphState
from prompts.query_prompt import ITEM_NAME_USER_EXTRACT_TEMPLATE
from utils import milvus_util
from utils.client.ai_clients import AIClients
from utils.client.storage_clients import StorageClients
from utils.embedding_util import generate_bge_m3_hybrid_vectors


class ItemNameConfirmedResult(BaseModel):
    item_names: list[str] = Field(default=[], description="提取的商品名称列表")
    rewritten_query: str = Field(description="规范化改写后的查询字符串")


class _ItemNameExtractor:
    """
    商品名称提取器
    负责从用户查询中提取商品名称的核心组件
    """

    def extract_item_name(self, original_query: str, history_text: str) -> ItemNameConfirmedResult:
        """
        从用户查询中提取商品名称

        Args:
            original_query (str): 用户的原始查询字符串
            history_text (str): 历史会话上下文信息

        Returns:
            ItemNameConfirmedResult: 包含提取的商品名称列表和规范化改写后的查询字符串
        """
        llm = AIClients.get_llm_client().with_structured_output(ItemNameConfirmedResult)
        history_text = history_text.strip() if history_text else "暂无历史上下文"

        llm_response = llm.invoke(
            [SystemMessage("你是一位商品名提取专家，请从用户的问题以及历史对话中提取相关的商品名以及改写原始查询"),
             HumanMessage(
                 ITEM_NAME_USER_EXTRACT_TEMPLATE.format(query=original_query, history_text=history_text))])

        return llm_response


class _ItemNameAligner:
    """
    商品名称对齐器
    负责将提取的商品名称与知识库中的标准名称进行对齐
    """

    def search_and_align(self, item_names: list[str]):
        """
        检索向量数据库，并且和向量数据库中的item_name对齐，最终返回确定的、模糊的商品名列表
        Args:
            item_names:
        Returns:
            confirmed  确定的商品名列表
            options 模糊的商品名类表
        """
        # 1.混合检索向量数据库Milvus
        # [
        #    { "extracted_name":"LLM提取的商品名1", "matches":[{},{}] },
        #    { "extracted_name":"LLM提取的商品名2", "matches":[{},{}] },
        #    { "extracted_name":"LLM提取的商品名3", "matches":[{},{}] }....
        # ]
        search_vector_results = self._search_vector(item_names)

        if not search_vector_results:
            return [], []

        # 2.根据混合检索结果，对齐商品名称
        confirmed, options = self._item_name_score_align(search_vector_results)

        # 3.分数差异过滤
        if len(confirmed) > 1:
            confirmed = self._item_name_score_filter(confirmed, search_vector_results)

        # 4.返回确定的、模糊的商品名列表
        return confirmed, options

    def _item_name_score_align(self, search_vector_results: list[dict]) -> tuple[list[str], list[str]]:
        config = get_config()
        # 1.定义两个容器
        confirmed = []
        options = []

        # 2.遍历混合向量检索结果
        for search_vector_result in search_vector_results:
            extracted_name = search_vector_result["extracted_name"]
            matches = search_vector_result["matches"]
            # 2.1 对某一个item_name匹配的多个结果根据分数进行降序排列
            sorted_matches = sorted(matches, key=lambda x: x["score"], reverse=True)
            # 2.2 筛选高置信（ score>=get_config().item_name_high_confidence  0.75 ）
            high = [match for match in sorted_matches if match["score"] >= config.item_name_high_confidence]

            if high:
                # 如果high中有精确匹配项，则添加到confirmed
                exact_hit = next((match for match in high if match["item_name"] == extracted_name), None)

                if exact_hit:
                    if exact_hit["item_name"] not in confirmed:
                        confirmed.append(exact_hit["item_name"])
                elif len(high) == 1:
                    if high[0]["item_name"] not in confirmed:
                        confirmed.append(high[0]["item_name"])
                else:
                    if high[0]["score"] - high[1]["score"] >= config.item_name_score_gap:
                        # 有多个高命中，且第一个score如果远大于第二个，则直接将最高分的作为精确匹配项
                        if high[0]["item_name"] not in confirmed:
                            confirmed.append(high[0]["item_name"])
                    else:
                        # 多个高命中，且第一个score如果接近第二个，则将所有高命中的item_name添加到options,让用户再次确认
                        for h in high[:config.item_name_max_options]:
                            picked = h.get('item_name')
                            if picked not in options and picked not in confirmed:
                                options.append(picked)
            else:
                # 2.3 中等置信
                mid = [m for m in sorted_matches if
                       m['score'] >= config.item_name_mid_confidence
                       and m.get('item_name') not in options
                       and m.get('item_name') not in confirmed]
                if mid:
                    for m in mid[:config.item_name_max_options]:
                        options.append(m.get('item_name'))

        # 3.返回
        return confirmed, options[:config.item_name_max_options]

    def _item_name_score_filter(self, confirmed: List[str], search_results: List[Dict[str, Any]]) -> List[str]:
        """
        当 confirmed 有多个商品时，踢掉score明显偏低的，防止误匹配污染下游检索。

        """
        # 1. 构建 商品名 → 最高分数 的映射
        # 例如：{"RS-12万用表": 0.95, "数字电压表": 0.88}
        item_name_score = {}
        for search_result in search_results:
            matches = search_result.get('matches', [])
            for m in matches:
                score = m.get('score', 0)
                item_name = m.get('item_name')
                if item_name in confirmed:
                    item_name_score[item_name] = max(item_name_score.get(item_name, 0), score)

        # 2. 防御性检查：如果没有收集到任何分数，直接返回原始 confirmed
        if not item_name_score:
            return confirmed

        # 3. 取出分数值最大的作为基准
        max_score = max(item_name_score.values())
        return [name for name, score in item_name_score.items()
                if max_score - score <= get_config().item_name_score_gap]

    def _search_vector(self, item_names: list[str]) -> list[dict]:
        """
        混合检索向量数据库Milvus
        """
        try:
            milvus_client = StorageClients.get_milvus_client()
            bge_m3_client = AIClients.get_bge_m3_client()
        except Exception as e:
            logging.error(f"获取客户端失败: {e}")
            return

        vectors = generate_bge_m3_hybrid_vectors(bge_m3_client, item_names)

        search_results: list[dict] = []

        for i, item_name in enumerate(item_names):
            search_requests = milvus_util.create_hybrid_search_requests(
                vectors["dense"][i], vectors["sparse"][i])
            search_result = milvus_util.execute_hybrid_search_query(
                milvus_client=milvus_client,
                collection_name=get_config().item_name_collection,
                search_requests=search_requests,
                ranker_weights=(0.5, 0.5),
                norm_score=True, limit=5,
                output_fields=["item_name"],
                search_params=None)

            search_matches: list[dict] = []
            if search_result:
                for hit in search_result[0]:
                    search_matches.append({
                        "score": hit.score,
                        "item_name": hit.entity.get("item_name")
                    })

            search_results.append({
                "extracted_name": item_name,
                "matches": search_matches
            })

        return search_results


class ItemNameConfirmedNode(BaseNode):
    """
    商品名称确认节点
    该节点负责处理用户查询中的商品名称，包括提取、对齐和确认等操作
    """

    name = "item_name_confirmed_node"

    def __init__(self):
        """
        初始化商品名称确认节点
        创建必要的内部组件实例
        """
        super().__init__()
        self._extractor = _ItemNameExtractor()
        self._aligner = _ItemNameAligner()

    def process(self, state: QueryGraphState) -> QueryGraphState:
        """
        处理商品名称确认逻辑

        Args:
            state (QueryGraphState): 查询图状态对象，包含用户查询相关信息

        Returns:
            QueryGraphState: 更新后的查询图状态对象
        """
        # 1. 从state中获取用户原始查询
        original_query = state["original_query"]
        # 2. 获取历史会话上下文
        history_text = ""
        # 3.根据用户原始查询及会话历史记录调用_extractor提取商品名
        #   同时对用户原始查询进行规范化改写
        item_name_confirmed_result = self._extractor.extract_item_name(original_query, history_text)

        # 4.如果商品名称不为空，则进行对齐
        if item_name_confirmed_result.item_names:
            confirmed, options = self._aligner.search_and_align(item_name_confirmed_result.item_names)
        else:
            confirmed, options = [], []

        self._decide(state, confirmed, options, item_name_confirmed_result)
        return state

    def _decide(self, state: QueryGraphState, confirmed: list[str], options: list[str],
                item_name_confirmed_result: ItemNameConfirmedResult):
        """
        根据提取和对齐的结果，更新查询图状态

        Args:
            state (QueryGraphState): 查询图状态对象
            confirmed (list): 确定的商品名称列表
            options (list): 模糊的商品名称列表
            item_name_confirmed_result (ItemNameConfirmedResult): 提取结果对象
        """
        if confirmed:
            state["item_names"] = confirmed
            state["rewritten_query"] = item_name_confirmed_result.rewritten_query
        elif options:
            state["answer"] = (
                f"我不确定您指的是哪款产品。"
                f"您是在询问以下产品吗：{'、'.join(options)}？"
            )
        else:
            state["answer"] = "抱歉，我无法识别您询问的具体产品名称，请提供更准确的产品名称或型号。"


if __name__ == "__main__":
    # 测试代码
    node = ItemNameConfirmedNode()
    state = QueryGraphState(original_query="帮我对比一下华为擎云940和740的参数?")
    updated_state = node.process(state)
    print(updated_state)
