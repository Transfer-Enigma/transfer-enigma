import { defineStore } from "pinia";
import { computed, ref } from "vue";

import type { IPointSynonym, PointSynonymLang } from "@/interfaces/PointSynonym";

interface INormalizedSynonymEntry {
    origin: string;
    synonyms: string[];
}

export const useSynonyms = defineStore("synonyms", () => {
    const synonyms = ref<IPointSynonym[]>([]);

    const setSynonyms = (entries: IPointSynonym[]) => {
        synonyms.value = entries;
    };

    /** Synonyms grouped by language, so consumers only read the group they need. */
    const byLang = computed(() => {
        const groups: Record<PointSynonymLang, IPointSynonym[]> = { RU: [], EN: [] };
        for (const entry of synonyms.value) groups[entry.lang]?.push(entry);
        return groups;
    });

    /**
     * The same groups with every name lowercased once, here, instead of on
     * every filter comparison (the point filter runs per option per keystroke).
     */
    const normalizedByLang = computed<Record<PointSynonymLang, INormalizedSynonymEntry[]>>(() => {
        const groups: Record<PointSynonymLang, INormalizedSynonymEntry[]> = { RU: [], EN: [] };
        for (const lang of [ "RU", "EN" ] as const)
            for (const entry of byLang.value[lang])
                groups[lang].push({
                    origin: entry.origin.toLowerCase(),
                    synonyms: entry.synonyms.map(item => item.toLowerCase()),
                });
        return groups;
    });

    return { synonyms, byLang, normalizedByLang, setSynonyms };
});
