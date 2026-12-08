// The component and electron tests of the player (specs/player.md section 12.1), the component tests of the
// step 4b preview (specs/preview-4b.md 7.4) and the ui-browser tests of the camera list (specs/camera-requests.md 0). Run them with `npm run test:player:browser`, which builds the
// harness first.
import {defineConfig} from '@playwright/test';

export default defineConfig({
    testDir: './src',
    testMatch: ['player/tests/browser/**/*.spec.ts', 'components/playback/tests/**/*.spec.ts', 'components/camera-views/tests/browser/**/*.spec.ts', 'components/camera-config-tree-view/tests/browser/**/*.spec.ts'],
    timeout: 60_000,
    expect: {timeout: 10_000},
    // Each test launches its own Electron app with its own temporary folders, so tests run in parallel (276 s at 1 worker, 48 s at 8).
    fullyParallel: true,
    workers: process.env.CI ? 2 : 8,
    globalSetup: './playwright.global-setup.ts',  // the Electron download once, before the workers
    retries: 0,
    forbidOnly: !!process.env.CI,
    reporter: [['list']],
    outputDir: 'test-results/player',
});
