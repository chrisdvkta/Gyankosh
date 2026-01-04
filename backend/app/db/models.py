from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy import Column, String, Text, Date, Integer, ForeignKey

Base = declarative_base()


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
