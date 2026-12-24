// Run: node --experimental-strip-types --test packages/cameras/tests/unit/corrupt-images.test.ts
// T-REQ-271 and T-REQ-278 (specs/camera-requests.md 1.8d): the cameras that the question names, and the texts of the package.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const en: Record<string, string> = JSON.parse(readFileSync(new URL('../../locales/en-english.json', import.meta.url), 'utf8'));
const cameras = [{ id: 'c3c6', index: 1, name: 'USB Camera' }, { id: 'a1b2', index: 2, name: 'Logitech C922' }];
const warned = (...kinds: string[]) => ({ status: { warnings: kinds.map(kind => ({ kind })) } });

test('T-REQ-271: the label of each camera with the warning, in the order of the list; an id with no row stays', async () => {
    const { corruptCameraLabels } = await import('../../store/corrupt-images.ts');
    const groups: Parameters<typeof corruptCameraLabels>[0] = [
        { cameras: { ffff: warned('corrupt_images'), a1b2: warned('add_light', 'corrupt_images') } },
        { cameras: { c3c6: warned('corrupt_images'), d4d4: warned('add_light'), e5e5: {} } },
    ];
    assert.deepEqual(corruptCameraLabels(groups, cameras), ['Camera 1 · USB Camera', 'Camera 2 · Logitech C922', 'ffff']);
    assert.deepEqual(corruptCameraLabels([{ cameras: { a1b2: warned('add_light') } }, {}], cameras), []);
    assert.deepEqual(corruptCameraLabels([], cameras), []);
});

test('T-REQ-271: the texts, to the character; the row shows its text whole', async () => {
    const { rowMessage } = await import('../../store/camera-labels.ts');
    assert.equal(en.corruptImages, 'USB connection is corrupting the images. Try another cable, port or hub.');
    assert.equal(rowMessage(en.corruptImages), en.corruptImages);
    assert.equal(en.corruptQuestionTitle, 'Record with corrupt images?');
    assert.equal(en.corruptQuestion, 'The USB connection corrupted images from {{cameras}} in the last 10 seconds. SkellyCam does not save '
        + 'corrupt images. The recording has a black frame in place of each one.');
    assert.equal(en.recordAnyway, 'Record anyway');
    assert.equal(en.cancel, 'Cancel');
});

test('T-REQ-278: the cameras behind a hub are the ones whose warning has the field, whatever its text says', async () => {
    const { corruptCameraLabels } = await import('../../store/corrupt-images.ts');
    const behind = { status: { warnings: [{ kind: 'corrupt_images', behind_hub: true }] } };
    const other = { status: { warnings: [{ kind: 'corrupt_images', text: "it's connected through a USB hub" }, { kind: 'add_light', behind_hub: true }] } };
    const groups: Parameters<typeof corruptCameraLabels>[0] = [{ cameras: { a1b2: behind, c3c6: other } }, { cameras: { ffff: behind } }];
    assert.deepEqual(corruptCameraLabels(groups, cameras), ['Camera 1 · USB Camera', 'Camera 2 · Logitech C922', 'ffff']);
    assert.deepEqual(corruptCameraLabels(groups, cameras, true), ['Camera 2 · Logitech C922', 'ffff']);
    assert.deepEqual(corruptCameraLabels([{ cameras: { c3c6: other } }], cameras, true), []);
});

test('T-REQ-278: the texts of a camera behind a hub, to the character', () => {
    assert.equal(en.corruptImagesHub, "This camera's images are getting corrupted, and it's connected through a USB hub. Plug it straight into the computer.");
    assert.equal(en.corruptQuestionHub_one, '{{cameras}} is connected through a USB hub. Plug it straight into the computer.');
    assert.equal(en.corruptQuestionHub_other, '{{cameras}} are connected through a USB hub. Plug them straight into the computer.');
});
