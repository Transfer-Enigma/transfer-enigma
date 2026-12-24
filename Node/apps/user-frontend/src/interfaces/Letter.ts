export interface ILetterPriceInput {
    value: number;
    currency: string;
    conversation_percents: number;
    container_name: string | null;
    container_type: string | null;
}

export interface ILetterSegmentInput {
    type: string | null;
    company: string | null;
    start: string;
    end: string;
    effective_from: string | null;
    effective_to: string | null;
    timetable: string | null;
    comment: string | null;
    container_substituted: boolean;
    arrived_via_alternative_port: boolean;
    price: ILetterPriceInput | null;
}

export interface ILetterServiceInput {
    name: string;
    price: number | null;
    currency: string | null;
    conversation_percents: number;
    checked: boolean;
    included: boolean;
    estimated: boolean;
    estimate_source_label: string | null;
    is_rental: boolean;
    deposit_value: number | null;
    deposit_currency: string | null;
    rental_default_conversion: boolean;
    rental_pickup_mismatch: boolean;
    rental_pickup_name: string | null;
}

export interface ILetterRouteInput {
    segments: ILetterSegmentInput[];
    drop: ILetterPriceInput | null;
    may_be_invalid: boolean;
    services: ILetterServiceInput[];
}

export interface ILetterProfitInput {
    amount: number | null;
    currency: string;
}

export interface ILetterCargoInput {
    sanctions_status: string | null;
    sanctions_manual: boolean;
    guard_status: string | null;
    assumption_value: number | null;
    assumption_currency: string | null;
}

export interface ILetterRequest {
    routes: ILetterRouteInput[];
    sea_profit: ILetterProfitInput;
    rail_profit: ILetterProfitInput;
    drop_profit: ILetterProfitInput;
    truck_profit: ILetterProfitInput;
    hide_counterparties: boolean;
    invoice_date: string | null;
    cargo: ILetterCargoInput | null;
}

export type LetterProfitArticle = "sea" | "rail" | "drop" | "truck";
