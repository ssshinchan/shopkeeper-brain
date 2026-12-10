# -*-coding:utf-8 -*-
import re
from typing import Tuple, List, Dict

from processor.import_process.base import BaseNode
from processor.import_process.state import ImportGraphState
from utils.markdown_utils import MarkdownTableLinearizer
from langchain_text_splitters import RecursiveCharacterTextSplitter


class DocumentSpliterNode(BaseNode):
    name = "document_spliter_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        md_content, file_title = self._get_input(state)

        sections = self._split_by_headings(md_content, file_title)
        final_sections = self._split_and_merge_sections(sections)

        return state

    def _split_and_merge_sections(self, sections: List[dict]) -> List[dict]:
        # 1.切分sections
        current_sections = self._split_long_sections(sections)

        # 2.合并sections
        final_sections = self._merge_short_sections(current_sections)

        # 3.返回切分合并后的sections
        return final_sections

    def _split_long_sections(self, sections: List[dict]) -> List[dict]:
        max_content_length = self.config.max_content_length
        current_sections = []

        for section in sections:
            file_title = section.get("file_title")
            parent_title = section.get("parent_title")
            title = section.get("title")
            body = str(section.get("body"))
            total_length = len(f"${title}\n\n${body}")

            if total_length > max_content_length:
                text_separator = RecursiveCharacterTextSplitter(
                    separators=["\n\n", "\n", "。", "！", "？", ".", "!", "?", " ", ""],
                    chunk_size=max_content_length - len(f"${title}\n\n"),
                    chunk_overlap=0,
                    keep_separator=False  # 切分后的内容是否保留分隔符
                )
                texts = text_separator.split_text(body)
                for i, text in enumerate(texts):
                    current_sections.append({
                        "file_title": file_title,
                        "parent_title": parent_title,
                        "title": title,
                        "body": text,
                        "part": i + 1,
                    })
            else:
                current_sections.append(section)
        return current_sections

    def _get_input(self, state: ImportGraphState) -> Tuple[str, str]:
        md_content = state.get("md_content", "")

        if not md_content:
            raise ValueError("md_content is empty. Please provide valid markdown content.")

        md_content = md_content.replace("\r\n", "\n").replace("\r", "\n")

        return md_content, state.get("file_title", "")

    def _split_by_headings(self, md_content: str, file_title: str) -> List[Dict]:
        # 1.定义所需业务变量 及封装section的闭包函数
        sections: List[dict] = []
        in_fence = False  # 标记是否在代码围栏中
        body_lines = []  # 用于收集按一个标题切分的section的内容行
        current_title_level = 0  # 当前标题的层级 1~6
        current_title = ""  # 遍历的当前标题
        hierarchy = [""] * 7  # 用于保存标题层级，索引0~6：索引1~6存储1~6级标题

        # 定义闭包函数，用于将标题行前面的内容封装为section,将section添加到列表中
        def _get_section() -> Dict:
            body_content = "\n".join(body_lines)
            if body_content or current_title:
                # 获取标题
                title = current_title if current_title else file_title
                # 获取父标题
                parent_title = ""
                for i in range(current_title_level - 1, 0, -1):
                    if hierarchy[i]:
                        parent_title = hierarchy[i]
                        break
                if not parent_title:
                    parent_title = current_title if current_title else file_title

                # 如果body中包含表格，则对表格进行处理
                if "<table>" in body_content:
                    self.logger.info('检测到表格并进行处理...')
                    body_content = MarkdownTableLinearizer.process(body_content)

                # 封装 section
                sections.append({
                    "file_title": file_title,
                    "parent_title": parent_title,
                    "title": title,
                    "body": body_content
                })

        # 2.定义正则表达式寻找md文档标题（包含两个捕获组：标题级别，标题内容）
        title_pattern = re.compile(r"^\s*(#{1,6})\s+(.+)")

        # 3.按行切分文档内容
        content_lines = md_content.split("\n")

        # 4.遍历md文档内容行，收集以标题切分的块（section）
        for content_line in content_lines:
            # 4.1 判断是否存在代码块围栏
            if content_line.strip().startswith("```") or content_line.strip().startswith("~~~"):
                in_fence = not in_fence

            #  4.2 匹配标题行：标题行以 # 开头，要跳过代码块围栏中的注释
            match = title_pattern.match(content_line) if not in_fence else None

            # 4.3 如果匹配到标题行，则将标题行前面的内容封装为section,将section添加到列表中
            if match:
                # 表示当前行是标题行，将标题行前面的内容封装为section,将section添加到列表中
                _get_section()

                # 获取当前标题是几级标题,将标题保存到hierarchy中（使用标题的级别作为索引）
                current_title_level = len(match.group(1))
                current_title = content_line  # 标题携带前面的#号
                hierarchy[current_title_level] = current_title

                # 清空hierarchy中当前标题之后的标题
                for i in range(current_title_level + 1, len(hierarchy)):
                    hierarchy[i] = ""

                # 清空 body_lines
                body_lines = []
            else:
                body_lines.append(content_line)

        # 5.将最后一个section添加到列表中
        _get_section()

        # 6.返回文档列表和是否有标题的bool值
        return sections


if __name__ == "__main__":
    state: ImportGraphState = {
        "md_content": """
        """
    }
