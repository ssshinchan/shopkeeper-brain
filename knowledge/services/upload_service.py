# -*-coding:utf-8 -*-
import os.path
import shutil
import uuid
from datetime import datetime

from fastapi import UploadFile

from core.paths import UPLOAD_DIR
from processor.import_process.config import get_config
from processor.import_process.main_graph import create_main_graph
from processor.import_process.state import create_default_state
from utils.client.client_base import logger
from utils.client.storage_clients import StorageClients
from utils.task_util import update_task_status, TASK_STATUS_PROCESSING, TASK_STATUS_FAILED, TASK_STATUS_COMPLETED


class UploadService:

    def process_upload_file(self, file: UploadFile) -> tuple[str, str, str, str]:
        task_id = uuid.uuid7().hex
        file_dir = os.path.join(UPLOAD_DIR, task_id)

        import_file_path = self.save_upload_file_to_local(file, file_dir)

        remote_url = self.save_upload_file_to_minio(import_file_path, file.filename)

        return import_file_path, file_dir, task_id, remote_url

    def save_upload_file_to_minio(self, import_file_path: str, filename: str) -> str:
        minio_client = StorageClients.get_minio_client()
        object_name = f"origin_files/{datetime.now().strftime("%Y%m%d")}/{filename}"

        bucket_name = os.getenv("MINIO_BUCKET_NAME", "knowledge")
        try:
            minio_client.fput_object(
                bucket_name=bucket_name,
                object_name=object_name,
                file_path=import_file_path,
            )
        except Exception as e:
            logger.error(f"Failed to upload file to MinIO: {e}")

        return f"{get_config().get_minio_base_url()}/{bucket_name}/{object_name}"

    def save_upload_file_to_local(self, file: UploadFile, upload_file_dir: str) -> str:
        os.makedirs(upload_file_dir, exist_ok=True)
        import_file_path = os.path.join(upload_file_dir, file.filename if file.filename else "uploaded_file")
        with open(import_file_path, "wb") as dest_file:
            shutil.copyfileobj(file.file, dest_file)

        return import_file_path

    def run_import_graph(self, import_file_path: str, file_dir: str, task_id: str):
        # 更新任务状态为 processing
        update_task_status(task_id, TASK_STATUS_PROCESSING)
        graph = create_main_graph()
        state = create_default_state()
        state["import_file_path"]= import_file_path
        state["file_dir"]= file_dir
        state["task_id"]= task_id
        try:
            for event in graph.stream(state):
                for node_name, node_output in event.items():
                    logger.info(f"{node_name}节点输出：{node_output}")

            # 任务完成后更新状态为 completed
            update_task_status(task_id, TASK_STATUS_COMPLETED)
        except Exception as e:
            update_task_status(task_id, TASK_STATUS_FAILED)
            logger.error(f"Error occurred during graph execution: {e}")