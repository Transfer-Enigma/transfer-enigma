import { API_ENDPOINTS } from "./ApiConfig";
import type { IApiKeyResponse, IUser, IUserPayload, IUserWithApiKey } from "@/interfaces/User";
import axios from "axios";

export const listUsers = async (): Promise<IUser[]> =>
    (await axios.get(API_ENDPOINTS.USERS.ROOT, { withCredentials: true })).data;

export const createUser = async (payload: IUserPayload): Promise<IUserWithApiKey> =>
    (await axios.post(API_ENDPOINTS.USERS.ROOT, payload, { withCredentials: true })).data;

export const updateUser = async (id: number, payload: Partial<IUserPayload>): Promise<IUserWithApiKey> =>
    (await axios.patch(API_ENDPOINTS.USERS.byId(id), payload, { withCredentials: true })).data;

export const rotateApiKey = async (id: number): Promise<IApiKeyResponse> =>
    (await axios.post(API_ENDPOINTS.USERS.rotateApiKey(id), null, { withCredentials: true })).data;

export const revokeApiKey = async (id: number): Promise<void> =>
    await axios.delete(API_ENDPOINTS.USERS.revokeApiKey(id), { withCredentials: true });
