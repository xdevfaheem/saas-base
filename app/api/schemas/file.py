from datetime import datetime

from pydantic import BaseModel


class FileResponse(BaseModel):
    id: str
    filename: str
    content_type: str
    file_size: int
    created_at: datetime

    model_config = {"from_attributes": True}
