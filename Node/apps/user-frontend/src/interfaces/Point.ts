import type { IdType } from "@/interfaces/EntityWithId";
import type { ICompany } from "./Company";

export type IdIsExternal = { id: IdType, isExternal: boolean };

export interface IPointIds {
    ids: number[];
    external_ids: string[];
}

export interface IPoint extends IPointIds {
    translates: Record<string, ITranslatePoint>;
    ports: IPort[];
    companies: ICompany[];
    /** Canonical origin of the SEARCH_MERGE rules that folded this point, by rule language. */
    origin: Record<string, string>;
    /** Plain names this point was folded from, by rule language (no port suffix). */
    synonyms: Record<string, string[]>;
}

export interface IPort extends IPointIds {
    translates: Record<string, ITranslatePort>;
    companies: ICompany[];
}

export interface ITranslatePoint {
    name: string;
    country: string;
}

export interface ITranslatePort {
    name: string;
}
