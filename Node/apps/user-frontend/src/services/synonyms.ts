import { getSynonyms } from "@/api_helpers/points";
import { useSynonyms } from "@/stores/synonyms";

let loader: Promise<void> | undefined;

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
