"""Run a mock AI screening interview in the terminal (no database, no website).

Uses the configured LLM (LLM_PROVIDER in .env), or the offline fake with --fake.

  cd apps/api
  uv run python -m app.cli.mock_interview              # you type the answers
  uv run python -m app.cli.mock_interview --auto       # canned answers, quick end-to-end check
  uv run python -m app.cli.mock_interview --fake --auto
"""

import argparse
import asyncio
import json
import sys
import time

from app.core.config import get_settings
from app.core.loop import selector_event_loop
from app.providers.llm import FakeLLM, LLMClient, LLMResult, get_llm
from app.services import interview_engine as engine
from app.services.ai_budget import cost_inr

JOB = {
    "title": "Machine Learning Intern",
    "required_skills": ["Python", "SQL", "PyTorch"],
    "description": (
        "Join our team building ranking models for an e-commerce search engine. You will clean "
        "data with SQL and pandas, train models in PyTorch, and run offline evaluations."
    ),
    "interview_focus": "practical ML debugging, SQL joins",
}
CANDIDATE = {
    "skills": ["Python", "SQL", "PyTorch", "pandas", "Flask"],
    "education": "B.Tech Computer Science, graduating 2027",
    "projects": "Image classifier: CNN in PyTorch on CIFAR-10 with data augmentation; "
    "Orders API: Flask + PostgreSQL REST service",
    "experience": "",
}
AUTO_ANSWERS = [
    "I like ranking problems because small model changes visibly improve what users see. In my "
    "CIFAR-10 project I learned how much data quality matters, and I want to apply that here.",
    "I would join orders to customers on customer_id with a LEFT JOIN so customers without orders "
    "still appear, then group by customer and count orders, checking for duplicate keys first.",
    "Not sure.",
    "First I would check the data pipeline for leakage or a label shift, then compare training "
    "and validation loss curves, then try a smaller learning rate and stronger regularisation.",
    "I would log the inputs and predictions, compare offline and online feature distributions, "
    "roll back if metrics drop, and add a monitoring alert on the score distribution.",
]


async def run(fake: bool, auto: bool, n: int) -> None:
    settings = get_settings()
    llm: LLMClient = FakeLLM() if fake else get_llm()
    usage = {"input": 0, "output": 0, "calls": 0}

    async def call(purpose: str, model: str, system: str, user: str, max_tokens: int) -> LLMResult:
        t = time.time()
        result = await llm.complete_json(
            purpose=purpose, model=model, system=system, user=user, max_tokens=max_tokens
        )
        usage["input"] += result.input_tokens
        usage["output"] += result.output_tokens
        usage["calls"] += 1
        print(
            f"  [{purpose}: {result.model}, {result.input_tokens}+{result.output_tokens} tokens, "
            f"{time.time() - t:.1f}s]"
        )
        return result

    print(
        f"\nMock interview for: {JOB['title']}  ({'fake LLM' if fake else settings.llm_provider})\n"
    )
    system, user = engine.build_plan_prompt(JOB, CANDIDATE, n)
    result = await call("interview_plan", settings.llm_interview_model, system, user, 4000)
    plan = engine.parse_plan(result.data, n)

    messages: list[tuple[str, str]] = []
    answers = iter(AUTO_ANSWERS * 3)
    index, followup_done, turns = 0, False, 0
    question = plan.questions[0].text
    while True:
        turns += 1
        messages.append(("interviewer", question))
        print(f"\nQ{index + 1}{' (follow-up)' if followup_done else ''}: {question}")
        if auto:
            text = next(answers)
            print(f"> {text}")
        else:
            raw = await asyncio.to_thread(input, "> ")
            text = raw.strip()[: engine.MAX_ANSWER_CHARS] or "(no answer)"
        messages.append(("candidate", text))
        step = engine.next_step(
            n_questions=n,
            current_index=index,
            followup_done=followup_done,
            interviewer_turns=turns,
            vague=engine.is_vague(text),
        )
        if step.action == "finish":
            break
        if step.action == "followup":
            followup_done = True
            question = plan.questions[index].followup
        else:
            index, followup_done = step.index, False
            question = plan.questions[index].text

    print("\nScoring...")
    transcript = engine.format_transcript(messages)
    system, user = engine.build_scoring_prompt(
        JOB, {"questions": [q.model_dump() for q in plan.questions]}, transcript
    )
    out = None
    for _ in range(2):
        result = await call("scoring", settings.llm_scoring_model, system, user, 3000)
        try:
            out = engine.parse_scorecard(result.data, transcript)
            break
        except ValueError as exc:
            print(f"  scorecard invalid ({exc}); retrying once")
    if out is None:
        print("Scorecard failed validation twice: would go to manual review.")
        return
    overall = engine.overall_score(out)
    print("\n=== Scorecard (AI recommendation; the company decides) ===")
    print(f"Overall: {overall}/100   Recommendation: {engine.recommendation_for(overall)}")
    for name in engine.DIMENSIONS:
        d = getattr(out.dimension_scores, name)
        print(f"  {name:20} {d.score:3}   evidence: {json.dumps(d.evidence[0])[:90]}")
    print("Strengths:", "; ".join(out.strengths) or "-")
    print("Concerns: ", "; ".join(out.concerns) or "-")
    print("Summary:  ", out.summary)
    cost = cost_inr(settings, usage["input"], usage["output"])
    print(
        f"\nUsage: {usage['calls']} LLM calls, {usage['input']} input + {usage['output']} "
        f"output tokens, estimated cost Rs {cost}"
    )


def main() -> None:
    # Windows terminals default to a legacy code page; model output can contain any Unicode.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--fake", action="store_true", help="use the offline fake LLM")
    parser.add_argument("--auto", action="store_true", help="answer automatically")
    parser.add_argument("--questions", type=int, default=4, choices=range(3, 11), metavar="3-10")
    args = parser.parse_args()
    with asyncio.Runner(loop_factory=selector_event_loop) as runner:
        runner.run(run(args.fake, args.auto, args.questions))


if __name__ == "__main__":
    main()
