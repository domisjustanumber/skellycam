// Run: node --experimental-strip-types --test packages/cameras/tests/unit/ui-texts.test.ts
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const en: Record<string, string> = JSON.parse(readFileSync(new URL('../../locales/en-english.json', import.meta.url), 'utf8'));

// The audio text is an app text: its part is in src/store/slices/tests/unit/app-texts.test.ts (shared-packages.md 5.3).
test('the English texts that the user ruled, to the character (ADR-F2KY, camera-requests.md 1.5a and 1.8)', () => {
    assert.equal(en.cameraIsSlow, 'Only {{measured}} of {{fps}} fps. Try adding light.');
    assert.equal(en.stopRecordingFirst, 'Stop the recording first');
});

test('the note about two identical cameras, to the character (Q101, ADR-4T9Q)', () => {
    assert.equal(en.identicalCameras, 'Two identical cameras are connected, so SkellyCam now tells them apart by USB port. Calibrate again, and keep each camera in its port.');
});

test('T-PRV-57 the texts of the tile controls; the search text is the text of the camera row, to the character', () => {
    assert.equal(en.settingExposure, 'Setting exposure…');
    assert.equal(en.retryCamera, 'Retry');
    assert.equal(en.closeCamera, 'Close');
    assert.equal(en.retryCameraLabel, 'Retry {{label}}');
    assert.equal(en.closeCameraLabel, 'Close {{label}}');
});

test('T-PRV-79 the texts of the start box are the texts of the camera row, to the character', () => {
    assert.equal(en.cameraOpening, 'Opening…');
    assert.equal(en.cameraWaiting, 'Waiting…');
});
