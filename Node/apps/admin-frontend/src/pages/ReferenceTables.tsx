import {
    createAlternativePort,
    createCargoCodeMapping,
    createCargoGuard,
    createCargoSanction,
    createRentalRate,
    deleteAlternativePort,
    deleteCargoCodeMapping,
    deleteCargoGuard,
    deleteCargoSanction,
    deleteRentalRate,
    listAlternativePorts,
    listCargoCodeMappings,
    listCargoGuards,
    listCargoSanctions,
    listContainers,
    listPoints,
    listRentalRates,
    updateAlternativePort,
    updateCargoCodeMapping,
    updateCargoGuard,
    updateCargoSanction,
    updateRentalRate,
} from "@/api/ReferenceTables";
import type {
    IAlternativePort,
    ICargoCodeMapping,
    ICargoGuard,
    ICargoSanction,
    IContainerOption,
    IPointOption,
    IRentalRate,
} from "@/interfaces/ReferenceTables";
import { FormEvent, ReactNode, useCallback, useEffect, useState } from "react";

function errorText(e: unknown, fallback: string): string {
    const err = e as { response?: { status?: number; data?: { detail?: unknown } }; message?: string };
    const detail = err?.response?.data?.detail;
    if (typeof detail === "string" && detail)
        return `Ошибка ${err.response?.status ?? ""}: ${detail}`.trim();
    return err?.message || fallback;
}

function useReferenceList<T>(loadFn: () => Promise<T[]>, fallback: string) {
    const [ items, setItems ] = useState<T[]>([]);
    const [ loading, setLoading ] = useState(false);
    const [ error, setError ] = useState<string | null>(null);

    const reload = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            setItems(await loadFn());
        } catch (e) {
            setError(errorText(e, fallback));
        } finally {
            setLoading(false);
        }
    }, [ loadFn, fallback ]);

    useEffect(() => { void reload(); }, [ reload ]);
    return { items, setItems, loading, error, setError, reload };
}

function pointLabel(point: IPointOption | undefined): string {
    return point ? (point.RU_city || point.city) : "—";
}

function PointSelect(props: { points: IPointOption[]; value: string; onChange: (value: string) => void; label: string }) {
    return <label>{props.label}
        <select required value={ props.value } onChange={ e => props.onChange(e.target.value) }>
            <option value="" disabled>Выберите точку</option>
            {props.points.map(point => <option key={ point.id } value={ point.id }>{pointLabel(point)} ({point.city})</option>)}
        </select>
    </label>;
}

function Section(props: { title: string; error: string | null; loading: boolean; children: ReactNode }) {
    return <section style={ { marginBottom: "2.5rem" } }>
        <h2>{props.title}</h2>
        {props.loading && <p>Загрузка…</p>}
        {props.error && <div className="message error">{props.error}</div>}
        {props.children}
    </section>;
}

function AlternativePortsSection(props: { points: IPointOption[] }) {
    const { items, setItems, loading, error, setError, reload } = useReferenceList(listAlternativePorts, "Не удалось загрузить альтернативные порты");
    const [ form, setForm ] = useState({ point_id: "", alternative_point_id: "" });
    const [ editingId, setEditingId ] = useState<number | null>(null);
    const pointsById = new Map(props.points.map(p => [ p.id, p ]));

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        try {
            const payload = { point_id: Number(form.point_id), alternative_point_id: Number(form.alternative_point_id) };
            if (editingId)
                await updateAlternativePort(editingId, payload);
            else
                await createAlternativePort(payload);
            setEditingId(null);
            setForm({ point_id: "", alternative_point_id: "" });
            await reload();
        } catch (e) {
            setError(errorText(e, "Не удалось сохранить ссылку"));
        }
    };

    const remove = async (item: IAlternativePort) => {
        if (!window.confirm("Удалить ссылку на альтернативный порт?")) return;
        try {
            await deleteAlternativePort(item.id);
            setItems(prev => prev.filter(i => i.id !== item.id));
        } catch (e) {
            setError(errorText(e, "Не удалось удалить ссылку"));
        }
    };

    return <Section title="Альтернативные порты" error={ error } loading={ loading }>
        <form className="button-group" onSubmit={ submit }>
            <PointSelect label="Запрошенный порт" points={ props.points } value={ form.point_id } onChange={ v => setForm({ ...form, point_id: v }) } />
            <PointSelect label="Альтернативный порт" points={ props.points } value={ form.alternative_point_id } onChange={ v => setForm({ ...form, alternative_point_id: v }) } />
            <button type="submit">{editingId ? "Сохранить" : "Добавить"}</button>
            {editingId !== null && <button type="button" onClick={ () => { setEditingId(null); setForm({ point_id: "", alternative_point_id: "" }); } }>Отмена</button>}
        </form>
        <table><thead><tr><th>Запрошенный порт</th><th>Альтернативный порт</th><th></th></tr></thead>
            <tbody>
                {items.map(item => <tr key={ item.id }>
                    <td>{pointLabel(pointsById.get(item.point_id))}</td>
                    <td>{pointLabel(pointsById.get(item.alternative_point_id))}</td>
                    <td>
                        <button type="button" onClick={ () => { setEditingId(item.id); setForm({ point_id: String(item.point_id), alternative_point_id: String(item.alternative_point_id) }); } }>Изменить</button>
                        <button type="button" onClick={ () => void remove(item) }>Удалить</button>
                    </td>
                </tr>)}
                {!loading && items.length === 0 && <tr><td colSpan={ 3 }>Пока нет ссылок</td></tr>}
            </tbody>
        </table>
    </Section>;
}

type CargoSectionProps<T extends { id: number }> = {
    title: string;
    load: () => Promise<T[]>;
    create: (payload: never) => Promise<T>;
    update: (id: number, payload: never) => Promise<T>;
    remove: (id: number) => Promise<void>;
    blank: Record<string, string>;
    toForm: (item: T) => Record<string, string>;
    toPayload: (form: Record<string, string>) => unknown;
    columns: string[];
    renderRow: (item: T) => ReactNode[];
    fields: ReactNode;
    form: Record<string, string>;
    setForm: (form: Record<string, string>) => void;
};

function CargoSection<T extends { id: number }>(props: CargoSectionProps<T>) {
    const { items, setItems, loading, error, setError, reload } = useReferenceList(props.load, `Не удалось загрузить: ${props.title.toLowerCase()}`);
    const [ editingId, setEditingId ] = useState<number | null>(null);

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        try {
            const payload = props.toPayload(props.form) as never;
            if (editingId)
                await props.update(editingId, payload);
            else
                await props.create(payload);
            setEditingId(null);
            props.setForm(props.blank);
            await reload();
        } catch (e) {
            setError(errorText(e, "Не удалось сохранить запись"));
        }
    };

    const remove = async (item: T) => {
        if (!window.confirm("Удалить запись?")) return;
        try {
            await props.remove(item.id);
            setItems(prev => prev.filter(i => i.id !== item.id));
            if (editingId === item.id) {
                setEditingId(null);
                props.setForm(props.blank);
            }
        } catch (e) {
            setError(errorText(e, "Не удалось удалить запись"));
        }
    };

    return <Section title={ props.title } error={ error } loading={ loading }>
        <form className="button-group" onSubmit={ submit }>
            {props.fields}
            <button type="submit">{editingId ? "Сохранить" : "Добавить"}</button>
            {editingId !== null && <button type="button" onClick={ () => { setEditingId(null); props.setForm(props.blank); } }>Отмена</button>}
        </form>
        <table><thead><tr>{props.columns.map(c => <th key={ c }>{c}</th>)}<th></th></tr></thead>
            <tbody>
                {items.map(item => <tr key={ item.id }>
                    {props.renderRow(item).map((cell, i) => <td key={ i }>{cell}</td>)}
                    <td>
                        <button type="button" onClick={ () => { setEditingId(item.id); props.setForm(props.toForm(item)); } }>Изменить</button>
                        <button type="button" onClick={ () => void remove(item) }>Удалить</button>
                    </td>
                </tr>)}
                {!loading && items.length === 0 && <tr><td colSpan={ props.columns.length + 1 }>Пока пусто</td></tr>}
            </tbody>
        </table>
    </Section>;
}

const optionalNumber = (value: string) => value.trim() === "" ? null : Number(value);
const optionalText = (value: string) => value.trim() === "" ? null : value.trim();

function CargoSanctionsSection() {
    const [ form, setForm ] = useState<Record<string, string>>({ code: "", sanctioned: "true", price_threshold: "", threshold_currency: "", description: "" });
    return <CargoSection<ICargoSanction>
        title="Санкции по кодам ТН ВЭД"
        load={ listCargoSanctions }
        create={ createCargoSanction }
        update={ updateCargoSanction }
        remove={ deleteCargoSanction }
        blank={ { code: "", sanctioned: "true", price_threshold: "", threshold_currency: "", description: "" } }
        form={ form } setForm={ setForm }
        toForm={ item => ({
            code: item.code,
            sanctioned: String(item.sanctioned),
            price_threshold: item.price_threshold === null ? "" : String(item.price_threshold),
            threshold_currency: item.threshold_currency ?? "",
            description: item.description ?? "",
        }) }
        toPayload={ f => ({
            code: f.code.trim(),
            sanctioned: f.sanctioned === "true",
            price_threshold: optionalNumber(f.price_threshold),
            threshold_currency: optionalText(f.threshold_currency),
            description: optionalText(f.description),
        }) }
        columns={ [ "Код", "Санкционный", "Порог цены", "Описание" ] }
        renderRow={ item => [
            item.code,
            item.sanctioned ? "да" : "нет",
            item.price_threshold === null ? "—" : `${item.price_threshold} ${item.threshold_currency ?? ""}`,
            item.description ?? "—",
        ] }
        fields={ <>
            <label>Код (префикс)<input required value={ form.code } onChange={ e => setForm({ ...form, code: e.target.value }) } /></label>
            <label>Санкционный<select value={ form.sanctioned } onChange={ e => setForm({ ...form, sanctioned: e.target.value }) }><option value="true">да</option><option value="false">нет</option></select></label>
            <label>Порог цены (если ограничение выше порога)<input type="number" step="0.01" value={ form.price_threshold } onChange={ e => setForm({ ...form, price_threshold: e.target.value }) } /></label>
            <label>Валюта порога<input value={ form.threshold_currency } onChange={ e => setForm({ ...form, threshold_currency: e.target.value }) } /></label>
            <label>Описание<input value={ form.description } onChange={ e => setForm({ ...form, description: e.target.value }) } /></label>
        </> }
    />;
}

function CargoGuardsSection() {
    const [ form, setForm ] = useState<Record<string, string>>({ code: "", guard_required: "true", description: "" });
    return <CargoSection<ICargoGuard>
        title="Охрана по кодам ТН ВЭД"
        load={ listCargoGuards }
        create={ createCargoGuard }
        update={ updateCargoGuard }
        remove={ deleteCargoGuard }
        blank={ { code: "", guard_required: "true", description: "" } }
        form={ form } setForm={ setForm }
        toForm={ item => ({ code: item.code, guard_required: String(item.guard_required), description: item.description ?? "" }) }
        toPayload={ f => ({ code: f.code.trim(), guard_required: f.guard_required === "true", description: optionalText(f.description) }) }
        columns={ [ "Код", "Требуется охрана", "Описание" ] }
        renderRow={ item => [ item.code, item.guard_required ? "да" : "нет", item.description ?? "—" ] }
        fields={ <>
            <label>Код (префикс)<input required value={ form.code } onChange={ e => setForm({ ...form, code: e.target.value }) } /></label>
            <label>Требуется охрана<select value={ form.guard_required } onChange={ e => setForm({ ...form, guard_required: e.target.value }) }><option value="true">да</option><option value="false">нет</option></select></label>
            <label>Описание<input value={ form.description } onChange={ e => setForm({ ...form, description: e.target.value }) } /></label>
        </> }
    />;
}

function CargoMappingsSection() {
    const [ form, setForm ] = useState<Record<string, string>>({ code: "", name: "" });
    return <CargoSection<ICargoCodeMapping>
        title="Наименования кодов ТН ВЭД"
        load={ listCargoCodeMappings }
        create={ createCargoCodeMapping }
        update={ updateCargoCodeMapping }
        remove={ deleteCargoCodeMapping }
        blank={ { code: "", name: "" } }
        form={ form } setForm={ setForm }
        toForm={ item => ({ code: item.code, name: item.name }) }
        toPayload={ f => ({ code: f.code.trim(), name: f.name.trim() }) }
        columns={ [ "Код", "Наименование" ] }
        renderRow={ item => [ item.code, item.name ] }
        fields={ <>
            <label>Код (префикс)<input required value={ form.code } onChange={ e => setForm({ ...form, code: e.target.value }) } /></label>
            <label>Наименование<input required value={ form.name } onChange={ e => setForm({ ...form, name: e.target.value }) } /></label>
        </> }
    />;
}

const rentalBlank: Record<string, string> = {
    pickup_point_id: "", return_point_id: "", container_id: "",
    price: "", currency: "", conversation_percents: "",
    deposit_value: "", deposit_currency: "",
    free_days: "", daily_rate: "", daily_currency: "",
    effective_from: "", effective_to: "",
};

function RentalRatesSection(props: { points: IPointOption[]; containers: IContainerOption[] }) {
    const [ form, setForm ] = useState<Record<string, string>>(rentalBlank);
    const pointsById = new Map(props.points.map(p => [ p.id, p ]));
    const containersById = new Map(props.containers.map(c => [ c.id, c ]));

    return <CargoSection<IRentalRate>
        title="Аренда SOC"
        load={ listRentalRates }
        create={ createRentalRate }
        update={ updateRentalRate }
        remove={ deleteRentalRate }
        blank={ rentalBlank }
        form={ form } setForm={ setForm }
        toForm={ item => ({
            pickup_point_id: String(item.pickup_point_id),
            return_point_id: String(item.return_point_id),
            container_id: String(item.container_id),
            price: item.price === null ? "" : String(item.price),
            currency: item.currency ?? "",
            conversation_percents: item.conversation_percents === null ? "" : String(item.conversation_percents),
            deposit_value: item.deposit_value === null ? "" : String(item.deposit_value),
            deposit_currency: item.deposit_currency ?? "",
            free_days: item.free_days === null ? "" : String(item.free_days),
            daily_rate: item.daily_rate === null ? "" : String(item.daily_rate),
            daily_currency: item.daily_currency ?? "",
            effective_from: item.effective_from,
            effective_to: item.effective_to,
        }) }
        toPayload={ f => ({
            pickup_point_id: Number(f.pickup_point_id),
            return_point_id: Number(f.return_point_id),
            container_id: Number(f.container_id),
            price: optionalNumber(f.price),
            currency: optionalText(f.currency),
            conversation_percents: optionalNumber(f.conversation_percents),
            deposit_value: optionalNumber(f.deposit_value),
            deposit_currency: optionalText(f.deposit_currency),
            free_days: f.free_days.trim() === "" ? null : Number(f.free_days),
            daily_rate: optionalNumber(f.daily_rate),
            daily_currency: optionalText(f.daily_currency),
            effective_from: f.effective_from,
            effective_to: f.effective_to,
        }) }
        columns={ [ "Выдача -> Возврат", "Контейнер", "Цена", "Залог", "Период" ] }
        renderRow={ item => [
            `${pointLabel(pointsById.get(item.pickup_point_id))} -> ${pointLabel(pointsById.get(item.return_point_id))}`,
            containersById.get(item.container_id)?.name ?? item.container_id,
            item.price === null ? "не уточнена" : `${item.price} ${item.currency ?? ""}`,
            item.deposit_value === null ? "—" : `${item.deposit_value} ${item.deposit_currency ?? ""}`,
            `${item.effective_from} — ${item.effective_to}`,
        ] }
        fields={ <>
            <PointSelect label="Точка выдачи" points={ props.points } value={ form.pickup_point_id } onChange={ v => setForm({ ...form, pickup_point_id: v }) } />
            <PointSelect label="Точка возврата" points={ props.points } value={ form.return_point_id } onChange={ v => setForm({ ...form, return_point_id: v }) } />
            <label>Контейнер<select required value={ form.container_id } onChange={ e => setForm({ ...form, container_id: e.target.value }) }>
                <option value="" disabled>Выберите контейнер</option>
                {props.containers.map(c => <option key={ c.id } value={ c.id }>{c.name}</option>)}
            </select></label>
            <label>Цена аренды<input type="number" step="0.01" value={ form.price } onChange={ e => setForm({ ...form, price: e.target.value }) } /></label>
            <label>Валюта<input value={ form.currency } onChange={ e => setForm({ ...form, currency: e.target.value }) } /></label>
            <label>% конвертации (пусто = правило 3%)<input type="number" step="0.01" value={ form.conversation_percents } onChange={ e => setForm({ ...form, conversation_percents: e.target.value }) } /></label>
            <label>Залог<input type="number" step="0.01" value={ form.deposit_value } onChange={ e => setForm({ ...form, deposit_value: e.target.value }) } /></label>
            <label>Валюта залога<input value={ form.deposit_currency } onChange={ e => setForm({ ...form, deposit_currency: e.target.value }) } /></label>
            <label>Бесплатных дней<input type="number" min="0" step="1" value={ form.free_days } onChange={ e => setForm({ ...form, free_days: e.target.value }) } /></label>
            <label>Ставка за день<input type="number" step="0.01" value={ form.daily_rate } onChange={ e => setForm({ ...form, daily_rate: e.target.value }) } /></label>
            <label>Валюта ставки<input value={ form.daily_currency } onChange={ e => setForm({ ...form, daily_currency: e.target.value }) } /></label>
            <label>Действует с<input required type="date" value={ form.effective_from } onChange={ e => setForm({ ...form, effective_from: e.target.value }) } /></label>
            <label>Действует по<input required type="date" value={ form.effective_to } onChange={ e => setForm({ ...form, effective_to: e.target.value }) } /></label>
        </> }
    />;
}

export default function ReferenceTables() {
    const [ points, setPoints ] = useState<IPointOption[]>([]);
    const [ containers, setContainers ] = useState<IContainerOption[]>([]);

    useEffect(() => {
        void listPoints().then(setPoints).catch(() => setPoints([]));
        void listContainers().then(setContainers).catch(() => setContainers([]));
    }, []);

    return <div className="data-import-page">
        <h1>Справочники расчёта</h1>
        <AlternativePortsSection points={ points } />
        <CargoSanctionsSection />
        <CargoGuardsSection />
        <CargoMappingsSection />
        <RentalRatesSection points={ points } containers={ containers } />
    </div>;
}
