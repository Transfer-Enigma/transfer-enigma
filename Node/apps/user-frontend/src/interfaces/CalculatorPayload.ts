import type { IdIsExternal } from "@/interfaces/Point";

export interface ICalculatorReadyToSendPayload {
    dispatchDate?: string;
    departureInternalIds: number[];
    destinationInternalIds: number[];
    departureExternalIds: string[];
    destinationExternalIds: string[];
    containerType?: string;
    cargoWeight?: number;
    currency: string;
    headTruck?: boolean;
    tailTruck?: boolean;
    viaAlternativePorts?: boolean;
    cargoCodes?: string[];
    sanctionsMode?: string;
    containerRental?: boolean;
    rentalUsageDays?: number | null;
}

export interface ICalculatorPayload {
    date?: string;
    departureIds?: IdIsExternal[];
    destinationIds?: IdIsExternal[];
    containerType?: string;
    containerWeight?: number;
    headTruck?: boolean;
    tailTruck?: boolean;
    viaAlternativePorts?: boolean;
    cargoCodes?: string[];
    sanctionsMode?: string;
    containerRental?: boolean;
    rentalUsageDays?: number | null;
}

export interface ICalculatorPayloadWithCurrency extends ICalculatorPayload {
    currency?: string;
}
