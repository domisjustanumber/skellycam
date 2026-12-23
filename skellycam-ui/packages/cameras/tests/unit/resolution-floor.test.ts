// Run: node --experimental-strip-types --test packages/cameras/tests/unit/resolution-floor.test.ts
import assert from 'node:assert/strict';
import test from 'node:test';
import { sizeAtFloor } from '../../store/resolution-floor.ts';

test('T-CAP-165: the size floor of the UI is 1280x720, also upright (windows-capture.md 22.2)', () => {
    for (const [width, height] of [[1280, 720], [1280, 960], [1920, 1080], [720, 1280]]) {
        assert.equal(sizeAtFloor(width, height), true, `${width}x${height}`);
    }
    for (const [width, height] of [[640, 360], [640, 480], [960, 720], [1279, 720], [1280, 719], [719, 1280]]) {
        assert.equal(sizeAtFloor(width, height), false, `${width}x${height}`);
    }
});
