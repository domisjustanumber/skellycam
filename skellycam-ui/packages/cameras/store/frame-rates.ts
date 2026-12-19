// No imports: the node unit test loads this file directly.

type Mode = { width: number; height: number; framerates: number[] };
type Size = { width: number; height: number };
interface RateCamera {
    desiredConfig: { resolution: Size };
    autoResolution?: boolean;  // false: the user chose the size
    deviceInfo: { supportedModes?: Mode[]; virtual?: boolean };
}
interface ListCamera extends RateCamera {
    selected: boolean;
    rateTookTick?: boolean;
    inGroup?: boolean;
    desiredConfig: { resolution: Size; framerate: number; use_this_camera: boolean };
}

/** 29.97 and 30, 59.94 and 60, 119.88 and 120 are one rate in a group. */
export const sameRate = (a: number, b: number): boolean => Math.abs(a - b) <= 0.0011 * Math.max(a, b);

/** The true rate, with no decimals on a whole rate: "59.94", "60". */
export const fpsText = (rate: number): string => String(+rate.toFixed(2));

/** The longest exposure (log2 of seconds) that fits one frame, as `longest_exposure` of the server. -1 and 0: no rate. */
export const longestExposure = (rate: number): number => (rate > 0 ? Math.min(-5, Math.floor(-Math.log2(rate))) : -5);

/** The message of a slow camera: above 30 fps the user can also pick a lower rate. */
export const slowKey = (rate: number): 'cameraIsSlow' | 'cameraIsSlowHighRate' =>
    rate > 30 && !sameRate(rate, 30) ? 'cameraIsSlowHighRate' : 'cameraIsSlow';

export const sizeText = ({ width, height }: Size): string => `${width} × ${height}`;

/** The size in a camera row: "1080p" and "720p", else its numbers. */
export const shortSizeText = ({ width, height }: Size): string =>
    width === 1920 && height === 1080 ? '1080p' : width === 1280 && height === 720 ? '720p' : `${width}×${height}`;

export const sameSize = (a: Size, b: Size): boolean => a.width === b.width && a.height === b.height;
const rateOf = (mode: Mode, rate: number): number | undefined => mode.framerates.find(r => sameRate(r, rate));

/** The size of Auto: the largest one at the rate that fits inside 1920x1080, else the smallest one at the rate. */
export function autoSize(modes: Mode[], rate: number): Size | null {
    const sizes = modes.filter(mode => rateOf(mode, rate) !== undefined).sort((a, b) => b.width * b.height - a.width * a.height);
    const fits = sizes.find(({ width, height }) => Math.max(width, height) <= 1920 && Math.min(width, height) <= 1080);
    const size = fits ?? sizes.at(-1);
    return size ? { width: size.width, height: size.height } : null;
}

/** The size and the true rate that a camera uses at the rate of the group, or why it cannot: no mode at any size, or none
 * at the size that the user chose. Null when its modes are not known. */
export function modeAtRate(camera: RateCamera, rate: number): { size: Size; fps: number } | { block: 'rate' | 'size' } | null {
    const modes = camera.deviceInfo.supportedModes ?? [];
    if (modes.length === 0) return null;
    const auto = autoSize(modes, rate);
    if (!auto) return { block: 'rate' };
    const size = camera.autoResolution === false ? camera.desiredConfig.resolution : auto;
    const fps = modes.filter(mode => sameSize(mode, size)).map(mode => rateOf(mode, rate)).find(r => r !== undefined);
    return fps === undefined ? { block: 'size' } : { size, fps };
}

/** The cameras of the list at a rate: the rate, each "Auto" size and the ticks. A camera that cannot use the rate loses its
 * tick, and gets it back at a rate that it can use (`rateTookTick`). `pick`: the user picked the rate; a detection
 * (`pick` false) closes no open camera. */
export function camerasAtRate<C extends ListCamera>(cameras: C[], rate: number, pick: boolean): C[] {
    return cameras.map(camera => {
        const mode = modeAtRate(camera, rate);
        const blocked = mode !== null && 'block' in mode && (pick || !camera.inGroup);
        const selected = !blocked && (camera.selected || (mode !== null && Boolean(camera.rateTookTick)));
        return {
            ...camera, selected, rateTookTick: blocked && (camera.selected || camera.rateTookTick) || undefined,
            desiredConfig: { ...camera.desiredConfig, framerate: rate, use_this_camera: selected,
                             resolution: mode && 'size' in mode ? mode.size : camera.desiredConfig.resolution },
        };
    });
}

/** One option for each rate that a camera has at any size, with the number of cameras that can use it now. The chosen rate
 * is always an option, so the app never changes it by itself. A camera with no mode list has only 30 fps. */
export function rateOptions(cameras: RateCamera[], chosen: number): { rate: number; label: string; count: number; total: number }[] {
    const real = cameras.filter(camera => !camera.deviceInfo.virtual);
    const classes: number[][] = [];
    const ratesOf = (camera: RateCamera) => camera.deviceInfo.supportedModes?.length ? camera.deviceInfo.supportedModes.flatMap(mode => mode.framerates) : [30];
    for (const rate of [...new Set(real.flatMap(ratesOf))].sort((a, b) => a - b)) {
        const last = classes.at(-1);
        if (last && sameRate(last[0], rate)) last.push(rate);
        else classes.push([rate]);
    }
    if (!classes.some(rates => sameRate(rates[0], chosen))) classes.push([chosen]);
    return classes.sort((a, b) => a[0] - b[0]).map(rates => ({
        rate: rates.at(-1)!, label: rates.map(fpsText).join(' / '), total: real.length,
        count: real.filter(camera => {
            const mode = modeAtRate(camera, rates[0]);
            return mode ? 'size' in mode : sameRate(rates[0], 30);
        }).length,
    }));
}
