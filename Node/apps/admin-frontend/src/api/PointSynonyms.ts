import axios from "axios";
import { API_ENDPOINTS } from "./ApiConfig";
import type { IPointSynonym, IPointSynonymPayload } from "@/interfaces/PointSynonym";

const root = API_ENDPOINTS.SYNONYMS.ROOT;
const resolveId = API_ENDPOINTS.SYNONYMS.byId;
const config = { withCredentials: true };
export const listPointSynonyms = async () => (await axios.get<IPointSynonym[]>(root, config)).data;

export const createPointSynonym = async (payload: IPointSynonymPayload) =>
    (await axios.post<IPointSynonym>(root, payload, config)).data;

export const updatePointSynonym = async (id: number, payload: IPointSynonymPayload) =>
    (await axios.put<IPointSynonym>(resolveId(id), payload, config)).data;

export const deletePointSynonym = async (id: number) => axios.delete(resolveId(id), config);
