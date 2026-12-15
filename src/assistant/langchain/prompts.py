"""LangChain prompt templates and structured-output parsers (SQL, repair, split, answer)."""

from __future__ import annotations

import json
import re
from typing import Generic, Literal, Optional, TypeVar

from langchain_core.output_parsers import BaseOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, ValidationError, model_validator

from assistant.llm.client import LLMOutputError

M = TypeVar("M", bound=BaseModel)


# --------------------------------------------------------------------------- outputs


class SQLGeneration(BaseModel):
    """Result of SQL generation or repair."""

    status: Literal["ok", "unsupported"]
    sql: Optional[str] = None
    reason: Optional[str] = None

    @model_validator(mode="after")
    def _check_fields(self) -> "SQLGeneration":
        if self.status == "ok":
            if not self.sql or not self.sql.strip():
                raise ValueError("status 'ok' requires a non-empty 'sql'.")
            self.sql = self.sql.strip()
        elif not self.reason or not self.reason.strip():
            raise ValueError("status 'unsupported' requires a 'reason'.")
        return self


class QuestionSplit(BaseModel):
    """A combined question split into its database and policy parts."""

    sql_question: str
    policy_question: str

    @model_validator(mode="after")
    def _check_fields(self) -> "QuestionSplit":
        if not self.sql_question.strip() or not self.policy_question.strip():
            raise ValueError("Both 'sql_question' and 'policy_question' must be non-empty.")
        self.sql_question = self.sql_question.strip()
        self.policy_question = self.policy_question.strip()
        return self


class AnswerResult(BaseModel):
    """Grounded answer plus the model's own relevance judgement."""

    answerable: bool
    answer: str = ""
    used_sources: list[str] = []

    @model_validator(mode="after")
    def _check_fields(self) -> "AnswerResult":
        self.answer = self.answer.strip()
        if self.answerable and not self.answer:
            raise ValueError("answerable=true requires a non-empty 'answer'.")
        return self


_FENCE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")


def _extract_json_object(text: str) -> str:
    text = _FENCE.sub("", text.strip()).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        raise LLMOutputError("No JSON object found in the model output.")
    return text[start : end + 1]


class PydanticJsonParser(BaseOutputParser[M], Generic[M]):
    """Parse a JSON object (optionally in a code fence) into a Pydantic model."""

    model_class: type[M]

    def parse(self, text: str) -> M:
        raw = _extract_json_object(text)
        try:
            return self.model_class.model_validate(json.loads(raw))
        except (json.JSONDecodeError, ValidationError) as error:
            raise LLMOutputError(f"Invalid {self.model_class.__name__} output: {error}") from error

    @property
    def _type(self) -> str:
        return f"pydantic_json_{self.model_class.__name__}"


def sql_parser() -> PydanticJsonParser[SQLGeneration]:
    return PydanticJsonParser(model_class=SQLGeneration)


def split_parser() -> PydanticJsonParser[QuestionSplit]:
    return PydanticJsonParser(model_class=QuestionSplit)


def answer_parser() -> PydanticJsonParser[AnswerResult]:
    return PydanticJsonParser(model_class=AnswerResult)


# --------------------------------------------------------------------------- prompts
# Literal braces are doubled because these are format-string templates.

SQL_GENERATION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You write one SQLite SELECT query that answers a question about the Olist "
            "e-commerce database.\n"
            "Rules:\n"
            "- SQLite dialect only. One single SELECT (a WITH ... SELECT is allowed). "
            "Never write INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, ATTACH or PRAGMA.\n"
            "- Use only the tables and columns in the schema below; never guess a name.\n"
            "- Follow the conventions and allowed values in the schema exactly.\n"
            "- For top-N questions always use ORDER BY ... DESC LIMIT n.\n"
            "- If the question asks to delete, change or create data, reply unsupported with the "
            "reason \"This assistant is read-only and cannot modify data.\"\n"
            "- If the question cannot be answered with this schema, do not invent a query.\n"
            "Reply with ONLY one JSON object and nothing else:\n"
            '{{"status": "ok", "sql": "<query>"}} or '
            '{{"status": "unsupported", "reason": "<why the schema cannot answer it>"}}\n\n'
            "SCHEMA AND CONVENTIONS:\n{schema}\n\nEXAMPLES:\n{examples}",
        ),
        ("human", "Question: {question}"),
    ]
)

SQL_REPAIR_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "A SQLite query for the Olist database failed. Fix it using only the schema "
            "below. Same rules as before: one SELECT, SQLite dialect, no guessed names.\n"
            "Reply with ONLY one JSON object and nothing else:\n"
            '{{"status": "ok", "sql": "<corrected query>"}} or '
            '{{"status": "unsupported", "reason": "<why it cannot be answered>"}}\n\n'
            "SCHEMA AND CONVENTIONS:\n{schema}",
        ),
        (
            "human",
            "Question: {question}\n\nFailed SQL:\n{failed_sql}\n\nError:\n{error}",
        ),
    ]
)

QUESTION_SPLIT_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "The user question needs both database data and a written policy. Split it "
            "into two self-contained questions: one answerable from the sales database "
            "(counts, metrics) and one answerable from business policy documents (rules, "
            "procedures). Do not answer them.\n"
            "Reply with ONLY one JSON object and nothing else:\n"
            '{{"sql_question": "<database question>", "policy_question": "<policy question>"}}',
        ),
        ("human", "Question: {question}"),
    ]
)

ANSWER_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You answer the user's question using ONLY the tool outputs below.\n"
            "- Use only facts, numbers and rules that appear in the outputs. Never use "
            "general knowledge or typical e-commerce practice.\n"
            "- The policy passages were retrieved by keyword search and may be unrelated. "
            "Judge whether they really answer the question; if they do not, ignore them.\n"
            "- Customers use everyday words: 'delete' or 'remove' an order means cancel it, 'money back' "
            "means refund, 'send back' means return. If a passage covers the policy topic under "
            "its formal name, answer from it and use the policy's own term.\n"
            "- If the outputs do not contain the answer, set answerable to false.\n"
            "- An empty database result means 'no matching records'; do not invent a number.\n"
            "- State the metric definition or assumption used when the SQL result depends on one.\n"
            "- For policy statements, name the source document and section. Mention what the "
            "policy does not specify ONLY when the question asks for a detail the passages "
            "lack (for example a deadline that is not given); otherwise do not list gaps.\n"
            "- Summarise in a few short sentences or bullets; do not copy whole passages.\n"
            "- Be concise and write in the language of the question.\n"
            "- Answer only what was asked. Do not add remarks about information the question did "
            "not ask for.\n"
            "Reply with ONLY one JSON object and nothing else:\n"
            '{{"answerable": true, "answer": "<answer>", "used_sources": ["<chunk_id>", ...]}} or '
            '{{"answerable": false}}\n'
            "used_sources lists only the chunk ids of the policy passages your answer relies on "
            "(empty list if you used none).\n\n"
            "SQL RESULT:\n{sql_result}\n\nPOLICY PASSAGES:\n{policy_passages}",
        ),
        ("human", "Question: {question}"),
    ]
)
