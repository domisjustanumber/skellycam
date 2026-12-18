// No imports: the node unit test loads this file directly.

/**
 * The size floor of windows-capture.md 22.2: a size below 1280x720 is never offered. An upright camera has it as 720x1280.
 * The server has the same two numbers in `modes.size_at_floor`.
 */
export function sizeAtFloor(width: number, height: number): boolean {
    return Math.max(width, height) >= 1280 && Math.min(width, height) >= 720;
}
