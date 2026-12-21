# -*-coding:utf-8 -*-
import json
import logging
import os
import subprocess
import time

from path import Path

from core.paths import KNOWLEDGE_ROOT
from processor.import_process.base import BaseNode, setup_logging
from processor.import_process.exceptions import PdfConversionError
from processor.import_process.state import ImportGraphState


class PdfToMdNode(BaseNode):
    name = "pdf_to_md_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        pdf_path = Path(state["pdf_path"])
        file_dir = Path(state["file_dir"])

        self._execute_mineru(pdf_path, file_dir)
        state["md_path"] = str(self._get_md_path(pdf_path, file_dir))
        return state

    def _execute_mineru(self, pdf_path: Path, file_dir: Path) -> int:
        start_time = time.time()

        process = subprocess.Popen(
            args=["mineru-kit", "parse", str(pdf_path), "-o", str(file_dir)],
            stdout=subprocess.PIPE,  # コマンドのログ出力を取得する
            # stderr=subprocess.PIPE,  # コマンドのエラー出力を取得する
            text=True,  # コマンドの出力をテキストとして取得する
            encoding="utf-8",  # エンコード形式を設定する
            errors="replace",  # エンコードエラーを無視する
            bufsize=1,  # バッファサイズを設定する（1 にすると 1 行ずつ出力できる）
        )

        for line in process.stdout:
            self.logger.info(line.strip())

        process_code = process.wait()
        end_time = time.time()

        if process_code == 0:
            self.logger.info(f"mineru-kit解析PDF成功，耗时: {end_time - start_time:.2f} 秒")
        else:
            self.logger.error(f"mineru-kit解析PDF失败，耗时: {end_time - start_time:.2f} 秒，退出码: {process_code}")
            raise PdfConversionError(message=f"mineru-kit解析PDF失败，退出码: {process_code}", node_name=self.name)

        return process_code

    def _get_md_path(self, pdf_path: Path, file_dir: Path) -> Path:
        md_path = file_dir / f"{pdf_path.stem}.md"

        if not md_path.exists():
            raise PdfConversionError(message=f"转换后的Markdown文件不存在: {md_path}", node_name=self.name)

        return md_path


if __name__ == "__main__":
    setup_logging(logging.DEBUG)
    state = {
        "file_dir": os.path.join(KNOWLEDGE_ROOT, "processor", "import_process", "import_files"),
        "pdf_path": os.path.join(KNOWLEDGE_ROOT, "processor", "import_process", "import_files",
                                 "万用表RS-12的使用.pdf")
    }
    pdf_to_md_node = PdfToMdNode()
    result = pdf_to_md_node.process(state)
    json_str = json.dumps(result, ensure_ascii=False, indent=4)
    print(json_str)
