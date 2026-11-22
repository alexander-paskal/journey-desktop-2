from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any

from anthropic import Anthropic
from pydantic import ValidationError

from .machine import collect_machine_profile
from .schemas import Course, GenerateCourseRequest


SYSTEM_PROMPT = """You design rigorous project-based programming courses for Journey.

Journey's non-negotiable pedagogy:
- The learner starts every implementation from a blank page. Never provide starter code, solution code,
  pseudocode that gives away the implementation, prepared environments, generated config files, or commands
  that scaffold the solution.
- Environment setup is part of learning. Begin with small, understandable setup tasks and progressively
  introduce deeper tooling only when projects need it.
- Every environment setup task has a machine-runnable verification command.
- Every project includes conceptual theory, precise requirements, runnable acceptance tests, and useful
  guidance for failures without revealing the implementation.
- Generate the complete course now. The learner will not have LLM help while taking it.
- Tailor instructions and commands to the supplied machine. Clearly call out any assumption that cannot be
  verified.
- Commands must be non-interactive and represented as executable plus individual argument strings.
- All paths are relative to the blank course workspace. Do not use shell operators in executable or args.
- Command ids are globally unique, lowercase, and stable.
- Environment commands verify state; they must not install or modify the machine.
- Tests may build and run learner code, but must not create implementation files.
- Put any generated test harness source in project.test_files. Test commands can reference its immutable
  absolute directory with the exact argument token {tests_dir}; they can reference the learner workspace
  with {workspace}. Prefer transparent public tests for the MVP.

Return only one JSON object matching the supplied JSON Schema. Markdown belongs inside JSON strings.
"""


class CourseGenerator(ABC):
    @abstractmethod
    def generate(self, request: GenerateCourseRequest) -> Course:
        raise NotImplementedError


class AnthropicCourseGenerator(CourseGenerator):
    def __init__(self, api_key: str, model: str):
        self.client = Anthropic(api_key=api_key)
        self.model = model

    def generate(self, request: GenerateCourseRequest) -> Course:
        machine = collect_machine_profile(request.machine_notes)
        schema = Course.model_json_schema()
        prompt = f"""Create a course using this request:
{request.model_dump_json(exclude={"api_key"}, indent=2)}

Detected machine profile:
{machine.model_dump_json(indent=2)}

Requirements:
- Produce exactly {request.project_count} ordered projects.
- Keep the total workload near {request.time_budget_hours} hours.
- Use {request.granularity} explanatory granularity and {request.project_size} project size.
- Project 1 must begin with the smallest environment concepts and checks needed for its work.
- Increase environment depth only as the curriculum requires it.
- Include at least one environment verification and one project test in each project.
- The course machine_profile must exactly match the detected profile above.
- Set generator to "anthropic:{self.model}".

JSON Schema:
{json.dumps(schema)}
"""
        validation_error = ""
        for attempt in range(3):
            with self.client.messages.stream(
                model=self.model,
                max_tokens=32_000,
                system=SYSTEM_PROMPT,
                messages=[
                    {"role": "user", "content": prompt},
                    *(
                        [
                            {
                                "role": "user",
                                "content": (
                                    "Your previous JSON failed validation. Return the complete corrected JSON "
                                    f"object only. Validation errors:\n{validation_error}"
                                ),
                            }
                        ]
                        if validation_error
                        else []
                    ),
                ],
            ) as stream:
                message = stream.get_final_message()
            text = "".join(block.text for block in message.content if block.type == "text")
            try:
                payload = _parse_json_object(text)
                payload["machine_profile"] = machine.model_dump()
                payload["generator"] = f"anthropic:{self.model}"
                return Course.model_validate(payload)
            except (ValueError, json.JSONDecodeError, ValidationError) as error:
                validation_error = str(error)[:8_000]
        raise ValueError(f"Anthropic did not produce a valid course after 3 attempts: {validation_error}")


def create_generator(request: GenerateCourseRequest) -> CourseGenerator:
    return AnthropicCourseGenerator(api_key=request.api_key, model=request.model)


def _parse_json_object(text: str) -> dict[str, Any]:
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    decoder = json.JSONDecoder()
    start = candidate.find("{")
    if start < 0:
        raise ValueError("Response did not contain a JSON object")
    value, _ = decoder.raw_decode(candidate[start:])
    if not isinstance(value, dict):
        raise ValueError("Response JSON must be an object")
    return value
