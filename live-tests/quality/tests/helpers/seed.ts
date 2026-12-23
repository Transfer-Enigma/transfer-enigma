import { APIRequestContext, request } from "@playwright/test";

export interface QualitySeededData {
    suffix: string;
    company: { id: number; name: string };
    startPoint: { id: number; city: string; RU_city: string };
    endPoint: { id: number; city: string; RU_city: string };
    container: { id: number; name: string };
    service: { id: number; name: string };
    routeSegment: { id: number };
    mergeRouteSegment: { id: number };
    dropOff: { id: number };
    demoGuest: { id: number; uid: string };
    foldPoint: { id: number; city: string };
    searchSynonym: { id: number; alias: string };
    mergeSynonym: { id: number };
}

export interface QualitySeed {
    data: QualitySeededData;
    cleanup: () => Promise<void>;
}

export const adminCredentials = {
    login: process.env.ADMIN_LOGIN ?? "admin",
    password: process.env.ADMIN_PASSWORD ?? "admin",
};

function uniqueSuffix(): string {
    return `q${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
}

async function createEntity(
    api: APIRequestContext,
    path: string,
    payload: Record<string, unknown>,
): Promise<Record<string, unknown>> {
    const response = await api.post(path, { data: payload });
    if (!response.ok()) {
        throw new Error(`POST ${path} failed: ${response.status()} ${await response.text()}`);
    }
    return await response.json() as Record<string, unknown>;
}

export async function seedQualityData(baseURL: string): Promise<QualitySeed> {
    const api = await request.newContext({ baseURL, timeout: 60_000 });
    const suffix = uniqueSuffix();

    try {
        const loginResponse = await api.post("/api/user/login", { data: adminCredentials });
        if (!loginResponse.ok()) {
            throw new Error(`Admin login failed: ${loginResponse.status()} ${await loginResponse.text()}`);
        }

        const company = await createEntity(api, "/admin/api/db/companies", {
            name: `Quality Company ${suffix}`,
        });
        const startPoint = await createEntity(api, "/admin/api/db/points", {
            city: `Quality Start ${suffix}`,
            country: "Startland",
            RU_city: `Quality Start ${suffix} RU`,
            RU_country: "Startland Ru",
        });
        const endPoint = await createEntity(api, "/admin/api/db/points", {
            city: `Quality End ${suffix}`,
            country: "Endland",
            RU_city: `Quality End ${suffix} RU`,
            RU_country: "Endland Ru",
        });
        const container = await createEntity(api, "/admin/api/db/containers", {
            size: 20,
            weight_from: 1,
            weight_to: 30,
            name: `Quality 20DC ${suffix}`,
            type: "DC",
        });
        const service = await createEntity(api, "/admin/api/db/services", {
            name: `Quality Service ${suffix}`,
            internal_name: `quality_service_${suffix}`,
            description: "Quality test service",
            hint: null,
            mandatory: false,
            default: true,
        });
        const routeSegment = await createEntity(api, "/admin/api/db/route-segments", {
            company_id: company.id,
            start_point_id: startPoint.id,
            end_point_id: endPoint.id,
            dropp_off_point_id: null,
            effective_from: "2030-01-01",
            effective_to: "2030-12-31",
            comment: `Quality route ${suffix}`,
            timetable: "daily",
            is_through: true,
            type: "SEA",
            container_transfer_terms: "FIFO",
            container_shipment_terms: "FOR",
            container_owner: "COC",
            prices: [
                {
                    container_id: container.id,
                    value: 1000.0,
                    currency: "USD",
                    conversation_percents: 0,
                },
            ],
            services: [
                {
                    service_id: service.id,
                    container_id: container.id,
                    currency: "USD",
                    price: 100.0,
                },
            ],
        });
        const dropOff = await createEntity(api, "/admin/api/db/drop-off", {
            container_id: container.id,
            company_id: company.id,
            start_point_id: startPoint.id,
            end_point_id: endPoint.id,
            effective_from: "2030-01-01",
            effective_to: "2030-12-31",
            price: 50.0,
            conversation_percents: 0,
            currency: "USD",
        });
        const demoGuest = await createEntity(api, "/admin/api/demo-guests", {
            uid: `quality-guest-${suffix}`,
            sea_profit: 0,
            sea_profit_currency: "USD",
            rail_profit: 0,
            rail_profit_currency: "USD",
        });
        const foldPoint = await createEntity(api, "/admin/api/db/points", {
            city: `Quality Fold ${suffix}`,
            country: "Foldland",
            RU_city: `Quality Fold ${suffix} RU`,
            RU_country: "Foldland Ru",
        });
        const mergeRouteSegment = await createEntity(api, "/admin/api/db/route-segments", {
            company_id: company.id,
            start_point_id: foldPoint.id,
            end_point_id: endPoint.id,
            dropp_off_point_id: null,
            effective_from: "2030-01-01",
            effective_to: "2030-12-31",
            comment: `Quality fold route ${suffix}`,
            timetable: "daily",
            is_through: true,
            type: "SEA",
            container_transfer_terms: "FIFO",
            container_shipment_terms: "FOR",
            container_owner: "COC",
            prices: [
                {
                    container_id: container.id,
                    value: 700.0,
                    currency: "USD",
                    conversation_percents: 0,
                },
            ],
            services: [],
        });
        const searchSynonym = await createEntity(api, "/admin/api/db/point-synonyms", {
            lang: "EN",
            origin: String(startPoint.city),
            synonyms: [`Quality Alias ${suffix}`],
            apply_mode: "SEARCH",
        });
        const mergeSynonym = await createEntity(api, "/admin/api/db/point-synonyms", {
            lang: "EN",
            origin: String(startPoint.city),
            synonyms: [String(foldPoint.city)],
            apply_mode: "SEARCH_MERGE",
        });

        const data: QualitySeededData = {
            suffix,
            company: { id: Number(company.id), name: String(company.name) },
            startPoint: {
                id: Number(startPoint.id),
                city: String(startPoint.city),
                RU_city: String(startPoint.RU_city),
            },
            endPoint: {
                id: Number(endPoint.id),
                city: String(endPoint.city),
                RU_city: String(endPoint.RU_city),
            },
            container: { id: Number(container.id), name: String(container.name) },
            service: { id: Number(service.id), name: String(service.name) },
            routeSegment: { id: Number(routeSegment.id) },
            mergeRouteSegment: { id: Number(mergeRouteSegment.id) },
            dropOff: { id: Number(dropOff.id) },
            demoGuest: { id: Number(demoGuest.id), uid: String(demoGuest.uid) },
            foldPoint: { id: Number(foldPoint.id), city: String(foldPoint.city) },
            searchSynonym: { id: Number(searchSynonym.id), alias: `Quality Alias ${suffix}` },
            mergeSynonym: { id: Number(mergeSynonym.id) },
        };

        const cleanup = async () => {
            const paths = [
                `/admin/api/db/point-synonyms/${data.searchSynonym.id}`,
                `/admin/api/db/point-synonyms/${data.mergeSynonym.id}`,
                `/admin/api/demo-guests/${data.demoGuest.id}`,
                `/admin/api/db/drop-off/${data.dropOff.id}`,
                `/admin/api/db/route-segments/${data.mergeRouteSegment.id}`,
                `/admin/api/db/route-segments/${data.routeSegment.id}`,
                `/admin/api/db/services/${data.service.id}`,
                `/admin/api/db/containers/${data.container.id}`,
                `/admin/api/db/points/${data.foldPoint.id}`,
                `/admin/api/db/points/${data.endPoint.id}`,
                `/admin/api/db/points/${data.startPoint.id}`,
                `/admin/api/db/companies/${data.company.id}`,
            ];
            for (const path of paths) {
                try {
                    await api.delete(path);
                } catch {
                    // Cleanup is best-effort.
                }
            }
            await api.dispose();
        };

        return { data, cleanup };
    } catch (error) {
        await api.dispose();
        throw error;
    }
}
