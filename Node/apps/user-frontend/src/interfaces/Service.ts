export interface IService {
    segment_id: string | number;
    name: string;
    description: string;
    currency: string | null;
    price: number | null;
    checked: boolean;
    mandatory: boolean;
    included?: boolean;
    conversation_percents?: number;
    vat_included?: boolean | null;
    estimated?: boolean;
    estimate_source_segment_id?: number | null;
    estimate_source_label?: string | null;
}
