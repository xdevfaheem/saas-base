import os
import shutil
import uuid

from fastapi import UploadFile

from app.core.config import settings


# optionally a function to save file in local disk
def save_file_locally(file: UploadFile) -> str:
    file_name = f"{uuid.uuid4()}_{file.filename}"
    file_path = os.path.join(settings.LOCAL_STORAGE_DIR, file_name)

    # Save the file
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return file_name


def load_file_locally(filename):
    file_path = os.path.join(settings.LOCAL_STORAGE_DIR, filename)
    with open(file_path, "rb") as file:
        return file.read()


def stream_file_locally(filename):
    file_path = os.path.join(settings.LOCAL_STORAGE_DIR, filename)
    with open(file_path, "rb") as file:
        while chunk := file.read(settings.FILE_CHUNK_SIZE):
            yield chunk
