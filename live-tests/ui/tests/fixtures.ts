import { test as base, expect } from "@playwright/test";

import { seedLiveData, SeededData } from "./helpers/seed";

interface LiveFixtures {
    liveData: SeededData;
}

export const test = base.extend<LiveFixtures>({
    liveData: async ({ baseURL }, use) => {
        if (!baseURL) {
            throw new Error("LIVE_BASE_URL / baseURL is not configured");
        }
        const seeded = await seedLiveData(baseURL);
        try {
            await use(seeded.data);
        } finally {
            await seeded.cleanup();
        }
    },
});

export { expect };
