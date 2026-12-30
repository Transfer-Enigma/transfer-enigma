<script setup lang="ts">
import type {
    IMultiPriceSegment,
    ISinglePriceSegment,
    RouteExtendedDescriptor
} from "@/interfaces/Routes";

import ResultRouteView from "@/components/ResultRouteView.vue";
import RoutesSVG from "@/components/RoutesSVG.vue";

import { revalidateRoutes } from "@/services/calculator";
import { computed, inject, provide, ref, watch } from "vue";

import type { Ref } from "vue";

const props = defineProps<{
    routes: RouteExtendedDescriptor[],
}>();

const editMode: Ref<boolean> = inject("editable") || ref(false);

const buildErrorMessage = (
    val: number,
    routeIndex: number,
    segmentIndex: number,
    priceIndex?: number,
) => (
    `Can not set price ${val} to route `
    + `with route index = ${routeIndex}, segment index = ${segmentIndex}`
    + (priceIndex === undefined ? "" : ` and price index = ${priceIndex}`)
    + ": element is undefined"
);

const allRoutesSelected = (routes: RouteExtendedDescriptor[]) => {
    for (const route of routes)
        if (!route[1][2]) return false;

    return true;
}

const areAllRoutesSelected = ref<boolean>(allRoutesSelected(props.routes));
const areAllRoutesSelectedSignalRef = ref<boolean>(areAllRoutesSelected.value);
provide("allRoutesSelected", areAllRoutesSelected);
provide("allRoutesSelectedSignal", areAllRoutesSelectedSignalRef);
let quietAllRoutesSelectedChange: boolean = false;

function updateSinglePrice(
    val: number,
    segmentIndex: number,
    routeIndex: number,
) {
    const route = props.routes[routeIndex]?.[0][0];
    if (!route)
        throw new Error(buildErrorMessage(val, routeIndex, segmentIndex));

    const segment = (route as ISinglePriceSegment[])[segmentIndex];
    if (!segment)
        throw new Error(buildErrorMessage(val, routeIndex, segmentIndex));

    segment.price = val;
    revalidateRoutes(false);
}

function updateMultiPrice(
    val: number,
    priceIndex: number,
    segmentIndex: number,
    routeIndex: number,
) {
    const route = props.routes[routeIndex]?.[0][0];
    if (!route)
        throw new Error(buildErrorMessage(val, routeIndex, segmentIndex, priceIndex));

    const priceVariant = (route as IMultiPriceSegment[])[segmentIndex]?.prices[priceIndex];
    if (!priceVariant)
        throw new Error(buildErrorMessage(val, routeIndex, segmentIndex, priceIndex));

    priceVariant.value = val;
    revalidateRoutes(false);
}

function setIsRouteSelected(val: boolean, routeIndex: number) {
    const route = props.routes[routeIndex];
    if (!route)
        throw new Error(`Can not ${val ? "" : "un"}select route with index ${routeIndex}: undefined`);

    route[1][2] = val;

    if (!val && areAllRoutesSelected.value) {
        quietAllRoutesSelectedChange = true;
        areAllRoutesSelected.value = false;
    } else if (
        val && !areAllRoutesSelected.value
        && allRoutesSelected(props.routes)
    ) {
        quietAllRoutesSelectedChange = true;
        areAllRoutesSelected.value = true;
    }
}

function updateServiceChecked(val: boolean, serviceIndex: number, routeIndex: number) {
    const service = props.routes[routeIndex]?.[0][3][serviceIndex];
    if (!service)
        throw new Error(`Service [${serviceIndex}] not found in route [${routeIndex}]`);

    service.checked = val;
    revalidateRoutes(false);
}

// Stable key from immutable route identity (excludes mutable UI state:
// service toggles, edited prices, selection). With index keys every SSE
// re-sort reused component instances for different routes.
function routeKey(route: RouteExtendedDescriptor): string {
    const descriptor = route[0];
    const segments = descriptor[0].map((segment, segmentIndex) => {
        const base = [
            segmentIndex,
            segment.id ?? "",
            segment.company,
            segment.type,
            segment.startPointName,
            segment.endPointName,
            segment.container_owner,
            segment.container_transfer_terms,
            segment.container_shipment_terms,
            segment.effectiveFrom,
            segment.effectiveTo,
        ].join("|");

        if ((segment as ISinglePriceSegment).price !== undefined) {
            const single = segment as ISinglePriceSegment;
            return `${base}|${single.container?.name ?? ""}|${single.beginCond ?? ""}|${single.finishCond ?? ""}`;
        }

        const multi = segment as IMultiPriceSegment;
        return `${base}|${multi.prices.map((price) => price.container.name).join(",")}`;
    }).join("~");
    const drop = descriptor[1] ? `${descriptor[1].price}|${descriptor[1].currency}` : "";
    const services = descriptor[3].map((service) => `${service.segment_id}:${service.name}`).join(",");

    return `${segments}||${drop}||${services}`;
}

interface RouteGroup {
    key: string;
    members: number[];
}

function routeGroupKey(route: RouteExtendedDescriptor): string {
    const descriptor = route[0];
    const segments = descriptor[0].map((segment) => {
        const base = [
            segment.company,
            segment.type,
            segment.startPointName,
            segment.endPointName,
            segment.container_owner,
            segment.container_transfer_terms,
            segment.container_shipment_terms,
            segment.effectiveFrom,
            segment.effectiveTo,
        ].join("|");

        if ((segment as ISinglePriceSegment).price !== undefined) {
            const single = segment as ISinglePriceSegment;
            return `${base}|${single.container?.name ?? ""}|${single.price}|${single.currency}`;
        }

        const multi = segment as IMultiPriceSegment;
        const prices = multi.prices
            .map((price) => `${price.container.name}:${price.value}:${price.currency}`)
            .sort()
            .join(",");
        return `${base}|${prices}`;
    }).join("~");
    const drop = descriptor[1] ? `${descriptor[1].price}|${descriptor[1].currency}|${descriptor[1].conversation_percents}` : "";

    return `${segments}||${drop}||${descriptor[2]}||${route[1][3]}||${JSON.stringify(route[1][0])}`;
}

const groupingEnabled = ref(localStorage.getItem("groupSimilarRoutes") !== "0");
const expandedGroups = ref<Set<string>>(new Set());

watch(groupingEnabled, (enabled) => {
    localStorage.setItem("groupSimilarRoutes", enabled ? "1" : "0");
});

const routeGroups = computed<RouteGroup[]>(() => {
    const byKey = new Map<string, number[]>();
    props.routes.forEach((route, index) => {
        const key = routeGroupKey(route);
        const members = byKey.get(key);
        if (members)
            members.push(index);
        else
            byKey.set(key, [index]);
    });
    return [...byKey.entries()].map(([key, members]) => ({ key, members }));
});

function toggleGroup(key: string) {
    const next = new Set(expandedGroups.value);
    if (next.has(key))
        next.delete(key);
    else
        next.add(key);
    expandedGroups.value = next;
}

watch(areAllRoutesSelected, () => {
    if (quietAllRoutesSelectedChange) quietAllRoutesSelectedChange = false;
    else areAllRoutesSelectedSignalRef.value = !areAllRoutesSelectedSignalRef.value;
});
</script>

<template>
    <div v-show="editMode" class="mb-4">
        <label for="select-all-routes">Добавить все маршруты в КП: </label>
        <input id="select-all-routes" class="m-2" type="checkbox" v-model="areAllRoutesSelected">
    </div>

    <div hidden="hidden">
        <RoutesSVG />
    </div>

    <div id="results-direct" class="mt-4" v-if="props.routes.length">
        <div class="form-check mb-3">
            <input
                class="form-check-input"
                type="checkbox"
                id="group-similar-routes"
                v-model="groupingEnabled"
            >
            <label class="form-check-label" for="group-similar-routes">Группировать похожие маршруты</label>
        </div>

        <template v-if="!groupingEnabled">
            <ResultRouteView
                v-for="(route, index) in props.routes"
                :key="routeKey(route)"
                :route="route"
                @update:single-price="(val: number, segId: number) => updateSinglePrice(val, segId, index)"
                @update:multi-price="(val: number, segId: number, routeId: number) => updateMultiPrice(val, segId, routeId, index)"
                @set-selected="(val: boolean) => setIsRouteSelected(val, index)"
                @update:serviceChecked="(val: boolean, serviceIndex: number) => updateServiceChecked(val, serviceIndex, index)"
            />
        </template>
        <template v-else>
            <div v-for="group in routeGroups" :key="group.key">
                <ResultRouteView
                    :route="props.routes[group.members[0]]"
                    @update:single-price="(val: number, segId: number) => updateSinglePrice(val, segId, group.members[0])"
                    @update:multi-price="(val: number, segId: number, routeId: number) => updateMultiPrice(val, segId, routeId, group.members[0])"
                    @set-selected="(val: boolean) => setIsRouteSelected(val, group.members[0])"
                    @update:serviceChecked="(val: boolean, serviceIndex: number) => updateServiceChecked(val, serviceIndex, group.members[0])"
                />
                <button
                    v-if="group.members.length > 1"
                    type="button"
                    class="btn btn-link mb-3"
                    @click="toggleGroup(group.key)"
                >
                    {{ expandedGroups.has(group.key) ? "Свернуть похожие" : `Ещё похожие: ${group.members.length - 1}` }}
                </button>
                <template v-if="expandedGroups.has(group.key)">
                    <ResultRouteView
                        v-for="memberIndex in group.members.slice(1)"
                        :key="routeKey(props.routes[memberIndex])"
                        :route="props.routes[memberIndex]"
                        @update:single-price="(val: number, segId: number) => updateSinglePrice(val, segId, memberIndex)"
                        @update:multi-price="(val: number, segId: number, routeId: number) => updateMultiPrice(val, segId, routeId, memberIndex)"
                        @set-selected="(val: boolean) => setIsRouteSelected(val, memberIndex)"
                        @update:serviceChecked="(val: boolean, serviceIndex: number) => updateServiceChecked(val, serviceIndex, memberIndex)"
                    />
                </template>
            </div>
        </template>
    </div>
    <div v-else>
        <h5>Не найдены</h5>
    </div>
</template>

<style scoped></style>
