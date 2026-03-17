from datetime import datetime
import uuid

from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy import Column, String, Text, Date, Integer, ForeignKey, DateTime, Boolean

Base = declarative_base()


def generate_uuid():
    return str(uuid.uuid4())


class PaperChunk(Base):
    __tablename__ = "paper_chunks"

    id = Column(Integer, primary_key=True)
    paper_id = Column(String, ForeignKey("papers.paper_id"), index=True)
    section = Column(String, nullable=True)
    content = Column(Text, nullable=False)
    paper = relationship("Paper", back_populates="chunks")


class Paper(Base):
    __tablename__ = "papers"
    paper_id = Column(String, primary_key=True)
    title = Column(Text, nullable=False)
    abstract = Column(Text, nullable=False)
    published = Column(Date)
    primary_category = Column(String)
    chunks = relationship("PaperChunk", back_populates="paper")


class User(Base):
    """User model for authentication."""
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=generate_uuid)
    email = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    name = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)

    # Relationships
    saved_papers = relationship("SavedPaper", back_populates="user", cascade="all, delete-orphan")
    chat_sessions = relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")


class SavedPaper(Base):
    """Saved/bookmarked papers for a user."""
    __tablename__ = "saved_papers"

    id = Column(Integer, primary_key=True)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    paper_id = Column(String, ForeignKey("papers.paper_id", ondelete="CASCADE"), nullable=False, index=True)
    saved_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="saved_papers")
    paper = relationship("Paper")


class ChatSession(Base):
    """Chat session for a user, optionally tied to a paper."""
    __tablename__ = "chat_sessions"

    id = Column(String, primary_key=True, default=generate_uuid)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    paper_id = Column(String, ForeignKey("papers.paper_id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="chat_sessions")
    paper = relationship("Paper")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.created_at")


class ChatMessage(Base):
    """Individual message in a chat session."""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True)
    session_id = Column(String, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String, nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    message_metadata = Column(Text, nullable=True)  # JSON for sources/citations
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("ChatSession", back_populates="messages")
