// electron/main/index.ts
import { app, BrowserWindow, systemPreferences } from 'electron';
import { setupIPC } from './ipc';
import { WindowManager } from './services/window-manager';
import { PythonServer } from './services/python-server';
import { UpdateHandler } from './services/update-handler';
import { LifecycleLogger } from './services/logger';
import { buildApplicationMenu } from './services/menu-builder';
import { ShmFrameReader } from './services/shm-frame-reader';
import { ShmControlReader } from './services/shm-control-reader';
// import os from 'node:os'; // Uncomment if needed for platform-specific checks

// Export environment configuration
export const APP_ENVIRONMENT = {
    IS_DEV: process.env.NODE_ENV === 'development',
    VITE_DEV_SERVER_URL: process.env.VITE_DEV_SERVER_URL,
};

// Shared memory reader instances
const shmFrameReader = new ShmFrameReader();
const shmControlReader = new ShmControlReader();

let mainWindow: BrowserWindow | null = null;

function _dispatchShmControlMessage(data: Buffer, messageType: number): void {
    if (!mainWindow || mainWindow.isDestroyed()) return;
    try {
        const text = data.toString('utf-8');
        mainWindow.webContents.postMessage('shm-control', {
            messageType,
            text,
        });
    } catch {
        // malformed message, skip
    }
}

// Platform config
// if (os.release().startsWith('6.1')) app.disableHardwareAcceleration();
if (process.platform === 'win32') app.setAppUserModelId(app.getName());

// Prevent multiple instances
const gotTheLock = app.requestSingleInstanceLock();

if (!gotTheLock) {
    app.quit();
} else {
    app.on('second-instance', () => {
        // Someone tried to run a second instance, focus our window instead
        const windows = BrowserWindow.getAllWindows();
        if (windows.length > 0) {
            const window = windows[0];
            if (window.isMinimized()) window.restore();
            window.focus();
        }
    });

    // App lifecycle
    app.whenReady().then(async () => {
        LifecycleLogger.logProcessInfo();
        console.log('App is ready');

        // Request camera and microphone permissions on macOS up front.
        // AVFoundation triggers the camera dialog itself, but CoreAudio silently
        // returns zeros for mic without an explicit request — so we ask for both here.
        if (process.platform === 'darwin') {
            await systemPreferences.askForMediaAccess('camera');
            await systemPreferences.askForMediaAccess('microphone');
        }

        // Setup IPC
        setupIPC();

        // Build the native application menu with shortcuts
        buildApplicationMenu();

        // Create window
        mainWindow = WindowManager.createMainWindow();

        // Initialize auto-updater (only in production)
        if (!APP_ENVIRONMENT.IS_DEV) {
            UpdateHandler.initialize(mainWindow);
        }

        // Try to connect to the Python-side SHM control buffer
        // (this also creates the presence signal for Python to detect)
        const ctrlReady = shmControlReader.open();
        if (ctrlReady) {
            shmControlReader.onMessage = (msg) => {
                _dispatchShmControlMessage(msg.data, msg.messageType);
            };
            shmControlReader.startPolling(50);
            console.log('✔ SHM control reader connected and polling');
        } else {
            console.log('ℹ SHM control reader not available');
        }

        // Try to connect to the Python-side SHM frame ring buffer
        const shmReady = shmFrameReader.open();
        if (shmReady) {
            shmFrameReader.onRestart = () => {
                console.warn('⚡ Python server restart detected — reconnecting SHM reader...');
                shmFrameReader.close();
                setTimeout(() => {
                    if (shmFrameReader.open()) {
                        shmFrameReader.startPolling([mainWindow!]);
                        console.log('✔ SHM frame reader reconnected');
                    } else {
                        console.warn('ℹ SHM reconnection failed — WebSocket fallback active');
                    }
                }, 1000);
            };
            shmFrameReader.startPolling([mainWindow!]);
            console.log('✔ SHM frame reader connected and polling');
        } else {
            console.log('ℹ SHM frame reader not available — WebSocket fallback active');
        }

    });

    app.on('window-all-closed', async () => {
        console.log('All windows closed, shutting down...');
        await PythonServer.shutdown();
        app.quit();
    });

    app.on('activate', () => {
        if (BrowserWindow.getAllWindows().length === 0) {
            mainWindow = WindowManager.createMainWindow();
        }
    });

    app.on('before-quit', async (event) => {
        event.preventDefault();
        console.log('App is quitting, cleaning up...');
        shmFrameReader.close();
        shmControlReader.close();
        UpdateHandler.shutdown();
        await PythonServer.shutdown();
        app.exit(0);
    });
}
