from typing import Optional

from pydantic import BaseModel, EmailStr, constr


# Input for signup / create user
class UserCreate(BaseModel):
    full_name: constr(max_length=30)
    email: EmailStr
    password: constr(min_length=8)


class UserLogin(BaseModel):
    email: EmailStr
    password: constr(min_length=8)


# Input for update operations
class UserUpdate(BaseModel):
    full_name: Optional[constr(max_length=30)] = None
    email: Optional[EmailStr] = None
    old_password: Optional[constr(min_length=8)] = None
    new_password: Optional[constr(min_length=8)] = None
