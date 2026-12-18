export type SanctionsMode = "by_code" | "sanctioned" | "not_sanctioned" | "all";

export interface ICargoCodeCheck {
    code: string;
    name: string | null;
    sanctioned: boolean | null;
    guard_required: boolean | null;
}

export interface ICargoCheckResult {
    sanctions_status: string;
    sanctions_manual: boolean;
    guard_status: string;
    assumption_value: number | null;
    assumption_currency: string | null;
    codes: ICargoCodeCheck[];
}
