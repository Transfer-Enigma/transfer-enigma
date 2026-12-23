export const ADMIN_PANEL_PERMISSIONS = [
    "data.read",
    "data.import",
    "db.dump",
    "db.load",
    "db.erase",
    "cache.read",
    "settings.read",
    "demo.read",
    "users.read",
    "roles.read",
] as const;

export const DATA_IMPORT_PERMISSIONS = [ "data.import", "db.dump", "db.load", "db.erase" ] as const;

export const ROUTES = {
    ROOT: import.meta.env.VITE_PUBLIC_URL || "/",
    LOGIN: `${import.meta.env.VITE_PUBLIC_URL || ""}/login`,
    DASHBOARD: `${import.meta.env.VITE_PUBLIC_URL || ""}/dashboard`,
    ROUTES_MANAGEMENT: `${import.meta.env.VITE_PUBLIC_URL || ""}/routes-management`,
    POINTS_MANAGEMENT: `${import.meta.env.VITE_PUBLIC_URL || ""}/points-management`,
    DATA_IMPORT: `${import.meta.env.VITE_PUBLIC_URL || ""}/data-import`,
    DEMO_GUESTS: `${import.meta.env.VITE_PUBLIC_URL || ""}/demo-guests`,
    SYNONYMS: `${import.meta.env.VITE_PUBLIC_URL || ""}/point-synonyms`,
    SETTINGS: `${import.meta.env.VITE_PUBLIC_URL || ""}/settings`,
    CACHE: `${import.meta.env.VITE_PUBLIC_URL || ""}/cache`,
    USERS: `${import.meta.env.VITE_PUBLIC_URL || ""}/users`,
    ROLES: `${import.meta.env.VITE_PUBLIC_URL || ""}/roles`,
    MAIN_SITE: import.meta.env.VITE_REACT_ROUTING_MAIN_SITE || "/",
};
