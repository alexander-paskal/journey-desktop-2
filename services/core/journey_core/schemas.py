from __future__ import annotations

from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


class MachineProfile(BaseModel):
    os: str
    os_version: str
    architecture: str
    cpu: str
    logical_cores: int
    memory_gb: float | None = None
    gpu: list[str] = Field(default_factory=list)
    shells: list[str] = Field(default_factory=list)
    installed_tools: dict[str, str] = Field(default_factory=dict)
    notes: str = ""


class CommandSpec(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str
    purpose: str
    executable: str
    args: list[str] = Field(default_factory=list)
    working_directory: str = "."
    environment: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=120, ge=1, le=3600)
    platforms: list[Literal["linux", "darwin", "win32"]] = Field(default_factory=list)
    expected_exit_codes: list[int] = Field(default_factory=lambda: [0])
    failure_guidance: str
    kind: Literal["environment", "test"] = "test"

    @model_validator(mode="after")
    def safe_structure(self) -> CommandSpec:
        if any(character.isspace() for character in self.executable):
            raise ValueError("Executable must be a single program name or path")
        workdir = PurePosixPath(self.working_directory.replace("\\", "/"))
        if workdir.is_absolute() or ".." in workdir.parts:
            raise ValueError("Command working_directory must stay inside the learner workspace")
        return self


class ExpectedFile(BaseModel):
    path: str
    purpose: str
    language: str = "plaintext"

    @model_validator(mode="after")
    def relative_path(self) -> ExpectedFile:
        path = PurePosixPath(self.path.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
            raise ValueError("Expected file path must stay inside the learner workspace")
        return self


class TestFile(BaseModel):
    path: str
    content: str

    @model_validator(mode="after")
    def relative_path(self) -> TestFile:
        path = PurePosixPath(self.path.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
            raise ValueError("Test file path must stay inside its immutable test directory")
        return self


class Project(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str
    summary: str
    theory_markdown: str
    requirements_markdown: str
    expected_files: list[ExpectedFile]
    test_files: list[TestFile] = Field(default_factory=list)
    commands: list[CommandSpec]
    estimated_minutes: int = Field(ge=5, le=10_000)
    environment_depth: Literal["introductory", "intermediate", "advanced"]

    @model_validator(mode="after")
    def unique_commands(self) -> Project:
        ids = [command.id for command in self.commands]
        if len(ids) != len(set(ids)):
            raise ValueError("Command ids must be unique within a project")
        if not any(command.kind == "test" for command in self.commands):
            raise ValueError("Every project must include at least one project test")
        return self


class Course(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    id: str = Field(default_factory=lambda: str(uuid4()))
    title: str
    topic: str
    description: str
    learner_assumptions: list[str]
    machine_profile: MachineProfile
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    generator: str
    projects: list[Project] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_projects_and_commands(self) -> Course:
        project_ids = [project.id for project in self.projects]
        if len(project_ids) != len(set(project_ids)):
            raise ValueError("Project ids must be unique")
        command_ids = [command.id for project in self.projects for command in project.commands]
        if len(command_ids) != len(set(command_ids)):
            raise ValueError("Command ids must be unique across a course")
        return self


class GenerateCourseRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=2_000)
    prior_knowledge: str = Field(default="", max_length=4_000)
    goals: str = Field(default="", max_length=4_000)
    project_count: int = Field(default=4, ge=1, le=12)
    granularity: Literal["compact", "balanced", "detailed"] = "balanced"
    project_size: Literal["small", "medium", "large"] = "medium"
    time_budget_hours: int = Field(default=20, ge=1, le=1_000)
    machine_notes: str = Field(default="", max_length=4_000)
    model: str = "claude-sonnet-5-5"
    api_key: str = Field(exclude=True)


class FileWrite(BaseModel):
    path: str
    content: str


class RunRequest(BaseModel):
    command_id: str


class ProgressUpdate(BaseModel):
    project_id: str
    complete: bool
