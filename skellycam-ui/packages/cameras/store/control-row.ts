import { longestExposure } from './frame-rates.ts';

/** One control of the live status (`controls.<name>`, windows-capture.md 8.4, 11.5.4). */
export interface ControlStatus {
    present?: boolean;
    auto?: boolean | null;  // null for a control that the camera does not have (8.4)
    value?: number | null;
    min?: number | null;
    max?: number | null;
    step?: number | null;
    default?: number | null;
    settable?: boolean;  // false for a source that takes no focus or gain write (the OpenCV source, 11.5.1)
    auto_supported?: boolean | null;  // the camera has an auto mode of its own for this control (8.4)
}

export type ControlName = 'focus' | 'gain';

export type ControlRowView =
    | { kind: 'hidden' }
    | { kind: 'text'; key: string; value?: number | null }
    | { kind: 'value'; value: number | null | undefined }  // the camera or the search sets it: no slider
    | { kind: 'slider'; min: number; max: number; step: number; value: number; disabledReason: string | null };

interface ControlConfig {
    exposure_mode?: string;
    focus?: number | 'auto' | null;  // 'auto': a request value only (windows-capture.md 11.5.4)
    gain?: number | null;
}

/** The nearest value of the grid of `control` inside its range; `value` when the range is not known. */
export function clampToRange(value: number, control: ControlStatus): number {
    const { min, max } = control;
    if (min == null || max == null) return value;
    const step = control.step && control.step > 0 ? control.step : 1;
    const snapped = min + Math.round((Math.min(max, Math.max(min, value)) - min) / step) * step;
    return snapped > max ? snapped - step : snapped;
}

/**
 * The focus or gain row of the settings box (camera-requests.md 1.8): hidden, a text key (with the value of the status
 * for some), or a slider with its range, its value and its disabled reason. `status`: `controls.<name>` of the live
 * status, undefined when no live status gives it. Gain has a row only in `MANUAL`: it follows `exposure_mode` [AP5N 8].
 */
export function controlRow(
    name: ControlName,
    status: ControlStatus | undefined,
    desired: ControlConfig,
    streaming: boolean,
    recording: boolean,
): ControlRowView {
    if (name === 'gain' && desired.exposure_mode !== 'MANUAL') return { kind: 'hidden' };
    if (status?.present === false) return { kind: 'text', key: name === 'focus' ? 'noFocusControl' : 'noGainControl' };
    if (status?.settable === false) return { kind: 'text', key: 'controlNotSettable', value: status.value ?? null };
    if (!status) return { kind: 'hidden' };  // nothing is known of the control before the camera opens
    if (name === 'focus' && status.min != null && status.min === status.max) return { kind: 'text', key: 'fixedFocus' };
    if (status.min == null || status.max == null) return { kind: 'text', key: 'noControlRange', value: status.value ?? null };
    const asked = desired[name];
    const wanted = typeof asked === 'number' ? asked : status.value ?? status.min;
    return {
        kind: 'slider', min: status.min, max: status.max, step: status.step && status.step > 0 ? status.step : 1,
        value: clampToRange(wanted, status),
        disabledReason: recording ? 'stopRecordingToChangeSettings' : !streaming ? 'controlNeedsOpenCamera' : null,
    };
}

/** The shortest exposure of a camera that gives no range. */
const EXPOSURE_MIN = -13;

/** The exposure slider of `MANUAL`: the range of the camera up to the longest exposure of the rate (camera-requests.md 2.4). */
export function exposureSlider(status: ControlStatus | undefined, exposure: number, rate: number): ControlRowView & { kind: 'slider' } {
    const max = Math.min(status?.max ?? 0, longestExposure(rate));
    const min = Math.min(status?.min ?? EXPOSURE_MIN, max);
    return { kind: 'slider', min, max, step: 1, value: Math.max(min, Math.min(max, exposure)), disabledReason: null };
}

/** Who sets the focus: the camera (its own auto focus runs, or a request asks for it), or the user. */
export function focusMode(status: ControlStatus | undefined, desired: ControlConfig, applied: ControlConfig = {}): 'CAMERA' | 'MANUAL' {
    if (desired.focus === 'auto') return 'CAMERA';
    return desired.focus == null && applied.focus == null && status?.auto === true ? 'CAMERA' : 'MANUAL';
}

/** The change of "Manual": each value stays where the camera holds it now, and the sliders go on from there. */
export function manualFocus(status: ControlStatus | undefined): { focus: number | null } {
    return { focus: status?.value == null ? null : clampToRange(status.value, status) };
}

export function manualExposure(controls: Record<string, ControlStatus> | null | undefined, exposure: number, rate: number): { exposure_mode: 'MANUAL'; exposure: number; gain: number | null } {
    const gain = controls?.gain;
    return {
        exposure_mode: 'MANUAL',
        exposure: exposureSlider(controls?.exposure, controls?.exposure?.value ?? exposure, rate).value,
        gain: !gain || gain.present === false || gain.settable === false || gain.value == null ? null : clampToRange(gain.value, gain),
    };
}

/**
 * `config` with focus and gain clamped to the grid of the ranges of `controls` (null and an unknown range stay). The
 * same object when nothing changes. The store fits the desired config with it at each live state, so that a stored
 * value outside the range does not differ from the value that the camera holds (camera-requests.md 1.8).
 */
export function clampControls<C extends ControlConfig>(config: C, controls: Record<string, ControlStatus> | null | undefined): C {
    let result = config;
    for (const name of ['focus', 'gain'] as const) {
        const control = controls?.[name];
        const value = config[name];
        if (!control || control.present === false || typeof value !== 'number') continue;  // null and 'auto' stay
        const clamped = clampToRange(value, control);
        if (clamped !== value) result = { ...result, [name]: clamped };
    }
    return result;
}

/**
 * The desired config that an apply answer gives: the config of the answer, with the remembered focus and gain of
 * `desired` for a key that the answer does not have (an older server) [AP5N 7].
 */
export function keepControls<C extends ControlConfig>(answer: C, desired: ControlConfig): C {
    const result: ControlConfig = { ...answer };
    if (!('focus' in answer)) result.focus = desired.focus ?? null;
    if (!('gain' in answer)) result.gain = desired.gain ?? null;
    return result as C;
}

interface GroupWithControls {
    configs: Record<string, unknown>;
    cameras?: Record<string, { status?: { controls?: Record<string, ControlStatus> | null } | null }>;
}

/**
 * The configs of an apply request with focus and gain fitted to the live status of each camera (camera-requests.md 1.8,
 * [AP5N 15]): a value is clamped to the grid of its range, and it is null for a control that is absent or not settable.
 * A camera with no live status goes as it is: the server clamps. The configs given do not change.
 */
export function withControlRanges<C extends ControlConfig>(configs: Record<string, C>, groups: GroupWithControls[]): Record<string, C> {
    return Object.fromEntries(Object.entries(configs).map(([id, config]) => {
        const controls = groups.find(group => id in group.configs)?.cameras?.[id]?.status?.controls;
        if (!controls) return [id, config];
        const fitted = { ...config };
        for (const name of ['focus', 'gain'] as const) {
            const control = controls[name];
            const value = config[name];
            if (!control || typeof value !== 'number') continue;  // 'auto' goes as it is: the server decides (11.5.4)
            fitted[name] = control.present === false || control.settable === false ? null : clampToRange(value, control);
        }
        return [id, fitted];
    }));
}

/** A stored config of an older build can hold `focus_auto` or `gain_auto`: they load, and the field goes (cap 11.5.4). */
export function dropOldControlFields<T extends object>(config: T): Omit<T, 'focus_auto' | 'gain_auto'> {
    const { focus_auto: _focus, gain_auto: _gain, ...rest } = config as T & { focus_auto?: unknown; gain_auto?: unknown };
    return rest;
}

const CHIPS: Record<string, string> = {
    'control_change_failed:focus': 'focusNotSet',
    'control_change_failed:gain': 'gainNotSet',
    'control_value_clamped:focus': 'focusClamped',
    'control_value_clamped:gain': 'gainClamped',
    'control_changed_by_other:exposure': 'exposureChangedByOther',
    'control_changed_by_other:gain': 'gainChangedByOther',
    'control_changed_by_other:focus': 'focusChangedByOther',
    gain_search_failed: 'gainNotSet',  // it fails only when the camera refuses, changes or delays the gain, not for light
};

/** The warning messages of the camera row for exposure, focus and gain (camera-requests.md 1.8), each with its text. The
 *  row shows the first one, so a change by another program comes after each problem of a setting. */
export function controlChips(
    warnings: { kind: string; control?: string | null; text?: string; asked?: number; value?: number }[],
): { key: string; text: string; values: { asked?: number; value?: number } }[] {
    const byOther = (item: { kind: string }) => Number(item.kind === 'control_changed_by_other');
    return [...warnings].sort((a, b) => byOther(a) - byOther(b)).flatMap(({ kind, control, text, asked, value }) => {
        const key = CHIPS[`${kind}:${control ?? ''}`] ?? CHIPS[kind];
        return key ? [{ key, text: text ?? '', values: { asked, value } }] : [];
    });
}
