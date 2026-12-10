import { getSynonyms } from "@/api_helpers/points";
import { useSynonyms } from "@/stores/synonyms";

let loader: Promise<void> | undefined;

/**
 * Load point synonyms once; concurrent callers share the same request.
 * On failure the shared promise is cleared, so the next retry opportunity —
 * a component remount, or the next search keystroke (see the watcher in
 * PointsSelect) — starts a fresh request. Until a load succeeds the store
 * stays empty and the synonym filter simply stays off.
 */
export function loadSynonyms() {
    const store = useSynonyms();
    if (store.synonyms.length) return Promise.resolve();
    loader ??= getSynonyms()
        .then(entries => store.setSynonyms(entries))
        .catch(error => {
            console.warn("Failed to load point synonyms", error);
            loader = undefined;
        });

    return loader;
}
