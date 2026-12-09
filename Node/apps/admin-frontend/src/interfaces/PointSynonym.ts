export type PointSynonymLang = "RU" | "EN";
export type PointSynonymApplyMode = "LOAD" | "SEARCH";
export interface IPointSynonym {
    id: number;
    lang: PointSynonymLang;
    origin: string;
    synonyms: string[];
    apply_mode: PointSynonymApplyMode;
}
export type IPointSynonymPayload = Omit<IPointSynonym, "id">;
