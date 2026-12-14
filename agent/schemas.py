"""Structured outputs. The LLM must return JSON matching these models; pydantic validates it."""
from typing import Literal

from pydantic import BaseModel, Field

ToolName = Literal["wikipedia_search", "arxiv_search", "sql_query"]


class SubQuestion(BaseModel):
    question: str = Field(min_length=5)
    tool: ToolName
    query: str = Field(min_length=1, description="search terms, or one SQL SELECT for sql_query")


class Plan(BaseModel):
    sub_questions: list[SubQuestion] = Field(min_length=3, max_length=5)


class Reflection(BaseModel):
    """The researcher's thought after seeing a tool result."""
    thought: str
    verdict: Literal["good", "retry", "give_up"]
    next_tool: ToolName | None = None
    next_query: str | None = None


class Claim(BaseModel):
    text: str
    sources: list[int] = Field(description="source ids like 3 for [S3]")


class Section(BaseModel):
    sub_question: str
    claims: list[Claim]


class Report(BaseModel):
    summary: list[Claim]
    sections: list[Section]
    open_questions: list[str]


class Issue(BaseModel):
    claim: str
    reason: str


class Review(BaseModel):
    issues: list[Issue]
