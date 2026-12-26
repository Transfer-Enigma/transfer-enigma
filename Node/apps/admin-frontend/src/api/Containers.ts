import axios from "axios";
import { API_ENDPOINTS } from "./ApiConfig";
import type { IContainer, IContainerPayload } from "@/interfaces/Container";

const root = API_ENDPOINTS.CONTAINERS.ROOT;
const resolveId = API_ENDPOINTS.CONTAINERS.byId;
const config = { withCredentials: true };
export const listContainers = async () => (await axios.get<IContainer[]>(root, config)).data;

export const createContainer = async (payload: IContainerPayload) =>
    (await axios.post<IContainer>(root, payload, config)).data;

export const updateContainer = async (id: number, payload: IContainerPayload) =>
    (await axios.put<IContainer>(resolveId(id), payload, config)).data;

export const deleteContainer = async (id: number) => axios.delete(resolveId(id), config);
