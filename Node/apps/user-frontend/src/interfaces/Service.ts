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
}
