import base64
import hashlib
import io
import logging
import os
import re
import time
from collections import deque
from pathlib import Path

from core.paths import KNOWLEDGE_ROOT
from processor.import_process.base import BaseNode, setup_logging
from processor.import_process.exceptions import ImageProcessingError
from processor.import_process.state import ImportGraphState
from utils.client.ai_clients import AIClients
from utils.client.storage_clients import StorageClients


class MdImgNode(BaseNode):
    """
    Markdown图像处理节点
    负责处理Markdown文档中的Base64编码图像，生成图像摘要并上传到存储服务
    """

    name = "md_img_node"
    _IMAGE_SUMMARY_PROMPT = """任务：为Markdown文档中的图片生成一个简短的中文标题。
背景信息：
1. 所属文档标题："{title_content}"
2. 图片上下文：
   {img_context}
请结合图片视觉内容和上述上下文信息，用中文简要总结这张图片的内容，
生成一个精准的中文标题（不要包含"图片"二字）。"""

    __IMAGE_PATTERN = re.compile(
        r"!\[[^\]]*\]\(data:image(?:\/[a-zA-Z0-9+.-]+)?;base64,(?P<image_base64>[A-Za-z0-9+/]+={0,2})\)")
    __TITLE_PATTERN = re.compile(r'^#{1,6}\s+')

    def process(self, state: ImportGraphState) -> ImportGraphState:
        """
        处理Markdown文档中的图像

        Args:
            state (ImportGraphState): 导入图状态对象

        Returns:
            ImportGraphState: 更新后的导入图状态对象
        """
        md_path = Path(state["md_path"])
        image_dict, md_content = self._extract_image_context(md_path)
        image_summary_dict = self._generate_image_summary(image_dict)
        md_content = self._upload_img_and_update_md_content(md_path, image_summary_dict, md_content)

        state["md_content"] = md_content

        return state

    def _extract_image_context(self, md_path: Path) -> tuple[dict[str, tuple[str, str, str]], str]:
        """
        从指定的Markdown文件中提取图像（Base64）和图像上下文

        Args:
            md_path (Path): Markdown文件路径

        Returns:
            tuple[dict[str, tuple[str, str, str]], str]: 图像字典和Markdown内容
                图像字典的键为Base64编码，值为(title_content, img_pre_context, img_post_context)三元组
        """
        try:
            with md_path.open("r", encoding="utf-8") as f:
                md_content = f.read()
        except IOError as e:
            raise ImageProcessingError(f"Failed to read markdown ${md_path}", self.name, e)

        md_content_lines = md_content.split("\n")
        image_context_dict: dict[str, tuple[str, str, str]] = {}

        for i, line in enumerate(md_content_lines):
            image_match = MdImgNode.__IMAGE_PATTERN.search(line)
            if image_match:
                image_content_index = i
                image_base64 = image_match.group("image_base64")

                # 提取前面的上下文内容（标题行与图像行之间的行）
                context_title_index = -1
                context_title = ""
                for j in range(image_content_index - 1, -1, -1):
                    title_match = MdImgNode.__TITLE_PATTERN.match(md_content_lines[j])
                    if title_match:
                        context_title = md_content_lines[j]
                        context_title_index = j
                        break
                previous_context_content = "\n".join(md_content_lines[context_title_index + 1:image_content_index])
                cut_previous_context_content = self._extract_context_with_limit(previous_context_content, 200, "up")

                # 提取后面的上下文内容（图像行之后的行）
                following_title_index = len(md_content_lines)
                for j in range(image_content_index + 1, len(md_content_lines)):
                    title_match = MdImgNode.__TITLE_PATTERN.match(md_content_lines[j])
                    if title_match:
                        following_title_index = j
                        break
                following_context_content = "\n".join(md_content_lines[image_content_index + 1:following_title_index])
                cut_following_context_content = self._extract_context_with_limit(following_context_content, 200, "down")

                if image_base64 not in image_context_dict:
                    self.logger.debug(
                        f"Extracted image context for image: {image_base64[:10]}... with title: {context_title}")
                    image_context_dict[image_base64] = \
                        (context_title, cut_previous_context_content, cut_following_context_content)

        return image_context_dict, md_content

    def _extract_context_with_limit(self, extract_content: str, max_chars: int, direction: str) -> str:
        """
        从上下文内容中提取指定长度的文本，并跳过图像行

        Args:
            extract_content: 上下文内容
            max_chars: 要提取的长度
            direction: 上下文的方向。up表示向上提取，down表示向下提取

        Returns:
            返回截取后的文本
        """
        # 1. 将提取的内容按行分割
        lines = extract_content.split('\n')
        final_paragraph = []
        current_paragraph = []

        # 2. 将连续的非空行合并为一个段落
        for line in lines:
            # 去除字符串两端的空白字符
            stripped_line = line.strip()
            # 如果当前行为空行，则将当前段落添加到最终结果并创建新段落
            if not stripped_line:
                if current_paragraph:
                    final_paragraph.append('\n'.join(current_paragraph))
                    current_paragraph = []
            else:
                # 如果当前行为图像行，则将当前段落添加到最终结果并创建新段落
                if re.match(r"^!\[.*?\]\(.*?\)$", stripped_line):
                    if current_paragraph:
                        final_paragraph.append('\n'.join(current_paragraph))
                        current_paragraph = []
                    continue
                current_paragraph.append(line)

        # 3. 如果最后一行不是空行，则也将current_paragraph的内容作为一个段落添加到最终结果
        if current_paragraph:
            final_paragraph.append('\n'.join(current_paragraph))

        # 4. 截取max_chars长度的上下文
        # 如果direction是up，则将段落反转
        if direction == "up":
            final_paragraph.reverse()

        # 5. 遍历段落
        total_chars = 0
        selected_paragraphs = []
        for para in final_paragraph:
            para_chars = len(para)
            # 如果已选择段落的字符数超过max_chars并且已有选择的段落，则停止添加段落
            if total_chars + para_chars > max_chars and selected_paragraphs:
                break
            selected_paragraphs.append(para)
            total_chars += para_chars

        # 如果direction是up，则将最终选择的段落反转
        if direction == "up":
            selected_paragraphs.reverse()

        # 将最终选择的段落连接成字符串返回
        return '\n\n'.join(selected_paragraphs)

    def _generate_image_summary(self, image_dict: dict) -> dict:
        image_summary_dict = {}
        timestamps = deque()

        for image_base64, (context_title, previous_context, following_context) in image_dict.items():
            self._throttle_summary_request(timestamps, max_requests=5, time_window=30)
            create = AIClients.get_vlm_client().chat.completions.create(
                model=self.config.vl_model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": MdImgNode._IMAGE_SUMMARY_PROMPT.format(
                                    title_content=context_title,
                                    img_context=f"上文内容：{previous_context}\n下文内容：{following_context}"
                                )
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{image_base64}"
                                },
                            }
                        ]
                    }
                ]

            )
            image_summary_dict[image_base64] = create.choices[0].message.content

        return image_summary_dict

    def _throttle_summary_request(self, timestamps: deque, max_requests: int, time_window: int = 30) -> None:
        """
        对图像摘要请求进行限流。(滑动窗口算法)

        Args:
            timestamps: 保存请求时间戳的deque。
            max_requests: 在指定时间内允许的最大请求数。
            time_window: 时间窗口（秒）。
        """
        current_time = time.monotonic()
        while timestamps and current_time - timestamps[0] > time_window:
            timestamps.popleft()

        if len(timestamps) >= max_requests:
            sleep_time = time_window - (current_time - timestamps[0])
            self.logger.info(f"Throttling requests. Sleeping for {sleep_time:.2f} seconds.")
            time.sleep(sleep_time)

        timestamps.append(time.monotonic())

    def _upload_img_and_update_md_content(
            self, md_path: Path,
            image_summary_dict: dict[str, dict[str, str]],
            md_content: str
    ) -> str:
        """
        将图像上传到MinIO，并用新的图像URL更新Markdown内容。

        Args:
            md_path: Markdown文件路径。
            image_summary_dict: 以图像base64字符串为键，其摘要为值的字典。
            md_content: 原始Markdown内容。

        Returns:
            使用新图像URL更新后的Markdown内容。
        """
        for image_base64, image_summary in image_summary_dict.items():
            image_bytes = base64.b64decode(image_base64)
            image_filename = hashlib.sha256(image_bytes).hexdigest()
            StorageClients.get_minio_client().put_object(
                bucket_name=self.config.minio_bucket,
                object_name=f"{md_path.stem}/{image_filename}.jpg",
                data=io.BytesIO(image_bytes),
                length=len(image_bytes),
            )

            image_url = f"{self.config.minio_endpoint}/{self.config.minio_bucket}/{md_path.stem}/{image_filename}.jpg"
            self.logger.info(f"Uploaded image to MinIO: {image_url}")

            md_content = md_content.replace(f"![](data:image/jpeg;base64,{image_base64})",
                                            f"![{image_summary}]({image_url})")

        return md_content


if __name__ == "__main__":
    setup_logging(logging.DEBUG)
    node = MdImgNode()
    state: ImportGraphState = {
        "md_path": os.path.abspath(
            os.path.join(KNOWLEDGE_ROOT, "..", "out", "万用表RS-12的使用.md")
        )
    }
    state = node.process(state)
    print(state)