import { deserializeIds, serializeIds } from "./points";
import { getRoutesSSE } from "@/api_helpers/routes";
import { RouteType } from "@/interfaces/Routes";
import { convertToCurrentRate } from "@/services/rates";
import { useRates } from "@/stores/rates";
import { useRoutes } from "@/stores/routes";
import { roundPrice } from "@/helpers/roundPrice";
import { useCalculationStatus } from "@/composables/useCalculationStatus";
import { useToast } from "@/composables/useToast";

import type { ICalculatorPayload, ICalculatorPayloadWithCurrency } from "@/interfaces/CalculatorPayload";
import type {
    IMultiPriceSegment,
    ISinglePriceSegment,
    PriceDescriptor,
    RouteCompleteness,
    RouteDescriptor,
    RouteExtendedDescriptor,
} from "@/interfaces/Routes";

export const serializeCalculatorQueryParams = (payload: ICalculatorPayloadWithCurrency) => ({
    date: payload.date,
    departureIds: payload.departureIds ? serializeIds(payload.departureIds) : undefined,
    destinationIds: payload.departureIds && payload.destinationIds ? serializeIds(payload.destinationIds) : undefined,
    type: payload.containerType,
    weight: payload.containerWeight,
    currency: payload.currency,
    headTruck: payload.headTruck ? "1" : undefined,
    tailTruck: payload.tailTruck ? "1" : undefined,
    viaAlternativePorts: payload.viaAlternativePorts ? "1" : undefined,
    cargoCodes: payload.cargoCodes?.length ? payload.cargoCodes.join(",") : undefined,
    sanctionsMode: payload.sanctionsMode && payload.sanctionsMode !== "by_code" ? payload.sanctionsMode : undefined,
    rental: payload.containerRental ? "1" : undefined,
    rentalDays: payload.rentalUsageDays !== null && payload.rentalUsageDays !== undefined ? String(payload.rentalUsageDays) : undefined,
});

export function deserializeCalculatorQueryParams(query: Record<string, unknown>) {
    const params: Record<string, unknown> = {};

    if (query.currency) params.currency = query.currency;

    if (query.date && !Number.isNaN(new Date(query.date as string).getDate()))
        params.date = query.date;

    if (query.departureIds) {
        params.departureIds = deserializeIds(query.departureIds as string);

        if (query.destinationIds)
            params.destinationIds = deserializeIds(query.destinationIds as string);
    }

    if (query.type) {
        const legacyTypes: Record<string, string> = { "20": "20DC", "40": "40HC" };
        const normalizedType = String(query.type).trim().toUpperCase();
        params.containerType = legacyTypes[normalizedType] ?? normalizedType;
    }

    if (query.weight) params.containerWeight = Number(query.weight);

    if (query.headTruck) params.headTruck = true;

    if (query.tailTruck) params.tailTruck = true;

    if (query.viaAlternativePorts) params.viaAlternativePorts = true;

    if (query.cargoCodes) params.cargoCodes = String(query.cargoCodes).split(",");

    if (query.sanctionsMode) params.sanctionsMode = query.sanctionsMode;

    if (query.rental) params.containerRental = true;

    if (query.rentalDays) params.rentalUsageDays = Number(query.rentalDays);

    return params;
}

export async function updateRoutesSSE(payload: ICalculatorPayload) {
    if (
        !payload.date
        || !payload.departureIds?.length
        || !payload.destinationIds?.length
        || !payload.containerType
        || !payload.containerWeight
    ) throw new Error(`Insufficient payload! ${JSON.stringify(payload)}`);

    const { currentRate } = useRates();
    if (!currentRate)
        throw new Error("No current rate!");

    const departureInternalIds: number[] = [];
    const destinationInternalIds: number[] = [];
    const departureExternalIds: string[] = [];
    const destinationExternalIds: string[] = [];

    for (const departureIdDescriptor of payload.departureIds) {
        if (departureIdDescriptor.isExternal)
            departureExternalIds.push(departureIdDescriptor.id as string);
        else
            departureInternalIds.push(departureIdDescriptor.id as number);
    }

    for (const destinationIdDescriptor of payload.destinationIds) {
        if (destinationIdDescriptor.isExternal)
            destinationExternalIds.push(destinationIdDescriptor.id as string);
        else
            destinationInternalIds.push(destinationIdDescriptor.id as number);
    }

    const routesStore = useRoutes();
    const collected: RouteDescriptor[] = [];
    const calcStatus = useCalculationStatus();
    let hasWarnings = false;

    routesStore.setRoutes();
    calcStatus.setStatus("loading");

    try {
        for await (const event of getRoutesSSE({
            dispatchDate: payload.date,
            departureInternalIds,
            destinationInternalIds,
            departureExternalIds,
            destinationExternalIds,
            containerType: payload.containerType,
            cargoWeight: payload.containerWeight,
            currency: currentRate,
            headTruck: payload.headTruck,
            tailTruck: payload.tailTruck,
            viaAlternativePorts: payload.viaAlternativePorts ?? false,
            cargoCodes: payload.cargoCodes ?? [],
            sanctionsMode: payload.sanctionsMode ?? "by_code",
            containerRental: payload.containerRental ?? false,
            rentalUsageDays: payload.rentalUsageDays ?? null,
        })) {
            if (event.type === "route") {
                collected.push(event.route);
                routesStore.setRoutes(processRoutes(collected, true));
            } else if (event.type === "error") {
                hasWarnings = true;
                calcStatus.setStatus("loading-warnings");
                useToast().show(
                    `Ошибка: ${event.error.error_text}`,
                    "warning",
                );
            }
        }
    } catch (e) {
        calcStatus.setStatus("error");
        if (e instanceof DOMException && e.name === "AbortError") {
            useToast().show("Превышено время ожидания ответа от сервера", "error");
        } else {
            useToast().show(
                e instanceof Error ? e.message : "Неизвестная ошибка",
                "error",
            );
        }
        return;
    }

    routesStore.setRoutes(processRoutes(collected, true));

    if (collected.length > 0) {
        calcStatus.setStatus(hasWarnings ? "warnings" : "completed");
        useToast().show(
            hasWarnings
                ? "Расчёт маршрутов завершён с предупреждениями"
                : "Расчёт маршрутов завершён",
            "success",
        );
    } else {
        calcStatus.setStatus("completed");
        useToast().show("Маршруты не найдены", "warning");
    }
}

export function revalidateRoutes(resort: boolean = true) {
    const routes = useRoutes().routes;
    if (!routes)
        return;

    useRoutes().setRoutes(processRoutes(routes, resort));
}

export const clearRoutes = () => useRoutes().setRoutes();

export function describeMissing(item: string): string {
    if (item === "base_price")
        return "нет базовой цены";
    if (item === "alternative_transfer")
        return "нет цены трансфера до запрошенного порта";
    if (item.startsWith("estimate:"))
        return `оценка по аналогичному маршруту: ${item.slice("estimate:".length)}`;
    if (item.startsWith("service:"))
        return `нет цены услуги: ${item.slice("service:".length)}`;
    return item;
}

function csvCell(value: string | number): string {
    const text = String(value);
    return `"${text.replaceAll('"', '""')}"`;
}

function formatPriceDescriptor(price: PriceDescriptor): string {
    return Array.isArray(price) ? `${price[0]}-${price[1]}` : String(price);
}

function segmentLegText(segment: IMultiPriceSegment | ISinglePriceSegment): string {
    const single = segment as ISinglePriceSegment;
    if (single.price !== undefined)
        return `${segment.type} ${segment.company ?? ""} ${segment.startPointName} -> ${segment.endPointName}: ${single.price} ${single.currency}`;

    const multi = segment as IMultiPriceSegment;
    const prices = multi.prices
        .map((price) => `${price.container.name}: ${price.value} ${price.currency}`)
        .join(", ");
    return `${segment.type} ${segment.company ?? ""} ${segment.startPointName} -> ${segment.endPointName}: ${prices || "нет цены"}`;
}

export function buildRoutesCsv(routes: RouteExtendedDescriptor[]): string {
    const header = [
        "Номер",
        "Маршрут",
        "Плечи",
        "Drop-off",
        "Услуги",
        "Итого в валюте запроса",
        "Итого с конвертацией",
        "Полнота",
        "Чего не хватает",
        "Выбран в КП",
        "Может быть неактуален",
    ];

    const rows = routes.map((route, index) => {
        const descriptor = route[0];
        const routeText = descriptor[0]
            .map((segment) => `${segment.startPointName} -> ${segment.endPointName}`)
            .join(" / ");
        const legsText = descriptor[0].map(segmentLegText).join("; ");
        const dropText = descriptor[1] ? `${descriptor[1].price} ${descriptor[1].currency}` : "включён";
        const servicesText = descriptor[3]
            .filter((service) => service.checked)
            .map((service) => (service.estimated ? `${service.name} (оценка)` : service.name))
            .join(", ");
        const completeness = route[1][3] === "complete"
            ? "Полный"
            : route[1][3] === "incomplete"
                ? "Неполный"
                : "Нет базовой цены";
        const missingText = (route[1][4] ?? []).map(describeMissing).join("; ");

        return [
            index + 1,
            routeText,
            legsText,
            dropText,
            servicesText,
            formatPriceDescriptor(route[1][0]),
            formatPriceDescriptor(route[1][1]),
            completeness,
            missingText,
            route[1][2] ? "да" : "нет",
            descriptor[2] ? "да" : "нет",
        ];
    });

    return [header, ...rows].map((row) => row.map(csvCell).join(";")).join("\r\n");
}

export function downloadRoutesCsv(routes: RouteExtendedDescriptor[]): void {
    const blob = new Blob(["\ufeff", buildRoutesCsv(routes)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "routes.csv";
    link.click();
    URL.revokeObjectURL(url);
}

const completenessRank: Record<RouteCompleteness, number> = {
    complete: 0,
    incomplete: 1,
    no_base_price: 2,
};

function sortablePrice(price: PriceDescriptor): number {
    return Array.isArray(price) ? price[0] : price;
}

function processRoutes(routes: (RouteDescriptor | RouteExtendedDescriptor)[], sort: boolean): RouteExtendedDescriptor[] {
    const result: RouteExtendedDescriptor[] = Array.from({ length: routes.length });

    for (const key in routes) {
        const route = routes[key];
        if (!route)
            continue;

        let minSumPrice: number = 0, minSumPriceWithConv: number = 0;
        let maxSumPrice: number = 0, maxSumPriceWithConv: number = 0;

        const routeDescriptor = route.length === 2 ? (route as RouteExtendedDescriptor)[0] : (route as RouteDescriptor);

        const missing: string[] = [];
        let hasNoBasePrice = false;

        for (const segment of routeDescriptor[0]) {
            if (segment.arrived_via_alternative_port && !missing.includes("alternative_transfer"))
                missing.push("alternative_transfer");

            if ((segment as ISinglePriceSegment).price !== undefined) {
                const singlePriceSegment = segment as ISinglePriceSegment;

                // Without conversation percents
                const [inc] = convertToCurrentRate(singlePriceSegment.price, singlePriceSegment.currency);

                minSumPrice += inc;
                maxSumPrice += inc;
                // Without conversation percents
                minSumPriceWithConv += inc;
                maxSumPriceWithConv += inc;
            } else {
                const multiPriceSegment = segment as IMultiPriceSegment;
                if (!multiPriceSegment.prices?.length)
                    hasNoBasePrice = true;

                if (multiPriceSegment.type === RouteType.SEA_RAIL) {
                    for (const price of multiPriceSegment.prices) {
                        const [inc, incWithConv] = convertToCurrentRate(price.value, price.currency, price.conversation_percents);

                        minSumPrice += inc;
                        maxSumPrice += inc;

                        minSumPriceWithConv += incWithConv;
                        maxSumPriceWithConv += incWithConv;
                    }
                } else {
                    let minLocalPrice: number | undefined = undefined,
                        minLocalPriceWithConv: number | undefined = undefined;
                    let maxLocalPrice: number | undefined = undefined,
                        maxLocalPriceWithConv: number | undefined = undefined;

                    for (const price of multiPriceSegment.prices) {
                        const [val, valWithConv] = convertToCurrentRate(price.value, price.currency, price.conversation_percents);

                        if (minLocalPrice === undefined || minLocalPrice > val)
                            minLocalPrice = val;
                        if (maxLocalPrice === undefined || maxLocalPrice < val)
                            maxLocalPrice = val;

                        if (minLocalPriceWithConv === undefined || minLocalPriceWithConv > valWithConv)
                            minLocalPriceWithConv = valWithConv;
                        if (maxLocalPriceWithConv === undefined || maxLocalPriceWithConv < valWithConv)
                            maxLocalPriceWithConv = valWithConv;
                    }

                    minSumPrice += minLocalPrice ?? 0;
                    maxSumPrice += maxLocalPrice ?? 0;

                    minSumPriceWithConv += minLocalPriceWithConv ?? 0;
                    maxSumPriceWithConv += maxLocalPriceWithConv ?? 0;
                }
            }
        }

        const drop = routeDescriptor[1];
        if (drop) {
            const [inc, incWithConv] = convertToCurrentRate(drop.price, drop.currency, drop.conversation_percents);

            minSumPrice += inc;
            maxSumPrice += inc;

            minSumPriceWithConv += incWithConv;
            maxSumPriceWithConv += incWithConv;
        }

        const services = routeDescriptor[3];
        for (const service of services) {
            if (!service.checked || service.included)
                continue;

            if (service.price === null || service.currency === null) {
                missing.push(`service:${service.name}`);
                continue;
            }

            if (service.estimated)
                missing.push(`estimate:${service.name}`);

            // A service carries its leg percent, applied once in the with-conversion total even for rouble services.
            const [inc, incWithConv] = convertToCurrentRate(service.price, service.currency, service.conversation_percents ?? 0, true);

            minSumPrice += inc;
            maxSumPrice += inc;

            minSumPriceWithConv += incWithConv;
            maxSumPriceWithConv += incWithConv;
        }

        minSumPrice = roundPrice(minSumPrice);
        maxSumPrice = roundPrice(maxSumPrice);
        minSumPriceWithConv = roundPrice(minSumPriceWithConv);
        maxSumPriceWithConv = roundPrice(maxSumPriceWithConv);

        if (hasNoBasePrice)
            missing.unshift("base_price");

        const completeness: RouteCompleteness = hasNoBasePrice
            ? "no_base_price"
            : missing.length
                ? "incomplete"
                : "complete";

        result[key] = [
            routeDescriptor,
            [
                (maxSumPrice - minSumPrice > Number.EPSILON
                    ? [minSumPrice, maxSumPrice]
                    : minSumPrice) as PriceDescriptor,
                (maxSumPriceWithConv - minSumPriceWithConv > Number.EPSILON
                    ? [minSumPriceWithConv, maxSumPriceWithConv]
                    : minSumPriceWithConv) as PriceDescriptor,
                route.length === 2 ? (route as RouteExtendedDescriptor)[1][2] : false,
                completeness,
                missing,
            ],
        ];
    }

    if (sort)
        result.sort((a: RouteExtendedDescriptor, b: RouteExtendedDescriptor) =>
            completenessRank[a[1][3]] - completenessRank[b[1][3]]
            || sortablePrice(a[1][1]) - sortablePrice(b[1][1]));

    return result;
}
