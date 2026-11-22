from __future__ import annotations

import json
import sqlite3
import zipfile
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from .schemas import Course


class CourseStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir.resolve()
        self.courses_dir = self.data_dir / "courses"
        self.courses_dir.mkdir(parents=True, exist_ok=True)
        self.database = self.data_dir / "journey.db"
        self._initialize_database()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize_database(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS progress (
                    course_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    complete INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (course_id, project_id)
                )
                """
            )

    def save_course(self, course: Course) -> None:
        course_dir = self.courses_dir / course.id
        course_dir.mkdir(parents=True, exist_ok=False)
        (course_dir / "workspace").mkdir()
        (course_dir / "course.json").write_text(
            course.model_dump_json(indent=2),
            encoding="utf-8",
        )
        self._materialize_tests(course)

    def has_course(self, course_id: str) -> bool:
        try:
            return (self._course_dir(course_id) / "course.json").is_file()
        except ValueError:
            return False

    def sync_builtin_course(self, course: Course) -> None:
        if not course.generator.startswith("journey:builtin-"):
            raise ValueError("Only built-in catalog courses may be synchronized")
        if not self.has_course(course.id):
            self.save_course(course)
            return
        course_dir = self._course_dir(course.id)
        temporary = course_dir / "course.json.tmp"
        temporary.write_text(course.model_dump_json(indent=2), encoding="utf-8")
        temporary.replace(course_dir / "course.json")
        self._materialize_tests(course)

    def list_courses(self) -> list[dict]:
        courses = []
        for manifest in sorted(self.courses_dir.glob("*/course.json"), reverse=True):
            try:
                course = Course.model_validate_json(manifest.read_text(encoding="utf-8"))
                courses.append(
                    {
                        "id": course.id,
                        "title": course.title,
                        "topic": course.topic,
                        "description": course.description,
                        "generated_at": course.generated_at,
                        "project_count": len(course.projects),
                        "completed_count": len(self.completed_projects(course.id)),
                    }
                )
            except (OSError, ValueError):
                continue
        return courses

    def get_course(self, course_id: str) -> Course:
        manifest = self._course_dir(course_id) / "course.json"
        if not manifest.is_file():
            raise FileNotFoundError(f"Course {course_id!r} does not exist")
        return Course.model_validate_json(manifest.read_text(encoding="utf-8"))

    def workspace(self, course_id: str) -> Path:
        workspace = self._course_dir(course_id) / "workspace"
        if not workspace.is_dir():
            raise FileNotFoundError(f"Course {course_id!r} does not exist")
        return workspace

    def tests_directory(self, course_id: str, project_id: str) -> Path:
        course = self.get_course(course_id)
        if project_id not in {project.id for project in course.projects}:
            raise ValueError("Project does not belong to this course")
        return (self._course_dir(course_id) / "tests" / project_id).resolve()

    def resolve_workspace_path(self, course_id: str, relative_path: str) -> Path:
        workspace = self.workspace(course_id).resolve()
        candidate = (workspace / relative_path).resolve()
        if candidate != workspace and workspace not in candidate.parents:
            raise ValueError("Path must remain inside the course workspace")
        return candidate

    def write_file(self, course_id: str, relative_path: str, content: str) -> None:
        target = self.resolve_workspace_path(course_id, relative_path)
        if target == self.workspace(course_id):
            raise ValueError("A file path is required")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def read_file(self, course_id: str, relative_path: str) -> str:
        target = self.resolve_workspace_path(course_id, relative_path)
        if not target.is_file():
            return ""
        return target.read_text(encoding="utf-8")

    def list_files(self, course_id: str) -> list[str]:
        workspace = self.workspace(course_id)
        return sorted(str(path.relative_to(workspace)).replace("\\", "/") for path in workspace.rglob("*") if path.is_file())

    def set_progress(self, course_id: str, project_id: str, complete: bool) -> None:
        course = self.get_course(course_id)
        if project_id not in {project.id for project in course.projects}:
            raise ValueError("Project does not belong to this course")
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO progress(course_id, project_id, complete)
                VALUES (?, ?, ?)
                ON CONFLICT(course_id, project_id)
                DO UPDATE SET complete=excluded.complete
                """,
                (course_id, project_id, int(complete)),
            )

    def completed_projects(self, course_id: str) -> list[str]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT project_id FROM progress WHERE course_id=? AND complete=1",
                (course_id,),
            ).fetchall()
        return [row["project_id"] for row in rows]

    def course_payload(self, course_id: str) -> dict:
        course = self.get_course(course_id)
        return {
            "course": json.loads(course.model_dump_json()),
            "completed_projects": self.completed_projects(course_id),
        }

    def export_course(self, course_id: str) -> bytes:
        course_dir = self._course_dir(course_id)
        course = self.get_course(course_id)
        output = BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("course.json", course.model_dump_json(indent=2))
            workspace = course_dir / "workspace"
            for file in workspace.rglob("*"):
                if file.is_file():
                    archive.write(file, Path("workspace") / file.relative_to(workspace))
        return output.getvalue()

    def import_course(self, archive_bytes: bytes) -> Course:
        if len(archive_bytes) > 100 * 1024 * 1024:
            raise ValueError("Course archive exceeds the 100 MB import limit")
        with zipfile.ZipFile(BytesIO(archive_bytes)) as archive:
            names = archive.namelist()
            if "course.json" not in names:
                raise ValueError("Archive does not contain course.json")
            course = Course.model_validate_json(archive.read("course.json"))
            if (self.courses_dir / course.id).exists():
                course.id = str(uuid4())
            course_dir = self.courses_dir / course.id
            workspace = course_dir / "workspace"
            course_dir.mkdir()
            workspace.mkdir()
            try:
                (course_dir / "course.json").write_text(course.model_dump_json(indent=2), encoding="utf-8")
                for name in names:
                    path = Path(name)
                    if path.parts[:1] != ("workspace",) or name.endswith("/"):
                        continue
                    relative = Path(*path.parts[1:])
                    target = (workspace / relative).resolve()
                    if workspace.resolve() not in target.parents:
                        raise ValueError("Archive contains an invalid workspace path")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(name))
                self._materialize_tests(course)
            except Exception:
                for file in sorted(course_dir.rglob("*"), reverse=True):
                    if file.is_file():
                        file.unlink()
                    elif file.is_dir():
                        file.rmdir()
                course_dir.rmdir()
                raise
        return course

    def _materialize_tests(self, course: Course) -> None:
        course_dir = self._course_dir(course.id)
        for project in course.projects:
            project_dir = course_dir / "tests" / project.id
            for test_file in project.test_files:
                target = (project_dir / test_file.path).resolve()
                if project_dir.resolve() not in target.parents:
                    raise ValueError("Invalid generated test path")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(test_file.content, encoding="utf-8")

    def _course_dir(self, course_id: str) -> Path:
        if not course_id or any(character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-" for character in course_id):
            raise ValueError("Invalid course id")
        return self.courses_dir / course_id
