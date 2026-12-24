export const API_ENDPOINTS = {
    AUTH: {
        LOGIN: "/api/user/login",
        LOGOUT: "/api/user/logout",
        REFRESH: "/api/user/token/refresh",
        ME: "/api/user/me",
    },
    DATA: {
        UPDATE_FROM_GSHEETS: "/admin/api/data/update-from-gsheets",
        DB: "/admin/api/db/data",
    },
    DEMO_GUESTS: {
        ROOT: "/admin/api/demo-guests",
        byId: (id: number) => `/admin/api/demo-guests/${id}`,
    },
    SETTINGS: {
        ROOT: "/admin/api/db/settings",
        byId: (id: number) => `/admin/api/db/settings/${id}`,
    },
    SYNONYMS: {
        ROOT: "/admin/api/db/point-synonyms",
        byId: (id: number) => `/admin/api/db/point-synonyms/${id}`,
    },
    CONTAINERS: {
        ROOT: "/admin/api/db/containers",
        byId: (id: number) => `/admin/api/db/containers/${id}`,
    },
    ALT_PORTS: {
        ROOT: "/admin/api/db/alternative-ports",
        byId: (id: number) => `/admin/api/db/alternative-ports/${id}`,
    },
    CARGO_SANCTIONS: {
        ROOT: "/admin/api/db/cargo-sanctions",
        byId: (id: number) => `/admin/api/db/cargo-sanctions/${id}`,
    },
    CARGO_GUARDS: {
        ROOT: "/admin/api/db/cargo-guards",
        byId: (id: number) => `/admin/api/db/cargo-guards/${id}`,
    },
    CARGO_MAPPINGS: {
        ROOT: "/admin/api/db/cargo-code-mappings",
        byId: (id: number) => `/admin/api/db/cargo-code-mappings/${id}`,
    },
    RENTAL_RATES: {
        ROOT: "/admin/api/db/rental-rates",
        byId: (id: number) => `/admin/api/db/rental-rates/${id}`,
    },
    POINTS: {
        ROOT: "/admin/api/db/points",
    },
    CACHE_POLICIES: {
        ROOT: "/admin/api/cache/policies",
        byId: (id: number) => `/admin/api/cache/policies/${id}`,
        invalidate: () => "/admin/api/cache/policies/invalidate",
        invalidateById: (id: number) =>
            `/admin/api/cache/policies/${id}/invalidate`,
    },
};
