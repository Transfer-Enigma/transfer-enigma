import axios from "axios";
import { API_ENDPOINTS } from "./ApiConfig";
import type {
    IAlternativePort,
    IAlternativePortPayload,
    ICargoCodeMapping,
    ICargoCodeMappingPayload,
    ICargoGuard,
    ICargoGuardPayload,
    ICargoSanction,
    ICargoSanctionPayload,
    IContainerOption,
    IPointOption,
    IRentalRate,
    IRentalRatePayload,
} from "@/interfaces/ReferenceTables";

const config = { withCredentials: true };

async function list<T>(root: string): Promise<T[]> {
    return (await axios.get<T[]>(root, config)).data;
}

async function create<T>(root: string, payload: unknown): Promise<T> {
    return (await axios.post<T>(root, payload, config)).data;
}

async function update<T>(root: string, id: number, payload: unknown): Promise<T> {
    return (await axios.put<T>(`${root}/${id}`, payload, config)).data;
}

async function remove(root: string, id: number): Promise<void> {
    await axios.delete(`${root}/${id}`, config);
}

export const listPoints = () => list<IPointOption>(API_ENDPOINTS.POINTS.ROOT);
export const listContainers = () => list<IContainerOption>(API_ENDPOINTS.CONTAINERS.ROOT);

export const listAlternativePorts = () => list<IAlternativePort>(API_ENDPOINTS.ALT_PORTS.ROOT);
export const createAlternativePort = (payload: IAlternativePortPayload) =>
    create<IAlternativePort>(API_ENDPOINTS.ALT_PORTS.ROOT, payload);
export const updateAlternativePort = (id: number, payload: IAlternativePortPayload) =>
    update<IAlternativePort>(API_ENDPOINTS.ALT_PORTS.ROOT, id, payload);
export const deleteAlternativePort = (id: number) => remove(API_ENDPOINTS.ALT_PORTS.ROOT, id);

export const listCargoSanctions = () => list<ICargoSanction>(API_ENDPOINTS.CARGO_SANCTIONS.ROOT);
export const createCargoSanction = (payload: ICargoSanctionPayload) =>
    create<ICargoSanction>(API_ENDPOINTS.CARGO_SANCTIONS.ROOT, payload);
export const updateCargoSanction = (id: number, payload: ICargoSanctionPayload) =>
    update<ICargoSanction>(API_ENDPOINTS.CARGO_SANCTIONS.ROOT, id, payload);
export const deleteCargoSanction = (id: number) => remove(API_ENDPOINTS.CARGO_SANCTIONS.ROOT, id);

export const listCargoGuards = () => list<ICargoGuard>(API_ENDPOINTS.CARGO_GUARDS.ROOT);
export const createCargoGuard = (payload: ICargoGuardPayload) =>
    create<ICargoGuard>(API_ENDPOINTS.CARGO_GUARDS.ROOT, payload);
export const updateCargoGuard = (id: number, payload: ICargoGuardPayload) =>
    update<ICargoGuard>(API_ENDPOINTS.CARGO_GUARDS.ROOT, id, payload);
export const deleteCargoGuard = (id: number) => remove(API_ENDPOINTS.CARGO_GUARDS.ROOT, id);

export const listCargoCodeMappings = () => list<ICargoCodeMapping>(API_ENDPOINTS.CARGO_MAPPINGS.ROOT);
export const createCargoCodeMapping = (payload: ICargoCodeMappingPayload) =>
    create<ICargoCodeMapping>(API_ENDPOINTS.CARGO_MAPPINGS.ROOT, payload);
export const updateCargoCodeMapping = (id: number, payload: ICargoCodeMappingPayload) =>
    update<ICargoCodeMapping>(API_ENDPOINTS.CARGO_MAPPINGS.ROOT, id, payload);
export const deleteCargoCodeMapping = (id: number) => remove(API_ENDPOINTS.CARGO_MAPPINGS.ROOT, id);

export const listRentalRates = () => list<IRentalRate>(API_ENDPOINTS.RENTAL_RATES.ROOT);
export const createRentalRate = (payload: IRentalRatePayload) =>
    create<IRentalRate>(API_ENDPOINTS.RENTAL_RATES.ROOT, payload);
export const updateRentalRate = (id: number, payload: IRentalRatePayload) =>
    update<IRentalRate>(API_ENDPOINTS.RENTAL_RATES.ROOT, id, payload);
export const deleteRentalRate = (id: number) => remove(API_ENDPOINTS.RENTAL_RATES.ROOT, id);
