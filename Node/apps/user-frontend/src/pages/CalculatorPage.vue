<script setup lang="ts">
import CalculationStatusIndicator from "@/components/CalculationStatusIndicator.vue";
import LoadingSpinner from "@/components/LoadingSpinner.vue";
import CalculatorForm from "@/widgets/CalculatorForm.vue";
import CurrencySelect from "@/widgets/CurrencySelect.vue";
import ResultsWidget from "@/widgets/ResultsWidget.vue";

import { clearRoutes, downloadRoutesCsv, revalidateRoutes, serializeCalculatorQueryParams, updateRoutesSSE } from "@/services/calculator";
import { useCalculationStatus } from "@/composables/useCalculationStatus";
import { useDemoAuth } from "@/stores/demoAuth";
import { useRates } from "@/stores/rates";
import { useRoutes } from "@/stores/routes";

import { useRouter } from "vue-router";
import { checkCargoCodes, parseCargoCodes } from "@/services/cargo";
import { buildLetterRequest, createLetter } from "@/services/letter";
import type { LetterProfits } from "@/services/letter";
import { useToast } from "@/composables/useToast";
import { computed, nextTick, onMounted, provide, ref, watch } from "vue";

import type { ICargoCheckResult, SanctionsMode } from "@/interfaces/Cargo";
import type { IdIsExternal } from "@/interfaces/Point";
import type { RatesMap } from "@/stores/rates";
import type { RouteExtendedDescriptor } from "@/interfaces/Routes";
import type { Ref } from "vue";

interface Props {
    date?: string;
    departureIds?: IdIsExternal[];
    destinationIds?: IdIsExternal[];
    containerType?: string;
    containerWeight?: number;
    currency?: string;
    headTruck?: boolean;
    tailTruck?: boolean;
    viaAlternativePorts?: boolean;
    cargoCodes?: string[];
    sanctionsMode?: string;
    containerRental?: boolean;
    rentalUsageDays?: number;
}

const props = defineProps<Props>();

const ratesStore = useRates();
const ratesRef = computed((): RatesMap => ratesStore.rates);
const currentRateRef = computed({
    get() { return ratesStore.currentRate; },
    set(val: string) {
        const locker = ratesStore.getLocker();
        if (locker) locker.then(() => {
            ratesStore.setCurrentRate(val);
            revalidateRoutes();
        });
        else ratesStore.setCurrentRate(val);
    },
});

const routesStore = useRoutes();
const routesRef = computed((): RouteExtendedDescriptor[] | undefined => routesStore.routes);

const isDemoModeActive = computed(() => useDemoAuth().isDemo);  // TODO: use feature-flags
provide("isDemoModeActive", isDemoModeActive);

const editMode = ref<boolean>(false);

provide("editable", editMode);
const router = useRouter();

const resultsElementRef = ref<HTMLElement | undefined>();

const dateModel = ref<string | undefined>();
if (!dateModel.value) dateModel.value = new Date().toLocaleDateString("en-CA");

const departureIdsModel = ref<IdIsExternal[]>();
const destinationIdsModel = ref<IdIsExternal[]>();
const containerTypeModel = ref<string>("20DC");
const containerWeightModel = ref<number>();
const headTruckModel = ref<boolean>(false);
const tailTruckModel = ref<boolean>(false);
const viaAlternativePortsModel = ref<boolean>(false);
const containerRentalModel = ref<boolean>(false);
const rentalUsageDaysModel = ref<number | undefined>(undefined);
const cargoCodesTextModel = ref<string>("");
const sanctionsModeModel = ref<SanctionsMode>("by_code");
const cargoCheck = ref<ICargoCheckResult | null>(null);

provide("cargoCheck", cargoCheck);

const letterProfits = ref<LetterProfits>({
    sea: { amount: null, currency: "USD" },
    rail: { amount: null, currency: "RUB" },
    drop: { amount: null, currency: "USD" },
    truck: { amount: null, currency: "RUB" },
});
const letterHideCounterparties = ref<boolean>(false);
const invoiceDateModel = ref<string>(new Date().toLocaleDateString("en-CA"));
const letterText = ref<string>("");
const letterLoading = ref<boolean>(false);

const selectedRoutesCount = computed(() =>
    (routesRef.value ?? []).filter((route) => route[1][2]).length
);

async function generateLetter() {
    const selected = (routesRef.value ?? []).filter((route) => route[1][2]);
    if (!selected.length)
        return;

    letterLoading.value = true;
    try {
        const request = buildLetterRequest(
            selected,
            letterProfits.value,
            letterHideCounterparties.value,
            invoiceDateModel.value || null,
            cargoCheck.value,
        );
        letterText.value = await createLetter(request);
    } catch {
        useToast().show("Не удалось сформировать письмо", "warning");
    } finally {
        letterLoading.value = false;
    }
}

async function copyLetter() {
    try {
        await navigator.clipboard.writeText(letterText.value);
        useToast().show("Письмо скопировано", "success");
    } catch {
        useToast().show("Не удалось скопировать письмо", "warning");
    }
}

const loading = ref(false);

const models: { [key: string]: Ref<unknown> } = {
    date: dateModel,
    departureIds: departureIdsModel,
    destinationIds: destinationIdsModel,
    containerType: containerTypeModel,
    containerWeight: containerWeightModel,
};

for (const [key, val] of Object.entries(props)) {
    if (val === undefined) continue;

    if (models[key]) models[key].value = val;
}

if (props.headTruck !== undefined) headTruckModel.value = props.headTruck;
if (props.tailTruck !== undefined) tailTruckModel.value = props.tailTruck;
if (props.viaAlternativePorts !== undefined) viaAlternativePortsModel.value = props.viaAlternativePorts;
if (props.cargoCodes !== undefined) cargoCodesTextModel.value = props.cargoCodes.join(", ");
if (props.sanctionsMode !== undefined) sanctionsModeModel.value = props.sanctionsMode as SanctionsMode;
if (props.containerRental !== undefined) containerRentalModel.value = props.containerRental;
if (props.rentalUsageDays !== undefined) rentalUsageDaysModel.value = props.rentalUsageDays;

async function refreshCargoCheck(): Promise<string[]> {
    const codes = parseCargoCodes(cargoCodesTextModel.value);
    if (!codes.length && sanctionsModeModel.value === "by_code") {
        cargoCheck.value = null;
        return codes;
    }

    try {
        cargoCheck.value = await checkCargoCodes(codes, sanctionsModeModel.value);
    } catch {
        cargoCheck.value = null;
        useToast().show("Не удалось проверить коды груза", "warning");
    }
    return codes;
}

let cargoCheckTimer: ReturnType<typeof setTimeout> | undefined;
watch([cargoCodesTextModel, sanctionsModeModel], () => {
    if (cargoCheckTimer)
        clearTimeout(cargoCheckTimer);
    cargoCheckTimer = setTimeout(() => void refreshCargoCheck(), 400);
});

async function calculate(pushURL: boolean = true) {
    loading.value = true;

    await nextTick();
    resultsElementRef.value?.scrollIntoView({ behavior: "smooth" });

    await ratesStore.getLocker();

    const cargoCodes = await refreshCargoCheck();

    if (pushURL)
        await router.push({
            query: serializeCalculatorQueryParams({
                date: dateModel.value,
                departureIds: departureIdsModel.value,
                destinationIds: destinationIdsModel.value,
                containerType: containerTypeModel.value,
                containerWeight: containerWeightModel.value,
                currency: ratesStore.currentRate,
                headTruck: headTruckModel.value,
                tailTruck: tailTruckModel.value,
                viaAlternativePorts: viaAlternativePortsModel.value,
                cargoCodes,
                sanctionsMode: sanctionsModeModel.value,
                containerRental: containerRentalModel.value,
                rentalUsageDays: rentalUsageDaysModel.value ?? null,
            }),
        });

    await updateRoutesSSE({
        date: dateModel.value,
        departureIds: departureIdsModel.value,
        destinationIds: destinationIdsModel.value,
        containerType: containerTypeModel.value,
        containerWeight: containerWeightModel.value,
        headTruck: headTruckModel.value,
        tailTruck: tailTruckModel.value,
        viaAlternativePorts: viaAlternativePortsModel.value,
        cargoCodes,
        sanctionsMode: sanctionsModeModel.value,
        containerRental: containerRentalModel.value,
        rentalUsageDays: rentalUsageDaysModel.value ?? null,
    });

    loading.value = false;
}

function reset() {
    router.push({ query: {} });
    dateModel.value = new Date().toLocaleDateString("en-CA");
    currentRateRef.value = "RUB";
    loading.value = false;
    departureIdsModel.value = undefined;
    destinationIdsModel.value = undefined;
    headTruckModel.value = false;
    tailTruckModel.value = false;
    viaAlternativePortsModel.value = false;
    containerRentalModel.value = false;
    rentalUsageDaysModel.value = undefined;
    cargoCodesTextModel.value = "";
    sanctionsModeModel.value = "by_code";
    cargoCheck.value = null;
    clearRoutes();
    useCalculationStatus().reset();
}

function scrollToForm() {
    document.getElementById("calculator-form")?.scrollIntoView({ behavior: "smooth" });
}

function scrollToResults() {
    resultsElementRef.value?.scrollIntoView({ behavior: "smooth" });
}

async function saveInPdf() {
    editMode.value = false;
    await nextTick();

    document.getElementById("app")?.setAttribute("data-print-routes", "");
    window.print();
    document.getElementById("app")?.removeAttribute("data-print-routes");
}

onMounted(() => {
    currentRateRef.value = props.currency ?? "RUB";

    const data = [
        props.date,
        props.departureIds,
        props.destinationIds,
        props.containerType,
        props.containerWeight,
        props.currency,
    ];
    let allParamsSent = true;
    for (const item of data)
        if (item === undefined) {
            allParamsSent = false;
            break;
        }

    if (allParamsSent) nextTick().then(() => calculate(false));
});
</script>

<template>
    <div class="my-5 print-mode--hidden">
        <div id="calculator-form" class="card shadow-sm rounded-4 p-4">
            <h2 class="mb-4 text-center">Калькулятор маршрутов</h2>

            <CalculatorForm
                v-model:date="dateModel"
                v-model:departure="departureIdsModel"
                v-model:destination="destinationIdsModel"
                v-model:container-type="containerTypeModel"
                v-model:container-weight="containerWeightModel"
                v-model:head-truck="headTruckModel"
                v-model:tail-truck="tailTruckModel"
                v-model:via-alternative-ports="viaAlternativePortsModel"
                v-model:cargo-codes="cargoCodesTextModel"
                v-model:sanctions-mode="sanctionsModeModel"
                v-model:container-rental="containerRentalModel"
                v-model:rental-usage-days="rentalUsageDaysModel"
                :cargo-check="cargoCheck"
                @calculate="calculate"
                @reset="reset"
            />
        </div>

        <hr />
        <h3>Просуммировать стоимость маршрутов в валюте:</h3>
        <div class="mb-3 position-relative">
            <CurrencySelect :rates="ratesRef" v-model="currentRateRef" />
        </div>

        <div class="mb-3" v-if="routesRef?.length">
            <h3>Письмо клиенту</h3>
            <div class="row g-2">
                <div class="col-md-3" v-for="(label, article) in { sea: 'Море', rail: 'ЖД', drop: 'Drop-off', truck: 'Авто' }" :key="article">
                    <label class="form-label">Прибыль: {{ label }}</label>
                    <div class="input-group">
                        <input type="number" class="form-control" v-model="letterProfits[article].amount" placeholder="0" />
                        <input type="text" class="form-control" v-model="letterProfits[article].currency" style="max-width: 5rem" />
                    </div>
                </div>
            </div>
            <div class="row g-2 mt-1 align-items-end">
                <div class="col-md-3">
                    <label class="form-label">Дата счёта</label>
                    <input type="date" class="form-control" v-model="invoiceDateModel" />
                </div>
                <div class="col-md-4 form-check ms-2">
                    <input class="form-check-input" type="checkbox" id="hideCounterpartiesCheck" v-model="letterHideCounterparties" />
                    <label class="form-check-label" for="hideCounterpartiesCheck">Скрыть контрагентов</label>
                </div>
                <div class="col-md-4">
                    <button class="btn btn-primary" :disabled="!selectedRoutesCount || letterLoading" @click="generateLetter">
                        Сформировать письмо (выбрано: {{ selectedRoutesCount }})
                    </button>
                </div>
            </div>
            <div v-if="letterText" class="mt-3">
                <textarea class="form-control" rows="15" readonly :value="letterText"></textarea>
                <button class="btn btn-secondary mt-2" @click="copyLetter">Копировать письмо</button>
            </div>
        </div>

        <template v-if="!isDemoModeActive">
            <button class="btn btn-secondary" @click="editMode = !editMode">
                <template v-if="editMode">
                    Обычный режим
                </template>
                <template v-else>
                    Режим редактирования КП
                </template>
            </button>

            <button class="btn btn-success" :disabled="!routesRef" @click="saveInPdf">Сохранить результат в PDF</button>

            <button class="btn btn-success" :disabled="!routesRef?.length" @click="downloadRoutesCsv(routesRef!)">Экспорт CSV</button>
        </template>
    </div>

    <hr />

    <div ref="resultsElementRef" id="calculator-results" class="results" v-if="loading || routesRef">
        <div class="text-center" v-if="loading"><LoadingSpinner /></div>
        <ResultsWidget v-if="routesRef" :routes="routesRef!" />
    </div>

    <CalculationStatusIndicator />

    <nav class="navbar fixed-bottom navbar-light bg-light border-top d-md-none print-mode--hidden">
        <div class="container-fluid">
            <button type="button" class="btn btn-outline-primary flex-fill me-2" @click="scrollToForm">Форма</button>
            <button
                type="button"
                class="btn btn-primary flex-fill"
                :disabled="!routesRef?.length && !loading"
                @click="scrollToResults"
            >
                Результаты
            </button>
        </div>
    </nav>
    <div class="d-md-none print-mode--hidden" style="height: 4rem"></div>
</template>

<style scoped>
.results {
    min-height: 80vh;
}
</style>
