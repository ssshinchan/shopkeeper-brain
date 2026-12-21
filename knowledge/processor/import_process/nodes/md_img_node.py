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
        md_path = Path(state["md_path"])
        image_dict, md_content = self._extract_image_context(md_path)
        image_summary_dict = self._generate_image_summary(image_dict)
        md_content = self._upload_img_and_update_md_content(md_path, image_summary_dict, md_content)

        state["md_content"] = md_content

        return state

    def _extract_image_context(self, md_path: Path) -> tuple[dict[str, tuple[str, str, str]], str]:
        """
        指定された Markdown ファイルから画像（Base64）と画像コンテキストを抽出する。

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

                # 直前のコンテキスト内容を抽出する（タイトル行と画像行の間の行）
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

                # 直後のコンテキスト内容を抽出する（画像行より後ろの行）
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
        コンテキスト内容から指定した長さのテキストを切り出し、画像行をスキップする
        Args:
            extract_content:   コンテキスト内容
            max_chars:  切り出す長さ
            direction:  コンテキストの方向。up は上方へ切り出すこと、down は下方へ切り出すことを表す

        Returns:
            切り出した後のテキストを返す
        """
        # 1. 抽出した内容を行ごとに分割する
        lines = extract_content.split('\n')
        final_paragraph = []
        current_paragraph = []

        # 2. 連続する空でない行を 1 つの段落にまとめる
        for line in lines:
            # 文字列の両端の空白文字を除去する
            stripped_line = line.strip()
            # 現在の行が空行なら、現在の段落を最終結果に追加し、新しい段落を作成する
            if not stripped_line:
                if current_paragraph:
                    final_paragraph.append('\n'.join(current_paragraph))
                    current_paragraph = []
            else:
                # 現在の行が画像行なら、現在の段落を最終結果に追加し、新しい段落を作成する
                if re.match(r"^!\[.*?\]\(.*?\)$", stripped_line):
                    if current_paragraph:
                        final_paragraph.append('\n'.join(current_paragraph))
                        current_paragraph = []
                    continue
                current_paragraph.append(line)

        # 3. 最後の行が空行でない場合も、current_paragraph の内容を 1 つの段落にまとめて最終結果に追加する
        if current_paragraph:
            final_paragraph.append('\n'.join(current_paragraph))

        # 4. max_chars の長さのコンテキストを切り出す
        # direction が up の場合は段落を逆順にする
        if direction == "up":
            final_paragraph.reverse()

        # 5. 段落を走査する
        total_chars = 0
        selected_paragraphs = []
        for para in final_paragraph:
            para_chars = len(para)
            # 選択済み段落の文字数が max_chars を超える場合は段落の追加を停止する
            if total_chars + para_chars > max_chars and selected_paragraphs:
                break
            selected_paragraphs.append(para)
            total_chars += para_chars

        # direction が up の場合は最終的に選択した段落を逆順にする
        if direction == "up":
            selected_paragraphs.reverse()

        #  最終的に選択した段落を文字列に連結して返す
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
        画像要約リクエストのスロットリングを行う。(スライディングウィンドウアルゴリズム)
        Args:
            timestamps: リクエストのタイムスタンプを保持する deque。
            max_requests: 指定された時間内で許可される最大リクエスト数。
            time_window: 時間ウィンドウ（秒単位）。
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
        MinIO に画像をアップロードし、Markdown の内容を新しい画像 URL で更新する。
        Args:
            md_path: Markdown ファイルのパス。
            image_summary_dict: 画像の base64 文字列をキー、その要約を値とする辞書。
            md_content: 元の Markdown 内容。
        Returns:
            新しい画像 URL で更新された Markdown 内容。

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
