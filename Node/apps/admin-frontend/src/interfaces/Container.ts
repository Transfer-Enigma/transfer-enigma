export type ContainerType = "DC" | "HC";
export interface IContainer {
    id: number;
    size: number;
    type: ContainerType;
    weight_from: number;
    weight_to: number;
    name: string;
}
export type IContainerPayload = Omit<IContainer, "id">;
