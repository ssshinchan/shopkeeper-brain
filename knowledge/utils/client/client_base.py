import os
import logging
import threading
from typing import TypeVar, Optional

logger = logging.getLogger(__name__)

T = TypeVar("T")


class BaseClientManager:
    """
    クライアントマネージャーの基底クラス。以下を提供する：
        - _require_env(): 環境変数の検証
        - _get_or_create(): ダブルチェックロックのテンプレートメソッド

    サブクラスは「クライアントをどう作成するか」だけに集中すればよく、ロック処理を繰り返し書く必要はない。
    """

    @staticmethod
    def _require_env(key: str) -> str:
        """必須の環境変数を読み込む。欠落している場合は即座に例外を送出する。"""
        value = os.getenv(key)
        if not value:
            raise EnvironmentError(f"缺少必需的环境变量: {key}")
        return value

    @classmethod
    def _get_or_create(cls, attr_name: str, lock: threading.Lock, factory):
        """
        ダブルチェックロックの汎用テンプレート。
        Args:
            attr_name: クラス属性名（例: "_minio_client"）
            lock: 対応するスレッドロック
            factory: 引数なしのファクトリ関数。クライアントインスタンスを返す

        Returns:
            キャッシュ済み、または新しく作成したクライアントインスタンス
        """
        # 1 回目のチェック（ロックなしの高速パス）
        instance = getattr(cls, attr_name, None)
        if instance is not None:
            return instance

        with lock:
            # 2 回目のチェック（ロック保持中、並行実行による重複生成を防ぐ）
            instance = getattr(cls, attr_name, None)
            if instance is not None:
                return instance

            instance = factory()
            setattr(cls, attr_name, instance)
            return instance
