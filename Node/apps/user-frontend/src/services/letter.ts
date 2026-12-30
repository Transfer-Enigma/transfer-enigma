import { fetchAsJSON } from "@/helpers/requests";
import { convertToCurrentRate } from "@/services/rates";

import type { ICargoCheckResult } from "@/interfaces/Cargo";
import type {
    ILetterPriceInput,
    ILetterProfitInput,
    ILetterRequest,
    ILetterRouteInput,
    ILetterSegmentInput,
    LetterProfitArticle,
} from "@/interfaces/Letter";
import type {
    IMultiPriceSegment,
    ISinglePriceSegment,
    RouteExtendedDescriptor,
} from "@/interfaces/Routes";

export type LetterProfits = Record<LetterProfitArticle, ILetterProfitInput>;

function chosenPrice(
    segment: IMultiPriceSegment | ISinglePriceSegment,
): ILetterPriceInput | null {
    const single = segment as ISinglePriceSegment;
    if (single.price !== undefined) {
        return {
            value: single.price,
            currency: single.currency,
            conversation_percents: 0,
            container_name: single.container?.name ?? null,
            container_type: single.container?.type ?? null,
        };
    }

    const multi = segment as IMultiPriceSegment;
    if (!multi.prices?.length)
        return null;

    let best = multi.prices[0];
    let bestValue = Number.POSITIVE_INFINITY;
    for (const price of multi.prices) {
        let converted: number;
        try {
            [, converted] = convertToCurrentRate(price.value, price.currency, price.conversation_percents);
        } catch {
            converted = price.value;
        }
        if (converted < bestValue) {
            bestValue = converted;
            best = price;
        }
    }

    return {
        value: best.value,
        currency: best.currency,
        conversation_percents: best.conversation_percents,
        container_name: best.container?.name ?? null,
        container_type: best.container?.type ?? null,
    };
}

function toSegmentInput(segment: IMultiPriceSegment | ISinglePriceSegment): ILetterSegmentInput {
    return {
        type: segment.type ?? null,
        company: segment.company ?? null,
        start: segment.startPointName,
        end: segment.endPointName,
        effective_from: segment.effectiveFrom ? String(segment.effectiveFrom) : null,
        effective_to: segment.effectiveTo ? String(segment.effectiveTo) : null,
        timetable: segment.timetable ?? null,
        comment: segment.comment ?? null,
        container_substituted: segment.container_substituted ?? false,
        arrived_via_alternative_port: segment.arrived_via_alternative_port ?? false,
        price: chosenPrice(segment),
    };
}

export function buildLetterRequest(
    routes: RouteExtendedDescriptor[],
    profits: LetterProfits,
    hideCounterparties: boolean,
    invoiceDate: string | null,
    cargoCheck: ICargoCheckResult | null,
): ILetterRequest {
    const letterRoutes: ILetterRouteInput[] = routes.map((route) => {
        const descriptor = route[0];
        return {
            segments: descriptor[0].map(toSegmentInput),
            drop: descriptor[1]
                ? {
                    value: descriptor[1].price,
                    currency: descriptor[1].currency,
                    conversation_percents: descriptor[1].conversation_percents,
                    container_name: null,
                    container_type: null,
                }
                : null,
            may_be_invalid: descriptor[2],
            services: descriptor[3].map((service) => ({
                name: service.name,
                price: service.price,
                currency: service.currency,
                conversation_percents: service.conversation_percents ?? 0,
                checked: service.checked,
                included: service.included ?? false,
                estimated: service.estimated ?? false,
                estimate_source_label: service.estimate_source_label ?? null,
                is_rental: service.is_rental ?? false,
                deposit_value: service.deposit_value ?? null,
                deposit_currency: service.deposit_currency ?? null,
                rental_default_conversion: service.rental_default_conversion ?? false,
                rental_pickup_mismatch: service.rental_pickup_mismatch ?? false,
                rental_pickup_name: service.rental_pickup_name ?? null,
            })),
        };
    });

    return {
        routes: letterRoutes,
        sea_profit: profits.sea,
        rail_profit: profits.rail,
        drop_profit: profits.drop,
        truck_profit: profits.truck,
        hide_counterparties: hideCounterparties,
        invoice_date: invoiceDate,
        cargo: cargoCheck
            ? {
                sanctions_status: cargoCheck.sanctions_status,
                sanctions_manual: cargoCheck.sanctions_manual,
                guard_status: cargoCheck.guard_status,
                assumption_value: cargoCheck.assumption_value,
                assumption_currency: cargoCheck.assumption_currency,
            }
            : null,
    };
}

export async function createLetter(request: ILetterRequest): Promise<string> {
    const response = (await fetchAsJSON("/api/v2/routes/letter", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(request),
    })) as { letter: string };
    return response.letter;
}
