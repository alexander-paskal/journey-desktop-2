from __future__ import annotations

import asyncio
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

from .schemas import CommandSpec
from .storage import CourseStore


@dataclass
class Run:
    id: str
    course_id: str
    command_id: str
    command: list[str]
    working_directory: str
    status: str = "queued"
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    passed: bool | None = None
    failure_guidance: str = ""
    started_at: str | None = None
    finished_at: str | None = None
    process: asyncio.subprocess.Process | None = field(default=None, repr=False)
    task: asyncio.Task | None = field(default=None, repr=False)

    def payload(self) -> dict:
        return {
            "id": self.id,
            "course_id": self.course_id,
            "command_id": self.command_id,
            "command": self.command,
            "working_directory": self.working_directory,
            "status": self.status,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "exit_code": self.exit_code,
            "passed": self.passed,
            "failure_guidance": self.failure_guidance,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


class RunManager:
    def __init__(self, store: CourseStore):
        self.store = store
        self.runs: dict[str, Run] = {}

    def start(self, course_id: str, command_id: str) -> dict:
        project_id, command = self._find_command(course_id, command_id)
        platform_name = {"linux": "linux", "darwin": "darwin", "win32": "win32"}.get(sys.platform, sys.platform)
        if command.platforms and platform_name not in command.platforms:
            raise ValueError(f"This command supports {', '.join(command.platforms)}, not {platform_name}")

        working_directory = self.store.resolve_workspace_path(course_id, command.working_directory)
        working_directory.mkdir(parents=True, exist_ok=True)
        workspace = self.store.workspace(course_id).resolve()
        tests_directory = self.store.tests_directory(course_id, project_id)
        arguments = [
            argument.replace("{workspace}", str(workspace)).replace("{tests_dir}", str(tests_directory))
            for argument in command.args
        ]
        run = Run(
            id=str(uuid4()),
            course_id=course_id,
            command_id=command.id,
            command=[command.executable, *arguments],
            working_directory=str(working_directory),
            failure_guidance=command.failure_guidance,
        )
        self.runs[run.id] = run
        run.task = asyncio.create_task(self._execute(run, command, arguments))
        return run.payload()

    def get(self, run_id: str) -> dict:
        if run_id not in self.runs:
            raise KeyError("Run not found")
        return self.runs[run_id].payload()

    async def cancel(self, run_id: str) -> dict:
        if run_id not in self.runs:
            raise KeyError("Run not found")
        run = self.runs[run_id]
        if run.process and run.process.returncode is None:
            run.process.terminate()
            try:
                await asyncio.wait_for(run.process.wait(), timeout=3)
            except asyncio.TimeoutError:
                run.process.kill()
        if run.task and not run.task.done():
            run.task.cancel()
        run.status = "cancelled"
        run.finished_at = datetime.now(timezone.utc).isoformat()
        return run.payload()

    async def _execute(self, run: Run, command: CommandSpec, arguments: list[str]) -> None:
        run.status = "running"
        run.started_at = datetime.now(timezone.utc).isoformat()
        environment = {**os.environ, **command.environment}
        try:
            run.process = await asyncio.create_subprocess_exec(
                command.executable,
                *arguments,
                cwd=run.working_directory,
                env=environment,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                run.process.communicate(),
                timeout=command.timeout_seconds,
            )
            run.stdout = stdout.decode(errors="replace")
            run.stderr = stderr.decode(errors="replace")
            run.exit_code = run.process.returncode
            run.passed = run.exit_code in command.expected_exit_codes
            run.status = "passed" if run.passed else "failed"
        except FileNotFoundError:
            run.stderr = f"Executable not found: {command.executable}"
            run.exit_code = 127
            run.passed = False
            run.status = "failed"
        except asyncio.TimeoutError:
            if run.process and run.process.returncode is None:
                run.process.kill()
                await run.process.wait()
            run.stderr = f"Command exceeded its {command.timeout_seconds} second timeout."
            run.passed = False
            run.status = "timed_out"
        except asyncio.CancelledError:
            run.status = "cancelled"
            raise
        except OSError as error:
            run.stderr = str(error)
            run.passed = False
            run.status = "failed"
        finally:
            run.finished_at = datetime.now(timezone.utc).isoformat()

    def _find_command(self, course_id: str, command_id: str) -> tuple[str, CommandSpec]:
        course = self.store.get_course(course_id)
        for project in course.projects:
            for command in project.commands:
                if command.id == command_id:
                    return project.id, command
        raise ValueError("Command does not belong to this course")
