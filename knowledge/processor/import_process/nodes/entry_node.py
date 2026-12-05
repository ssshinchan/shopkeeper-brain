# -*-coding:utf-8 -*-
from path import Path

from knowledge.processor.import_process.base import BaseNode
from knowledge.processor.import_process.state import ImportGraphState
from processor.import_process.exceptions import StateFieldError


class EntryNode(BaseNode):
    name = "entry_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        import_file_path = state["import_file_path"]
        file_dir = state["file_dir"]
        pdf_path = state["pdf_path"]
        md_path = state["md_path"]

        if not import_file_path or not file_dir:
            raise StateFieldError(message="文件目录或路径不存在", field_name="import_file_path or file_dir",
                                  node_name=self.name)

        path = Path(import_file_path)

        if not path.exists():
            raise StateFieldError(message="文件不存在", field_name="import_file_path", node_name=self.name)

        if path.suffix.lower() == ".pdf":
            state["pdf_path"] = import_file_path
            state["is_pdf_read_enabled"] = True
        elif path.suffix.lower() == ".md":
            state["md_path"] = import_file_path
            state["is_md_read_enabled"] = True
        else:
            raise StateFieldError(message="文件格式不支持", field_name="import_file_path", node_name=self.name)

        state["file_title"] = path.stem

        return state
