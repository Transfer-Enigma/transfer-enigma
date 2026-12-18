<script setup lang="ts">
import type { ICargoCheckResult } from "@/interfaces/Cargo";
import type { IContainerCatalog } from "@/interfaces/Container";
import type { IPoint, IdIsExternal } from "@/interfaces/Point";
import { guardBadge, sanctionsBadge } from "@/services/cargo";
import PointsSelect from "@/widgets/PointsSelect.vue";

import { getContainers } from "@/api_helpers/containers";
import { getDepartures, getDestinations, getTruckDepartures, getTruckDestinations } from "@/api_helpers/points";
import { useToast } from "@/composables/useToast";
import { computed, onMounted, ref, useId, watch } from "vue";

const dateModel = defineModel<string>("date");
const departureIdsModel = defineModel<IdIsExternal[]>("departure");
const destinationIdsModel = defineModel<IdIsExternal[]>("destination");
const containerTypeModel = defineModel<string>("containerType");
const containerWeightModel = defineModel<number>("containerWeight");

const headTruckModel = defineModel<boolean>("headTruck", { required: false, default: false });
const tailTruckModel = defineModel<boolean>("tailTruck", { required: false, default: false });
const viaAlternativePortsModel = defineModel<boolean>("viaAlternativePorts", { required: false, default: false });
const containerRentalModel = defineModel<boolean>("containerRental", { required: false, default: false });
const rentalUsageDaysModel = defineModel<number | undefined>("rentalUsageDays", { required: false, default: undefined });
const cargoCodesModel = defineModel<string>("cargoCodes", { required: false, default: "" });
const sanctionsModeModel = defineModel<string>("sanctionsMode", { required: false, default: "by_code" });

defineProps<{
    cargoCheck?: ICargoCheckResult | null;
}>();

const emit = defineEmits(["calculate", "reset"]);

const dateInputId = useId();
const containerTypeSelectId = useId();
const containerWeightInputId = useId();
const cargoCodesInputId = useId();
const sanctionsModeSelectId = useId();
const rentalUsageDaysInputId = useId();

const departureInputText = ref<string>("");
const destinationInputText = ref<string>("");
const departurePoints = ref<IPoint[]>([]);
const destinationPoints = ref<IPoint[]>([]);
const truckDeparturePoints = ref<IPoint[]>([]);
const truckDestinationPoints = ref<IPoint[]>([]);
const containerCatalog = ref<IContainerCatalog[]>([]);
const calcForm = ref<HTMLFormElement>();

interface IContainerOption {
    designation: string;
    max_weight?: number;
}

const FALLBACK_CONTAINER_OPTIONS: IContainerOption[] = [
    { designation: "20DC" },
    { designation: "40DC" },
    { designation: "40HC" },
];

const containerOptions = computed<IContainerOption[]>(() => {
    const loaded: IContainerOption[] = containerCatalog.value.map(container => ({
        designation: container.designation,
        max_weight: container.max_weight,
    }));
    const options = loaded.length ? loaded : [...FALLBACK_CONTAINER_OPTIONS];
    const currentDesignation = containerTypeModel.value?.trim().toUpperCase();
    if (currentDesignation && !options.some(option => option.designation === currentDesignation))
        options.push({ designation: currentDesignation });
    return options;
});

const selectedContainerOption = computed(() =>
    containerOptions.value.find(option => option.designation === containerTypeModel.value?.trim().toUpperCase())
);

const containerMaxWeight = computed(() => selectedContainerOption.value?.max_weight);

const isContainerWeightTooLarge = computed(() =>
    containerMaxWeight.value !== undefined
    && containerWeightModel.value !== undefined
    && containerWeightModel.value !== null
    && containerWeightModel.value > containerMaxWeight.value
);

function formatMaxWeight(value: number): string {
    return Number.isInteger(value) ? String(value) : String(value);
}

const isInitialLoad = ref(true);
const isDateChanging = ref(false);
const pendingDestinationIds = ref<IdIsExternal[]>();

const isDepartureDisabled = ref(true);
const isDestinationDisabled = ref(true);

const effectiveDeparturePoints = computed(() =>
    headTruckModel.value ? truckDeparturePoints.value : departurePoints.value,
);

function unionDestinationPoints(regular: IPoint[], truck: IPoint[]): IPoint[] {
    const byKey = new Map<string, IPoint>();
    for (const point of [...regular, ...truck]) {
        const key = [...point.ids.map(String), ...point.external_ids.map(String)].sort().join("|");
        if (key && !byKey.has(key))
            byKey.set(key, point);
    }
    return [...byKey.values()];
}

const effectiveDestinationPoints = computed(() =>
    tailTruckModel.value
        ? unionDestinationPoints(destinationPoints.value, truckDestinationPoints.value)
        : destinationPoints.value,
);

function submit(e: Event) {
    if (!calcForm.value!.checkValidity()) return;

    e.preventDefault();
    emit("calculate");
}

function setSelectedPoints(
    points: IPoint[],
    ids: IdIsExternal[],
): IdIsExternal[] | undefined {
    if (!ids.length)
        return undefined;

    let pointFound: IPoint | undefined;
    for (const selectedId of ids) {
        for (const point of points) {
            if (point.ids.includes(Number(selectedId.id)) || point.external_ids.includes(String(selectedId.id))) {
                pointFound = point;
                break;
            }

            for (const port of point.ports) {
                if (port.ids.includes(Number(selectedId.id)) || port.external_ids.includes(String(selectedId.id))) {
                    pointFound = point;
                    break;
                }
            }
            if (pointFound) break;
        }
        if (pointFound) break;
    }

    if (!pointFound)
        return undefined;

    let allIds: IdIsExternal[] = [
        ...pointFound.ids.map(id => ({ id, isExternal: false })),
        ...pointFound.external_ids.map(id => ({ id, isExternal: true })),
    ];

    for (const port of pointFound.ports)
        allIds = [
            ...allIds,
            ...port.ids.map(id => ({ id, isExternal: false })),
            ...port.external_ids.map(id => ({ id, isExternal: true })),
        ];

    return allIds.length ? allIds : undefined;
}

const isDateValid = () => (dateModel.value && !isNaN(new Date(dateModel.value).getDay()));

// Update departures on 'dateModel' changing — save/restore selections
watch(dateModel, async () => {
    if (isInitialLoad.value) return;

    if (!isDateValid()) return;

    const prevDepartureIds = departureIdsModel.value?.length ? [...departureIdsModel.value] : undefined;
    const prevDestinationIds = destinationIdsModel.value?.length ? [...destinationIdsModel.value] : undefined;

    isDateChanging.value = true;
    isDepartureDisabled.value = true;
    isDestinationDisabled.value = true;

    try {
        // 1. Fetch departures
        const depResponse = await getDepartures(dateModel.value!);
        departurePoints.value = depResponse.data;

        const truckDepResponse = await getTruckDepartures(dateModel.value!);
        truckDeparturePoints.value = truckDepResponse.data;

        isDepartureDisabled.value = !depResponse.data.length && !truckDepResponse.data.length;

        if (!depResponse.data.length && !truckDepResponse.data.length) {
            if (prevDepartureIds)
                useToast().show("Выбранные пункты отправления недоступны на выбранную дату", "warning");
            departureIdsModel.value = undefined;
            destinationPoints.value = [];
            truckDestinationPoints.value = [];
            destinationIdsModel.value = undefined;
            isDestinationDisabled.value = true;
            return;
        }

        // 2. Try to restore departure
        if (prevDepartureIds) {
            const depPool = headTruckModel.value ? truckDeparturePoints.value : departurePoints.value;
            const depFound = setSelectedPoints(depPool, prevDepartureIds);
            departureIdsModel.value = depFound ?? undefined;
            if (!depFound)
                useToast().show("Выбранные пункты отправления недоступны на выбранную дату", "warning");
        }

        // 3. Fetch destinations if departure is selected
        if (departureIdsModel.value?.length) {
            const destResponse = await getDestinations(dateModel.value!, departureIdsModel.value);
            destinationPoints.value = destResponse.data;

            const truckDestResponse = await getTruckDestinations(dateModel.value!);
            truckDestinationPoints.value = truckDestResponse.data;

            isDestinationDisabled.value = !destResponse.data.length && !truckDestResponse.data.length;

            if (!destResponse.data.length && !truckDestResponse.data.length) {
                if (prevDestinationIds)
                    useToast().show("Выбранные пункты прибытия недоступны на выбранную дату", "warning");
                destinationIdsModel.value = undefined;
                pendingDestinationIds.value = undefined;
                return;
            }

            // 4. Try to restore destination
            if (prevDestinationIds) {
                const destPool = tailTruckModel.value ? unionDestinationPoints(destResponse.data, truckDestResponse.data) : destResponse.data;
                const destFound = setSelectedPoints(destPool, prevDestinationIds);
                destinationIdsModel.value = destFound ?? undefined;
                if (!destFound)
                    useToast().show("Выбранные пункты прибытия недоступны на выбранную дату", "warning");
            }
        } else {
            destinationPoints.value = [];
            truckDestinationPoints.value = [];
            isDestinationDisabled.value = true;
            if (prevDepartureIds)
                destinationIdsModel.value = undefined;
            pendingDestinationIds.value = undefined;
        }
    } catch {
        useToast().show("Ошибка загрузки данных", "error");
    } finally {
        isDateChanging.value = false;
    }
});

// Update destinations on departure change — skip during date change
watch(departureIdsModel, async () => {
    if (isInitialLoad.value || isDateChanging.value) return;

    if (!departureIdsModel.value?.length) {
        if (destinationIdsModel.value?.length)
            pendingDestinationIds.value = [...destinationIdsModel.value];
        isDestinationDisabled.value = true;
        destinationPoints.value = [];
        return;
    }

    const prevDestinationIds = pendingDestinationIds.value;
    pendingDestinationIds.value = undefined;

    isDestinationDisabled.value = true;
    destinationIdsModel.value = undefined;
    destinationPoints.value = [];

    if (!isDateValid()) return;

    try {
        const response = await getDestinations(dateModel.value!, departureIdsModel.value);
        destinationPoints.value = response.data;

        const truckDestResponse = await getTruckDestinations(dateModel.value!);
        truckDestinationPoints.value = truckDestResponse.data;

        isDestinationDisabled.value = !response.data.length && !truckDestResponse.data.length;

        if (prevDestinationIds && (response.data.length || truckDestResponse.data.length)) {
            const destPool = tailTruckModel.value ? unionDestinationPoints(response.data, truckDestResponse.data) : response.data;
            const destFound = setSelectedPoints(destPool, prevDestinationIds);
            destinationIdsModel.value = destFound ?? undefined;
            if (!destFound)
                useToast().show("Выбранные пункты прибытия недоступны для нового пункта отправления", "warning");
        }
    } catch {
        useToast().show("Ошибка загрузки данных", "error");
        isDestinationDisabled.value = false;
    }
});

// Clear pending destination when user manually clears it via ×
watch(destinationIdsModel, () => {
    if (isInitialLoad.value || isDateChanging.value) return;
    if (!departureIdsModel.value?.length && pendingDestinationIds.value?.length && !destinationIdsModel.value?.length)
        pendingDestinationIds.value = undefined;
});

// Load truck departure points when "From door" checkbox is activated
watch(headTruckModel, async (val) => {
    if (isInitialLoad.value) return;

    departureIdsModel.value = undefined;
    destinationIdsModel.value = undefined;
    destinationPoints.value = [];
    isDestinationDisabled.value = true;

    if (!isDateValid()) return;

    if (val && !truckDeparturePoints.value.length) {
        try {
            const response = await getTruckDepartures(dateModel.value!);
            truckDeparturePoints.value = response.data;
            if (!response.data.length)
                useToast().show("Пункты отгрузки от двери недоступны", "warning");
        } catch {
            useToast().show("Ошибка загрузки данных", "error");
        }
    }
});

// Load truck destination points when "To door" checkbox is activated
watch(tailTruckModel, async (val) => {
    if (isInitialLoad.value) return;

    destinationIdsModel.value = undefined;

    if (!isDateValid()) return;

    if (val && !truckDestinationPoints.value.length) {
        try {
            const response = await getTruckDestinations(dateModel.value!);
            truckDestinationPoints.value = response.data;
            if (!response.data.length)
                useToast().show("Пункты доставки до двери недоступны", "warning");
        } catch {
            useToast().show("Ошибка загрузки данных", "error");
        }
    }
});

const isCalculateDisabled = computed(() =>
    isDepartureDisabled.value ||
    isDestinationDisabled.value ||
    !departureIdsModel.value?.length ||
    !destinationIdsModel.value?.length
);

onMounted(async () => {
    try {
        containerCatalog.value = await getContainers();
    } catch {
        containerCatalog.value = [];
    }
});

onMounted(async () => {
    if (!isDateValid()) {
        isInitialLoad.value = false;
        return;
    }

    // Block before loading
    isDepartureDisabled.value = true;
    isDestinationDisabled.value = true;
    // Save initial values
    const initialDepartureIds = departureIdsModel.value;
    const initialDestinationIds = destinationIdsModel.value;

    try {
        const depResponse = await getDepartures(dateModel.value!);
        departurePoints.value = depResponse.data;

        const truckDepResponse = await getTruckDepartures(dateModel.value!);
        truckDeparturePoints.value = truckDepResponse.data;

        isDepartureDisabled.value = false;

        // Restore selected departure if it is in URL
        if (initialDepartureIds && (departurePoints.value.length || truckDeparturePoints.value.length)) {
            const depPool = headTruckModel.value ? truckDeparturePoints.value : departurePoints.value;
            const depFound = setSelectedPoints(depPool, initialDepartureIds);
            departureIdsModel.value = depFound ?? undefined;
        } else departureIdsModel.value = undefined;

        // Load destinations if a departure is selected
        if (departureIdsModel.value) {
            const destResponse = await getDestinations(dateModel.value!, departureIdsModel.value);
            destinationPoints.value = destResponse.data;

            const truckDestResponse = await getTruckDestinations(dateModel.value!);
            truckDestinationPoints.value = truckDestResponse.data;

            isDestinationDisabled.value = false;

            // Restore selected destination if it is in URL
            if (initialDestinationIds && (destResponse.data.length || truckDestResponse.data.length)) {
                const destPool = tailTruckModel.value ? unionDestinationPoints(destResponse.data, truckDestResponse.data) : destResponse.data;
                const destFound = setSelectedPoints(destPool, initialDestinationIds);
                destinationIdsModel.value = destFound ?? undefined;
            } else destinationIdsModel.value = undefined;
        } else {
            destinationPoints.value = [];
            truckDestinationPoints.value = [];
            destinationIdsModel.value = undefined;
            isDestinationDisabled.value = true;
        }
    } catch {
        useToast().show("Ошибка загрузки данных", "error");
    } finally {
        isInitialLoad.value = false;
    }
});
</script>

<template>
    <form ref="calcForm">
        <div class="mb-3">
            <label :for="dateInputId" class="form-label">Дата отгрузки</label>
            <input
                type="date"
                class="form-control"
                :id="dateInputId"
                v-model="dateModel"
                value=""
                required
            />
        </div>

        <div class="mb-3 position-relative">
            <PointsSelect
                :points="effectiveDeparturePoints"
                text-label="Пункт отправления"
                v-model="departureIdsModel"
                v-model:is-disabled="isDepartureDisabled"
                v-model:search-text="departureInputText"
            />
            <div class="form-check">
                <input
                    class="form-check-input"
                    type="checkbox"
                    id="fromDoorCheck"
                    v-model="headTruckModel"
                />
                <label class="form-check-label" for="fromDoorCheck">От двери</label>
            </div>
        </div>

        <div class="mb-3 position-relative">
            <PointsSelect
                :points="effectiveDestinationPoints"
                text-label="Пункт прибытия"
                v-model="destinationIdsModel"
                v-model:is-disabled="isDestinationDisabled"
                v-model:search-text="destinationInputText"
            />
            <div class="form-check">
                <input
                    class="form-check-input"
                    type="checkbox"
                    id="toDoorCheck"
                    v-model="tailTruckModel"
                />
                <label class="form-check-label" for="toDoorCheck">До двери</label>
            </div>
        </div>

        <div class="mb-3">
            <label :for="containerTypeSelectId" class="form-label">Тип контейнера</label>
            <select
                class="form-select"
                :id="containerTypeSelectId"
                v-model="containerTypeModel"
                required
            >
                <option selected disabled value="">Выберите тип контейнера</option>
                <option
                    v-for="option in containerOptions"
                    :key="option.designation"
                    :value="option.designation"
                >
                    {{ option.designation }}
                </option>
            </select>
        </div>

        <div class="md-3 row">
            <div class="col-md">
                <label :for="containerWeightInputId" class="form-label">Вес груза (т)</label>
                <input
                    type="number"
                    class="form-control"
                    :class="{ 'is-invalid': isContainerWeightTooLarge }"
                    :id="containerWeightInputId"
                    v-model="containerWeightModel"
                    min="1"
                    step="1"
                    :max="containerMaxWeight"
                    :aria-invalid="isContainerWeightTooLarge ? true : undefined"
                    placeholder="Введите вес груза"
                    required
                />
                <div v-if="isContainerWeightTooLarge" class="invalid-feedback">
                    Максимум {{ formatMaxWeight(containerMaxWeight!) }} т для {{ selectedContainerOption?.designation }}
                </div>
            </div>
        </div>

        <details class="mb-3">
            <summary class="form-label">Дополнительные условия</summary>

            <div class="form-check mb-3">
                <input
                    class="form-check-input"
                    type="checkbox"
                    id="viaAlternativePortsCheck"
                    v-model="viaAlternativePortsModel"
                />
                <label class="form-check-label" for="viaAlternativePortsCheck">Поиск через альтернативные порты</label>
            </div>

        <div class="mb-3">
            <label :for="cargoCodesInputId" class="form-label">Коды груза (ТН ВЭД)</label>
            <input
                type="text"
                class="form-control"
                :id="cargoCodesInputId"
                v-model="cargoCodesModel"
                placeholder="8504, 2701"
            />
            <label :for="sanctionsModeSelectId" class="form-label mt-2">Проверка по санкциям</label>
            <select
                class="form-select"
                :id="sanctionsModeSelectId"
                v-model="sanctionsModeModel"
            >
                <option value="by_code">По коду</option>
                <option value="sanctioned">Санкционный (вручную)</option>
                <option value="not_sanctioned">Несанкционный (вручную)</option>
                <option value="all">Все (без проверки)</option>
            </select>
            <div v-if="cargoCheck" class="mt-2 d-flex flex-wrap gap-2 align-items-center">
                <span class="badge" :class="sanctionsBadge(cargoCheck).className">{{ sanctionsBadge(cargoCheck).text }}</span>
                <span class="badge" :class="guardBadge(cargoCheck).className">{{ guardBadge(cargoCheck).text }}</span>
                <small v-if="cargoCheck.assumption_value !== null" class="text-muted">
                    Допущение: цена ниже порога {{ cargoCheck.assumption_value }} {{ cargoCheck.assumption_currency }}
                </small>
            </div>
        </div>

        <div class="mb-3">
            <div class="form-check">
                <input
                    class="form-check-input"
                    type="checkbox"
                    id="containerRentalCheck"
                    v-model="containerRentalModel"
                />
                <label class="form-check-label" for="containerRentalCheck">Нужна аренда контейнера (SOC)</label>
            </div>
            <div v-if="containerRentalModel" class="mt-2">
                <label :for="rentalUsageDaysInputId" class="form-label">Срок использования контейнера, дней</label>
                <input
                    type="number"
                    class="form-control"
                    :id="rentalUsageDaysInputId"
                    v-model="rentalUsageDaysModel"
                    min="0"
                    step="1"
                    placeholder="Не указывать"
                />
            </div>
        </div>

        </details>

        <p></p>
        <hr />

        <div class="md-3 row">
            <button type="submit" @click.stop="submit" :disabled="isCalculateDisabled" class="btn btn-primary col-md">
                Расcчитать
            </button>
            <button type="reset" @click.stop="$emit('reset')" class="btn btn-danger col-md">Очистить</button>
        </div>
    </form>
</template>
