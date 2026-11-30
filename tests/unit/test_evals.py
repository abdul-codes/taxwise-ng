from evals.run_evals import (
    EvalQuestion,
    Expected,
    Outcome,
    citation_validity,
    first_hit_rank,
    hit_rate,
    load_questions,
    render_report,
)


def _question(sections: list[str], act: str = "nta-2025") -> EvalQuestion:
    return EvalQuestion(
        id="q1",
        question="What are the rates?",
        expected=[Expected(act=act, sections=sections)],
        topic="individuals",
    )


def test_shipped_questions_load_with_unique_ids() -> None:
    questions = load_questions()
    assert len(questions) == 30
    assert all(q.expected for q in questions)


def test_first_hit_rank_matches_sections_and_schedules() -> None:
    question = _question(["Fourth Schedule", "58"])
    retrieved = [("nta-2025", "28"), ("nta-2025", "Fourth Schedule"), ("nta-2025", "58")]
    assert first_hit_rank(question, retrieved) == 2


def test_first_hit_rank_needs_the_right_act() -> None:
    question = _question(["14"], act="ntaa-2025")
    assert first_hit_rank(question, [("nta-2025", "14")]) is None
    assert first_hit_rank(question, [("ntaa-2025", "14")]) == 1


def test_rates_and_report() -> None:
    hit = Outcome(_question(["30"]), [("nta-2025", "30")], 1, 4, 3, "high")
    miss = Outcome(_question(["58"]), [("nta-2025", "28")], None, 1, 1, "low")
    assert hit_rate([hit, miss]) == 0.5
    assert citation_validity([hit, miss]) == 0.8
    report = render_report([hit, miss])
    assert "**hit@8:** 50% (1/2)" in report
    assert "**Citation validity:** 80%" in report
    assert "Retrieved: nta-2025 28" in report


def test_validity_is_unmeasured_without_answers() -> None:
    outcome = Outcome(_question(["30"]), [("nta-2025", "30")], 1)
    assert citation_validity([outcome]) is None
    assert "not measured" in render_report([outcome])
