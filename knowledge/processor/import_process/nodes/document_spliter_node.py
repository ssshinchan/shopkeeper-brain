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
        chunks = self._assmble_chunks(final_sections)
        self._log_summary(md_content, final_sections)

        state["chunks"] = chunks

        return state

    def _assmble_chunks(self, final_sections):
        chunks = []

        for section in final_sections:
            chunk = {
                "file_title": section.get("file_title"),
                "parent_title": section.get("parent_title"),
                "title": section.get("title"),
                "content": f"{section.get('title', '')}\n\n{section.get('body', '')}",
            }
            if "part" in section:
                chunk["part"] = section.get("part")

            chunks.append(chunk)

        return chunks

    def _split_and_merge_sections(self, sections: List[dict]) -> List[dict]:
        # 1.切分sections
        current_sections = self._split_long_sections(sections)

        # 2.合并sections
        final_sections = self._merge_short_sections(current_sections)

        # 3.返回切分合并后的sections
        return final_sections

    def _merge_short_sections(self, sections: List[dict]) -> List[dict]:
        """
        贪心累加算法：判断连续的两个section是否为同源（副标题相同），如果同源且上一个section的body长度还不到最小值，则让上面一个section吃掉下一个section
        Args:
            current_sections:
            min_content_length:

        Returns:
        """
        min_content_length = self.config.min_content_length

        # 1.判断上一步处理完的sections是否为空，若为空则返回空列表
        if not sections:
            return []

        # 2.使用贪心累加算法对同源的section进行合并
        # 2.1 定义final_sections列表，存放合并后的section
        final_sections = []
        # 2.2 定义current_section变量，存放第一个section
        current_section = sections[0]

        # 2.3 从第二个开始依次遍历sections，采用贪心累加算法进行section合并
        for i in range(1, len(sections)):
            next_section = sections[i]
            # 判断当前section和下一个section是否为同源
            # 如果同源且当前section的body长度小于最小长度，则将下一个section的body添加到当前section的body中
            if current_section["parent_title"] == next_section["parent_title"] and len(
                    current_section["body"]) < min_content_length:
                # 合并 section的body
                current_section["body"] = f"{current_section.get("body", "")}\n\n{next_section.get("body", "")}"
                # 标题回退为父标题
                current_section["title"] = current_section.get("parent_title", current_section.get("title", ""))
                # 更新 part 编号
                if "part" in next_section:
                    current_section["part"] = next_section["part"]
            # 如果不是同源，或者当前section的body长度不小于最小长度
            else:
                # 则将当前current_section添加到final_sections中
                final_sections.append(current_section)
                # 且current_section更新为下一个section
                current_section = next_section
        # 2.4 添加最后一个section
        final_sections.append(current_section)

        # 3.为相同的父标题的多个section进行part编号
        part_counter = {}
        result = []
        for section in final_sections:
            if "part" in section:
                parent_title = section.get("parent_title")
                part_counter[parent_title] = part_counter.get(parent_title, 0) + 1
                section["part"] = f"{part_counter[parent_title]}"
            result.append(section)

        # 4.返回处理后的section列表
        return result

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

    def _log_summary(self, raw_content, sections):
        lines_count = raw_content.count("\n") + 1
        self.logger.info(f"原文档行数: {lines_count}")
        self.logger.info(f"最终切分章节数: {len(sections)}")
        self.logger.info(f"最大切片长度: {self.config.max_content_length}")

        if sections:
            self.logger.info("章节预览:")
            for i, sec in enumerate(sections[:5]):
                title = sec.get("title", "")[:50]
                self.logger.info(f"  {i + 1}. {title}...")
            if len(sections) > 5:
                self.logger.info(f"  ... 还有 {len(sections) - 5} 个章节")

if __name__ == "__main__":
    state: ImportGraphState = {
        "md_content": """
        """
    }
