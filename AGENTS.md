# Journey Agent Guide

## Product intent

Journey is a local-first, cross-platform desktop application for project-based programming
courses. A learner describes a subject and Journey generates the complete course before study
begins. During the course there are no LLM calls.

The central pedagogical constraint is a genuinely blank implementation workspace. Learners write
all implementation code themselves. Course artifacts may provide theory, requirements, test
harnesses, environment setup instructions, and environment verification commands, but must not
provide starter implementations or prepared development environments.

Environment setup is part of the curriculum. Lessons should introduce setup incrementally,
explain the relevant tools, and include executable verification checks. Theory is intended to be
textbook-style reference material: it should assume only the prerequisites declared by the
course and include the syntax and technical details needed to complete the project.

## Architecture

- `src/`: React/TypeScript renderer. `App.tsx` currently contains the major screens and learning
  workflow. Monaco is the code editor.
- `electron/main.ts`: Electron main process, Python-service lifecycle, encrypted API-key storage,
  native dialogs, and renderer IPC handlers.
- `electron/preload.ts`: narrow context-isolated API exposed as `window.journey`.
- `scripts/start-electron.cjs`: development launcher. It removes Cursor's
  `ELECTRON_RUN_AS_NODE` environment variable before starting Electron.
- `services/core/journey_core/`: Python application service.
  - `app.py`: FastAPI routes and background generation jobs.
  - `schemas.py`: versioned Pydantic course contract.
  - `generation.py`: provider boundary and Anthropic implementation.
  - `storage.py`: course manifests, learner workspaces, tests, progress, and import/export.
  - `runner.py`: direct local command execution, polling, cancellation, and timeouts.
  - `machine.py`: editable machine-profile inputs and detected host information.
  - `catalog.py`: built-in course catalog assembly.
  - `linux_catalog.py`, `cuda_catalog.py`: extensive built-in reference courses.
  - `demo.py`: small no-LLM demo course.
- `services/core/tests/test_core.py`: Python schema, storage, runner, provider, catalog, and API
  regression tests.

Electron starts the Python service on a random loopback port and communicates over JSON HTTP.
The renderer never receives Node or filesystem access directly. Long course generation is a
background Python job; Electron polls it through short local requests.

## Course storage and execution

Each course is a versioned JSON manifest stored under Electron's user-data directory. Learner
files live in a separate workspace. Generated public test files are materialized outside that
workspace and referenced using `{tests_dir}`; `{workspace}` resolves to the learner workspace.

Commands are represented as an executable plus argument array and run without a shell unless the
course explicitly selects a shell executable. Working directories are constrained to the learner
workspace. The UI displays and confirms the exact command before execution.

Built-in catalog courses use stable IDs and are synchronized on service startup. Synchronization
updates their manifests and tests while preserving learner workspace files and progress. Do not
change this preservation behavior.

## Provider and cost rules

`CourseGenerator` is the provider abstraction. Anthropic is the initial implementation, but the
project is expected to move to Gemini or a self-hosted provider. Keep provider-specific code
inside the adapter.

Never make a paid LLM request merely to run tests, develop UI, or validate schemas. Use mocked
provider tests and built-in course fixtures. Only run a live generation when the user explicitly
authorizes the cost, and use the smallest request that answers the question.

The Anthropic key can come from `ANTHROPIC_API_KEY` or Electron's local credential storage.
Never print, commit, or include credentials in errors or fixtures.

## Development

Requirements:

- Node.js 22+
- Python 3.11+
- `uv`

```bash
npm install
uv sync --project services/core --extra dev
npm run dev
```

This workstation may use the ignored project-local Node installation at `.tooling/node`. If the
system Node is obsolete, prepend `.tooling/node/bin` to `PATH`.

Useful verification:

```bash
npm run typecheck
npm run build
services/core/.venv/bin/pytest services/core/tests -q
# or:
npm test
```

Package on the target operating system:

```bash
npm run dist
```

The Python service is bundled with PyInstaller before Electron Builder creates an installer.
Windows and macOS packages need verification on those operating systems.

## Implementation conventions

- Keep TypeScript strict and preserve Electron context isolation.
- Add new renderer capabilities through typed preload IPC rather than enabling Node integration.
- Keep Python data contracts in Pydantic models and validate all generated artifacts before
  persistence.
- Use executable/argument arrays; do not introduce string-based command execution or `shell=True`.
- Constrain all learner paths to their workspace and all test paths to immutable test directories.
- Preserve the blank-page rule. Infrastructure and tests are allowed; solution-bearing source
  files are not.
- Built-in courses should have unique project and command IDs, progressive environment depth,
  substantive theory, exact requirements, at least one environment check, at least one project
  test, and non-spoiling failure guidance.
- Theory must explain required syntax, not merely concepts. Catalog regression tests enforce
  minimum depth for the comprehensive Linux and CUDA courses.
- Keep import/export portable and avoid embedding host-specific paths in course artifacts. The
  current built-in execution commands may reference tools expected on the target host.
- Surface errors through the API/UI with enough context to diagnose them, but do not expose
  secrets.

## Current boundaries

- Local commands run directly on the learner's machine; there is no container sandbox.
- Generated semantic quality still depends on the model, despite schema validation and repair
  retries.
- Built-in CUDA projects require Linux, an NVIDIA GPU/driver, `nvcc`, CMake, NumPy, and pybind11.
- The broad built-in Linux course is Linux-only.
- Accounts, cloud sync, billing, and managed execution are intentionally outside the current MVP.
