from __future__ import annotations

import asyncio
import base64
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from .catalog import create_builtin_courses
from .demo import create_demo_course
from .generation import create_generator
from .machine import collect_machine_profile
from .runner import RunManager
from .schemas import FileWrite, GenerateCourseRequest, ProgressUpdate, RunRequest
from .storage import CourseStore


class FileRequest(FileWrite):
    courseId: str | None = None


class ImportRequest(BaseModel):
    archive_base64: str


def create_app(data_dir: Path) -> FastAPI:
    app = FastAPI(title="Journey Core", version="0.1.0")
    store = CourseStore(data_dir)
    for builtin_course in create_builtin_courses():
        store.sync_builtin_course(builtin_course)
    runs = RunManager(store)
    generation_jobs: dict[str, dict] = {}
    generation_tasks: set[asyncio.Task] = set()

    @app.get("/api/initialize")
    async def initialize():
        return {
            "machine_profile": collect_machine_profile().model_dump(),
            "courses": store.list_courses(),
        }

    @app.get("/api/courses")
    async def list_courses():
        return store.list_courses()

    @app.post("/api/courses/demo")
    async def create_demo():
        course = create_demo_course()
        store.save_course(course)
        return store.course_payload(course.id)

    @app.post("/api/courses/generate")
    async def generate_course(request: GenerateCourseRequest):
        job_id = str(uuid4())
        generation_jobs[job_id] = {"id": job_id, "status": "queued"}

        async def generate() -> None:
            generation_jobs[job_id] = {"id": job_id, "status": "generating"}
            try:
                generator = create_generator(request)
                course = await asyncio.to_thread(generator.generate, request)
                store.save_course(course)
                generation_jobs[job_id] = {
                    "id": job_id,
                    "status": "complete",
                    "result": store.course_payload(course.id),
                }
            except Exception as error:
                generation_jobs[job_id] = {
                    "id": job_id,
                    "status": "failed",
                    "error": str(error),
                }

        task = asyncio.create_task(generate())
        generation_tasks.add(task)
        task.add_done_callback(generation_tasks.discard)
        return generation_jobs[job_id]

    @app.get("/api/generation-jobs/{job_id}")
    async def get_generation_job(job_id: str):
        job = generation_jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Generation job not found")
        return job

    @app.get("/api/courses/{course_id}")
    async def get_course(course_id: str):
        try:
            return store.course_payload(course_id)
        except (FileNotFoundError, ValueError) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.get("/api/courses/{course_id}/export")
    async def export_course(course_id: str):
        try:
            return {"archive_base64": base64.b64encode(store.export_course(course_id)).decode("ascii")}
        except (FileNotFoundError, ValueError, OSError) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.post("/api/courses/import")
    async def import_course(request: ImportRequest):
        try:
            archive = base64.b64decode(request.archive_base64, validate=True)
            course = store.import_course(archive)
            return store.course_payload(course.id)
        except Exception as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.put("/api/courses/{course_id}/files")
    async def write_file(course_id: str, request: FileRequest):
        try:
            store.write_file(course_id, request.path, request.content)
            return {"saved": True}
        except (FileNotFoundError, ValueError, OSError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/courses/{course_id}/files/list")
    async def list_files(course_id: str):
        try:
            return {"files": store.list_files(course_id)}
        except (FileNotFoundError, ValueError, OSError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/courses/{course_id}/files")
    async def read_file(course_id: str, path: str = Query(min_length=1)):
        try:
            return {"path": path, "content": store.read_file(course_id, path)}
        except (FileNotFoundError, ValueError, OSError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/api/courses/{course_id}/runs")
    async def start_run(course_id: str, request: RunRequest):
        try:
            return runs.start(course_id, request.command_id)
        except (FileNotFoundError, ValueError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: str):
        try:
            return runs.get(run_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.delete("/api/runs/{run_id}")
    async def cancel_run(run_id: str):
        try:
            return await runs.cancel(run_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.put("/api/courses/{course_id}/progress")
    async def update_progress(course_id: str, request: ProgressUpdate):
        try:
            store.set_progress(course_id, request.project_id, request.complete)
            return {"completed_projects": store.completed_projects(course_id)}
        except (FileNotFoundError, ValueError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    return app
