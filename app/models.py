import uuid
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from .database import Base

class User(Base):
    __tablename__ = "users"

    user_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String, nullable=False, unique=True)
    password_hash = Column(String, nullable=False)

class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint("joined >= 0", name="ck_posts_joined_nonnegative"),
        CheckConstraint("needed IS NULL OR needed >= 1", name="ck_posts_needed_positive"),
    )

    post_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False, index=True)
    post = Column(Text, nullable=False)
    needed = Column(Integer)
    joined = Column(Integer, default=0, nullable=False)

class Join(Base):
    __tablename__ = "post_joins"
    __table_args__ = (
        UniqueConstraint("user_id", "post_id", name="uq_post_joins_user_post"),
    )

    join_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False)
    post_id = Column(UUID(as_uuid=True), ForeignKey("posts.post_id"), nullable=False)

class RevokedToken(Base):
    """Logged-out session IDs. Holds no user_id, only the token's random jti."""
    __tablename__ = "revoked_tokens"

    jti = Column(String, primary_key=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
