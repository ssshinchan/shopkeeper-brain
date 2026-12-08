"""
インポート処理のカスタム例外クラス

統一されたエラーハンドリングを行い、より明確なエラー情報を提供する
"""


class ImportProcessError(Exception):
    """インポート処理の基底例外"""

    def __init__(self, message: str, node_name: str = "", cause: Exception = None):
        self.node_name = node_name
        self.cause = cause
        super().__init__(message)

    def __str__(self):
        parts = []
        if self.node_name:
            parts.append(f"[{self.node_name}]")
        parts.append(super().__str__())
        if self.cause:
            parts.append(f"(原因: {self.cause})")
        return " ".join(parts)



class StateFieldError(ImportProcessError):
    """状態フィールドのエラー。

    state から必須フィールドを取得する際に、欠落・空・型不一致の場合に送出される。

    Attributes:
        field_name: 欠落または無効なフィールド名。
        expected_type: 期待されるフィールド型（任意）。
    """

    def __init__(
            self,
            node_name: str = "",
            field_name: str = "",
            expected_type: type = None,
            message: str = "",
            cause: Exception = None,
    ):
        self.field_name = field_name
        self.expected_type = expected_type
        if not message:
            message = f"状态字段 '{field_name}' 缺失或无效"
            if expected_type:
                message += f"，期望类型: {expected_type.__name__}"
        super().__init__(message, node_name=node_name, cause=cause)


class ConfigurationError(ImportProcessError):
    """設定エラー：環境変数の欠落、または設定値が無効"""
    pass


class FileProcessingError(ImportProcessError):
    """ファイル処理エラー：ファイルが存在しない、形式不正、読み書き失敗"""
    pass


class PdfConversionError(FileProcessingError):
    """PDF 変換エラー：MinerU の変換失敗"""
    pass


class ImageProcessingError(FileProcessingError):
    """画像処理エラー：画像要約、アップロードの失敗"""
    pass


class DocumentSplitError(ImportProcessError):
    """文書分割エラー：分割ロジックの異常"""
    pass


class EmbeddingError(ImportProcessError):
    """ベクトル化エラー：モデル呼び出しの失敗、ベクトル生成の異常"""
    pass


class LLMError(ImportProcessError):
    """LLM 呼び出しエラー：API 呼び出しの失敗、レスポンス解析の失敗"""
    pass


class StorageError(ImportProcessError):
    """ストレージエラー：データベース操作の失敗"""
    pass


class MilvusError(StorageError):
    """Milvus ストレージエラー"""
    pass

class Neo4jError(StorageError):
    """Neo4j ストレージエラー"""
    pass

class MinioError(StorageError):
    """MinIO ストレージエラー"""
    pass


class ValidationError(ImportProcessError):
    """データ検証エラー：入力データが想定どおりでない"""
    pass
