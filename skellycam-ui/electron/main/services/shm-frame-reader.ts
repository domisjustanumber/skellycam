import koffi from 'koffi';
import {BrowserWindow} from 'electron';

const UI_SHM_CONTROL_BLOCK_SIZE = 128;
const UI_SHM_SLOT_HEADER_SIZE = 64;
const UI_SHM_MAGIC = 0x55495348;
const DEFAULT_SHM_NAME = 'skellycam_ui_shm';

const FILE_MAP_ALL_ACCESS = 0xF001F;

interface ControlBlock {
    magic: number;
    numSlots: number;
    slotSize: number;
    writeIndex: number;
    readIndex: number;
    frameFormat: number;
    frameWidth: number;
    frameHeight: number;
    numCameras: number;
    totalShmSize: number;
    heartbeatNs: bigint;
    framesWritten: bigint;
}

interface FrameSlot {
    frameNumber: number;
    cameraId: string;
    cameraIndex: number;
    width: number;
    height: number;
    colorChannels: number;
    dataSize: number;
    frameFormat: number;
    timestampNs: bigint;
    data: Buffer;
}

export interface ShmFrame {
    cameraId: string;
    frameNumber: number;
    width: number;
    height: number;
    frameFormat: number;
    data: Buffer;
}

export class ShmFrameReader {
    private handle: Buffer | null = null;
    private mappedView: Buffer | null = null;
    private totalSize: number = 0;
    private numSlots: number = 8;
    private slotSize: number = 4 * 1024 * 1024;
    private lastReadIndex: number = -1;
    private lastHeartbeatNs: bigint = 0n;
    private restartDetected: boolean = false;
    private frameInterval: NodeJS.Timeout | null = null;
    private windows: BrowserWindow[] = [];
    private _shmName: string;
    private _frameCallback: ((frame: ShmFrame) => void) | null = null;
    private _restartCallback: (() => void) | null = null;

    constructor(shmName: string = DEFAULT_SHM_NAME) {
        this._shmName = shmName;
    }

    set onRestart(callback: (() => void) | null) {
        this._restartCallback = callback;
    }

    get shmName(): string {
        return this._shmName;
    }

    set onFrame(callback: ((frame: ShmFrame) => void) | null) {
        this._frameCallback = callback;
    }

    open(): boolean {
        try {
            const kernel32 = koffi.load('kernel32.dll');

            const OpenFileMappingW = kernel32.func(
                'OpenFileMappingW',
                koffi.pointer(koffi.void),
                ['uint32', 'int32', 'string']
            );

            this.handle = OpenFileMappingW(FILE_MAP_ALL_ACCESS, 0, this._shmName);

            if (!this.handle || this.handle.isNull()) {
                console.warn(`[ShmFrameReader] Failed to open file mapping '${this._shmName}'`);
                return false;
            }

            const MapViewOfFile = kernel32.func(
                'MapViewOfFile',
                koffi.pointer(koffi.void),
                [koffi.pointer(koffi.void), 'uint32', 'uint32', 'uint32', 'uint32']
            );

            this.mappedView = MapViewOfFile(
                this.handle,
                FILE_MAP_ALL_ACCESS,
                0,
                0,
                0
            );

            if (!this.mappedView || this.mappedView.isNull()) {
                console.warn('[ShmFrameReader] Failed to map view of file');
                this.close();
                return false;
            }

            const control = this.readControlBlock();
            if (control.magic !== UI_SHM_MAGIC) {
                console.warn(`[ShmFrameReader] Invalid magic: 0x${control.magic.toString(16)}`);
                this.close();
                return false;
            }

            this.numSlots = control.numSlots;
            this.slotSize = control.slotSize;
            this.totalSize = control.totalShmSize > 0
                ? Number(control.totalShmSize)
                : UI_SHM_CONTROL_BLOCK_SIZE + this.numSlots * this.slotSize;
            this.lastReadIndex = Number(control.framesWritten);
            this.lastHeartbeatNs = control.heartbeatNs;
            this.restartDetected = false;

            console.log(
                `[ShmFrameReader] Connected: ${this.numSlots} slots x ${this.slotSize} bytes, ` +
                `heartbeat=${control.heartbeatNs}, framesWritten=${control.framesWritten}`
            );
            return true;
        } catch (err) {
            console.error('[ShmFrameReader] Failed to open:', err);
            return false;
        }
    }

    private readControlBlock(): ControlBlock {
        if (!this.mappedView) {
            throw new Error('ShmFrameReader not opened');
        }

        const buf = Buffer.from(
            this.mappedView.buffer,
            this.mappedView.byteOffset,
            UI_SHM_CONTROL_BLOCK_SIZE
        );

        let offset = 0;
        const magic = buf.readUInt32LE(offset); offset += 4;
        const numSlots = buf.readUInt32LE(offset); offset += 4;
        const slotSize = buf.readUInt32LE(offset); offset += 4;
        const writeIndex = Number(buf.readBigInt64LE(offset)); offset += 8;
        const readIndex = Number(buf.readBigInt64LE(offset)); offset += 8;
        const frameFormat = buf.readUInt8(offset); offset += 1;
        const frameWidth = buf.readUInt32LE(offset); offset += 4;
        const frameHeight = buf.readUInt32LE(offset); offset += 4;
        const numCameras = buf.readUInt32LE(offset);
        offset = 105;
        const totalShmSize = buf.readUInt32LE(offset); offset += 4;
        const heartbeatNs = buf.readBigInt64LE(offset); offset += 8;
        const framesWritten = buf.readBigInt64LE(offset);

        return {
            magic, numSlots, slotSize, writeIndex, readIndex,
            frameFormat, frameWidth, frameHeight, numCameras,
            totalShmSize, heartbeatNs, framesWritten,
        };
    }

    private getSlotState(slot: number): number {
        if (!this.mappedView) return 0;
        const stateOffset = 41 + slot;
        return Buffer.from(this.mappedView.buffer, this.mappedView.byteOffset + stateOffset, 1)[0];
    }

    private readSlot(slot: number): FrameSlot | null {
        if (!this.mappedView) return null;

        const slotOffset = UI_SHM_CONTROL_BLOCK_SIZE + slot * this.slotSize;
        const headerBuf = Buffer.from(
            this.mappedView.buffer,
            this.mappedView.byteOffset + slotOffset,
            UI_SHM_SLOT_HEADER_SIZE
        );

        let offset = 0;
        const frameNumber = Number(headerBuf.readBigInt64LE(offset)); offset += 8;
        const cameraId = headerBuf.toString('utf8', offset, offset + 16).replace(/\0+$/, ''); offset += 16;
        const cameraIndex = headerBuf.readInt32LE(offset); offset += 4;
        const width = headerBuf.readInt32LE(offset); offset += 4;
        const height = headerBuf.readInt32LE(offset); offset += 4;
        const colorChannels = headerBuf.readInt32LE(offset); offset += 4;
        const dataSize = headerBuf.readInt32LE(offset); offset += 4;
        const frameFormat = headerBuf.readUInt8(offset); offset += 1;
        const timestampNs = headerBuf.readBigInt64LE(offset);

        if (dataSize <= 0 || dataSize > this.slotSize - UI_SHM_SLOT_HEADER_SIZE) {
            return null;
        }

        const dataBuf = Buffer.from(
            this.mappedView.buffer,
            this.mappedView.byteOffset + slotOffset + UI_SHM_SLOT_HEADER_SIZE,
            dataSize
        );

        return {
            frameNumber,
            cameraId,
            cameraIndex,
            width,
            height,
            colorChannels,
            dataSize,
            frameFormat,
            timestampNs,
            data: dataBuf,
        };
    }

    private detectRestart(control: ControlBlock): boolean {
        if (this.restartDetected) return false;

        const framesWritten = Number(control.framesWritten);
        const heartbeatStale = control.heartbeatNs !== 0n && control.heartbeatNs === this.lastHeartbeatNs;
        const framesWentBackward = framesWritten < this.lastReadIndex;

        if (framesWentBackward && control.heartbeatNs === 0n) {
            console.warn(
                `[ShmFrameReader] Python restart detected: framesWritten went from ` +
                `${this.lastReadIndex} to ${framesWritten} (heartbeat=0)`
            );
            this.restartDetected = true;
            this._restartCallback?.();
            return true;
        }
        if (heartbeatStale) {
            this.lastHeartbeatNs = control.heartbeatNs;
        }
        return false;
    }

    poll(): ShmFrame[] {
        if (!this.mappedView) return [];

        const control = this.readControlBlock();
        const frames: ShmFrame[] = [];

        if (this.detectRestart(control)) {
            return frames;
        }

        if (control.writeIndex > this.lastReadIndex) {
            const startSlot = (this.lastReadIndex + 1) % this.numSlots;
            const endSlot = control.writeIndex % this.numSlots;

            let slot = startSlot;
            while (true) {
                const state = this.getSlotState(slot);
                if (state !== 2) break;

                const frameSlot = this.readSlot(slot);
                if (frameSlot) {
                    frames.push({
                        cameraId: frameSlot.cameraId,
                        frameNumber: frameSlot.frameNumber,
                        width: frameSlot.width,
                        height: frameSlot.height,
                        frameFormat: frameSlot.frameFormat,
                        data: frameSlot.data,
                    });
                }

                if (slot === endSlot) break;
                slot = (slot + 1) % this.numSlots;
            }

            this.lastReadIndex = control.writeIndex;
        }

        this.lastHeartbeatNs = control.heartbeatNs;
        return frames;
    }

    startPolling(windows: BrowserWindow[], intervalMs: number = 16): void {
        this.windows = windows;
        if (this.frameInterval) return;

        this.frameInterval = setInterval(() => {
            const frames = this.poll();
            for (const frame of frames) {
                if (this._frameCallback) {
                    this._frameCallback(frame);
                }
                for (const win of this.windows) {
                    if (!win.isDestroyed()) {
                        win.webContents.postMessage('shm-frame', {
                            cameraId: frame.cameraId,
                            frameNumber: frame.frameNumber,
                            width: frame.width,
                            height: frame.height,
                            frameFormat: frame.frameFormat,
                            data: frame.data.buffer,
                        }, [frame.data.buffer]);
                    }
                }
            }
        }, intervalMs);

        console.log(`[ShmFrameReader] Started polling (${intervalMs}ms interval)`);
    }

    stopPolling(): void {
        if (this.frameInterval) {
            clearInterval(this.frameInterval);
            this.frameInterval = null;
            console.log('[ShmFrameReader] Stopped polling');
        }
        this.windows = [];
    }

    close(): void {
        this.stopPolling();
        this._frameCallback = null;
        this._restartCallback = null;
        this.lastReadIndex = -1;
        this.lastHeartbeatNs = 0n;
        this.restartDetected = false;

        if (this.mappedView) {
            try {
                const kernel32 = koffi.load('kernel32.dll');
                const UnmapViewOfFile = kernel32.func('UnmapViewOfFile', 'bool', [koffi.pointer(koffi.void)]);
                UnmapViewOfFile(this.mappedView);
            } catch (err) {
                console.error('[ShmFrameReader] Failed to unmap view:', err);
            }
            this.mappedView = null;
        }

        if (this.handle) {
            try {
                const kernel32 = koffi.load('kernel32.dll');
                const CloseHandle = kernel32.func('CloseHandle', 'bool', [koffi.pointer(koffi.void)]);
                CloseHandle(this.handle);
            } catch (err) {
                console.error('[ShmFrameReader] Failed to close handle:', err);
            }
            this.handle = null;
        }

        console.log('[ShmFrameReader] Closed');
    }
}
