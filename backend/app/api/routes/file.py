import uuid

import magic
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.schemas.file import FileResponse
from app.core.config import settings
from app.db.crud import file as file_crud
from app.db.models.file import File
from app.db.models.user import User
from app.db.session import get_db
from app.services import storage

router = APIRouter(prefix="/files", tags=["Files"])

_ALLOWED_CONTENT_TYPES = {
    "application/pdf": "pdf",
    "text/plain": "txt",
    "text/txt": "txt",
}



async def _validate_file(uploaded_file: UploadFile) -> tuple[str, str, bytes]:

    # validate file size limit
    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    if uploaded_file.size is not None and uploaded_file.size > max_bytes:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"File exceeds maximum size of {settings.MAX_FILE_SIZE_MB}MB",
        )

    file_bytes = await uploaded_file.read()
    if not file_bytes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File is empty")

    # validate file content
    content_type = magic.from_buffer(file_bytes, mime=True)
    if content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Unsupported file type. Allowed: {', '.join(_ALLOWED_CONTENT_TYPES.values())}",
        )

    filename = uploaded_file.filename or f"file.{_ALLOWED_CONTENT_TYPES[content_type]}"

    return content_type, filename, file_bytes


@router.post(
    "/upload",
    response_model=FileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a file to object storage.",
)
async def upload_file(
    file: UploadFile,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> File:

    content_type, filename, file_bytes = await _validate_file(file)

    file_id = str(uuid.uuid4())

    # upload file bytes to object storage
    storage_key = await storage.upload_file(
        file_bytes=file_bytes,
        owner_id=user.id,
        file_id=file_id,
        filename=filename,
        content_type=content_type,
    )

    file_obj = await file_crud.create_file(
        db,
        file_id=file_id,
        owner_id=user.id,
        filename=filename,
        content_type=content_type,
        file_size=file.size or len(file_bytes),
        storage_key=storage_key,
    )

    return file_obj


@router.get(
    "",
    response_model=list[FileResponse],
    summary="List all the uploaded files.",
)
async def list_files(
    skip: int = 0,
    limit: int = 100,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[File]:

    files = await file_crud.list_files(db, user.id, skip=skip, limit=limit)
    return files


@router.get(
    "/{file_id}",
    response_model=FileResponse,
    summary="Get a single file's metadata.",
)
async def get_file(
    file_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> File:

    file = await file_crud.get_file(db, file_id, owner_id=user.id)
    if not file:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    return file


@router.get(
    "/{file_id}/download",
    summary="Download an upload file. Redirects to presigned r2 download url.",
)
async def download_file(
    file_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:

    file = await file_crud.get_file(db, file_id, owner_id=user.id)
    if not file:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    url = await storage.get_presigned_download_url(file.storage_key)
    return RedirectResponse(url)


@router.delete(
    "/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a file and remove it from storage.",
)
async def delete_file(
    file_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:

    file = await file_crud.get_file(db, file_id, owner_id=user.id)
    if not file:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    # remove from cloud object storage
    await storage.delete_file(file.storage_key)

    # delete the file from db as well
    await file_crud.delete_file(db, file_id, owner_id=user.id)
