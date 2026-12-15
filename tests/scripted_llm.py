"""Test helpers: a prompt-aware scripted chat model and a stub tool backend."""

import json

from langchain_core.language_models.fake_chat_models import FakeListChatModel

from assistant.llm.client import LLMClient

KINDS = {
    "split": "Split it into two self-contained questions",
    "repair": "A SQLite query for the Olist database failed",
    "sql": "You write one SQLite SELECT query",
    "answer": "ONLY the tool outputs",
}


def ok(sql):
    return json.dumps({"status": "ok", "sql": sql})


def unsupported(reason):
    return json.dumps({"status": "unsupported", "reason": reason})


def answered(text, sources=()):
    return json.dumps({"answerable": True, "answer": text, "used_sources": list(sources)})


def not_answerable():
    return json.dumps({"answerable": False})


def split(sql_question, policy_question):
    return json.dumps({"sql_question": sql_question, "policy_question": policy_question})


class ScriptedModel(FakeListChatModel):
    """Answers by prompt kind from per-kind queues; records every prompt it receives."""

    queues: dict = {}
    seen: list = []

    def _call(self, messages, stop=None, run_manager=None, **kwargs):
        text = messages[0].content
        kind = next((name for name, marker in KINDS.items() if marker in text), "unknown")
        self.seen.append((kind, messages))
        queue = self.queues.get(kind)
        if not queue:
            raise AssertionError(f"Unexpected or exhausted LLM call of kind {kind!r}")
        return queue.pop(0)


def scripted_llm(**queues):
    model = ScriptedModel(responses=["unused"], queues={k: list(v) for k, v in queues.items()}, seen=[])
    return LLMClient(model, max_retries=0, sleep=lambda _: None), model


def calls(model, kind):
    return [messages for seen_kind, messages in model.seen if seen_kind == kind]
