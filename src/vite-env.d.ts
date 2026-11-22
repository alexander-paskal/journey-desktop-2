/// <reference types="vite/client" />

import type {
  CoursePayload,
  CourseSummary,
  GenerateRequest,
  InitializePayload,
  RunResult,
} from './types'

declare global {
  interface Window {
    journey: {
      initialize(): Promise<InitializePayload>
      setApiKey(key: string): Promise<void>
      hasApiKey(): Promise<boolean>
      generateCourse(request: GenerateRequest): Promise<CoursePayload>
      createDemoCourse(): Promise<CoursePayload>
      listCourses(): Promise<CourseSummary[]>
      getCourse(courseId: string): Promise<CoursePayload>
      exportCourse(courseId: string, title: string): Promise<boolean>
      importCourse(): Promise<CoursePayload | null>
      saveFile(courseId: string, path: string, content: string): Promise<{ saved: boolean }>
      readFile(courseId: string, path: string): Promise<{ path: string; content: string }>
      listFiles(courseId: string): Promise<{ files: string[] }>
      runCommand(courseId: string, commandId: string): Promise<RunResult>
      getRun(runId: string): Promise<RunResult>
      cancelCommand(runId: string): Promise<RunResult>
      updateProgress(courseId: string, projectId: string, complete: boolean): Promise<{ completed_projects: string[] }>
    }
  }
}

export {}
