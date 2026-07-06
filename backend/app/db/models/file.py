from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqladmin import ModelView
from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.utils import _utcnow
from app.db.session import Base

if TYPE_CHECKING:
    from app.db.models.user import User


class File(Base):
    __tablename__ = "files"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    owner_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(256), nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="mime type inferred via libmagic"
    )
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, comment="bytes")
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    owner: Mapped["User"] = relationship(back_populates="files", lazy="noload")


class FileAdmin(ModelView, model=File):
    name = "File"
    name_plural = "Files"
    icon = "fa-solid fa-file"
    category = "Content"

    column_list = [
        File.id,
        File.filename,
        File.owner_id,
        File.content_type,
        File.file_size,
        File.created_at,
    ]
    column_searchable_list = [File.filename, File.owner_id]
    column_sortable_list = [File.filename, File.file_size, File.created_at]
    column_default_sort = [(File.created_at, True)]
    column_labels = {
        File.id: "Id",
        File.filename: "Filename",
        File.owner_id: "Owner Id",
        File.content_type: "Content Type",
        File.file_size: "Size (bytes)",
        File.created_at: "Uploaded at",
    }

    # storage_key points at the actual bytes in object storage. Letting an
    # admin retype it here would silently repoint the DB row at different
    # content, so keep it read-only; files are created via the upload flow,
    # not from this panel.
    form_excluded_columns = [File.storage_key, File.owner]
    can_create = False

    page_size = 20
    page_size_options = [25, 50, 100, 200]
