# -*-coding:utf-8 -*-
import logging
import os

from langgraph.constants import START, END
from langgraph.graph import StateGraph

from core.paths import KNOWLEDGE_ROOT
from processor.import_process.base import setup_logging
from processor.import_process.nodes.document_spliter_node import DocumentSpliterNode
from processor.import_process.nodes.embedding_chunks_node import EmbeddingChunksNode
from processor.import_process.nodes.entry_node import EntryNode
from processor.import_process.nodes.item_name_recognition_node import ItemNameRecognitionNode
from processor.import_process.nodes.md_img_node import MdImgNode
from processor.import_process.nodes.milvus_import_node import MilvusImportNode
from processor.import_process.nodes.pdf_to_md_node import PdfToMdNode
from processor.import_process.state import ImportGraphState, create_default_state


def import_route_node(state: ImportGraphState) -> str:
    if state["is_md_read_enabled"]:
        return "md"
    elif state["is_pdf_read_enabled"]:
        return "pdf"
    else:
        return "unsupported"


def create_main_graph():
    graph = StateGraph(ImportGraphState)

    entry_node = EntryNode()
    pdf_to_md_node = PdfToMdNode()
    md_img_node = MdImgNode()
    document_spliter_node = DocumentSpliterNode()
    item_name_recognition_node = ItemNameRecognitionNode()
    embedding_chunks_node = EmbeddingChunksNode()
    milvus_import_node = MilvusImportNode()

    graph.add_node(entry_node.name, entry_node)
    graph.add_node(pdf_to_md_node.name, pdf_to_md_node)
    graph.add_node(md_img_node.name, md_img_node)
    graph.add_node(document_spliter_node.name, document_spliter_node)
    graph.add_node(item_name_recognition_node.name, item_name_recognition_node)
    graph.add_node(embedding_chunks_node.name, embedding_chunks_node)
    graph.add_node(milvus_import_node.name, milvus_import_node)

    graph.add_edge(START, entry_node.name)
    graph.add_conditional_edges(entry_node.name, import_route_node, {
        "pdf": pdf_to_md_node.name,
        "md": md_img_node.name,
        "unsupported": END
    })
    graph.add_edge(pdf_to_md_node.name, md_img_node.name)
    graph.add_edge(md_img_node.name, document_spliter_node.name)
    graph.add_edge(document_spliter_node.name, item_name_recognition_node.name)
    graph.add_edge(item_name_recognition_node.name, embedding_chunks_node.name)
    graph.add_edge(embedding_chunks_node.name, milvus_import_node.name)

    return graph.compile()


if __name__ == "__main__":
    setup_logging(logging.DEBUG)
    graph = create_main_graph()
    import_file_path: str = os.path.join(
        KNOWLEDGE_ROOT, "processor", "import_process", "import_files", "万用表RS-12的使用.pdf"
    )
    # import_file_path: str = os.path.join(KNOWLEDGE_ROOT, "..", "out", "万用表RS-12的使用.md")
    file_dir: str = os.path.abspath(os.path.join(KNOWLEDGE_ROOT, "..", "out"))
    state = create_default_state(
        import_file_path=import_file_path,
        file_dir=file_dir
    )
    graph.invoke(state)
