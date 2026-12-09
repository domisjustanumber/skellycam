// Unit test of a take with the old in-file name (specs/player.md section 10; recorder spec 6.10; ADR-XCX0, Q1395):
// T-PLAY-99. The reader accepts `skellyspecs` and the old name `skellyfileformat`; a take that differs only by the
// name opens and plays as a take of the new name, the row CRCs still protect it, and no file changes.
import assert from 'node:assert/strict';
import {readdirSync, readFileSync, statSync, writeFileSync} from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import {defaultTake, MEDIA, writeTake} from '../fixtures/take.ts';
import type {TakePlan} from '../fixtures/take.ts';
import {nodeTakeFiles} from '../fixtures/node-take-files.ts';
import {FakeLoop, FakeTile, product, settle, tempRoot, testDecoder} from './helpers.ts';
import type {BuiltTake} from '../fixtures/take.ts';

type Manifest = typeof import('../../reader/manifest.ts');
type Sidecar = typeof import('../../reader/sidecar.ts');
type Take = typeof import('../../reader/take.ts');
type Player = typeof import('../../index.ts');

/** The take `normal` with a capture info that gives each camera a label (8.4). */
function plan(): TakePlan {
    const p = defaultTake('normal');
    const camera_configs = Object.fromEntries(p.cameras.map((c, i) => [c.key, {
        camera_label: c.label, device: {os_index: i, os_name: 'USB Camera'}}]));
    const info = JSON.stringify({skellyspecs: 'capture_info', format_version: '2.0', format_prerelease: 1,
        writer: 'fixture 1.0.0', take_uuid: p.takeUuid, camera_configs, audio: null}, null, 2) + '\n';
    p.extraFiles = [{path: `${p.rec}_info.json`, content: info}];
    return p;
}

/** The same take with `skellyfileformat` in place of `skellyspecs` in each file that names the format. This is not
 * the old writer: the manifest keeps each `sha256` of the new-name files, which the reader does not check. */
function toOldName(dir: string): void {
    const files = [...readdirSync(dir).filter(n => n.endsWith('.json')), ...readdirSync(path.join(dir, MEDIA))
        .filter(n => n.endsWith('.csv')).map(n => `${MEDIA}/${n}`)];
    for (const rel of files) {
        const text = readFileSync(path.join(dir, rel), 'utf8');
        const old = text.replace('"skellyspecs"', '"skellyfileformat"').replace(/^# skellyspecs=/, '# skellyfileformat=');
        assert.notEqual(old, text, `${rel} names the format`);
        writeFileSync(path.join(dir, rel), old);
    }
}

/** Each file under dir and its bytes. */
function bytesOf(dir: string, rel = ''): Map<string, string> {
    const out = new Map<string, string>();
    for (const name of readdirSync(path.join(dir, rel))) {
        const r = rel ? `${rel}/${name}` : name;
        if (statSync(path.join(dir, r)).isDirectory()) for (const [k, v] of bytesOf(dir, r)) out.set(k, v);
        else out.set(r, readFileSync(path.join(dir, r)).toString('base64'));
    }
    return out;
}

/** Open the take with the player, seek to frame k, and give the state and the frame row that each tile shows. */
async function play(t: import('node:test').TestContext, built: BuiltTake, k: number) {
    const {openTake} = await product<Player>('index.ts');
    const files = await nodeTakeFiles(built.dir);
    const p = await openTake(files, {frameLoop: new FakeLoop().frameLoop, decode: testDecoder(built).decode});
    t.after(() => p.close());
    const tiles = p.state.cameras.map(() => new FakeTile());
    tiles.forEach((tile, i) => p.attachTile(i, tile as never));
    await settle();
    p.seekFrame(k);
    await settle();
    return {state: JSON.parse(JSON.stringify(p.state)), rows: tiles.map(tile => [built.identify(tile.image)?.row, tile.mark])};
}

/** Change one byte of the first data row of a sidecar: its CRC no longer matches. */
function corruptRow(bytes: Uint8Array): Uint8Array {
    const out = bytes.slice();
    const text = new TextDecoder().decode(out);
    const at = text.indexOf('\n', text.indexOf('\nframe,') + 1) + 1;
    out[at] = out[at] === 0x30 ? 0x31 : 0x30;
    return out;
}

test('T-PLAY-99 a take with the old name skellyfileformat opens and plays as a take of the new name', async t => {
    const {readManifest, readLabels} = await product<Manifest>('reader/manifest.ts');
    const {readSidecar} = await product<Sidecar>('reader/sidecar.ts');
    const {isTakeFolder, readTake} = await product<Take>('reader/take.ts');

    const fresh = writeTake(tempRoot(t), plan());
    const old = writeTake(tempRoot(t), plan());
    toOldName(old.dir);
    const files = await nodeTakeFiles(fresh.dir);
    const oldFiles = await nodeTakeFiles(old.dir);
    t.after(() => files.close());
    t.after(() => oldFiles.close());
    const before = bytesOf(old.dir);

    assert.equal(await isTakeFolder(files), true, 'a take of the new name is a take folder');
    assert.equal(await isTakeFolder(oldFiles), true, 'the old name marks a device pair');
    const manifest = await readManifest(files);
    assert.ok(manifest, 'the manifest of the new name is used');
    assert.deepEqual(await readManifest(oldFiles), manifest, 'the old manifest reads as the new one');
    assert.equal((await readLabels(files, manifest)).size, fresh.cameras.length, 'each camera gets its label');
    assert.deepEqual(await readLabels(oldFiles, manifest), await readLabels(files, manifest), 'the old capture info gives the labels');
    const take = await readTake(files);
    assert.equal(take.cameras.length, fresh.cameras.length);
    assert.equal(take.take.manifest, 'present');
    assert.deepEqual(await readTake(oldFiles), take, 'the old take reads as the new take');
    const csv = (b: BuiltTake) => readFileSync(path.join(b.dir, b.cameras[0].csv));
    assert.equal(readSidecar(csv(fresh)).state, 'finished');
    assert.deepEqual(readSidecar(csv(old)), readSidecar(csv(fresh)), 'the old sidecar reads as the new one');

    // the row CRCs protect the old take as they protect the new take
    const damagedNew = readSidecar(corruptRow(csv(fresh)));
    assert.deepEqual([damagedNew.state, damagedNew.reason, damagedNew.damagedAt], ['damaged', 'crc_mismatch', 0]);
    const damagedOld = readSidecar(corruptRow(csv(old)));
    assert.deepEqual([damagedOld.state, damagedOld.reason, damagedOld.damagedAt], ['damaged', 'crc_mismatch', 0]);
    // the other checks of the header stay: no name, or the old name with another major version
    const text = new TextDecoder().decode(csv(old));
    const noName = readSidecar(new TextEncoder().encode(text.replace(/^# skellyfileformat=video_timing\n/, '')));
    assert.deepEqual([noName.state, noName.reason], ['invalid', 'missing_metadata']);
    const v3 = readSidecar(new TextEncoder().encode(text.replace('# format_version=2.0\n', '# format_version=3.0\n')));
    assert.equal(v3.state, 'unsupported_version');

    assert.deepEqual(await play(t, old, 10), await play(t, fresh, 10), 'the old take plays as the new take');
    assert.deepEqual(bytesOf(old.dir), before, 'the open and the play change no file of the old take');
});
