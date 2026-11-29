import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128)


class PostCreate(BaseModel):
    post: str = Field(min_length=1, max_length=2000)
    needed: int = Field(ge=1, le=1_000_000)

    @field_validator("post")
    @classmethod
    def post_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Post cannot be blank.")
        return stripped


class PostOut(BaseModel):
    """Public view of a post. Deliberately excludes the author's user_id."""
    model_config = ConfigDict(from_attributes=True)

    post_id: uuid.UUID
    post: str
    needed: int | None
    joined: int
