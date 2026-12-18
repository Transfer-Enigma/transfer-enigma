import { fetchAsJSON } from "@/helpers/requests";

import type { ICargoCheckResult, SanctionsMode } from "@/interfaces/Cargo";

export function parseCargoCodes(text: string | undefined): string[] {
    if (!text)
        return [];
    return text
        .split(/[,\s;]+/)
        .map((part) => part.trim())
        .filter(Boolean);
}

export async function checkCargoCodes(codes: string[], mode: SanctionsMode): Promise<ICargoCheckResult> {
    const params = new URLSearchParams({
        codes: codes.join(","),
        mode,
    });
    return (await fetchAsJSON(`/api/v2/cargo/check?${params}`)) as ICargoCheckResult;
}

export interface StatusBadge {
    className: string;
    text: string;
}

export function sanctionsBadge(check: ICargoCheckResult): StatusBadge {
    const manualSuffix = check.sanctions_manual ? " (вручную)" : "";
    switch (check.sanctions_status) {
        case "sanctioned":
            return { className: "text-bg-danger", text: `Санкционный${manualSuffix}` };
        case "not_sanctioned":
            return { className: "text-bg-success", text: `Несанкционный${manualSuffix}` };
        case "not_checked":
            return { className: "text-bg-secondary", text: "Санкции не проверялись" };
        default:
            return { className: "text-bg-warning", text: "Требуется проверка по санкциям" };
    }
}

export function guardBadge(check: ICargoCheckResult): StatusBadge {
    switch (check.guard_status) {
        case "required":
            return { className: "text-bg-danger", text: "Требуется охрана" };
        case "not_required":
            return { className: "text-bg-success", text: "Охрана не требуется" };
        default:
            return { className: "text-bg-warning", text: "Охрана: требуется уточнение" };
    }
}
