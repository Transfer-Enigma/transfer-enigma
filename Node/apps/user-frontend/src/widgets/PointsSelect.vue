<script setup lang="ts">
import type { IdIsExternal, IPoint } from "@/interfaces/Point";

import SelectWithFilter from "@/components/SelectWithFilter.vue";

import { useBlurredFields } from "@/composables/useBlurredFields";
import { detectLang } from "@/helpers/lang";
import { useLang } from "@/stores/lang";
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

    const detected = detectLang(value);
    if (detected && detected !== lang.value) langStore.setLang(detected);
}, { immediate: true });
</script>

<template>
    <SelectWithFilter
        v-model="selectedPointModel"
        v-model:search-text="searchTextModel"
        :key-fn="option => option.value.map(idDescriptor => idDescriptor.id).join(',')"
        :options="pointOptions"
        :label="textLabel"
        :placeholder="textLabel"
        :disabled="isDisabledModel"
        @update:clear-signal="$emit('update:clearSignal')"
        required
    />
</template>
