# Journey

Journey is a local-first desktop application that generates complete, machine-aware programming courses. It is built around one constraint: learners begin with a blank page and write every line of implementation themselves.

The LLM generates the entire course before learning begins:

- progressive environment setup and verification checks
- theory for each project
- precise project requirements
- local acceptance tests
- failure guidance that does not reveal solutions

No container runtime, account, cloud persistence, or mid-course LLM access is required.

## Architecture

- `apps/desktop` from the design is represented by `electron/` and `src/`: Electron, React, TypeScript, Monaco.
- `services/core/`: Python/FastAPI service for machine profiling, Anthropic generation, immutable course storage, progress, and direct local command execution.
- Courses are versioned JSON manifests. Learner files live in a separate workspace and are never populated with starter implementations.
- `CourseGenerator` is the provider boundary. The MVP implements Anthropic; a self-hosted generator can implement the same interface later.

## Development

Requirements:

- Node.js 22+
- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

```bash
npm install
uv sync --project services/core --extra dev
npm run dev
```

Journey uses `ANTHROPIC_API_KEY` when it is present in the launch environment. Otherwise, it asks for an Anthropic API key on first generation and uses Electron's encrypted storage when available, with a user-only file fallback.

## Verification

```bash
npm run typecheck
npm run build
uv run --project services/core pytest services/core/tests
```

## Current MVP boundaries

- Generated artifacts are schema-validated and retried when malformed, but semantic test quality still depends on the selected model.
- Commands run directly on the learner's machine without a shell or container. Journey shows the exact executable, arguments, purpose, and working directory before each run.
- Desktop packages must be built on their target operating system. `npm run dist` bundles the Python service and creates that platform's installer.
