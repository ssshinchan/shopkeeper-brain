# -*-coding:utf-8 -*-
from typing import Annotated

import uvicorn
from fastapi import Depends, FastAPI, UploadFile, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from starlette.staticfiles import StaticFiles

from core.deps import get_upload_service
from core.paths import FRONT_PAGE_DIR
from processor.import_process.base import setup_logging
from schema.upload_schema import UploadResponse, TaskStatusResponse
from services.upload_service import UploadService
from utils.task_util import get_task_info

app = FastAPI(title="Knowledge API", description="Knowledge API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,  # ← 默认值，可以省略
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/front", StaticFiles(directory=FRONT_PAGE_DIR))


@app.post("/upload", response_model=UploadResponse)
def upload_file(
        file: UploadFile,
        background_tasks: BackgroundTasks,
        upload_service: Annotated[UploadService, Depends(get_upload_service)],
):
    import_file_path, file_dir, task_id, remote_url = upload_service.process_upload_file(file)
    background_tasks.add_task(upload_service.run_import_graph, import_file_path, file_dir, task_id)

    return UploadResponse(message="File uploaded successfully", task_id=task_id, remote_url=remote_url)


@app.get("/status/{task_id}", response_model=TaskStatusResponse)
def get_task_status(task_id: str):
    return TaskStatusResponse(**get_task_info(task_id))


if __name__ == "__main__":
    setup_logging()
    uvicorn.run(
        app=app,
        host="localhost",
        port=8000,
        log_level="info"
    )
