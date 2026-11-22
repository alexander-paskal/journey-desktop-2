import { useEffect, useMemo, useRef, useState } from 'react'
import Editor, { type OnMount } from '@monaco-editor/react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  ArrowLeft,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronRight,
  Clock3,
  Code2,
  Cpu,
  FileCode2,
  FlaskConical,
  KeyRound,
  LoaderCircle,
  Play,
  Plus,
  Save,
  Settings2,
  TerminalSquare,
  Upload,
  XCircle,
} from 'lucide-react'
import type {
  CommandSpec,
  CoursePayload,
  CourseSummary,
  GenerateRequest,
  InitializePayload,
  MachineProfile,
  Project,
  RunResult,
} from './types'

const defaultRequest: GenerateRequest = {
  topic: '',
  prior_knowledge: '',
  goals: '',
  project_count: 4,
  granularity: 'balanced',
  project_size: 'medium',
  time_budget_hours: 20,
  machine_notes: '',
  model: 'claude-sonnet-5-5',
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : String(error)
}

function languageForPath(path: string) {
  const extension = path.split('.').pop()?.toLowerCase()
  return {
    py: 'python',
    ts: 'typescript',
    tsx: 'typescript',
    js: 'javascript',
    jsx: 'javascript',
    cpp: 'cpp',
    cc: 'cpp',
    c: 'c',
    h: 'c',
    cu: 'cpp',
    rs: 'rust',
    go: 'go',
    java: 'java',
    json: 'json',
    md: 'markdown',
    sh: 'shell',
    toml: 'ini',
    yaml: 'yaml',
    yml: 'yaml',
  }[extension ?? ''] ?? 'plaintext'
}

function App() {
  const [initial, setInitial] = useState<InitializePayload | null>(null)
  const [activeCourse, setActiveCourse] = useState<CoursePayload | null>(null)
  const [creating, setCreating] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    window.journey.initialize()
      .then(setInitial)
      .catch((reason) => setError(errorMessage(reason)))
      .finally(() => setLoading(false))
  }, [])

  async function openCourse(id: string) {
    setLoading(true)
    setError('')
    try {
      setActiveCourse(await window.journey.getCourse(id))
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setLoading(false)
    }
  }

  async function refreshCourses() {
    if (!initial) return
    setInitial({ ...initial, courses: await window.journey.listCourses() })
  }

  if (loading && !initial) return <Splash />

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="brand" onClick={() => { setActiveCourse(null); setCreating(false) }}>
          <span className="brand-mark">J</span>
          <span>Journey</span>
        </button>
        <span className="topbar-note">Learn from a blank page.</span>
        <button className="icon-button" title="Settings"><Settings2 size={18} /></button>
      </header>

      {error && (
        <div className="error-banner">
          <XCircle size={17} /> <span>{error}</span>
          <button onClick={() => setError('')}>Dismiss</button>
        </div>
      )}

      {activeCourse ? (
        <CourseWorkspace
          payload={activeCourse}
          onChange={setActiveCourse}
          onBack={async () => {
            setActiveCourse(null)
            await refreshCourses()
          }}
        />
      ) : creating && initial ? (
        <CourseCreator
          machine={initial.machine_profile}
          onCancel={() => {
            setCreating(false)
            void refreshCourses()
          }}
          onCreated={(payload) => {
            setActiveCourse(payload)
            setCreating(false)
          }}
        />
      ) : initial ? (
        <Library
          courses={initial.courses}
          machine={initial.machine_profile}
          onCreate={() => setCreating(true)}
          onOpen={openCourse}
          onDemo={async () => {
            setError('')
            try {
              setActiveCourse(await window.journey.createDemoCourse())
            } catch (reason) {
              setError(errorMessage(reason))
            }
          }}
          onImport={async () => {
            const imported = await window.journey.importCourse()
            if (imported) setActiveCourse(imported)
          }}
        />
      ) : (
        <Splash />
      )}
    </div>
  )
}

function Splash() {
  return (
    <div className="splash">
      <span className="brand-mark large">J</span>
      <LoaderCircle className="spin" size={24} />
    </div>
  )
}

function Library({
  courses,
  machine,
  onCreate,
  onOpen,
  onImport,
  onDemo,
}: {
  courses: CourseSummary[]
  machine: MachineProfile
  onCreate: () => void
  onOpen: (id: string) => void
  onImport: () => void
  onDemo: () => void
}) {
  return (
    <main className="library">
      <section className="hero">
        <div>
          <p className="eyebrow">YOUR LEARNING WORKSHOP</p>
          <h1>What will you learn<br />to build next?</h1>
          <p className="hero-copy">
            Generate a complete, machine-aware curriculum. Set up every tool, write every line,
            and prove your work against real tests.
          </p>
          <button className="primary big" onClick={onCreate}><Plus size={19} /> Create a journey</button>
        </div>
        <div className="machine-card">
          <div className="machine-icon"><Cpu size={24} /></div>
          <div>
            <span className="label">THIS MACHINE</span>
            <strong>{machine.os} · {machine.architecture}</strong>
            <span>{machine.logical_cores} logical cores{machine.memory_gb ? ` · ${machine.memory_gb} GB RAM` : ''}</span>
            <span>{Object.keys(machine.installed_tools).length} development tools detected</span>
          </div>
        </div>
      </section>

      <section className="course-section">
        <div className="section-heading">
          <div><p className="eyebrow">LIBRARY</p><h2>Your journeys</h2></div>
          <div className="section-actions">
            <button className="secondary" onClick={onDemo}><FlaskConical size={16} /> Load demo</button>
            <button className="secondary" onClick={onImport}><Upload size={16} /> Import</button>
            {courses.length > 0 && <button className="secondary" onClick={onCreate}><Plus size={16} /> New</button>}
          </div>
        </div>
        {courses.length === 0 ? (
          <div className="empty-state">
            <BookOpen size={31} />
            <h3>No journeys yet</h3>
            <p>Your generated courses will live here and remain available offline.</p>
          </div>
        ) : (
          <div className="course-grid">
            {courses.map((course) => (
              <button className="course-card" key={course.id} onClick={() => onOpen(course.id)}>
                <div className="course-card-top">
                  <span>{course.project_count} projects</span>
                  <ChevronRight size={18} />
                </div>
                <h3>{course.title}</h3>
                <p>{course.description}</p>
                <div className="progress-track">
                  <span style={{ width: `${course.project_count ? course.completed_count / course.project_count * 100 : 0}%` }} />
                </div>
                <small>{course.completed_count} of {course.project_count} complete</small>
              </button>
            ))}
          </div>
        )}
      </section>
    </main>
  )
}

function CourseCreator({
  machine,
  onCancel,
  onCreated,
}: {
  machine: MachineProfile
  onCancel: () => void
  onCreated: (course: CoursePayload) => void
}) {
  const [request, setRequest] = useState(defaultRequest)
  const [apiKey, setApiKey] = useState('')
  const [needsKey, setNeedsKey] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')
  const [preview, setPreview] = useState<CoursePayload | null>(null)

  useEffect(() => {
    window.journey.hasApiKey().then((present) => setNeedsKey(!present))
  }, [])

  function update<K extends keyof GenerateRequest>(key: K, value: GenerateRequest[K]) {
    setRequest((current) => ({ ...current, [key]: value }))
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setGenerating(true)
    setError('')
    try {
      if (needsKey) {
        if (!apiKey.trim()) throw new Error('Enter an Anthropic API key')
        await window.journey.setApiKey(apiKey)
      }
      setPreview(await window.journey.generateCourse(request))
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setGenerating(false)
    }
  }

  if (preview) {
    return (
      <main className="creator preview">
        <button className="back-button" onClick={onCancel}><ArrowLeft size={17} /> Library</button>
        <div className="creator-heading">
          <p className="eyebrow">COURSE READY · SCHEMA VALIDATED</p>
          <h1>{preview.course.title}</h1>
          <p>{preview.course.description}</p>
        </div>
        <section className="preview-card">
          <div className="preview-summary">
            <span><BookOpen size={17} /> {preview.course.projects.length} projects</span>
            <span><Clock3 size={17} /> {Math.round(preview.course.projects.reduce((sum, project) => sum + project.estimated_minutes, 0) / 60)} hours</span>
            <span><CheckCircle2 size={17} /> Structure and commands validated</span>
          </div>
          <ol className="preview-projects">
            {preview.course.projects.map((project) => (
              <li key={project.id}>
                <span>{project.title}</span>
                <small>{project.environment_depth} · {project.commands.filter((command) => command.kind === 'environment').length} setup checks · {project.commands.filter((command) => command.kind === 'test').length} tests</small>
              </li>
            ))}
          </ol>
          <div className="preview-assumptions">
            <strong>Course assumptions</strong>
            <ul>{preview.course.learner_assumptions.map((assumption) => <li key={assumption}>{assumption}</li>)}</ul>
          </div>
        </section>
        <div className="preview-actions">
          <p>This course is now frozen and can be completed without further LLM calls.</p>
          <button className="primary big" onClick={() => onCreated(preview)}>Begin journey <ChevronRight size={18} /></button>
        </div>
      </main>
    )
  }

  return (
    <main className="creator">
      <button className="back-button" onClick={onCancel}><ArrowLeft size={17} /> Library</button>
      <div className="creator-heading">
        <p className="eyebrow">NEW JOURNEY</p>
        <h1>Design your course</h1>
        <p>Journey will generate the complete course once, tailored to this machine.</p>
      </div>
      <form className="creator-form" onSubmit={submit}>
        <label className="wide">
          <span>What do you want to learn?</span>
          <textarea
            autoFocus
            required
            rows={3}
            placeholder="e.g. CUDA performance engineering, from memory hierarchy through custom kernels"
            value={request.topic}
            onChange={(event) => update('topic', event.target.value)}
          />
        </label>
        <label>
          <span>What do you already know?</span>
          <textarea rows={4} placeholder="Languages, math, tools, related experience…" value={request.prior_knowledge} onChange={(event) => update('prior_knowledge', event.target.value)} />
        </label>
        <label>
          <span>What should you be able to do?</span>
          <textarea rows={4} placeholder="Specific outcomes or a capstone idea…" value={request.goals} onChange={(event) => update('goals', event.target.value)} />
        </label>
        <div className="field-row wide">
          <label><span>Projects</span><input type="number" min={1} max={12} value={request.project_count} onChange={(event) => update('project_count', Number(event.target.value))} /></label>
          <label><span>Total hours</span><input type="number" min={1} max={1000} value={request.time_budget_hours} onChange={(event) => update('time_budget_hours', Number(event.target.value))} /></label>
          <label><span>Granularity</span><select value={request.granularity} onChange={(event) => update('granularity', event.target.value as GenerateRequest['granularity'])}><option value="compact">Compact</option><option value="balanced">Balanced</option><option value="detailed">Detailed</option></select></label>
          <label><span>Project size</span><select value={request.project_size} onChange={(event) => update('project_size', event.target.value as GenerateRequest['project_size'])}><option value="small">Small</option><option value="medium">Medium</option><option value="large">Large</option></select></label>
        </div>
        <label className="wide">
          <span>Machine details or constraints <small>optional — edit or supplement detection</small></span>
          <textarea rows={3} placeholder="Shared GPU, no admin access, prefer a particular compiler…" value={request.machine_notes} onChange={(event) => update('machine_notes', event.target.value)} />
          <small>Detected: {machine.os} {machine.architecture}, {machine.logical_cores} cores, {machine.memory_gb ?? '?'} GB RAM{machine.gpu.length ? `, ${machine.gpu.join(', ')}` : ''}</small>
        </label>
        {needsKey && (
          <label className="wide key-field">
            <span><KeyRound size={15} /> Anthropic API key</span>
            <input type="password" required placeholder="sk-ant-…" value={apiKey} onChange={(event) => setApiKey(event.target.value)} />
            <small>Encrypted with your operating system credential service and never sent anywhere except Anthropic.</small>
          </label>
        )}
        {error && <div className="form-error wide"><XCircle size={17} /> {error}</div>}
        <div className="generation-note wide">
          <BookOpen size={19} />
          <div><strong>Generated once, learned offline.</strong><span>Theory, setup checks, projects, tests, and guidance are created before you begin.</span></div>
        </div>
        <div className="form-actions wide">
          <button type="button" className="secondary" onClick={onCancel}>Cancel</button>
          <button className="primary" disabled={generating || !request.topic.trim()}>
            {generating ? <><LoaderCircle className="spin" size={17} /> Generating complete course…</> : <><BookOpen size={17} /> Generate journey</>}
          </button>
        </div>
      </form>
    </main>
  )
}

function CourseWorkspace({
  payload,
  onChange,
  onBack,
}: {
  payload: CoursePayload
  onChange: (payload: CoursePayload) => void
  onBack: () => void
}) {
  const [projectIndex, setProjectIndex] = useState(0)
  const project = payload.course.projects[projectIndex]
  return (
    <div className="workspace">
      <aside className="course-nav">
        <button className="back-button" onClick={onBack}><ArrowLeft size={17} /> Library</button>
        <div className="course-title">
          <p className="eyebrow">{payload.course.topic}</p>
          <h2>{payload.course.title}</h2>
          <span>{payload.completed_projects.length}/{payload.course.projects.length} projects complete</span>
          <button className="export-button" onClick={() => window.journey.exportCourse(payload.course.id, payload.course.title)}>
            <Upload size={13} /> Export course
          </button>
        </div>
        <nav>
          {payload.course.projects.map((item, index) => (
            <button className={index === projectIndex ? 'active' : ''} key={item.id} onClick={() => setProjectIndex(index)}>
              <span className={`project-number ${payload.completed_projects.includes(item.id) ? 'complete' : ''}`}>
                {payload.completed_projects.includes(item.id) ? <Check size={14} /> : index + 1}
              </span>
              <span><strong>{item.title}</strong><small>{item.estimated_minutes} min · {item.environment_depth}</small></span>
            </button>
          ))}
        </nav>
      </aside>
      <ProjectView
        key={project.id}
        courseId={payload.course.id}
        project={project}
        completed={payload.completed_projects.includes(project.id)}
        onComplete={async (complete) => {
          const result = await window.journey.updateProgress(payload.course.id, project.id, complete)
          onChange({ ...payload, completed_projects: result.completed_projects })
        }}
      />
    </div>
  )
}

function ProjectView({
  courseId,
  project,
  completed,
  onComplete,
}: {
  courseId: string
  project: Project
  completed: boolean
  onComplete: (complete: boolean) => Promise<void>
}) {
  const [tab, setTab] = useState<'theory' | 'build'>('theory')
  const [filePath, setFilePath] = useState(project.expected_files[0]?.path ?? '')
  const [files, setFiles] = useState(project.expected_files.map((file) => file.path))
  const [content, setContent] = useState('')
  const [saved, setSaved] = useState(true)
  const [runs, setRuns] = useState<Record<string, RunResult>>({})
  const [error, setError] = useState('')
  const editorRef = useRef<Parameters<OnMount>[0] | null>(null)
  const [confirmation, setConfirmation] = useState<{
    command: CommandSpec
    printable: string
    resolve: (approved: boolean) => void
  } | null>(null)

  useEffect(() => {
    window.journey.listFiles(courseId).then((result) => {
      setFiles(Array.from(new Set([...project.expected_files.map((file) => file.path), ...result.files])))
    })
  }, [courseId, project.expected_files])

  useEffect(() => {
    if (!filePath) return
    window.journey.readFile(courseId, filePath)
      .then((result) => { setContent(result.content); setSaved(true) })
      .catch((reason) => setError(errorMessage(reason)))
  }, [courseId, filePath])

  async function save() {
    if (!filePath) return
    await window.journey.saveFile(courseId, filePath, content)
    setSaved(true)
  }

  async function addFile() {
    const path = window.prompt('New file path (relative to the course workspace)')
    if (!path?.trim()) return
    try {
      if (!saved) await save()
      await window.journey.saveFile(courseId, path.trim(), '')
      setFiles((current) => Array.from(new Set([...current, path.trim()])))
      setFilePath(path.trim())
    } catch (reason) {
      setError(errorMessage(reason))
    }
  }

  async function run(command: CommandSpec) {
    const printable = [command.executable, ...command.args].map((part) => part.includes(' ') ? JSON.stringify(part) : part).join(' ')
    const approved = await new Promise<boolean>((resolve) => {
      setConfirmation({ command, printable, resolve })
    })
    if (!approved) return
    setError('')
    try {
      let result = await window.journey.runCommand(courseId, command.id)
      setRuns((current) => ({ ...current, [command.id]: result }))
      while (result.status === 'queued' || result.status === 'running') {
        await new Promise((resolve) => setTimeout(resolve, 500))
        result = await window.journey.getRun(result.id)
        setRuns((current) => ({ ...current, [command.id]: result }))
      }
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      window.requestAnimationFrame(() => {
        const editor = editorRef.current
        if (editor?.getModel() && !editor.getModel()?.isDisposed()) {
          editor.updateOptions({ readOnly: false, domReadOnly: false })
          editor.focus()
        }
      })
    }
  }

  async function cancel(runId: string, commandId: string) {
    const result = await window.journey.cancelCommand(runId)
    setRuns((current) => ({ ...current, [commandId]: result }))
  }

  const testsPassed = useMemo(
    () => project.commands.filter((command) => command.kind === 'test').every((command) => runs[command.id]?.passed),
    [project.commands, runs],
  )

  return (
    <main className="project-view">
      <header className="project-header">
        <div>
          <p className="eyebrow">PROJECT · {project.environment_depth.toUpperCase()} ENVIRONMENT</p>
          <h1>{project.title}</h1>
          <p>{project.summary}</p>
        </div>
        <div className="project-time"><Clock3 size={16} /> {project.estimated_minutes} min</div>
      </header>
      <div className="tabs">
        <button className={tab === 'theory' ? 'active' : ''} onClick={() => setTab('theory')}><BookOpen size={16} /> Theory & setup</button>
        <button className={tab === 'build' ? 'active' : ''} onClick={() => setTab('build')}><Code2 size={16} /> Build & test</button>
      </div>

      {error && <div className="form-error"><XCircle size={17} /> {error}</div>}
      {tab === 'theory' ? (
        <div className="reading-layout">
          <article className="markdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{project.theory_markdown}</ReactMarkdown></article>
          <CommandPanel title="Environment checks" commands={project.commands.filter((command) => command.kind === 'environment')} runs={runs} onRun={run} onCancel={cancel} />
          <button className="primary next-button" onClick={() => setTab('build')}>Start building <ChevronRight size={17} /></button>
        </div>
      ) : (
        <div className="build-layout">
          <section className="requirements-pane">
            <h3>Requirements</h3>
            <div className="markdown compact"><ReactMarkdown remarkPlugins={[remarkGfm]}>{project.requirements_markdown}</ReactMarkdown></div>
            <div className="files-heading"><h3>Workspace files</h3><button onClick={addFile}><Plus size={13} /> New</button></div>
            <div className="file-list">
              {files.map((path) => {
                const expected = project.expected_files.find((file) => file.path === path)
                return (
                  <button className={path === filePath ? 'active' : ''} key={path} onClick={async () => { if (!saved) await save(); setFilePath(path) }}>
                    <FileCode2 size={15} /><span><strong>{path}</strong><small>{expected?.purpose ?? 'Learner-created file'}</small></span>
                  </button>
                )
              })}
            </div>
          </section>
          <section className="editor-pane">
            <div className="editor-toolbar">
              <span><FileCode2 size={15} /> {filePath || 'No file specified'}</span>
              <button className="secondary small" disabled={saved || !filePath} onClick={save}><Save size={14} /> {saved ? 'Saved' : 'Save'}</button>
            </div>
            {filePath ? (
              <Editor
                height="100%"
                theme="vs-dark"
                language={project.expected_files.find((file) => file.path === filePath)?.language ?? languageForPath(filePath)}
                value={content}
                onMount={(editor) => {
                  editorRef.current = editor
                  editor.updateOptions({ readOnly: false, domReadOnly: false })
                  editor.focus()
                }}
                onChange={(value) => { setContent(value ?? ''); setSaved(false) }}
                options={{
                  readOnly: false,
                  domReadOnly: false,
                  minimap: { enabled: false },
                  fontSize: 14,
                  padding: { top: 18 },
                  automaticLayout: true,
                }}
              />
            ) : <div className="editor-empty">This project has no declared implementation files.</div>}
          </section>
          <section className="test-pane">
            <CommandPanel title="Project tests" commands={project.commands.filter((command) => command.kind === 'test')} runs={runs} onRun={async (command) => { await save(); await run(command) }} onCancel={cancel} />
            <button className={completed ? 'secondary complete-button' : 'primary complete-button'} disabled={!completed && !testsPassed} onClick={() => onComplete(!completed)}>
              {completed ? <><CheckCircle2 size={17} /> Completed — mark incomplete</> : <><Check size={17} /> Complete project</>}
            </button>
          </section>
        </div>
      )}
      {confirmation && (
        <div className="modal-backdrop" role="presentation">
          <section className="command-confirm" role="dialog" aria-modal="true" aria-labelledby="command-confirm-title">
            <div className="command-confirm-icon"><TerminalSquare size={21} /></div>
            <p className="eyebrow">LOCAL COMMAND</p>
            <h2 id="command-confirm-title">{confirmation.command.title}</h2>
            <p>{confirmation.command.purpose}</p>
            <code>$ {confirmation.printable}</code>
            <small>Working directory: {confirmation.command.working_directory}</small>
            <div className="form-actions">
              <button className="secondary" onClick={() => {
                confirmation.resolve(false)
                setConfirmation(null)
              }}>Cancel</button>
              <button className="primary" autoFocus onClick={() => {
                confirmation.resolve(true)
                setConfirmation(null)
              }}><Play size={15} /> Run command</button>
            </div>
          </section>
        </div>
      )}
    </main>
  )
}

function CommandPanel({
  title,
  commands,
  runs,
  onRun,
  onCancel,
}: {
  title: string
  commands: CommandSpec[]
  runs: Record<string, RunResult>
  onRun: (command: CommandSpec) => void | Promise<void>
  onCancel: (runId: string, commandId: string) => void | Promise<void>
}) {
  return (
    <section className="command-panel">
      <h3><TerminalSquare size={17} /> {title}</h3>
      {commands.length === 0 && <p className="muted">No checks were generated for this section.</p>}
      {commands.map((command) => {
        const run = runs[command.id]
        const busy = run?.status === 'queued' || run?.status === 'running'
        return (
          <div className="command-card" key={command.id}>
            <div className="command-heading">
              <div><strong>{command.title}</strong><span>{command.purpose}</span></div>
              <button className="run-button" onClick={() => busy ? onCancel(run.id, command.id) : onRun(command)}>
                {busy ? <XCircle size={16} /> : run?.passed ? <Check size={16} /> : <Play size={15} />}
                {busy ? 'Cancel' : run?.passed ? 'Run again' : 'Run'}
              </button>
            </div>
            <code>$ {[command.executable, ...command.args].join(' ')}</code>
            {run && !busy && (
              <div className={`run-result ${run.passed ? 'passed' : 'failed'}`}>
                <strong>{run.passed ? 'Passed' : `${run.status.replace('_', ' ')}${run.exit_code !== null ? ` · exit ${run.exit_code}` : ''}`}</strong>
                {(run.stdout || run.stderr) && <pre>{run.stdout}{run.stderr}</pre>}
                {!run.passed && <p>{command.failure_guidance}</p>}
              </div>
            )}
          </div>
        )
      })}
    </section>
  )
}

export default App
