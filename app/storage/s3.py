import uuid

from fastapi import UploadFile
from minio import Minio

from app.core.config import (
    FILE_CHUNK_SIZE,
    S3_ACCESS_KEY,
    S3_BUCKET,
    S3_ENDPOINT,
    S3_SECRET_KEY,
)

s3_client = Minio(
    endpoint=S3_ENDPOINT,
    access_key=S3_ACCESS_KEY,
    secret_key=S3_SECRET_KEY,
    secure=True,
)
if not s3_client.bucket_exists(S3_BUCKET):
    s3_client.make_bucket(S3_BUCKET)


def save_file_s3(file: UploadFile):
    file_name = str(uuid.uuid4()) + "_" + file.filename
    s3_client.put_object(
        bucket_name=S3_BUCKET,
        object_name=file_name,
        data=file.file,
        content_type=file.content_type,
        length=file.size,
    )
    return file_name


def load_file_s3(filename):
    response = s3_client.get_object(S3_BUCKET, filename)
    try:
        if response:
            return response.read(decode_content=True)
    finally:
        if response:
            response.close()
            response.release_conn()


def stream_file_s3(filename):
    response = s3_client.get_object(S3_BUCKET, filename)
    try:
        if response:
            for chunk in response.stream(FILE_CHUNK_SIZE):
                yield chunk
    finally:
        if response:
            response.close()
            response.release_conn()
