"""
インポート処理ノードの基底クラス

統一されたノードインターフェース仕様を定義し、共通機能を提供する
"""
import time
from abc import ABC, abstractmethod
from typing import TypeVar, Optional
import logging

from knowledge.processor.import_process.config import ImportConfig, get_config
from knowledge.processor.import_process.exceptions import ImportProcessError
from utils.task_util import add_running_task, add_done_task, add_node_duration

T = TypeVar("T")  # 汎用の状態型


class BaseNode(ABC):
    """
    インポート処理ノードの基底クラス

    すべてのノードクラスはこの基底クラスを継承し、process メソッドを実装する。
    基底クラスは統一されたログ出力、タスク追跡、エラーハンドリングを提供する。

    使用例:
        class MyNode(BaseNode):
            name = "my_node"

            def process(self, state):
                # 具体的な処理を実装する
                return state

        # LangGraph のノードとして使用する
        node = MyNode()
        workflow.add_node("my_node", node)
    """

    name: str = "base_node"  # ノード名。サブクラスでオーバーライドすること

    def __init__(self, config: Optional[ImportConfig] = None):
        """
        ノードを初期化する

        Args:
            config: 設定オブジェクト。省略時はグローバル設定を使用する
        """
        self.config = config or get_config()
        self.logger = logging.getLogger(f"import.{self.name}")

    def __call__(self, state: T) -> T:
        """
        ノード実行のエントリーポイント

        LangGraph がノードを呼び出す際にこのメソッドが呼ばれる。
        統一されたログ出力、タスク追跡、例外処理を提供する。

        Args:
            state: グラフの状態辞書

        Returns:
            更新後の状態辞書

        Raises:
            ImportProcessError: ノードの実行に失敗した場合に送出される
        """

        self.logger.info(f"--- {self.name} 开始 ---")

        try:
            task_id = state.get("task_id")
            start_time = time.time()
            add_running_task(task_id, self.name)

            result = self.process(state)
            self.logger.info(f"--- {self.name} 完成 ---")

            add_done_task(task_id, self.name)
            add_node_duration(task_id, self.name, time.time() - start_time)

            return result
        except ImportProcessError:
            # すでにカスタム例外なのでそのまま送出する
            raise
        except Exception as e:
            self.logger.error(f"{self.name} 执行失败: {e}")
            raise ImportProcessError(
                message=str(e),
                node_name=self.name,
                cause=e
            )

    @abstractmethod
    def process(self, state: T) -> T:
        """
        ノードのコア処理ロジック

        サブクラスはこのメソッドを必ず実装する。

        Args:
            state: グラフの状態辞書

        Returns:
            更新後の状態辞書
        """
        pass

    def log_step(self, step_name: str, message: str = ""):
        """
        ステップログを記録する

        Args:
            step_name: ステップ名
            message: 補足情報
        """
        log_msg = f"[{step_name}]"
        if message:
            log_msg += f" {message}"
        self.logger.info(log_msg)


# ログフォーマットを設定する
def setup_logging(level: int = logging.INFO):
    """
    インポート処理のログを設定する

    Args:
        level: ログレベル
    """
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
