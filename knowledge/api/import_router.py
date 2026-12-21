# -*-coding:utf-8 -*-
from typing import Annotated

import uvicorn
from fastapi import Depends, FastAPI, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from starlette.staticfiles import StaticFiles

from core.deps import get_upload_service
from core.paths import FRONT_PAGE_DIR
from schema.upload_schema import UploadResponse, TaskStatusResponse
from services.upload_service import UploadService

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
        upload_service: Annotated[UploadService, Depends(get_upload_service)],
):
    import_file_path, task_id, remote_url = upload_service.process_upload_file(file)
    return UploadResponse(message="File uploaded successfully", task_id=task_id, remote_url=remote_url)


@app.get("/status/{task_id}", response_model=TaskStatusResponse)
def get_task_status(task_id: str):
    print(task_id)
    return {"msg": f"get_task_status! {task_id}"}


if __name__ == "__main__":
    uvicorn.run(
        app=app,
        host="localhost",
        port=8000,
        log_level="info"
    )
