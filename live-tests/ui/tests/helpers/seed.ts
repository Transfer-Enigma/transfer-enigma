import { APIRequestContext, request } from "@playwright/test";

export interface SeededEntity {
    id: number;
}

export interface SeededData {
    suffix: string;
    company: SeededEntity & { name: string };
    startPoint: SeededEntity & { city: string; RU_city: string; country: string; RU_country: string };
    endPoint: SeededEntity & { city: string; RU_city: string; country: string; RU_country: string };
    container: SeededEntity & { name: string };
    service: SeededEntity & { name: string };
    routeSegment: SeededEntity;
    mergeRouteSegment: SeededEntity;
    dropOff: SeededEntity;
    demoGuest: SeededEntity & { uid: string };
    foldPoint: SeededEntity & { city: string };
    searchSynonym: SeededEntity & { alias: string };
    mergeSynonym: SeededEntity;
}

export interface SeededFixture {
    data: SeededData;
    cleanup: () => Promise<void>;
}

export const adminCredentials = {
    login: process.env.ADMIN_LOGIN ?? "admin",
    password: process.env.ADMIN_PASSWORD ?? "admin",
};

function uniqueSuffix(): string {
    return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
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

export async function seedLiveData(baseURL: string): Promise<SeededFixture> {
    const api = await request.newContext({ baseURL, timeout: 60_000 });
    const suffix = uniqueSuffix();

    try {
        const loginResponse = await api.post("/api/user/login", {
            data: adminCredentials,
        });
        if (!loginResponse.ok()) {
            throw new Error(`Admin login failed: ${loginResponse.status()} ${await loginResponse.text()}`);
        }

        const company = await createEntity(api, "/admin/api/db/companies", {
            name: `UI Live Company ${suffix}`,
        });
        const startPoint = await createEntity(api, "/admin/api/db/points", {
            city: `UI Start ${suffix}`,
            country: "Startland",
            RU_city: `UI Start ${suffix} RU`,
            RU_country: "Startland Ru",
        });
        const endPoint = await createEntity(api, "/admin/api/db/points", {
            city: `UI End ${suffix}`,
            country: "Endland",
            RU_city: `UI End ${suffix} RU`,
            RU_country: "Endland Ru",
        });
        const container = await createEntity(api, "/admin/api/db/containers", {
            size: 20,
            weight_from: 1,
            weight_to: 30,
            name: `UI 20DC ${suffix}`,
            type: "DC",
        });
        const service = await createEntity(api, "/admin/api/db/services", {
            name: `UI Live Service ${suffix}`,
            internal_name: `ui_live_service_${suffix}`,
            description: "UI live test service",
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
            comment: `UI live route ${suffix}`,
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
            uid: `ui-guest-${suffix}`,
            sea_profit: 0,
            sea_profit_currency: "USD",
            rail_profit: 0,
            rail_profit_currency: "USD",
        });
        const foldPoint = await createEntity(api, "/admin/api/db/points", {
            city: `UI Fold ${suffix}`,
            country: "Foldland",
            RU_city: `UI Fold ${suffix} RU`,
            RU_country: "Foldland Ru",
        });
        const mergeRouteSegment = await createEntity(api, "/admin/api/db/route-segments", {
            company_id: company.id,
            start_point_id: foldPoint.id,
            end_point_id: endPoint.id,
            dropp_off_point_id: null,
            effective_from: "2030-01-01",
            effective_to: "2030-12-31",
            comment: `UI fold route ${suffix}`,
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
            synonyms: [`UI Alias ${suffix}`],
            apply_mode: "SEARCH",
        });
        const mergeSynonym = await createEntity(api, "/admin/api/db/point-synonyms", {
            lang: "EN",
            origin: String(startPoint.city),
            synonyms: [String(foldPoint.city)],
            apply_mode: "SEARCH_MERGE",
        });

        const data: SeededData = {
            suffix,
            company: { id: Number(company.id), name: String(company.name) },
            startPoint: {
                id: Number(startPoint.id),
                city: String(startPoint.city),
                RU_city: String(startPoint.RU_city),
                country: String(startPoint.country),
                RU_country: String(startPoint.RU_country),
            },
            endPoint: {
                id: Number(endPoint.id),
                city: String(endPoint.city),
                RU_city: String(endPoint.RU_city),
                country: String(endPoint.country),
                RU_country: String(endPoint.RU_country),
            },
            container: { id: Number(container.id), name: String(container.name) },
            service: { id: Number(service.id), name: String(service.name) },
            routeSegment: { id: Number(routeSegment.id) },
            mergeRouteSegment: { id: Number(mergeRouteSegment.id) },
            dropOff: { id: Number(dropOff.id) },
            demoGuest: { id: Number(demoGuest.id), uid: String(demoGuest.uid) },
            foldPoint: { id: Number(foldPoint.id), city: String(foldPoint.city) },
            searchSynonym: { id: Number(searchSynonym.id), alias: `UI Alias ${suffix}` },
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
