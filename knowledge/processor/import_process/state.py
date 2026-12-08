"""

インポート処理の状態型定義



完全な状態構造と補助関数を定義する

"""

from typing import TypedDict, List

import copy


class ImportGraphState(TypedDict, total=False):


    """

    インポート処理グラフの状態



    インポート処理全体を通じて受け渡されるすべてのデータを含む

    """

    # ==================== タスク識別子 ====================

    task_id: str  # タスク ID。タスク追跡用（Web 連携時に使用し、ノードの処理ログをリアルタイムに確認できる）

    # ==================== 制御フラグ ====================

    is_md_read_enabled: bool  # MD 読み込みを有効にするか

    is_pdf_read_enabled: bool  # PDF 読み込みを有効にするか

    # ==================== パス情報 ====================

    import_file_path: str  # インポートファイルのパス

    file_dir: str  # インポート(出力)ファイルのディレクトリ

    pdf_path: str  # PDF ファイルのパス

    md_path: str  # 変換後の Markdown ファイルのパス

    # ==================== ファイル情報 ====================

    file_title: str  # ファイルタイトル（拡張子なし）

    item_name: str  # 識別された商品/製品名（開発者向け）

    # ==================== 処理中間データ ====================

    md_content: str  # Markdown ドキュメントの内容

    chunks: List  # ドキュメントチャンクのリスト

    # ==================== デフォルト状態 ====================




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
    デフォルト状態を作成する。フィールドの上書きをサポートする

    Args:
        **overrides: 上書きするフィールド

    Returns:
        新しい状態インスタンス

    Examples:
        >>> state = create_default_state(task_id="task_001", local_file_path="doc.pdf")
    """
    state = copy.deepcopy(GRAPH_DEFAULT_STATE)
    state.update(overrides)
    return state


def get_default_state() -> ImportGraphState:
    """
    デフォルト状態のコピーを取得する

    Returns:
        状態のコピー（グローバル状態の汚染を防ぐ）
    """
    return copy.deepcopy(GRAPH_DEFAULT_STATE)
