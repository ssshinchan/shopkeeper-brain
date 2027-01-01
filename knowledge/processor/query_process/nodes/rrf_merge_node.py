# -*-coding:utf-8 -*-
# knowledge/processor/query_process/nodes/rrf_merge_node.py
from typing import List, Dict, Any, Tuple

from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.state import QueryGraphState


class RRFMergeNode(BaseNode):
    """
    RRFMergeNode类用于将混合向量检索和HyDE检索的结果进行RRF（Reciprocal Rank Fusion）融合。
    """
    name = "rrf_merge_node"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        # 1.获取混合向量检索和HyDE检索两路的结果
        embedding_chunks = state.get("embedding_chunks") or []
        hyde_embedding_chunks = state.get("hyde_embedding_chunks") or []

        validated_embedding_chunks = self._validate_search_results(embedding_chunks)
        validated_hyde_embedding_chunks = self._validate_search_results(hyde_embedding_chunks)

        # 2.定义两路检索结果和对应录的权重映射表
        rrf_inputs = [
            (validated_embedding_chunks, 1.0),
            (validated_hyde_embedding_chunks, 1.0)
        ]

        # 3.利用RRF计算两路文档的分数
        rrf_results = self._rrf_merge(rrf_inputs)

        # 4.如果rrf_results为空，则返回state
        if not rrf_results:
            return state

        # 5.将rrf_results添加到state中
        state['rrf_chunks'] = [chunk for chunk, score in rrf_results]

        return state

    def _rrf_merge(self, rrf_inputs: List[Tuple[List[Dict[str, Any]], float]]) -> List[Tuple[Dict[str, Any], float]]:
        """
        Args:
            rrf_inputs: 输入的文档列表，每个文档是一个字典，包含"chunk_id"和"score"字段
        Returns:
            [(chunk,score),(chunk,score),(chunk,score)]
        """
        # 1.遍历每一路的搜索结果列表
        chunk_scores = {}  # {"1001":0.0126,"1002":0.0162....}
        chunk_data = {}  # {"1001":entity_1,"1002":entity_2....}

        # 2.分别遍历混合检索、HyDE检索的搜索结果，进行RRF计算
        for search_results, weight in rrf_inputs:
            for index, entity in enumerate(search_results):
                chunk_id = entity.get("chunk_id")
                if chunk_id is None:
                    continue
                rrf_score = weight / (index + 1 + self.config.rrf_k)
                chunk_scores[chunk_id] = chunk_scores.get(chunk_id, 0) + rrf_score
                chunk_data.setdefault(chunk_id, entity)

        # 3.将融合后的结果按照分数从高到低排序
        sorted_chunks = sorted(chunk_scores.items(), key=lambda x: x[1], reverse=True)
        return [(chunk_data[chunk_id], score) for chunk_id, score in sorted_chunks[:self.config.rrf_max_results]]

    def _validate_search_results(self, chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        检查并转换检索结果的格式，确保每个chunk包含有效的entity字段。

        """
        if not chunks or not isinstance(chunks, list):
            return []
        validated_chunks = []
        for chunk in chunks:
            # 2.1 判断res是否存在且为字典类型
            if not chunk or not isinstance(chunk, dict):
                continue
            # 2.2 获取entity
            entity = chunk.get("entity")
            # 2.3 判断entity是否存在且为字典类型
            if not entity or not isinstance(entity, dict):
                continue
            validated_chunks.append(entity)
        return validated_chunks


if __name__ == '__main__':
    import json

    node = RRFMergeNode()
    state = {
        "embedding_chunks": [
            {"entity": {"chunk_id": 1, "content": "content_1", "item_name": "..."}},
            {"entity": {"chunk_id": 2, "content": "content_2", "item_name": "..."}},
            {"entity": {"chunk_id": 3, "content": "content_3", "item_name": "..."}}
        ],
        "hyde_embedding_chunks": [
            {"entity": {"chunk_id": 2, "content": "content_2", "item_name": "..."}},
            {"entity": {"chunk_id": 4, "content": "content_4", "item_name": "..."}},
            {"entity": {"chunk_id": 1, "content": "content_1", "item_name": "..."}}
        ]
    }
    state = node.process(state)
    json_str = json.dumps(state.get("rrf_chunks"), indent=4, ensure_ascii=False)
    print(json_str)
