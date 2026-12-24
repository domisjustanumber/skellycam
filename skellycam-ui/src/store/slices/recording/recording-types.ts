import { z } from 'zod';
import type { EndedTakeNotice, GroupTakeState } from './ended-take';

// A statistic with no data is NaN in the server, which JSON gives as null (preview-4b.md 5.10); the dialog shows it blank.
const Statistic = z.number().nullable();

const StatsSummarySchema = z.object({
    median: Statistic,
    mean: Statistic,
    std: Statistic,
    min: Statistic,
    max: Statistic,
});

export type StatsSummary = z.infer<typeof StatsSummarySchema>;

export const StopRecordingResponseSchema = z.object({
    recording_name: z.string(),
    recording_path: z.string(),
    number_of_cameras: z.number(),
    number_of_frames: z.number(),
    total_duration_sec: Statistic,
    mean_framerate: Statistic,
    mean_inter_camera_sync_ms: Statistic,
    framerate_stats: StatsSummarySchema,
    frame_duration_stats: StatsSummarySchema,
    inter_camera_grab_range_ms_stats: StatsSummarySchema,
    // recorder.md 8.2; an older server that the UI connects to does not send them
    corrupt_images: z.array(z.object({
        camera_id: z.string(), count: z.number().nullable(), behind_hub: z.boolean().default(false),
        all_cameras: z.number().default(0), hub_cameras: z.number().default(0),
    })).default([]),
    skipped_images: z.boolean().default(false),
});

export type RecordingCompletionData = z.infer<typeof StopRecordingResponseSchema>;

const StartRecordingResponseSchema = z.object({
    warnings: z.array(z.object({ kind: z.string().optional(), cause: z.string().optional(), camera_ids: z.array(z.string()), text: z.string() })),
});

export type StartWarning = z.infer<typeof StartRecordingResponseSchema>['warnings'][number];

/** The warnings of the start answer (camera-requests.md 1.8d). An answer that does not parse gives none, no error: the
 * recording already runs. */
export function startWarningsOf(answer: unknown): StartWarning[] {
    const parsed = StartRecordingResponseSchema.safeParse(answer);
    return parsed.success ? parsed.data.warnings : [];
}

export const RecordingInfoSchema = z.object({
    isRecording: z.boolean(),
    recordingDirectory: z.string(),
    recordingName: z.string().nullable(),
    startedAt: z.string().nullable(),
    duration: z.number().nullable(),
    completionData: StopRecordingResponseSchema.nullable(),
});

export type RecordingInfo = z.infer<typeof RecordingInfoSchema> & {
    takeStates: Record<string, GroupTakeState>;  // the take_state of each group in the last app state
    endedTake: EndedTakeNotice | null;           // a take that ended by itself with an error (camera-requests.md 8.4)
    startWarnings: StartWarning[];               // of the recording that runs (camera-requests.md 1.8d)
};
