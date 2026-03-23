from sqlalchemy import (
    Column, String, Integer, Text, JSON, DateTime, Boolean,
    ForeignKey, Float
)
from sqlalchemy.orm import DeclarativeBase, relationship
from datetime import datetime


class Base(DeclarativeBase):
    pass


class Chapter(Base):
    __tablename__ = "chapters"

    id = Column(String, primary_key=True)           # e.g. "cls10_science_ch01"
    class_num = Column(Integer, nullable=False)
    subject = Column(String, nullable=False)
    chapter_num = Column(Integer, nullable=False)
    chapter_title = Column(String, nullable=False)
    pdf_url = Column(String, nullable=False)

    # Pipeline status tracking (per stage)
    status_scrape = Column(String, default="pending")    # pending|running|done|failed
    status_index = Column(String, default="pending")
    status_structure = Column(String, default="pending")
    status_theory = Column(String, default="pending")
    status_questions = Column(String, default="pending")
    status_answers = Column(String, default="pending")

    raw_text_preview = Column(Text)                      # First 500 chars for UI
    page_count = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    concepts = relationship("Concept", back_populates="chapter", cascade="all, delete-orphan")
    images = relationship("NCERTImage", back_populates="chapter", cascade="all, delete-orphan")


class NCERTImage(Base):
    __tablename__ = "images"

    id = Column(String, primary_key=True)              # e.g. "cls10_sci_ch01_p5_img1"
    chapter_id = Column(String, ForeignKey("chapters.id"), nullable=False)
    page_number = Column(Integer, nullable=False)
    image_path = Column(String, nullable=False)        # Relative path in storage/images/
    caption = Column(Text)
    width = Column(Integer)
    height = Column(Integer)
    image_type = Column(String, default="unknown")     # "diagram" | "photo" | "chart" | "table"
    has_text_overlay = Column(Boolean, default=False)  # Flagged for VLM review
    description = Column(Text)                         # Filled by VLM analysis
    diagram_labels = Column(JSON)                      # Labeled parts from VLM

    chapter = relationship("Chapter", back_populates="images")


class Concept(Base):
    __tablename__ = "concepts"

    id = Column(String, primary_key=True)              # e.g. "cls10_sci_ch01_c1"
    chapter_id = Column(String, ForeignKey("chapters.id"), nullable=False)
    title = Column(String, nullable=False)
    order_index = Column(Integer, nullable=False)

    chapter = relationship("Chapter", back_populates="concepts")
    subconcepts = relationship("Subconcept", back_populates="concept", cascade="all, delete-orphan")


class Subconcept(Base):
    __tablename__ = "subconcepts"

    id = Column(String, primary_key=True)              # e.g. "cls10_sci_ch01_c1_sc1"
    concept_id = Column(String, ForeignKey("concepts.id"), nullable=False)
    chapter_id = Column(String, nullable=False)        # Denormalized for fast lookup
    title = Column(String, nullable=False)
    order_index = Column(Integer, nullable=False)
    page_start = Column(Integer)
    page_end = Column(Integer)
    key_terms = Column(JSON)                           # ["reactant", "product", ...]

    concept = relationship("Concept", back_populates="subconcepts")
    theory = relationship("Theory", back_populates="subconcept", uselist=False, cascade="all, delete-orphan")
    questions = relationship("Question", back_populates="subconcept", cascade="all, delete-orphan")


class Theory(Base):
    __tablename__ = "theory"

    id = Column(String, primary_key=True)
    subconcept_id = Column(String, ForeignKey("subconcepts.id"), nullable=False)
    markdown_content = Column(Text, nullable=False)
    embedded_image_ids = Column(JSON)                  # ["img_id1", "img_id2"]
    key_formulas = Column(JSON)
    word_count = Column(Integer)
    rag_chunks_used = Column(Integer)
    generated_at = Column(DateTime, default=datetime.utcnow)

    subconcept = relationship("Subconcept", back_populates="theory")


class Question(Base):
    __tablename__ = "questions"

    id = Column(String, primary_key=True)
    subconcept_id = Column(String, ForeignKey("subconcepts.id"), nullable=False)
    chapter_id = Column(String, nullable=False)        # Denormalized
    question_type = Column(String, nullable=False)     # mcq|short|long|blank|truefalse|casebased
    bloom_level = Column(String)                       # Remember|Understand|Apply|Analyze|Evaluate
    difficulty = Column(String)                        # easy|medium|hard
    marks = Column(Integer)
    question_text = Column(Text, nullable=False)
    options = Column(JSON)                             # For MCQ: [{id, text}, ...]
    correct_answer = Column(Text)
    tags = Column(JSON)

    subconcept = relationship("Subconcept", back_populates="questions")
    answer = relationship("Answer", back_populates="question", uselist=False, cascade="all, delete-orphan")


class Answer(Base):
    __tablename__ = "answers"

    id = Column(String, primary_key=True)
    question_id = Column(String, ForeignKey("questions.id"), nullable=False)
    answer_markdown = Column(Text, nullable=False)
    explanation_markdown = Column(Text)
    diagram_instruction = Column(Text)
    generated_at = Column(DateTime, default=datetime.utcnow)

    question = relationship("Question", back_populates="answer")


class PipelineJob(Base):
    __tablename__ = "pipeline_jobs"

    id = Column(String, primary_key=True)
    chapter_id = Column(String, nullable=False)
    triggered_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)
    status = Column(String, default="running")         # running|completed|failed
    current_stage = Column(String)
    error_message = Column(Text)
    stages_log = Column(JSON)                          # {stage: {start, end, status}}
