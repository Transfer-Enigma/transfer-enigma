<script setup lang="ts">
import BeautifulRatio from "@/components/BeautifulRatio.vue";
import type { IService } from "@/interfaces/Service";

import { computed } from "vue";

const props = defineProps<{
    service: IService;
}>();

const emit = defineEmits(["update:checked"]);

// No local copy: read the source of truth directly, so reused component
// instances (SSE streaming re-sorts routes while v-for keys are unstable)
// can not go stale and show an outdated toggle state.
const checked = computed<boolean>({
    get: () => props.service.checked,
    set: (val: boolean) => emit("update:checked", val),
});
</script>

<template>
    <div class="row" :class="{ 'service-unchecked': !checked && !service.included }">
        <div class="col-md-1 print-mode--hidden">
            <BeautifulRatio :is-disabled="service.mandatory || service.included" v-model="checked" />
        </div>
        <div class="col-md-6 service-name-col">
            <div>{{ service.name }}</div>
            <small v-if="service.description" class="text-muted">{{ service.description }}</small>
        </div>
        <div class="col-md-4 service-price-col text-end">
            <span v-if="service.included">включено в тариф</span>
            <span v-else-if="service.price === null || service.currency === null">цена не уточнена</span>
            <span v-else>{{ service.price }} {{ service.currency }}</span>
            <div v-if="service.estimated" class="text-muted">
                оценка по аналогичному маршруту<template v-if="service.estimate_source_label">: {{ service.estimate_source_label }}</template>
            </div>
        </div>
    </div>
</template>
