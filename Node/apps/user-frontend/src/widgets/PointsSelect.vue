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

// Switch to the typed language. Selecting an option writes its label back
// but is not typing, so it must not switch; immediate covers a pre-filled value.
watch(searchTextModel, (text: string) => {
    const value = text ?? "";
    if (value === selectedLabel.value) return;

    if (value && !synonymStore.synonyms.length) void loadSynonyms();

    const detected = detectLang(value);
    if (detected && detected !== lang.value) langStore.setLang(detected);
}, { immediate: true });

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
    // Cut the query at the first bracket
    const plainSearch = search.toLowerCase().split("(")[0].trim();
    // A bracket-only query matches nothing
    // Check before the label fast-path so the label suffix cannot match it
    if (!plainSearch) return false;
    if (option.label.toLowerCase().includes(plainSearch)) return true;

    let point: IPoint | undefined;
    for (const { id } of option.value) {
        point = pointById.value.get(id);
        if (point) break;
    }

    // Folded points also answer to their folded-from names in the typed language.
    const langCode = lang.value === "ru" ? "RU" : "EN";
    const folded = [
        point?.origin?.[langCode],
        ...(point?.synonyms?.[langCode] ?? []),
    ];
    if (folded.some(name => name?.toLowerCase().includes(plainSearch))) return true;

    const translatedName = point?.translates[lang.value]?.name.toLowerCase();
    if (!translatedName) return false;

    const name = translatedName.replace(/\s*\([^)]*\)\s*$/, "").trim();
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
