from typing import Optional

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=8, max_length=72)
    display_name: str = Field(default="", max_length=80)


class LoginIn(BaseModel):
    email: str
    password: str = Field(max_length=256)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeOut(BaseModel):
    user_id: str
    email: str
    display_name: str


class CategoryChangeIn(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    note: Optional[str] = Field(default="", max_length=200)
