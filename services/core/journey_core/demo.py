from __future__ import annotations

import sys

from .machine import collect_machine_profile
from .schemas import CommandSpec, Course, ExpectedFile, Project, TestFile


TEST_PIPELINE = r'''from __future__ import annotations

import importlib
import sys
from pathlib import Path

workspace = Path(sys.argv[1])
sys.path.insert(0, str(workspace))

pipeline = importlib.import_module("pipeline")

assert hasattr(pipeline, "take"), "pipeline.py must define take"
assert hasattr(pipeline, "running_totals"), "pipeline.py must define running_totals"

values = (number for number in range(1, 1_000_000))
assert list(pipeline.take(values, 4)) == [1, 2, 3, 4]
assert next(values) == 5, "take consumed more input than requested"

assert list(pipeline.running_totals([3, -1, 4])) == [3, 2, 6]

result = pipeline.running_totals(number for number in range(3))
assert iter(result) is result, "running_totals must return an iterator, not a list"

print("All iterator pipeline tests passed.")
'''


def create_demo_course() -> Course:
    return Course(
        title="Lazy Data Pipelines in Python",
        topic="Python iterators and generators",
        description=(
            "A short demo journey for testing Journey's complete blank-page learning loop "
            "without making an LLM request."
        ),
        learner_assumptions=[
            "You can write Python functions and use loops.",
            "Python 3 is available on this machine.",
            "You have not implemented custom lazy iterators before.",
        ],
        machine_profile=collect_machine_profile("Local pregenerated demo course."),
        generator="journey:demo-fixture",
        projects=[
            Project(
                id="lazy-pipeline",
                title="Build a Lazy Data Pipeline",
                summary=(
                    "Implement two composable generator functions and verify that they process "
                    "large input streams without eager materialization."
                ),
                theory_markdown="""# Iteration as a protocol

Python's `for` loop works with the **iterator protocol**, not only with collections. An
*iterable* can produce an iterator through `iter(value)`. An *iterator* additionally keeps
its traversal state and returns successive values from `next(iterator)`, raising
`StopIteration` when exhausted.

## Why laziness matters

A list stores every result. A generator computes one result only when its consumer asks for
it. This lets a pipeline process a file, sensor stream, or very large range while retaining
roughly constant memory. Laziness is behavioral: a function is not truly lazy if it first
copies its complete input and only then yields values.

## Generator functions

Any function containing `yield` returns a generator iterator when called. Execution pauses
after each yielded value and resumes from that point on the next request. Local variables
remain available between requests.

## Composition

Lazy stages can consume other lazy stages. A bounded consumer such as `take` should request
only the values it returns. An aggregation stage such as `running_totals` should retain just
its current accumulator rather than its complete history.

## Environment checkpoint

Run the Python environment check below. Read the displayed version and confirm that it is
Python 3 before creating any source files.
""",
                requirements_markdown="""## Deliverables

Create `pipeline.py` from a blank file and implement:

1. `take(iterable, count)`, which lazily yields at most the first `count` values.
2. `running_totals(iterable)`, which lazily yields the cumulative total after each input.

Both functions must:

- work with arbitrary iterables, including one-use generator objects;
- return iterators rather than materialized lists;
- avoid consuming values that are not needed;
- handle an empty input without errors.

Add `README.md` containing a short explanation of how you verified that the implementation
is lazy. Do not copy values into an intermediate collection.
""",
                expected_files=[
                    ExpectedFile(
                        path="pipeline.py",
                        purpose="Your iterator and generator implementations.",
                        language="python",
                    ),
                    ExpectedFile(
                        path="README.md",
                        purpose="Your explanation of the implementation's lazy behavior.",
                        language="markdown",
                    ),
                ],
                test_files=[
                    TestFile(path="test_pipeline.py", content=TEST_PIPELINE),
                ],
                commands=[
                    CommandSpec(
                        id="demo-python-version",
                        title="Verify Python",
                        purpose="Confirms the Python interpreter used by Journey is available.",
                        executable=sys.executable,
                        args=["--version"],
                        failure_guidance=(
                            "Journey could not start its Python interpreter. Restart the app "
                            "from the development environment and try again."
                        ),
                        kind="environment",
                    ),
                    CommandSpec(
                        id="demo-pipeline-tests",
                        title="Run pipeline tests",
                        purpose="Checks correctness, laziness, and iterator behavior.",
                        executable=sys.executable,
                        args=["{tests_dir}/test_pipeline.py", "{workspace}"],
                        timeout_seconds=30,
                        failure_guidance=(
                            "Read the first assertion failure. Check whether each function uses "
                            "yield, avoids list conversion, and consumes only the requested input."
                        ),
                        kind="test",
                    ),
                ],
                estimated_minutes=45,
                environment_depth="introductory",
            )
        ],
    )
