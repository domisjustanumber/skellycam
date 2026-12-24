// The one block of the app that keeps the screen on during a recording (specs/recorder.md 9.5)
import { powerSaveBlocker } from 'electron';
import { createKeepScreenOn } from '@skellycam/cameras/main';

export const keepScreenOn = createKeepScreenOn(powerSaveBlocker);
