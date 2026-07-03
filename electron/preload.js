/**
 * Electron preload script — exposes a safe bridge API to the React renderer.
 * All values are accessed via window.jarvisAPI in the frontend.
 */
const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('jarvisAPI', {
  /** Base URL for REST API calls (http://127.0.0.1:7777) */
  getApiBaseUrl: () => 'http://127.0.0.1:7777',

  /** WebSocket URL for real-time chat */
  getWsUrl: () => 'ws://127.0.0.1:7777/ws',

  /** Platform string: 'win32', 'darwin', 'linux' */
  platform: process.platform,

  /** App version from package.json */
  getAppVersion: () => '1.0.0',

  /** Show a native OS notification */
  showNotification: (title, body) => {
    new Notification(title, { body, silent: false })
  },

  /** Listen for notification clicks from the main process */
  onNotificationClick: (callback) => {
    ipcRenderer.on('notification-clicked', (_event, data) => callback(data))
  },

  /** Check if running inside Electron (so frontend can adapt behavior) */
  isElectron: true,
})
