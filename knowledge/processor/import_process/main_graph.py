# -*-coding:utf-8 -*-
import logging

from langgraph.constants import START
from langgraph.graph import StateGraph

from processor.import_process.base import setup_logging
from processor.import_process.nodes.entry_node import EntryNode
from processor.import_process.nodes.pdf_to_md_node import PdfToMdNode
from processor.import_process.state import ImportGraphState, create_default_state


def create_main_graph() -> StateGraph:
    graph = StateGraph(ImportGraphState)

    entry_node = EntryNode()
    pdf_to_md_node = PdfToMdNode()
    graph.add_node(entry_node.name, entry_node)
    graph.add_node(pdf_to_md_node.name, pdf_to_md_node)

    graph.add_edge(START, entry_node.name)
    graph.add_edge(entry_node.name, pdf_to_md_node.name)

    return graph.compile()


if __name__ == "__main__":
    setup_logging(logging.DEBUG)
    graph = create_main_graph()
    state = create_default_state(
        import_file_path=r"D:\programming\code\shopkeeper_brain\knowledge\processor\import_process\import_files\万用表RS-12的使用.pdf",
        file_dir=r"D:\programming\code\shopkeeper_brain\knowledge\processor\import_process\import_files"
    )
    graph.invoke(state)
