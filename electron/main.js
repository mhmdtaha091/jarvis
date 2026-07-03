/**
 * Jarvis Desktop — Electron main process
 *
 * Manages: window lifecycle, system tray, backend process, auto-start, permissions.
 * Loads the React SPA from the Python FastAPI backend (http://127.0.0.1:7777).
 */

const { app, BrowserWindow, Tray, Menu, session, dialog, Notification } = require('electron')
const { spawn } = require('child_process')
const path = require('path')
const http = require('http')

// ---------------------------------------------------------------------------
// Paths
// ---------------------------------------------------------------------------
const PROJECT_DIR = path.resolve(__dirname, '..')
const VENV_PYTHON = path.join(PROJECT_DIR, 'venv', 'Scripts', 'python.exe')
const ASSETS_DIR = path.join(PROJECT_DIR, 'assets')
const LOG_DIR = path.join(process.env.HOME || process.env.USERPROFILE, '.jarvis', 'logs')

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------
let mainWindow = null
let tray = null
let backendProcess = null
let isQuitting = false

// ---------------------------------------------------------------------------
// Backend lifecycle
// ---------------------------------------------------------------------------
function startBackend() {
  return new Promise((resolve, reject) => {
    const args = ['-m', 'uvicorn', 'jarvis.ui:create_app', '--host', '127.0.0.1', '--port', '7777', '--factory']
    console.log('[Jarvis] Starting backend:', VENV_PYTHON, args.join(' '))

    backendProcess = spawn(VENV_PYTHON, args, {
      cwd: PROJECT_DIR,
      env: { ...process.env, PYTHONUNBUFFERED: '1', PYTHONIOENCODING: 'utf-8' },
      stdio: ['ignore', 'pipe', 'pipe'],
    })

    let started = false
    const startTimeout = setTimeout(() => {
      if (!started) {
        console.log('[Jarvis] Backend taking longer than expected, still waiting...')
      }
    }, 10000)

    backendProcess.stdout.on('data', (data) => {
      const text = data.toString()
      console.log('[backend]', text.trim())
      // Uvicorn signals readiness with this line
      if (!started && text.includes('Uvicorn running on') || text.includes('Application startup complete')) {
        started = true
        clearTimeout(startTimeout)
        // Give it a moment, then resolve
        setTimeout(resolve, 1000)
      }
    })

    backendProcess.stderr.on('data', (data) => {
      console.log('[backend:err]', data.toString().trim())
    })

    backendProcess.on('error', (err) => {
      clearTimeout(startTimeout)
      reject(new Error(`Failed to start backend: ${err.message}`))
    })

    backendProcess.on('exit', (code) => {
      console.log(`[Jarvis] Backend exited with code ${code}`)
      backendProcess = null
      if (!started) {
        clearTimeout(startTimeout)
        reject(new Error(`Backend exited with code ${code} before becoming ready`))
      }
    })

    // Fallback: resolve after 15 seconds even without log signal
    setTimeout(() => {
      if (!started) {
        started = true
        clearTimeout(startTimeout)
        console.log('[Jarvis] Backend start timeout — resolving anyway')
        resolve()
      }
    }, 15000)
  })
}

function stopBackend() {
  return new Promise((resolve) => {
    if (!backendProcess) return resolve()

    console.log('[Jarvis] Stopping backend...')
    backendProcess.on('exit', () => resolve())

    // SIGTERM on Windows is process.kill, but we use taskkill for reliability
    if (process.platform === 'win32') {
      spawn('taskkill', ['/pid', String(backendProcess.pid), '/f', '/t'], { stdio: 'ignore' })
    } else {
      backendProcess.kill('SIGTERM')
      // Force kill after 3 seconds
      setTimeout(() => {
        if (backendProcess) backendProcess.kill('SIGKILL')
      }, 3000)
    }
    resolve() // don't block quit
  })
}

function healthCheck() {
  return new Promise((resolve) => {
    const req = http.get('http://127.0.0.1:7777/api/health', { timeout: 3000 }, (res) => {
      resolve(res.statusCode === 200)
    })
    req.on('error', () => resolve(false))
    req.on('timeout', () => { req.destroy(); resolve(false) })
  })
}

// ---------------------------------------------------------------------------
// Window
// ---------------------------------------------------------------------------
function createWindow() {
  mainWindow = new BrowserWindow({
    width: 500,
    height: 700,
    minWidth: 400,
    minHeight: 550,
    title: 'Jarvis',
    icon: path.join(ASSETS_DIR, 'jarvis.jpeg'),
    frame: false,
    transparent: true,
    resizable: true,
    alwaysOnTop: false,
    skipTaskbar: false,
    backgroundColor: '#00000000',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
    show: false,
  })

  // Remove default menu bar for clean look
  mainWindow.setMenuBarVisibility(false)

  // Load voice-first interface (Iron Man Jarvis style)
  // Use voice.html for voice-first, or '/' for the full chat UI
  mainWindow.loadURL('http://127.0.0.1:7777/voice.html')

  mainWindow.once('ready-to-show', () => {
    mainWindow.show()
  })

  // Minimize to tray instead of closing
  mainWindow.on('close', (event) => {
    if (!isQuitting) {
      event.preventDefault()
      mainWindow.hide()
    }
  })

  mainWindow.on('closed', () => {
    mainWindow = null
  })
}

// ---------------------------------------------------------------------------
// System Tray
// ---------------------------------------------------------------------------
function createTray() {
  const iconPath = path.join(ASSETS_DIR, 'jarvis.jpeg')
  // Electron supports PNG/JPG for tray on Windows (it auto-scales)
  tray = new Tray(iconPath)
  tray.setToolTip('Jarvis AI Assistant')

  const contextMenu = Menu.buildFromTemplate([
    {
      label: 'Show Jarvis',
      click: () => {
        if (mainWindow) {
          mainWindow.show()
          mainWindow.focus()
        }
      },
    },
    { type: 'separator' },
    {
      label: 'Quit',
      click: () => {
        isQuitting = true
        app.quit()
      },
    },
  ])

  tray.setContextMenu(contextMenu)

  // Double-click tray icon to show window
  tray.on('double-click', () => {
    if (mainWindow) {
      mainWindow.show()
      mainWindow.focus()
    }
  })
}

// ---------------------------------------------------------------------------
// Permissions (media, mic, camera)
// ---------------------------------------------------------------------------
function setupPermissions() {
  session.defaultSession.setPermissionRequestHandler((webContents, permission, callback) => {
    const allowed = ['media', 'microphone', 'camera']
    callback(allowed.includes(permission))
  })
}

// ---------------------------------------------------------------------------
// App lifecycle
// ---------------------------------------------------------------------------
app.whenReady().then(async () => {
  setupPermissions()

  // Check Python venv exists
  const fs = require('fs')
  if (!fs.existsSync(VENV_PYTHON)) {
    dialog.showErrorBox(
      'Python Environment Not Found',
      `Jarvis requires the Python virtual environment at:\n${VENV_PYTHON}\n\nPlease run install.bat first to set up the environment.`
    )
    app.quit()
    return
  }

  // Auto-start with Windows
  app.setLoginItemSettings({ openAtLogin: true })

  // Start backend
  try {
    await startBackend()
    console.log('[Jarvis] Backend ready')
  } catch (err) {
    dialog.showErrorBox('Backend Error', `Failed to start Jarvis backend:\n${err.message}`)
    app.quit()
    return
  }

  createWindow()
  createTray()

  app.on('activate', () => {
    if (mainWindow) {
      mainWindow.show()
    } else {
      createWindow()
    }
  })
})

app.on('before-quit', async () => {
  isQuitting = true
  await stopBackend()
})

app.on('window-all-closed', () => {
  // On Windows/Linux, the app stays alive in the tray
  // Only quit if explicitly quitting
  if (isQuitting) {
    app.quit()
  }
})
