// The frame rates of each camera in the browser. Type imports only: the node unit tests load this file.
import type {TileRate} from '../host-types.ts';

const MAX_DURATION_HISTORY = 1000;

/** Matches the shape sent by the Python backend's CurrentFramerate.model_dump() */
export type DetailedFramerate = {
    mean_frame_duration_ms: number;
    mean_frames_per_second: number;
    frame_duration_max: number;
    frame_duration_min: number;
    frame_duration_mean: number;
    frame_duration_stddev: number;
    frame_duration_median: number;
    frame_duration_coefficient_of_variation: number;
    calculation_window_size: number;
    framerate_source: string;
};

/** A single data point with the real timestamp of when it was recorded. */
export type TimestampedSample = {
    timestamp: number;
    value: number;
};

/**
 * Fixed-capacity ring buffer for timestamped numeric samples.
 * O(1) push. toArray() reuses its output array when possible to reduce GC pressure.
 */
class TimestampedRingBuffer {
    private readonly timestamps: Float64Array;
    private readonly values: Float64Array;
    private writeIndex: number = 0;
    private count: number = 0;

    /** Cached array from the last toArray() call — reused if count hasn't changed. */
    private _cachedArray: TimestampedSample[] | null = null;
    private _cachedVersion: number = 0;
    private _version: number = 0;

    constructor(capacity: number) {
        this.timestamps = new Float64Array(capacity);
        this.values = new Float64Array(capacity);
    }

    push(timestamp: number, value: number): void {
        this.timestamps[this.writeIndex] = timestamp;
        this.values[this.writeIndex] = value;
        this.writeIndex = (this.writeIndex + 1) % this.timestamps.length;
        if (this.count < this.timestamps.length) {
            this.count++;
        }
        this._version++;
    }

    /** Return contents in chronological order (oldest → newest). */
    toArray(): TimestampedSample[] {
        // Return cached array if no writes since last call
        if (this._cachedArray !== null && this._cachedVersion === this._version) {
            return this._cachedArray;
        }

        const result = new Array<TimestampedSample>(this.count);
        if (this.count < this.timestamps.length) {
            for (let i = 0; i < this.count; i++) {
                result[i] = {timestamp: this.timestamps[i], value: this.values[i]};
            }
        } else {
            for (let i = 0; i < this.count; i++) {
                const idx = (this.writeIndex + i) % this.timestamps.length;
                result[i] = {timestamp: this.timestamps[idx], value: this.values[idx]};
            }
        }

        this._cachedArray = result;
        this._cachedVersion = this._version;
        return result;
    }

    /** Copy current values into a Float64Array in chronological order (for stats computation). */
    valuesToFloat64Array(): Float64Array {
        const result = new Float64Array(this.count);
        this.copyValuesInto(result);
        return result;
    }

    /** Copy current values in chronological order into the provided array.
     *  The target must have at least `count` elements. */
    copyValuesInto(target: Float64Array): void {
        if (this.count < this.values.length) {
            for (let i = 0; i < this.count; i++) {
                target[i] = this.values[i];
            }
        } else {
            for (let i = 0; i < this.count; i++) {
                target[i] = this.values[(this.writeIndex + i) % this.values.length];
            }
        }
    }

    getCount(): number {
        return this.count;
    }

    clear(): void {
        this.writeIndex = 0;
        this.count = 0;
        this._cachedArray = null;
        this._version++;
    }
}

/** The statistics of a set of frame durations (ms), as `CurrentFramerate` of the server. */
function statsOf(values: Float64Array, source: string): DetailedFramerate | null {
    const count = values.length;
    if (count === 0) return null;
    let sum = 0;
    let min = Infinity;
    let max = -Infinity;
    for (let i = 0; i < count; i++) {
        const v = values[i];
        sum += v;
        if (v < min) min = v;
        if (v > max) max = v;
    }
    const mean = sum / count;
    let m2 = 0;
    for (let i = 0; i < count; i++) {
        const d = values[i] - mean;
        m2 += d * d;
    }
    const stddev = Math.sqrt(count > 1 ? m2 / count : 0);
    values.sort();
    const median = count % 2 === 0 ? (values[count / 2 - 1] + values[count / 2]) / 2 : values[Math.floor(count / 2)];
    return {
        mean_frame_duration_ms: mean,
        mean_frames_per_second: mean > 0 ? 1000 / mean : 0,
        frame_duration_mean: mean,
        frame_duration_median: median,
        frame_duration_min: min,
        frame_duration_max: max,
        frame_duration_stddev: stddev,
        frame_duration_coefficient_of_variation: mean > 0 ? stddev / mean : 0,
        calculation_window_size: count,
        framerate_source: source,
    };
}

/** One series of one camera: the windowed durations, and the current value. */
export interface SeriesValues {
    current: DetailedFramerate | null;
    aggregate: DetailedFramerate | null;
}

/** The values of one camera (specs/preview-4b.md 5.8). Captured and Displayed are two series; the four counts are
 * four numbers, never added [A7]. */
export interface CameraFramerate {
    captured: SeriesValues;
    displayed: SeriesValues;
    skipped: number;   // the camera frames that this window did not draw, in the window of the Displayed rate
    notShown: number;
    ringSkipped: number;
    oversize: number;
    replaced: number;
}

export interface FramerateUpdateLike {
    cameras: Record<string, {
        delivered_framerate: DetailedFramerate | null;
        dropped_count: number;
        rate_warning: boolean;
        not_shown_count: number;
        ring_skipped_count: number;
        oversize_count: number;
    }>;
}

export interface AppStateWithReplaced {
    state?: {camera_groups?: Record<string, {cameras?: Record<string, {status?: {replaced_count?: number} | null} | null>} | null>};
}

const DISPLAYED_GAP_MS = 1000;   // a longer time is a pause or a hidden page: not added (5.8)
const DISPLAY_WINDOW_MS = 3000;   // RATE_WINDOW_S of the server: the two rates of a camera are over the same time
const NO_DRAW_MS = 1000;   // no draw for this time: the rate is 0 [Q864]

/**
 * How fast a window draws one camera, and how many camera frames it did not draw, over the last 3 s. It includes each
 * delay before the draw, so in FreeMoCap also the real-time pipeline. It is a fact, not a warning. This is the one
 * measurement of a display rate: a host gives it each draw with `record`.
 */
export class DisplayRate {
    private draws: {atMs: number; frame: number | null}[] = [];
    private drewBefore = false;

    /** A draw at `atMs`. `frame`: the number of the camera frame, or null when the host does not know it. */
    record(atMs: number, frame: number | null): void {
        const last = this.draws[this.draws.length - 1];
        if (last && frame !== null && last.frame !== null && frame <= last.frame) {
            if (frame === last.frame) return;   // the same image again
            this.draws = [];   // the camera opened again: its numbers start from 0
        }
        if (last && atMs - last.atMs > NO_DRAW_MS) this.draws = [];   // after a pause: its frames are not skipped frames
        this.drewBefore = true;
        this.draws.push({atMs, frame});
        this.expire(atMs);   // keep the window short also when no viewer reads it
    }

    private expire(nowMs: number): void {
        while (this.draws.length > 0 && this.draws[0].atMs < nowMs - DISPLAY_WINDOW_MS) this.draws.shift();
    }

    /** Null before the first draw. `durationsMs`: the times between the draws. */
    read(nowMs: number): {fps: number; skipped: number; durationsMs: Float64Array} | null {
        if (!this.drewBefore) return null;
        this.expire(nowMs);
        const n = this.draws.length;
        if (n < 2 || nowMs - this.draws[n - 1].atMs > NO_DRAW_MS) return {fps: 0, skipped: 0, durationsMs: new Float64Array(0)};
        const durationsMs = new Float64Array(n - 1);
        let skipped = 0;
        for (let i = 1; i < n; i++) {
            const a = this.draws[i - 1];
            const b = this.draws[i];
            durationsMs[i - 1] = b.atMs - a.atMs;
            if (a.frame !== null && b.frame !== null) skipped += b.frame - a.frame - 1;
        }
        const elapsed = this.draws[n - 1].atMs - this.draws[0].atMs;
        return {fps: elapsed > 0 ? ((n - 1) * 1000) / elapsed : 0, skipped, durationsMs};
    }
}

class CameraRecord {
    capturedCurrent: DetailedFramerate | null = null;
    readonly capturedDurations = new TimestampedRingBuffer(MAX_DURATION_HISTORY);
    readonly displayedDurations = new TimestampedRingBuffer(MAX_DURATION_HISTORY);
    dropped = 0;
    slow = false;
    lastDrawnMs: number | null = null;
    readonly display = new DisplayRate();
    notShown = 0;
    ringSkipped = 0;
    oversize = 0;
    replaced = 0;
}

/**
 * Mutable store of the frame rates of each camera. It lives in a ref: no Redux, no re-render for an update.
 * The viewer reads it on its own schedule. Captured: each `delivered_framerate` of `framerate_update`. Displayed:
 * the times between the frames that this window drew (`recordDrawn`). The times are `performance.now()` values.
 */
export class FramerateStore {
    private readonly cameras = new Map<string, CameraRecord>();
    private readonly now: () => number;

    /** `now`: the clock of the Displayed window, the clock of `recordDrawn` (5.8) [Q864]. */
    constructor(now: () => number = () => performance.now()) {
        this.now = now;
    }

    private record(cameraId: string): CameraRecord {
        let r = this.cameras.get(cameraId);
        if (!r) {
            r = new CameraRecord();
            this.cameras.set(cameraId, r);
        }
        return r;
    }

    recordFramerateUpdate(message: FramerateUpdateLike): void {
        for (const [cameraId, c] of Object.entries(message.cameras)) {
            const r = this.record(cameraId);
            r.capturedCurrent = c.delivered_framerate;
            if (c.delivered_framerate && c.delivered_framerate.mean_frame_duration_ms > 0) {
                r.capturedDurations.push(performance.now(), c.delivered_framerate.mean_frame_duration_ms);
            }
            r.dropped = c.dropped_count;
            r.slow = c.rate_warning;
            r.notShown = c.not_shown_count;
            r.ringSkipped = c.ring_skipped_count;
            r.oversize = c.oversize_count;
        }
    }

    recordAppState(message: AppStateWithReplaced): void {
        for (const group of Object.values(message.state?.camera_groups ?? {})) {
            for (const [cameraId, camera] of Object.entries(group?.cameras ?? {})) {
                const n = camera?.status?.replaced_count;
                if (typeof n === 'number') this.record(cameraId).replaced = n;
            }
        }
    }

    /** The camera frame `frame` drawn at `atMs` (`onDrawn` of PreviewTiles). */
    recordDrawn(cameraId: string, atMs: number, frame: number | null = null): void {
        const r = this.record(cameraId);
        if (r.lastDrawnMs !== null && atMs - r.lastDrawnMs <= DISPLAYED_GAP_MS) {
            r.displayedDurations.push(atMs, atMs - r.lastDrawnMs);
        }
        r.lastDrawnMs = atMs;
        r.display.record(atMs, frame);
    }

    cameraIds(): string[] {
        return [...this.cameras.keys()];
    }

    getCamera(cameraId: string): CameraFramerate | null {
        const r = this.cameras.get(cameraId);
        if (!r) return null;
        const shown = r.display.read(this.now());
        // a camera that drew before and does not draw now shows 0 [Q864]
        const displayed = shown && (statsOf(shown.durationsMs, 'Displayed') ?? {...statsOf(Float64Array.of(0), 'Displayed')!, calculation_window_size: 0});
        return {
            captured: {current: r.capturedCurrent, aggregate: statsOf(r.capturedDurations.valuesToFloat64Array(), 'Captured')},
            displayed: {current: displayed, aggregate: statsOf(r.displayedDurations.valuesToFloat64Array(), 'Displayed')},
            skipped: shown?.skipped ?? 0,
            notShown: r.notShown,
            ringSkipped: r.ringSkipped,
            oversize: r.oversize,
            replaced: r.replaced,
        };
    }

    /** The rate of the camera and the frames that the app dropped, for the text on its tile. */
    tileRate(cameraId: string): TileRate | null {
        const r = this.cameras.get(cameraId);
        return r ? {fps: r.capturedCurrent?.mean_frames_per_second ?? null, slow: r.slow, dropped: r.dropped} : null;
    }

    /** The timestamped durations of one series of a camera, oldest first (for the timeline and the histogram). */
    recentDurations(cameraId: string, series: 'captured' | 'displayed'): TimestampedSample[] {
        const r = this.cameras.get(cameraId);
        if (!r) return [];
        return (series === 'captured' ? r.capturedDurations : r.displayedDurations).toArray();
    }

    clear(): void {
        this.cameras.clear();
    }
}
