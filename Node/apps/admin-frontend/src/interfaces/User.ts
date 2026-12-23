export type AuthMethod = "password" | "api_key";

export interface IUser {
    id: number;
    login: string;
    auth_method: AuthMethod;
    role_id: number;
    role_slug: string | null;
    role_name: string | null;
    is_active: boolean;
    api_key_hint: string | null;
    api_key_created_at: string | null;
}

export interface IUserWithApiKey extends IUser {
    api_key: string | null;
}

export interface IUserPayload {
    login: string;
    auth_method: AuthMethod;
    password?: string | null;
    role_id: number;
    is_active: boolean;
}

export interface IApiKeyResponse {
    api_key: string;
    api_key_hint: string;
    api_key_created_at: string;
}
