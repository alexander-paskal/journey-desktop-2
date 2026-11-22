from __future__ import annotations

import asyncio
import json
import sys
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from journey_core.app import create_app
from journey_core.catalog import create_builtin_courses
from journey_core.demo import create_demo_course
from journey_core.generation import AnthropicCourseGenerator
from journey_core.machine import collect_machine_profile
from journey_core.runner import RunManager
from journey_core.schemas import CommandSpec, Course, ExpectedFile, GenerateCourseRequest, Project
from journey_core.storage import CourseStore


def sample_course() -> Course:
    profile = collect_machine_profile("test profile")
    return Course(
        id="course-test",
        title="Blank Page Test",
        topic="Testing",
        description="A fixture course.",
        learner_assumptions=["Can read"],
        machine_profile=profile,
        generator="fixture",
        projects=[
            Project(
                id="project-one",
                title="First project",
                summary="Write one file.",
                theory_markdown="# Theory",
                requirements_markdown="Create `answer.txt`.",
                expected_files=[
                    ExpectedFile(path="answer.txt", purpose="The answer", language="plaintext")
                ],
                estimated_minutes=10,
                environment_depth="introductory",
                commands=[
                    CommandSpec(
                        id="env-python",
                        title="Verify Python",
                        purpose="Confirms Python can run.",
                        executable=sys.executable,
                        args=["--version"],
                        failure_guidance="Install Python.",
                        kind="environment",
                    ),
                    CommandSpec(
                        id="test-answer",
                        title="Test answer",
                        purpose="Checks the learner file.",
                        executable=sys.executable,
                        args=["-c", "from pathlib import Path; assert Path('answer.txt').read_text() == '42'"],
                        failure_guidance="The file must contain exactly 42.",
                        kind="test",
                    ),
                ],
            )
        ],
    )


class FakeMessageStream:
    def __init__(self, text: str):
        self.message = SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)]
        )

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def get_final_message(self):
        return self.message


class FakeMessages:
    def __init__(self, responses: list[str]):
        self.responses = iter(responses)
        self.calls = 0

    def stream(self, **_kwargs):
        self.calls += 1
        return FakeMessageStream(next(self.responses))


def generation_request() -> GenerateCourseRequest:
    return GenerateCourseRequest(
        topic="Python iterators",
        project_count=1,
        granularity="compact",
        project_size="small",
        time_budget_hours=1,
        model="test-model",
        api_key="test-key",
    )


def generated_payload() -> str:
    payload = sample_course().model_dump(mode="json")
    payload["title"] = "Generated Iterator Journey"
    payload["topic"] = "Python iterators"
    payload["generator"] = "ignored-and-replaced"
    return json.dumps(payload)


def test_anthropic_provider_parses_and_validates_generated_course():
    generator = AnthropicCourseGenerator("test-key", "test-model")
    messages = FakeMessages([generated_payload()])
    generator.client = SimpleNamespace(messages=messages)

    course = generator.generate(generation_request())

    assert course.title == "Generated Iterator Journey"
    assert course.generator == "anthropic:test-model"
    assert len(course.projects[0].commands) == 2
    assert messages.calls == 1


def test_anthropic_provider_retries_malformed_course():
    generator = AnthropicCourseGenerator("test-key", "test-model")
    messages = FakeMessages(["not json", generated_payload()])
    generator.client = SimpleNamespace(messages=messages)

    course = generator.generate(generation_request())

    assert course.projects[0].expected_files[0].path == "answer.txt"
    assert messages.calls == 2


def test_store_keeps_manifest_and_workspace_separate(tmp_path):
    store = CourseStore(tmp_path)
    course = sample_course()
    store.save_course(course)

    store.write_file(course.id, "answer.txt", "42")

    assert store.read_file(course.id, "answer.txt") == "42"
    assert store.get_course(course.id).title == course.title
    assert store.list_courses()[0]["completed_count"] == 0


def test_store_blocks_workspace_escape(tmp_path):
    store = CourseStore(tmp_path)
    store.save_course(sample_course())

    with pytest.raises(ValueError):
        store.write_file("course-test", "../outside.txt", "no")


def test_builtin_catalog_sync_preserves_learner_workspace(tmp_path):
    store = CourseStore(tmp_path)
    course = create_builtin_courses(sample_course().machine_profile)[-1]
    store.sync_builtin_course(course)
    store.write_file(course.id, "learner-notes.txt", "keep me")

    updated = course.model_copy(update={"title": "Updated built-in title"})
    store.sync_builtin_course(updated)

    assert store.get_course(course.id).title == "Updated built-in title"
    assert store.read_file(course.id, "learner-notes.txt") == "keep me"


def test_course_export_import_preserves_workspace(tmp_path):
    source = CourseStore(tmp_path / "source")
    source.save_course(sample_course())
    source.write_file("course-test", "answer.txt", "42")

    target = CourseStore(tmp_path / "target")
    imported = target.import_course(source.export_course("course-test"))

    assert target.read_file(imported.id, "answer.txt") == "42"
    assert target.get_course(imported.id).title == "Blank Page Test"


@pytest.mark.asyncio
async def test_runner_executes_generated_command_without_a_shell(tmp_path):
    store = CourseStore(tmp_path)
    course = sample_course()
    store.save_course(course)
    store.write_file(course.id, "answer.txt", "42")
    runner = RunManager(store)

    started = runner.start(course.id, "test-answer")
    while runner.get(started["id"])["status"] in {"queued", "running"}:
        await asyncio.sleep(0.01)

    assert runner.get(started["id"])["passed"] is True


@pytest.mark.asyncio
async def test_demo_course_exercises_complete_learning_loop(tmp_path):
    store = CourseStore(tmp_path)
    course = create_demo_course()
    store.save_course(course)
    store.write_file(
        course.id,
        "pipeline.py",
        """def take(iterable, count):
    iterator = iter(iterable)
    for _ in range(max(0, count)):
        try:
            yield next(iterator)
        except StopIteration:
            return

def running_totals(iterable):
    total = 0
    for value in iterable:
        total += value
        yield total
""",
    )
    runner = RunManager(store)

    started = runner.start(course.id, "demo-pipeline-tests")
    while runner.get(started["id"])["status"] in {"queued", "running"}:
        await asyncio.sleep(0.01)

    assert runner.get(started["id"])["passed"] is True


def test_api_initializes_with_machine_profile(tmp_path):
    client = TestClient(create_app(tmp_path))

    response = client.get("/api/initialize")

    assert response.status_code == 200
    assert response.json()["machine_profile"]["logical_cores"] >= 1
    assert len(response.json()["courses"]) == 6


def test_api_creates_pregenerated_demo_without_credentials(tmp_path):
    client = TestClient(create_app(tmp_path))

    response = client.post("/api/courses/demo", json={})

    assert response.status_code == 200
    assert response.json()["course"]["generator"] == "journey:demo-fixture"
    assert response.json()["course"]["projects"][0]["test_files"]


def test_builtin_catalog_is_comprehensive_and_has_valid_test_harnesses():
    courses = create_builtin_courses(sample_course().machine_profile)

    assert len(courses) == 6
    assert [len(course.projects) for course in courses] == [3, 3, 3, 4, 20, 12]
    assert len({command.id for course in courses for project in course.projects for command in project.commands}) == 90
    for course in courses:
        for project in course.projects:
            assert len(project.theory_markdown) >= 1_000
            assert len(project.requirements_markdown) >= 600
            if course.id == "builtin-linux-bash-internals-v1":
                assert len(project.theory_markdown) >= 3_500
                assert "## Syntax reference" in project.theory_markdown
            if course.id == "builtin-cuda-python-simulations-v1":
                assert len(project.theory_markdown) >= 3_200
                assert "```" in project.theory_markdown
            assert {command.kind for command in project.commands} == {"environment", "test"}
            assert project.test_files
            for test_file in project.test_files:
                if test_file.path.endswith(".py"):
                    compile(test_file.content, test_file.path, "exec")


def test_api_generation_uses_pollable_background_job(tmp_path, monkeypatch):
    class FakeGenerator:
        def generate(self, _request):
            return sample_course()

    monkeypatch.setattr("journey_core.app.create_generator", lambda _request: FakeGenerator())
    with TestClient(create_app(tmp_path)) as client:
        started = client.post(
            "/api/courses/generate",
            json={"topic": "Iterators", "project_count": 1, "api_key": "test"},
        )
        assert started.status_code == 200
        job_id = started.json()["id"]

        for _ in range(50):
            job = client.get(f"/api/generation-jobs/{job_id}").json()
            if job["status"] == "complete":
                break
            time.sleep(0.01)

        assert job["status"] == "complete"
        assert job["result"]["course"]["title"] == "Blank Page Test"
