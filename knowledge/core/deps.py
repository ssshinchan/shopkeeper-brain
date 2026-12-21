# -*-coding:utf-8 -*-
from functools import lru_cache
from typing import Annotated

from services.upload_service import UploadService

@lru_cache
def get_upload_service() -> Annotated[UploadService, "UploadService"]:
    return UploadService()
