import { app, BrowserWindow, dialog, ipcMain, safeStorage } from 'electron'
import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const root = join(__dirname, '..')
let window: BrowserWindow | null = null
let core: ChildProcessWithoutNullStreams | null = null
let coreUrl = ''
let coreExitDescription = ''

function startCore(): Promise<void> {
  const dataDir = join(app.getPath('userData'), 'data')
  const packagedBinary = join(process.resourcesPath, 'core', process.platform === 'win32' ? 'journey-core.exe' : 'journey-core')
  const isPackagedCore = app.isPackaged && existsSync(packagedBinary)
  const command = isPackagedCore ? packagedBinary : 'uv'
  const args = isPackagedCore
    ? ['--port', '0', '--data-dir', dataDir]
    : ['run', '--project', join(root, 'services/core'), 'python', '-m', 'journey_core', '--port', '0', '--data-dir', dataDir]

  return new Promise((resolve, reject) => {
    core = spawn(command, args, { env: { ...process.env, PYTHONUNBUFFERED: '1' } })
    const timeout = setTimeout(() => reject(new Error('Journey core did not start in time')), 20_000)
    let buffer = ''

    core.stdout.on('data', (chunk) => {
      buffer += chunk.toString()
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        if (line.startsWith('JOURNEY_READY=')) {
          coreUrl = `http://127.0.0.1:${line.slice('JOURNEY_READY='.length)}`
          coreExitDescription = ''
          clearTimeout(timeout)
          resolve()
        }
      }
    })
    core.stderr.on('data', (chunk) => console.error(`[journey-core] ${chunk}`))
    core.on('error', (error) => {
      clearTimeout(timeout)
      reject(error)
    })
    core.on('exit', (code, signal) => {
      coreUrl = ''
      coreExitDescription = `Journey core exited${code !== null ? ` with code ${code}` : ''}${signal ? ` from ${signal}` : ''}`
    })
  })
}

async function request(path: string, init?: RequestInit) {
  if (!coreUrl) throw new Error(coreExitDescription || 'Journey core is not running')
  let response: Response
  try {
    response = await fetch(`${coreUrl}${path}`, {
      ...init,
      headers: { 'content-type': 'application/json', ...(init?.headers ?? {}) },
    })
  } catch (error) {
    const reason = error instanceof Error && error.cause ? `: ${String(error.cause)}` : ''
    throw new Error(`Lost connection to Journey core while calling ${path}${reason}`, { cause: error })
  }
  const body = await response.json()
  if (!response.ok) throw new Error(body.detail ?? body.message ?? `Request failed (${response.status})`)
  return body
}

function secretPath() {
  return join(app.getPath('userData'), 'anthropic-key')
}

function saveApiKey(key: string) {
  const value = safeStorage.isEncryptionAvailable()
    ? Buffer.concat([Buffer.from('encrypted:'), safeStorage.encryptString(key)])
    : Buffer.from(`plaintext:${key}`)
  writeFileSync(secretPath(), value, { mode: 0o600 })
}

function loadApiKey(): string | null {
  if (process.env.ANTHROPIC_API_KEY?.trim()) return process.env.ANTHROPIC_API_KEY.trim()
  if (!existsSync(secretPath())) return null
  const value = readFileSync(secretPath())
  if (value.subarray(0, 10).toString() === 'encrypted:' && safeStorage.isEncryptionAvailable()) {
    return safeStorage.decryptString(value.subarray(10))
  }
  if (value.subarray(0, 10).toString() === 'plaintext:') return value.subarray(10).toString()
  return null
}

function registerIpc() {
  ipcMain.handle('journey:initialize', () => request('/api/initialize'))
  ipcMain.handle('journey:set-api-key', (_event, key: string) => saveApiKey(key.trim()))
  ipcMain.handle('journey:has-api-key', () => Boolean(loadApiKey()))
  ipcMain.handle('journey:create-demo-course', () =>
    request('/api/courses/demo', { method: 'POST', body: '{}' }))
  ipcMain.handle('journey:generate-course', async (_event, body) => {
    const apiKey = loadApiKey()
    if (!apiKey) throw new Error('Add an Anthropic API key before generating a course')
    const started = await request('/api/courses/generate', {
      method: 'POST',
      body: JSON.stringify({ ...body, api_key: apiKey }),
    })
    while (true) {
      await new Promise((resolve) => setTimeout(resolve, 750))
      const job = await request(`/api/generation-jobs/${started.id}`)
      if (job.status === 'complete') return job.result
      if (job.status === 'failed') throw new Error(job.error || 'Course generation failed')
    }
  })
  ipcMain.handle('journey:list-courses', () => request('/api/courses'))
  ipcMain.handle('journey:get-course', (_event, id: string) => request(`/api/courses/${id}`))
  ipcMain.handle('journey:export-course', async (_event, id: string, title: string) => {
    const result = await request(`/api/courses/${id}/export`)
    const selection = await dialog.showSaveDialog(window!, {
      defaultPath: `${title.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}.journey`,
      filters: [{ name: 'Journey course', extensions: ['journey'] }],
    })
    if (selection.canceled || !selection.filePath) return false
    writeFileSync(selection.filePath, Buffer.from(result.archive_base64, 'base64'))
    return true
  })
  ipcMain.handle('journey:import-course', async () => {
    const selection = await dialog.showOpenDialog(window!, {
      properties: ['openFile'],
      filters: [{ name: 'Journey course', extensions: ['journey'] }],
    })
    if (selection.canceled || !selection.filePaths[0]) return null
    const archive = readFileSync(selection.filePaths[0]).toString('base64')
    return request('/api/courses/import', {
      method: 'POST',
      body: JSON.stringify({ archive_base64: archive }),
    })
  })
  ipcMain.handle('journey:save-file', (_event, body) =>
    request(`/api/courses/${body.courseId}/files`, { method: 'PUT', body: JSON.stringify(body) }))
  ipcMain.handle('journey:read-file', (_event, body) =>
    request(`/api/courses/${body.courseId}/files?path=${encodeURIComponent(body.path)}`))
  ipcMain.handle('journey:list-files', (_event, courseId: string) =>
    request(`/api/courses/${courseId}/files/list`))
  ipcMain.handle('journey:run-command', (_event, body) =>
    request(`/api/courses/${body.courseId}/runs`, {
      method: 'POST',
      body: JSON.stringify({ command_id: body.commandId }),
    }))
  ipcMain.handle('journey:get-run', (_event, runId: string) => request(`/api/runs/${runId}`))
  ipcMain.handle('journey:cancel-command', (_event, runId: string) =>
    request(`/api/runs/${runId}`, { method: 'DELETE' }))
  ipcMain.handle('journey:update-progress', (_event, body) =>
    request(`/api/courses/${body.courseId}/progress`, {
      method: 'PUT',
      body: JSON.stringify({ project_id: body.projectId, complete: body.complete }),
    }))
}

async function createWindow() {
  window = new BrowserWindow({
    width: 1440,
    height: 940,
    minWidth: 1040,
    minHeight: 700,
    backgroundColor: '#f4f1ea',
    titleBarStyle: process.platform === 'darwin' ? 'hiddenInset' : 'default',
    webPreferences: {
      preload: join(root, 'dist-electron/preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  })
  if (process.env.VITE_DEV_SERVER_URL) await window.loadURL(process.env.VITE_DEV_SERVER_URL)
  else await window.loadFile(join(root, 'dist/index.html'))
}

app.whenReady().then(async () => {
  await startCore()
  registerIpc()
  await createWindow()
}).catch((error) => {
  dialog.showErrorBox('Journey could not start', error instanceof Error ? error.message : String(error))
  app.quit()
})
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})
app.on('before-quit', () => core?.kill())
app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow()
})
