export interface IRole {
    id: number;
    slug: string;
    name: string;
    is_system: boolean;
    permissions: string[];
    user_count: number;
}

export interface IRolePayload {
    slug: string;
    name: string;
    permissions: string[];
}

export interface IPermissionCatalogItem {
    code: string;
    group: string;
    group_label: string;
    label: string;
}
