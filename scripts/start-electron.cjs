const { spawn } = require('node:child_process')
const electron = require('electron')

const env = { ...process.env }
delete env.ELECTRON_RUN_AS_NODE

const runningAsRoot = typeof process.getuid === 'function' && process.getuid() === 0
const child = spawn(electron, ['.', ...(runningAsRoot ? ['--no-sandbox'] : [])], {
  env,
  stdio: 'inherit',
})

child.on('exit', (code, signal) => {
  process.exit(code ?? (signal ? 1 : 0))
})

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => child.kill(signal))
}
