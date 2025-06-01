import uuid

from fastapi import UploadFile
from minio import Minio

from app.core.config import settings

s3_client = Minio(
    endpoint=settings.S3_ENDPOINT,
    access_key=settings.S3_ACCESS_KEY,
    secret_key=settings.S3_SECRET_KEY,
    secure=True,
)
if not s3_client.bucket_exists(settings.S3_BUCKET):
    s3_client.make_bucket(settings.S3_BUCKET)


def save_file_s3(file: UploadFile):
    file_name = str(uuid.uuid4()) + "_" + file.filename
    s3_client.put_object(
        bucket_name=settings.S3_BUCKET,
        object_name=file_name,
        data=file.file,
        content_type=file.content_type,
        length=file.size,
    )
    return file_name


def load_file_s3(filename):
    response = s3_client.get_object(settings.S3_BUCKET, filename)
    try:
        if response:
            return response.read(decode_content=True)
    finally:
        if response:
            response.close()
            response.release_conn()


def stream_file_s3(filename):
    response = s3_client.get_object(settings.S3_BUCKET, filename)
    try:
        if response:
            for chunk in response.stream(settings.FILE_CHUNK_SIZE):
                yield chunk
    finally:
        if response:
            response.close()
            response.release_conn()
