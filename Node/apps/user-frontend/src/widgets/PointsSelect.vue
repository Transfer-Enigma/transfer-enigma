<script setup lang="ts">
import type { IdIsExternal, IPoint } from "@/interfaces/Point";
import type { IdType } from "@/interfaces/EntityWithId";

import SelectWithFilter from "@/components/SelectWithFilter.vue";

import { useBlurredFields } from "@/composables/useBlurredFields";
import { detectLang } from "@/helpers/lang";
import { loadSynonyms } from "@/services/synonyms";
import { useLang } from "@/stores/lang";
import { useSynonyms } from "@/stores/synonyms";
import { storeToRefs } from "pinia";
import { computed, watch } from "vue";

interface PointOption {
    value: IdIsExternal[];
    label: string;
}

interface Props {
    points: IPoint[];
    textLabel: string;
    clearSignal?: boolean;
}

const props = withDefaults(defineProps<Props>(), {
    clearSignal: false,
});

const selectedPointModel = defineModel<IdIsExternal[] | undefined>({ required: false });
const searchTextModel = defineModel<string>("searchText", { required: false, default: "" });
const isDisabledModel = defineModel<boolean>("isDisabled", { required: false, default: false });

defineEmits(["update:clearSignal"]);

const langStore = useLang();
const { lang } = storeToRefs(langStore);
const synonymStore = useSynonyms();
void loadSynonyms();
const { isFieldBlurred } = useBlurredFields();

const pointOptions = computed<PointOption[]>(() =>
    props.points?.map((point: IPoint) => {
        let companiesString = "";
        if (!isFieldBlurred("company")) {
            const seen = new Set<number>();
            const names: string[] = [];
            for (const c of point.companies)
                if (!seen.has(c.id)) {
                    seen.add(c.id);
                    names.push(c.name);
                }

            for (const port of point.ports)
                for (const c of port.companies)
                    if (!seen.has(c.id)) {
                        seen.add(c.id);
                        names.push(c.name);
                    }

            companiesString = names.join(",");
        }

        let ids: IdIsExternal[] = [
            ...point.ids.map(id => ({ id, isExternal: false })),
            ...point.external_ids.map(id => ({ id, isExternal: true })),
        ];

        for (const port of point.ports) ids = [
            ...ids,
            ...port.ids.map(id => ({ id, isExternal: false })),
            ...port.external_ids.map(id => ({ id, isExternal: true })),
        ];

        const translate = point.translates[lang.value];
        if (!translate) {
            console.warn(`Translation to ${lang.value} for points [${ids.join(", ")}] not found`);
            return;
        }

        const pointName = `${translate.country}, ${translate.name}`;
        const label = companiesString ? `${pointName} [${companiesString}]` : pointName;

        return { value: ids, label };
    }).filter((i): i is PointOption => !!i)
);

const selectedLabel = computed(() => {
    const value = selectedPointModel.value;
    if (!value?.length)
        return undefined;

    const key = value.map((idDescriptor: IdIsExternal) => idDescriptor.id).join(",");
    return pointOptions.value.find(
        (option: PointOption) =>
            option.value.map((idDescriptor: IdIsExternal) => idDescriptor.id).join(",") === key,
    )?.label;
});

// Switch the store language to the one being typed, so both the point list
// and its filter work in the language of the search input. Selecting an option
// writes its label back into the input — that is not typing, so it must not
// switch the language; `immediate` also covers a search value present at mount
// (pre-filled/restored query).
watch(searchTextModel, (text: string) => {
    const value = text ?? "";
    if (value === selectedLabel.value) return;

    // A failed initial synonyms load leaves the store empty; the loader
    // clears its shared promise on failure, so typing again retries it
    // (concurrent calls still share one in-flight request).
    if (value && !synonymStore.synonyms.length) void loadSynonyms();

    const detected = detectLang(value);
    if (detected && detected !== lang.value) langStore.setLang(detected);
}, { immediate: true });

// One lookup per id instead of scanning every point on each keystroke: the
// first point owning an id wins, matching the previous in-order .find().
const pointById = computed(() => {
    const map = new Map<IdType, IPoint>();
    for (const point of props.points ?? []) {
        const ids = [
            ...point.ids,
            ...point.external_ids,
            ...point.ports.flatMap(port => [...port.ids, ...port.external_ids]),
        ];
        for (const id of ids) if (!map.has(id)) map.set(id, point);
    }
    return map;
});

const filterPointOption = (option: { value: IdIsExternal[]; label: string }, search: string) => {
    // Origins and synonyms are plain names, while the query may still carry a
    // bracketed terminal/port suffix ("ningbo (east port)"): cut the query at
    // the first bracket so the suffix cannot hide a folded point from its own
    // names. This first-bracket cut is a typing heuristic only (the suffix
    // may be unfinished); complete names are normalized by the trailing-only
    // cut below, mirroring the backend's split_trailing_port. SelectWithFilter
    // already lowercases the search text; normalize here too so this filter
    // does not depend on that contract.
    const plainSearch = search.toLowerCase().split("(")[0].trim();
    // A query that is nothing but a bracketed suffix cannot name a plain
    // point — and must not match the bracketed suffix inside the label
    // either, so this check comes before the label fast-path.
    if (!plainSearch) return false;
    if (option.label.toLowerCase().includes(plainSearch)) return true;
    let point: IPoint | undefined;
    for (const { id } of option.value) {
        point = pointById.value.get(id);
        if (point) break;
    }
    // A SEARCH_MERGE point also answers to every name it was folded from,
    // in the language of the search input (the store language follows it);
    // those live on the point itself, not in the SEARCH synonyms store.
    // One lang-code conversion for both payload conventions: fold maps and
    // normalized synonyms are keyed by the API enum values ("RU"/"EN").
    const langCode = lang.value === "ru" ? "RU" : "EN";
    const folded = [
        point?.origin?.[langCode],
        ...(point?.synonyms?.[langCode] ?? []),
    ];
    if (folded.some(name => name?.toLowerCase().includes(plainSearch))) return true;
    const translatedName = point?.translates[lang.value]?.name.toLowerCase();
    if (!translatedName) return false;
    // The displayed name may carry a trailing bracketed terminal
    // ("vladivostok (sea port)"), while origins and synonyms are plain names:
    // cut only the trailing bracketed group, mirroring the backend's
    // split_trailing_port (middle brackets stay part of the name).
    const name = translatedName.replace(/\s*\([^)]*\)\s*$/, "").trim();
    // A point belongs to an entry when its name is that entry's origin or
    // one of its synonyms; it matches when the search hits the origin or any synonym
    // of an entry the point belongs to. The label fast-path above already covers the
    // plain "country, name [companies]" match.
    // Normalized entries are already lowercased in the store, and both
    // `name` and `plainSearch` are lowercase here — plain comparisons only.
    // (JS toLowerCase differs from the backend's casefold only on exotic
    // characters like ß/İ, which RU/EN point names do not contain.)
    return synonymStore.normalizedByLang[langCode].some(entry => {
        const belongs = name === entry.origin || entry.synonyms.includes(name);
        if (!belongs) return false;
        return entry.origin.includes(plainSearch)
            || entry.synonyms.some(item => item.includes(plainSearch));
    });
};
</script>

<template>
    <SelectWithFilter
        v-model="selectedPointModel"
        v-model:search-text="searchTextModel"
        :key-fn="option => option.value.map(idDescriptor => idDescriptor.id).join(',')"
        :options="pointOptions"
        :filter-fn="filterPointOption"
        :label="textLabel"
        :placeholder="textLabel"
        :disabled="isDisabledModel"
        @update:clear-signal="$emit('update:clearSignal')"
        required
    />
</template>
