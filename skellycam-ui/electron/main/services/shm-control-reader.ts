import koffi from 'koffi';

const UI_SHM_CONTROL_BLOCK_SIZE = 128;
const UI_SHM_CONTROL_SLOT_HEADER_SIZE = 24;
const UI_SHM_CONTROL_MAGIC = 0x534B4354;
const DEFAULT_CTRL_SHM_NAME = 'skellycam_ui_shm_ctrl';
const PRESENCE_SHM_NAME = 'skellycam_ui_present';
const PRESENCE_SHM_SIZE = 8;

const FILE_MAP_ALL_ACCESS = 0xF001F;

interface ControlBlock {
    magic: number;
    numSlots: number;
    slotSize: number;
    writeIndex: number;
    readIndex: number;
    totalShmSize: number;
    heartbeatNs: bigint;
    readerHeartbeatNs: bigint;
    messagesWritten: bigint;
}

interface ControlSlot {
    messageType: number;
    dataSize: number;
    timestampNs: bigint;
    data: Buffer;
}

export interface ShmControlMessage {
    messageType: number;
    data: Buffer;
}

export class ShmControlReader {
    private handle: Buffer | null = null;
    private mappedView: Buffer | null = null;
    private numSlots: number = 32;
    private slotSize: number = 8 * 1024;
    private lastReadIndex: number = -1;
    private pollInterval: NodeJS.Timeout | null = null;
    private _shmName: string;
    private _messageCallback: ((msg: ShmControlMessage) => void) | null = null;
    private _presenceHandle: Buffer | null = null;

    constructor(shmName: string = DEFAULT_CTRL_SHM_NAME) {
        this._shmName = shmName;
    }

    set onMessage(callback: ((msg: ShmControlMessage) => void) | null) {
        this._messageCallback = callback;
    }

    createPresenceSignal(): void {
        try {
            const kernel32 = koffi.load('kernel32.dll');

            const CreateFileMappingW = kernel32.func(
                'CreateFileMappingW',
                koffi.pointer(koffi.void),
                [koffi.pointer(koffi.void), koffi.pointer(koffi.void), 'uint32', 'uint32', 'uint32', 'string']
            );

            this._presenceHandle = CreateFileMappingW(
                { isNull: true },
                { isNull: true },
                FILE_MAP_ALL_ACCESS,
                0,
                PRESENCE_SHM_SIZE,
                PRESENCE_SHM_NAME,
            );

            console.log('[ShmControlReader] Presence signal created');
        } catch (err) {
            console.error('[ShmControlReader] Failed to create presence signal:', err);
        }
    }

    open(): boolean {
        this.createPresenceSignal();

        try {
            const kernel32 = koffi.load('kernel32.dll');

            const OpenFileMappingW = kernel32.func(
                'OpenFileMappingW',
                koffi.pointer(koffi.void),
                ['uint32', 'int32', 'string']
            );

            this.handle = OpenFileMappingW(FILE_MAP_ALL_ACCESS, 0, this._shmName);

            if (!this.handle || this.handle.isNull()) {
                console.warn(`[ShmControlReader] Failed to open file mapping '${this._shmName}'`);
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
                console.warn('[ShmControlReader] Failed to map view of file');
                this.close();
                return false;
            }

            const control = this.readControlBlock();
            if (control.magic !== UI_SHM_CONTROL_MAGIC) {
                console.warn(`[ShmControlReader] Invalid magic: 0x${control.magic.toString(16)}`);
                this.close();
                return false;
            }

            this.numSlots = control.numSlots;
            this.slotSize = control.slotSize;
            this.lastReadIndex = Number(control.messagesWritten);
            this.writeReaderHeartbeat();

            console.log(`[ShmControlReader] Connected: ${this.numSlots} slots x ${this.slotSize} bytes`);
            return true;
        } catch (err) {
            console.error('[ShmControlReader] Failed to open:', err);
            return false;
        }
    }

    private readControlBlock(): ControlBlock {
        if (!this.mappedView) {
            throw new Error('ShmControlReader not opened');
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
        const totalShmSize = buf.readUInt32LE(offset); offset += 4;
        const heartbeatNs = buf.readBigInt64LE(offset); offset += 8;
        const readerHeartbeatNs = buf.readBigInt64LE(offset); offset += 8;
        const messagesWritten = buf.readBigInt64LE(offset);

        return {
            magic, numSlots, slotSize, writeIndex, readIndex,
            totalShmSize, heartbeatNs, readerHeartbeatNs, messagesWritten,
        };
    }

    private writeReaderHeartbeat(): void {
        if (!this.mappedView) return;
        const READER_HB_OFFSET = 40;
        const now = process.hrtime.bigint();
        const buf = Buffer.alloc(8);
        buf.writeBigInt64LE(now);
        Buffer.from(this.mappedView.buffer, this.mappedView.byteOffset + READER_HB_OFFSET, 8)
            .set(buf);
    }

    private getSlotState(slot: number): number {
        if (!this.mappedView) return 0;
        const stateOffset = 56 + slot;
        return Buffer.from(this.mappedView.buffer, this.mappedView.byteOffset + stateOffset, 1)[0];
    }

    private readSlot(slot: number): ControlSlot | null {
        if (!this.mappedView) return null;

        const slotOffset = UI_SHM_CONTROL_BLOCK_SIZE + slot * this.slotSize;
        const headerBuf = Buffer.from(
            this.mappedView.buffer,
            this.mappedView.byteOffset + slotOffset,
            UI_SHM_CONTROL_SLOT_HEADER_SIZE
        );

        let offset = 0;
        const messageType = headerBuf.readUInt32LE(offset); offset += 4;
        const dataSize = headerBuf.readUInt32LE(offset); offset += 4;
        const timestampNs = headerBuf.readBigInt64LE(offset);

        if (dataSize <= 0 || dataSize > this.slotSize - UI_SHM_CONTROL_SLOT_HEADER_SIZE) {
            return null;
        }

        const dataBuf = Buffer.from(
            this.mappedView.buffer,
            this.mappedView.byteOffset + slotOffset + UI_SHM_CONTROL_SLOT_HEADER_SIZE,
            dataSize
        );

        return { messageType, dataSize, timestampNs, data: dataBuf };
    }

    poll(): ShmControlMessage[] {
        if (!this.mappedView) return [];

        this.writeReaderHeartbeat();

        const control = this.readControlBlock();
        const messages: ShmControlMessage[] = [];
        const msgsWritten = Number(control.messagesWritten);

        if (msgsWritten > this.lastReadIndex) {
            const startSlot = (this.lastReadIndex + 1) % this.numSlots;
            const endSlot = Math.min(msgsWritten - 1, this.lastReadIndex + this.numSlots);

            let msgIdx = this.lastReadIndex + 1;
            let slot = startSlot;
            while (msgIdx <= endSlot) {
                const state = this.getSlotState(slot);
                if (state !== 2) break;

                const ctrlSlot = this.readSlot(slot);
                if (ctrlSlot) {
                    messages.push({
                        messageType: ctrlSlot.messageType,
                        data: ctrlSlot.data,
                    });
                }

                msgIdx++;
                slot = (slot + 1) % this.numSlots;
            }

            this.lastReadIndex = msgsWritten;
        }

        return messages;
    }

    startPolling(intervalMs: number = 50): void {
        if (this.pollInterval) return;

        this.pollInterval = setInterval(() => {
            const messages = this.poll();
            for (const msg of messages) {
                this._messageCallback?.(msg);
            }
        }, intervalMs);

        console.log(`[ShmControlReader] Started polling (${intervalMs}ms interval)`);
    }

    stopPolling(): void {
        if (this.pollInterval) {
            clearInterval(this.pollInterval);
            this.pollInterval = null;
            console.log('[ShmControlReader] Stopped polling');
        }
    }

    close(): void {
        this.stopPolling();
        this._messageCallback = null;
        this.lastReadIndex = -1;

        if (this.mappedView) {
            try {
                const kernel32 = koffi.load('kernel32.dll');
                const UnmapViewOfFile = kernel32.func('UnmapViewOfFile', 'bool', [koffi.pointer(koffi.void)]);
                UnmapViewOfFile(this.mappedView);
            } catch (err) {
                console.error('[ShmControlReader] Failed to unmap view:', err);
            }
            this.mappedView = null;
        }

        if (this.handle) {
            try {
                const kernel32 = koffi.load('kernel32.dll');
                const CloseHandle = kernel32.func('CloseHandle', 'bool', [koffi.pointer(koffi.void)]);
                CloseHandle(this.handle);
            } catch (err) {
                console.error('[ShmControlReader] Failed to close handle:', err);
            }
            this.handle = null;
        }

        if (this._presenceHandle) {
            try {
                const kernel32 = koffi.load('kernel32.dll');
                const CloseHandle = kernel32.func('CloseHandle', 'bool', [koffi.pointer(koffi.void)]);
                CloseHandle(this._presenceHandle);
            } catch (err) {
                console.error('[ShmControlReader] Failed to close presence handle:', err);
            }
            this._presenceHandle = null;
        }

        console.log('[ShmControlReader] Closed');
    }
}
