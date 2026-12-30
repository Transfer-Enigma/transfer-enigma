export interface IPointOption {
    id: number;
    city: string;
    country: string;
    RU_city: string | null;
    RU_country: string | null;
}

export interface IContainerOption {
    id: number;
    size: number;
    type: string;
    weight_from: number;
    weight_to: number;
    name: string;
}

export interface IAlternativePort {
    id: number;
    point_id: number;
    alternative_point_id: number;
}
export type IAlternativePortPayload = Omit<IAlternativePort, "id">;

export interface ICargoSanction {
    id: number;
    code: string;
    sanctioned: boolean;
    price_threshold: number | null;
    threshold_currency: string | null;
    description: string | null;
}
export type ICargoSanctionPayload = Omit<ICargoSanction, "id">;

export interface ICargoGuard {
    id: number;
    code: string;
    guard_required: boolean;
    description: string | null;
}
export type ICargoGuardPayload = Omit<ICargoGuard, "id">;

export interface ICargoCodeMapping {
    id: number;
    code: string;
    name: string;
}
export type ICargoCodeMappingPayload = Omit<ICargoCodeMapping, "id">;

export interface IRentalRate {
    id: number;
    pickup_point_id: number;
    return_point_id: number;
    container_id: number;
    price: number | null;
    currency: string | null;
    conversation_percents: number | null;
    deposit_value: number | null;
    deposit_currency: string | null;
    free_days: number | null;
    daily_rate: number | null;
    daily_currency: string | null;
    effective_from: string;
    effective_to: string;
}
export type IRentalRatePayload = Omit<IRentalRate, "id">;
