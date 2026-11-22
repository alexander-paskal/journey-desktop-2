export type MachineProfile = {
  os: string
  os_version: string
  architecture: string
  cpu: string
  logical_cores: number
  memory_gb: number | null
  gpu: string[]
  shells: string[]
  installed_tools: Record<string, string>
  notes: string
}

export type CommandSpec = {
  id: string
  title: string
  purpose: string
  executable: string
  args: string[]
  working_directory: string
  environment: Record<string, string>
  timeout_seconds: number
  platforms: Array<'linux' | 'darwin' | 'win32'>
  expected_exit_codes: number[]
  failure_guidance: string
  kind: 'environment' | 'test'
}

export type ExpectedFile = {
  path: string
  purpose: string
  language: string
}

export type Project = {
  id: string
  title: string
  summary: string
  theory_markdown: string
  requirements_markdown: string
  expected_files: ExpectedFile[]
  test_files: Array<{ path: string; content: string }>
  commands: CommandSpec[]
  estimated_minutes: number
  environment_depth: 'introductory' | 'intermediate' | 'advanced'
}

export type Course = {
  schema_version: '1.0'
  id: string
  title: string
  topic: string
  description: string
  learner_assumptions: string[]
  machine_profile: MachineProfile
  generated_at: string
  generator: string
  projects: Project[]
}

export type CourseSummary = {
  id: string
  title: string
  topic: string
  description: string
  generated_at: string
  project_count: number
  completed_count: number
}

export type CoursePayload = {
  course: Course
  completed_projects: string[]
}

export type RunResult = {
  id: string
  course_id: string
  command_id: string
  command: string[]
  working_directory: string
  status: 'queued' | 'running' | 'passed' | 'failed' | 'timed_out' | 'cancelled'
  stdout: string
  stderr: string
  exit_code: number | null
  passed: boolean | null
  failure_guidance: string
}

export type InitializePayload = {
  machine_profile: MachineProfile
  courses: CourseSummary[]
}

export type GenerateRequest = {
  topic: string
  prior_knowledge: string
  goals: string
  project_count: number
  granularity: 'compact' | 'balanced' | 'detailed'
  project_size: 'small' | 'medium' | 'large'
  time_budget_hours: number
  machine_notes: string
  model: string
}
