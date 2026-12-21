# -*-coding:utf-8 -*-
import os

from modelscope import snapshot_download

from core.paths import KNOWLEDGE_ROOT

# 相对于 knowledge 目录：../model/BAAI/bge-m3
model_dir: str = os.path.abspath(
    os.path.join(KNOWLEDGE_ROOT, "..", "model", "BAAI", "bge-m3")
)

local_dir: str = snapshot_download(
    model_id="BAAI/bge-m3",
    local_dir=model_dir
)

if __name__ == '__main__':
    from pymilvus.model.hybrid import BGEM3EmbeddingFunction

    # 1. 加载模型
    bge_m3 = BGEM3EmbeddingFunction(
        model_name=model_dir,  # 本地模型存储路径
        device='cpu',  # 'cpu' or 'cuda:0'
        use_fp16=False  # False / True
    )

    # 2. 生成嵌入
    embeddings = bge_m3.encode_documents(["RS-12 数字万用表"])

    # 3. 提取向量
    dense_vector = embeddings["dense"][0].tolist()   # List[float], 长度 1024
    sparse_matrix = embeddings["sparse"]              # CSR 稀疏矩阵

    # 4. 从 CSR 矩阵提取稀疏向量
    start_idx = sparse_matrix.indptr[0]
    end_idx = sparse_matrix.indptr[1]
    token_ids = sparse_matrix.indices[start_idx:end_idx].tolist()
    weights = sparse_matrix.data[start_idx:end_idx].tolist()
    sparse_vector = dict(zip(token_ids, weights))    # Dict[int, float]