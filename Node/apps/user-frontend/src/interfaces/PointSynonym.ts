export type PointSynonymLang = "RU" | "EN";

export interface IPointSynonym {
    lang: PointSynonymLang;
    origin: string;
    synonyms: string[];
}
