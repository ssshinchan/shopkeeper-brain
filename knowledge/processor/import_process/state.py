"""
导入处理的状态类型定义

定义完整的状态结构和辅助函数
"""

from typing import TypedDict, List

import copy


class ImportGraphState(TypedDict, total=False):
    """
    导入处理图的状态

    包含在整个导入处理过程中传递的所有数据
    """

    # ==================== 任务标识符 ====================
    task_id: str  # 任务ID，用于任务追踪（与Web交互时使用，可实时查看节点处理日志）

    # ==================== 控制标志 ====================
    is_md_read_enabled: bool  # 是否启用MD读取
    is_pdf_read_enabled: bool  # 是否启用PDF读取

    # ==================== 路径信息 ====================
    import_file_path: str  # 导入文件的路径
    file_dir: str  # 导入(输出)文件的目录
    pdf_path: str  # PDF文件的路径
    md_path: str  # 转换后的Markdown文件路径

    # ==================== 文件信息 ====================
    file_title: str  # 文件标题（不含扩展名）
    item_name: str  # 识别出的商品/产品名称（开发者用）

    # ==================== 处理中间数据 ====================
    md_content: str  # Markdown文档内容
    chunks: List  # 文档块列表

    # ==================== 默认状态 ====================


GRAPH_DEFAULT_STATE: ImportGraphState = {
    "task_id": "",
    "is_pdf_read_enabled": False,
    "is_md_read_enabled": False,
    "file_dir": "",
    "import_file_path": "",
    "pdf_path": "",
    "md_path": "",
    "file_title": "",
    "md_content": "",
    "chunks": [],
    "item_name": "",
}


def create_default_state(**overrides) -> ImportGraphState:
    """
    创建默认状态，支持字段覆盖

    Args:
        **overrides: 要覆盖的字段

    Returns:
        新的状态实例

    Examples:
        >>> state = create_default_state(task_id="task_001", local_file_path="doc.pdf")
    """
    state = copy.deepcopy(GRAPH_DEFAULT_STATE)
    state.update(overrides)
    return state


def get_default_state() -> ImportGraphState:
    """
    获取默认状态的副本

    Returns:
        状态的副本（防止污染全局状态）
    """
    return copy.deepcopy(GRAPH_DEFAULT_STATE)