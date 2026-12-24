import { fetchAsJSON } from "@/helpers/requests";

import type { IContainerCatalog } from "@/interfaces/Container";

export async function getContainers(): Promise<IContainerCatalog[]> {
    return (await fetchAsJSON("/api/v3/containers")) as IContainerCatalog[];
}
