"""Score retrieval (hit@8) and, with --answers, citation validity; write evals/results.md.

uv run --env-file .env python -m evals.run_evals            # retrieval only, no LLM calls
uv run --env-file .env python -m evals.run_evals --answers  # also asks the model
"""

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from core.ask.citations import normalise_section, validate_citations
from core.ask.stream_parser import StreamParser
from core.llm.prompt import build_prompt
from core.llm.provider import LLMError, LLMProvider
from core.retrieval.search import EmbedQuery, RetrievedChunk, retrieve

EVALS_DIR = Path(__file__).resolve().parent
DEFAULT_QUESTIONS = EVALS_DIR / "questions.yaml"
DEFAULT_RESULTS = EVALS_DIR / "results.md"
HIT_TARGET = 0.85
VALIDITY_TARGET = 0.90


class Expected(BaseModel):
    model_config = ConfigDict(extra="forbid")

    act: str  # a document short_name
    sections: list[str]


class EvalQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    expected: list[Expected]
    topic: str


@dataclass(frozen=True)
class Outcome:
    question: EvalQuestion
    retrieved: list[tuple[str, str]]  # (short_name, section_number), in rank order
    rank: int | None  # 1-based rank of the first expected section, None for a miss
    citations_raw: int | None = None  # None when answers were not generated
    citations_valid: int | None = None
    confidence: str | None = None


def load_questions(path: Path = DEFAULT_QUESTIONS) -> list[EvalQuestion]:
    questions = [EvalQuestion.model_validate(item) for item in yaml.safe_load(path.read_text())]
    ids = [question.id for question in questions]
    if len(set(ids)) != len(ids):
        raise ValueError("questions.yaml: ids must be unique")
    return questions


def expected_identities(question: EvalQuestion) -> set[tuple[str, str]]:
    return {
        (expected.act, normalise_section(section))
        for expected in question.expected
        for section in expected.sections
    }


def first_hit_rank(question: EvalQuestion, retrieved: Sequence[tuple[str, str]]) -> int | None:
    wanted = expected_identities(question)
    for rank, (short_name, section) in enumerate(retrieved, start=1):
        if (short_name, normalise_section(section)) in wanted:
            return rank
    return None


def _identities(chunks: Sequence[RetrievedChunk]) -> list[tuple[str, str]]:
    return [(chunk.short_name, chunk.section_number) for chunk in chunks]


def _answer(
    question: str, chunks: Sequence[RetrievedChunk], provider: LLMProvider
) -> tuple[int, int, str]:
    """(raw citation count, valid citation count, confidence) for one model answer."""
    system, user = build_prompt(question, chunks)
    parser = StreamParser()
    for delta in provider.stream(system, user):
        parser.feed(delta)
    _, tail = parser.finish()
    valid, confidence = validate_citations(tail.citations, tail.confidence, chunks)
    return len(tail.citations), len(valid), confidence


def evaluate(
    questions: Sequence[EvalQuestion],
    engine: Engine,
    embed_query: EmbedQuery,
    provider: LLMProvider | None = None,
) -> list[Outcome]:
    outcomes: list[Outcome] = []
    for question in questions:
        with Session(engine) as session:
            chunks = retrieve(session, question.question, embed_query)
        retrieved = _identities(chunks)
        rank = first_hit_rank(question, retrieved)
        if provider is None:
            outcomes.append(Outcome(question, retrieved, rank))
            continue
        try:
            raw, valid, confidence = _answer(question.question, chunks, provider)
        except LLMError as exc:
            print(f"{question.id}: model failed: {exc}", file=sys.stderr)
            outcomes.append(Outcome(question, retrieved, rank))
            continue
        outcomes.append(Outcome(question, retrieved, rank, raw, valid, confidence))
    return outcomes


def hit_rate(outcomes: Sequence[Outcome]) -> float:
    return sum(o.rank is not None for o in outcomes) / len(outcomes) if outcomes else 0.0


def citation_validity(outcomes: Sequence[Outcome]) -> float | None:
    raw = sum(o.citations_raw or 0 for o in outcomes)
    valid = sum(o.citations_valid or 0 for o in outcomes)
    return valid / raw if raw else None


def _label(short_name: str, section: str) -> str:
    return f"{short_name} {section}"


def _expected_label(question: EvalQuestion) -> str:
    return ", ".join(
        _label(expected.act, section)
        for expected in question.expected
        for section in expected.sections
    )


def render_report(outcomes: Sequence[Outcome]) -> str:
    hits = hit_rate(outcomes)
    validity = citation_validity(outcomes)
    lines = [
        "# Eval results",
        "",
        f"- **hit@8:** {hits:.0%} ({sum(o.rank is not None for o in outcomes)}/{len(outcomes)}),"
        f" target {HIT_TARGET:.0%}",
    ]
    if validity is not None:
        lines.append(f"- **Citation validity:** {validity:.0%}, target {VALIDITY_TARGET:.0%}")
    else:
        lines.append("- **Citation validity:** not measured (run with --answers)")
    lines += [
        "",
        "| id | topic | expected | rank | citations | confidence |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for o in outcomes:
        cited = "" if o.citations_raw is None else f"{o.citations_valid}/{o.citations_raw}"
        rank = str(o.rank) if o.rank is not None else "miss"
        lines.append(
            f"| {o.question.id} | {o.question.topic} | {_expected_label(o.question)} "
            f"| {rank} | {cited} | {o.confidence or ''} |"
        )
    misses = [o for o in outcomes if o.rank is None]
    if misses:
        lines += ["", "## Misses", ""]
        for o in misses:
            got = ", ".join(_label(*identity) for identity in o.retrieved)
            lines.append(f"- **{o.question.id}:** {o.question.question} Retrieved: {got}")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.run_evals")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--out", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--answers", action="store_true", help="ask the model too")
    args = parser.parse_args(argv)

    from core.config import get_settings
    from core.db.engine import get_engine
    from core.embeddings import get_embedder
    from core.llm.deepseek import DeepSeekProvider

    provider: LLMProvider | None = None
    if args.answers:
        settings = get_settings()
        if not settings.deepseek_api_key:
            print("error: --answers needs DEEPSEEK_API_KEY", file=sys.stderr)
            return 2
        provider = DeepSeekProvider(settings.deepseek_api_key, settings.deepseek_model)

    outcomes = evaluate(
        load_questions(args.questions), get_engine(), get_embedder().embed_query, provider
    )
    report = render_report(outcomes)
    args.out.write_text(report, encoding="utf-8")
    print(report.split("\n\n| id")[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
