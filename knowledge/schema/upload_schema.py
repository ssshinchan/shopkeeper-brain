# -*-coding:utf-8 -*-
from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    message: str = Field(..., description="Upload response message")
    task_id: str = Field(..., description="Task ID for tracking the upload status")
    remote_url: str = Field(..., description="URL of the uploaded file in remote storage")


class TaskStatusResponse(BaseModel):
    status: str = Field(..., description="Current status of the task")
    done_list: list[str] = Field(..., description="List of completed tasks")
    running_list: list[str] = Field(..., description="List of tasks currently running")
    durations: dict[str, float] = Field(..., description="Duration of the task in seconds")
