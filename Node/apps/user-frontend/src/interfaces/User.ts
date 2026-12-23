export interface ILoginCredentials {
    login: string;
    password: string;
}

export interface IUser {
    username: string;
    role?: string | null;
    role_name?: string | null;
    auth_method?: string | null;
    permissions?: string[];
}
