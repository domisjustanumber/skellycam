import React, { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { clampToRange, type ControlRowView } from '../store/control-row.ts';
import {InputWithUnit, Tooltip} from '@skellycam/style';


interface CameraConfigControlProps {
    label: string;          // the name of the control: the accessible name of the slider
    row: ControlRowView;    // controlRow() of control-row.ts
    onCommit?: (value: number) => void;  // the value at the release (pointer up, key up, blur); a move sends nothing (1.8a)
    children?: React.ReactNode;  // in the place of the slider, for a value that the user does not set
}

/**
 * One exposure, gain or focus control (camera-requests.md 1.8): a range input with the min, the max and the step of the
 * camera, its value at its left in a box to type in, and the ends of the scale under it; the value with no slider; or the text of a control
 * that cannot be set.
 */
export const CameraConfigControl: React.FC<CameraConfigControlProps> = ({ label, row, onCommit, children }) => {
    const { t } = useTranslation('cameras');
    const reasonId = useId();
    const [draft, setDraft] = useState<number | null>(null);  // the value of a move that is not released yet
    if (row.kind === 'hidden') return null;
    const commit = () => {
        if (draft !== null && row.kind === 'slider' && draft !== row.value) onCommit?.(draft);
        setDraft(null);
    };

    // a typed value goes to the grid of the camera; the value that is set already sends nothing
    const type = (typed: number) => {
        if (row.kind !== 'slider') return;
        const value = clampToRange(typed, row);
        if (value !== row.value) onCommit?.(value);
    };
    if (row.kind === 'text') {
        return (
            <p className="text sm text-gray">
                {t(row.key, { value: row.value })}{row.value != null ? `: ${row.value}` : ''}
            </p>
        );
    }
    return (
        <div className="camera-control tooltip-wrapper pos-rel flex items-start gap-2">
            <div className="camera-control-value camera-control-line text md text-gray flex items-center justify-center">
                {row.kind === 'value' ? row.value ?? '–' : (
                    <InputWithUnit ariaLabel={label} value={draft ?? row.value} min={row.min} max={row.max} step={row.step}
                                   disabled={row.disabledReason !== null} onChange={type} />
                )}
            </div>
            {row.kind === 'value' ? (
                <div className="camera-control-width camera-control-line flex items-center">{children}</div>
            ) : (
                <div className="camera-control-width">
                    <div className="camera-control-line flex items-center">
                        <input
                            type="range"
                            className="range-input"
                            aria-label={label}
                            aria-describedby={row.disabledReason ? reasonId : undefined}
                            min={row.min}
                            max={row.max}
                            step={row.step}
                            value={draft ?? row.value}
                            disabled={row.disabledReason !== null}
                            onChange={(e) => setDraft(Number(e.target.value))}
                            onPointerUp={commit}
                            onKeyUp={commit}
                            onBlur={commit}
                        />
                    </div>
                    <div className="flex justify-content-space-between">
                        <p className="text md text-gray">{row.min}</p>
                        <p className="text md text-gray">{row.max}</p>
                    </div>
                </div>
            )}
            {row.kind === 'slider' && row.disabledReason && (
                <Tooltip id={reasonId} position="pos-top" text={t(row.disabledReason)} />
            )}
        </div>
    );
};
