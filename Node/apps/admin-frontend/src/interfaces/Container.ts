export interface IContainer {
    id: number;
    size: number;
    type: string;
    weight_from: number;
    weight_to: number;
    name: string;
}
export type IContainerPayload = Omit<IContainer, "id">;
