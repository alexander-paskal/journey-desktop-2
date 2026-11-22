"""Exercise paid course generation with small requests and validate the results."""

from __future__ import annotations

import os
import sys

from journey_core.generation import create_generator
from journey_core.schemas import GenerateCourseRequest


TOPICS = [
    (
        "Python iterators and generators",
        "I know Python syntax and functions.",
        "Implement lazy data pipelines and explain their memory behavior.",
    ),
    (
        "CUDA memory coalescing",
        "I know C++ and basic GPU terminology.",
        "Measure and improve the global-memory access pattern of a small CUDA kernel.",
    ),
]


def validate(course) -> list[str]:
    findings: list[str] = []
    assert len(course.projects) == 1
    project = course.projects[0]
    assert len(project.theory_markdown) >= 300
    assert len(project.requirements_markdown) >= 100
    assert project.expected_files
    assert any(command.kind == "environment" for command in project.commands)
    assert any(command.kind == "test" for command in project.commands)
    assert all(command.failure_guidance.strip() for command in project.commands)
    assert all(file.path.strip() and file.purpose.strip() for file in project.expected_files)
    if not project.test_files:
        findings.append("No test harness files; tests rely entirely on direct command arguments.")
    return findings


def main() -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ANTHROPIC_API_KEY is not available")
    model = sys.argv[1] if len(sys.argv) > 1 else "claude-sonnet-5-5"
    run_count = int(sys.argv[2]) if len(sys.argv) > 2 else len(TOPICS)
    selected_topics = TOPICS[:run_count]

    for index, (topic, prior_knowledge, goals) in enumerate(selected_topics, start=1):
        request = GenerateCourseRequest(
            topic=topic,
            prior_knowledge=prior_knowledge,
            goals=goals,
            project_count=1,
            granularity="compact",
            project_size="small",
            time_budget_hours=1,
            machine_notes="This is a generation pipeline dry run. Avoid unnecessary dependencies.",
            model=model,
            api_key=api_key,
        )
        print(f"[{index}/{len(selected_topics)}] Generating: {topic}", flush=True)
        course = create_generator(request).generate(request)
        findings = validate(course)
        project = course.projects[0]
        print(
            f"  OK: {course.title!r}; {len(project.expected_files)} learner files; "
            f"{len(project.test_files)} test files; {len(project.commands)} commands",
            flush=True,
        )
        for finding in findings:
            print(f"  NOTE: {finding}", flush=True)


if __name__ == "__main__":
    main()
