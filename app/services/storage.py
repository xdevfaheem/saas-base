"""Cloudflare R2 Storage wrapper"""

from contextlib import asynccontextmanager

from aiobotocore.session import get_session
from botocore.exceptions import ClientError
from loguru import logger

from app.core.config import settings


@asynccontextmanager
async def _r2_client():
    session = get_session()
    async with session.create_client(
        "s3",
        endpoint_url=settings.R2_ENDPOINT_URL,
        aws_access_key_id=settings.R2_ACCESS_KEY_ID,
        aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
        region_name=settings.R2_REGION,
    ) as client:
        yield client


def _make_storage_key(owner_id: int, file_id: str, filename: str) -> str:
    return f"files/{owner_id}/{file_id}/{filename}"


async def upload_file(
    file_bytes: bytes,
    owner_id: int,
    file_id: str,
    filename: str,
    content_type: str,
) -> str:
    key = _make_storage_key(owner_id, file_id, filename)
    async with _r2_client() as client:
        await client.put_object(
            Bucket=settings.R2_BUCKET_NAME,
            Key=key,
            Body=file_bytes,
            ContentType=content_type,
        )
    logger.info(f"Uploaded to storage: {key} ({len(file_bytes)} bytes)")
    return key


async def download_file(storage_key: str) -> bytes:
    async with _r2_client() as client:
        response = await client.get_object(
            Bucket=settings.R2_BUCKET_NAME, Key=storage_key
        )
        return await response["Body"].read()


async def delete_file(storage_key: str) -> None:
    async with _r2_client() as client:
        try:
            await client.delete_object(Bucket=settings.R2_BUCKET_NAME, Key=storage_key)
        except ClientError as e:
            if e.response["Error"]["Code"] != "NoSuchKey":
                raise
    logger.info(f"Deleted from storage: {storage_key}")


async def get_presigned_upload_url(storage_key: str, expires_in: int = 3600) -> str:
    """Generate a presigned GET URL for a file, to upload."""
    async with _r2_client() as client:
        return await client.generate_presigned_url(
            "put_object",
            Params={"Bucket": settings.R2_BUCKET_NAME, "Key": storage_key},
            ExpiresIn=expires_in,
        )


async def get_presigned_download_url(storage_key: str, expires_in: int = 3600) -> str:
    """Generate a presigned GET URL for a file, to download."""
    async with _r2_client() as client:
        return await client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.R2_BUCKET_NAME, "Key": storage_key},
            ExpiresIn=expires_in,
        )
