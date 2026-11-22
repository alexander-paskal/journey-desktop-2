import { contextBridge, ipcRenderer } from 'electron'

const api = {
  initialize: () => ipcRenderer.invoke('journey:initialize'),
  setApiKey: (key: string) => ipcRenderer.invoke('journey:set-api-key', key),
  hasApiKey: () => ipcRenderer.invoke('journey:has-api-key'),
  generateCourse: (request: unknown) => ipcRenderer.invoke('journey:generate-course', request),
  createDemoCourse: () => ipcRenderer.invoke('journey:create-demo-course'),
  listCourses: () => ipcRenderer.invoke('journey:list-courses'),
  getCourse: (courseId: string) => ipcRenderer.invoke('journey:get-course', courseId),
  exportCourse: (courseId: string, title: string) => ipcRenderer.invoke('journey:export-course', courseId, title),
  importCourse: () => ipcRenderer.invoke('journey:import-course'),
  saveFile: (courseId: string, path: string, content: string) =>
    ipcRenderer.invoke('journey:save-file', { courseId, path, content }),
  readFile: (courseId: string, path: string) =>
    ipcRenderer.invoke('journey:read-file', { courseId, path }),
  listFiles: (courseId: string) => ipcRenderer.invoke('journey:list-files', courseId),
  runCommand: (courseId: string, commandId: string) =>
    ipcRenderer.invoke('journey:run-command', { courseId, commandId }),
  getRun: (runId: string) => ipcRenderer.invoke('journey:get-run', runId),
  cancelCommand: (runId: string) => ipcRenderer.invoke('journey:cancel-command', runId),
  updateProgress: (courseId: string, projectId: string, complete: boolean) =>
    ipcRenderer.invoke('journey:update-progress', { courseId, projectId, complete }),
}

contextBridge.exposeInMainWorld('journey', api)

export type JourneyApi = typeof api
