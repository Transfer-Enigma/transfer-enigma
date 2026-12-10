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
    if (option.label.toLowerCase().includes(search)) return true;
    let point: IPoint | undefined;
    for (const { id } of option.value) {
        point = pointById.value.get(id);
        if (point) break;
    }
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
    // `name` and `search` are lowercase here — plain comparisons only.
    // (JS toLowerCase differs from the backend's casefold only on exotic
    // characters like ß/İ, which RU/EN point names do not contain.)
    return synonymStore.normalizedByLang[lang.value === "ru" ? "RU" : "EN"].some(entry => {
        const belongs = name === entry.origin || entry.synonyms.includes(name);
        if (!belongs) return false;
        return entry.origin.includes(search) || entry.synonyms.some(item => item.includes(search));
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
