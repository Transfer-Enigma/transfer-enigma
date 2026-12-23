import { API_ENDPOINTS } from "./ApiConfig";
import type { IPermissionCatalogItem, IRole, IRolePayload } from "@/interfaces/Role";
import axios from "axios";

export const listRoles = async (): Promise<IRole[]> =>
    (await axios.get(API_ENDPOINTS.ROLES.ROOT, { withCredentials: true })).data;

export const listPermissionCatalog = async (): Promise<IPermissionCatalogItem[]> =>
    (await axios.get(API_ENDPOINTS.ROLES.permissions, { withCredentials: true })).data;

export const createRole = async (payload: IRolePayload): Promise<IRole> =>
    (await axios.post(API_ENDPOINTS.ROLES.ROOT, payload, { withCredentials: true })).data;

export const updateRole = async (id: number, payload: Partial<IRolePayload>): Promise<IRole> =>
    (await axios.patch(API_ENDPOINTS.ROLES.byId(id), payload, { withCredentials: true })).data;

export const deleteRole = async (id: number): Promise<void> =>
    await axios.delete(API_ENDPOINTS.ROLES.byId(id), { withCredentials: true });
