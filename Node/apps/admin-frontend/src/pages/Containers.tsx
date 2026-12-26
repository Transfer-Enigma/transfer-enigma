import axios from "axios";
import { createContainer, deleteContainer, listContainers, updateContainer } from "@/api/Containers";
import type { IContainer, IContainerPayload } from "@/interfaces/Container";
import { FormEvent, useEffect, useRef, useState } from "react";

const blank: IContainerPayload = { size: 20, type: "DC", weight_from: 0, weight_to: 24, name: "" };

const FIELD_LABELS: Record<string, string> = {
    size: "Размер",
    type: "Тип",
    weight_from: "Вес от",
    weight_to: "Вес до",
    name: "Название",
};

function formatSaveError(e: unknown): string {
    if (!axios.isAxiosError(e))
        return (e as Error).message || "Не удалось сохранить запись";
    const status = e.response?.status;
    const detail: unknown = e.response?.data?.detail;
    if (status === 409)
        return "Контейнер с таким размером, типом и диапазоном веса уже существует.";
    if (status === 422 && Array.isArray(detail)) {
        const parts = (detail as { loc?: unknown[]; msg?: string }[]).map(item => {
            const field = Array.isArray(item?.loc) ? String(item.loc[item.loc.length - 1]) : "";
            const label = FIELD_LABELS[field];
            return label ? `${label}: ${item?.msg ?? "невалидное значение"}` : `${item?.msg ?? ""}`;
        }).filter(Boolean);
        return parts.length ? `Проверьте поля: ${parts.join("; ")}` : "Проверьте правильность заполнения полей.";
    }
    if (typeof detail === "string" && detail)
        return `Ошибка ${status}: ${detail}`;
    return status ? `Не удалось сохранить запись (ошибка ${status}).` : "Не удалось сохранить запись: нет связи с сервером.";
}

function formatDeleteError(e: unknown): string {
    if (axios.isAxiosError(e) && e.response?.status === 409)
        return "Нельзя удалить контейнер: он используется в ценах, сервисных ценах или дроп-оффах.";
    return "Не удалось удалить запись";
}

/** Mirror the container rules so common failures never reach the API. */
function validateContainer(payload: IContainerPayload): string | null {
    if (!Number.isInteger(payload.size) || payload.size <= 0)
        return "Размер должен быть положительным целым числом.";
    if (!Number.isFinite(payload.weight_from) || !Number.isFinite(payload.weight_to))
        return "Вес от и вес до должны быть числами.";
    if (payload.weight_from > payload.weight_to)
        return "Вес от не должен быть больше веса до.";
    if (!/^[A-Z0-9]{1,6}$/.test(payload.type.trim().toUpperCase()))
        return "Тип должен быть от 1 до 6 букв или цифр.";
    if (!payload.name)
        return "Название обязательно и не может состоять только из пробелов.";
    if (Array.from(payload.name).length > 30)
        return "Название длиннее 30 символов (после удаления краевых пробелов).";
    return null;
}

export default function Containers() {
    const [ items, setItems ] = useState<IContainer[]>([]);
    const [ form, setForm ] = useState(blank);
    const [ editing, setEditing ] = useState<number | null>(null);
    const [ error, setError ] = useState("");
    const [ loading, setLoading ] = useState(false);
    const [ loadFailed, setLoadFailed ] = useState(false);
    const [ saving, setSaving ] = useState(false);
    const [ deletingId, setDeletingId ] = useState<number | null>(null);

    const savingRef = useRef(false);
    const deletingRef = useRef(false);
    const loadSeq = useRef(0);

    // A failed refresh after a successful save must not be reported as a failed save.
    const load = async (afterSave = false) => {
        const seq = ++loadSeq.current;
        setLoading(true);
        try {
            const data = await listContainers();
            if (seq !== loadSeq.current) return;
            setItems(data);
            setError("");
            setLoadFailed(false);
        } catch {
            if (seq !== loadSeq.current) return;
            setLoadFailed(true);
            setError(afterSave ? "Сохранено, но список не обновился." : "Не удалось загрузить контейнеры.");
        } finally {
            if (seq === loadSeq.current) setLoading(false);
        }
    };

    useEffect(() => { void load(); }, []);

    const resetForm = () => {
        setEditing(null);
        setForm(blank);
        setError("");
    };
    const submit = async (event: FormEvent) => {
        event.preventDefault();
        // submit/delete interlock
        if (savingRef.current || deletingRef.current) return;

        const payload = { ...form, name: form.name.trim(), type: form.type.trim().toUpperCase() };

        const validationError = validateContainer(payload);
        if (validationError) {
            setError(validationError);
            return;
        }

        savingRef.current = true;
        setSaving(true);

        try {
            const saved = editing === null
                ? await createContainer(payload)
                : await updateContainer(editing, payload);
            setItems(prev => editing === null ? [ ...prev, saved ] : prev.map(i => i.id === saved.id ? saved : i));
            resetForm();
        } catch (e) {
            setError(formatSaveError(e));
            return;
        } finally {
            savingRef.current = false;
            setSaving(false);
        }

        await load(true);
    };
    const edit = (item: IContainer) => {
        // save/delete interlock
        if (savingRef.current || deletingRef.current) return;

        let dirty: boolean;
        if (editing === null)
            dirty = Boolean(
                form.name.trim()
                || form.size !== blank.size
                || form.type !== blank.type
                || form.weight_from !== blank.weight_from
                || form.weight_to !== blank.weight_to,
            );
        else {
            const current = items.find(i => i.id === editing);
            dirty = !current
                || form.size !== current.size
                || form.type !== current.type
                || form.weight_from !== current.weight_from
                || form.weight_to !== current.weight_to
                || form.name !== current.name;
        }

        if (dirty && !window.confirm("Несохранённые изменения будут потеряны. Продолжить?"))
            return;

        setError("");
        const { id, ...payload } = item;
        setEditing(id);
        setForm(payload);
    };

    const remove = async (item: IContainer) => {
        // save/delete interlock
        if (deletingRef.current || savingRef.current) return;

        if (!window.confirm(`Удалить «${item.name}»?`)) return;

        deletingRef.current = true;
        setDeletingId(item.id);

        try {
            await deleteContainer(item.id);
        } catch (e) {
            setError(formatDeleteError(e));
            return;
        } finally {
            deletingRef.current = false;
            setDeletingId(null);
        }

        setItems(prev => prev.filter(i => i.id !== item.id));
        if (editing === item.id) resetForm();
        await load();
    };

    const busy = saving || deletingId !== null;

    return <div className="data-import-page">
        <h1>Контейнеры</h1>
        {loading && <p>Загрузка…</p>}
        {error && <div className="message error">{error}{loadFailed && <button type="button" onClick={ () => void load() } style={ { marginLeft: "0.5rem" } }>Повторить</button>}</div>}
        <form className="button-group" onSubmit={ submit }>
            <label>Размер<input required type="number" min="1" step="1" disabled={ busy } value={ form.size } onChange={ e => setForm({ ...form, size: Number(e.target.value) }) } /></label>
            <label>Тип<input list="container-type-suggestions" required disabled={ busy } value={ form.type } onChange={ e => setForm({ ...form, type: e.target.value }) } /></label>
            <datalist id="container-type-suggestions"><option value="DC" /><option value="HC" /></datalist>
            <label>Вес от<input required type="number" step="any" disabled={ busy } value={ form.weight_from } onChange={ e => setForm({ ...form, weight_from: Number(e.target.value) }) } /></label>
            <label>Вес до<input required type="number" step="any" disabled={ busy } value={ form.weight_to } onChange={ e => setForm({ ...form, weight_to: Number(e.target.value) }) } /></label>
            <label>Название<input required disabled={ busy } value={ form.name } onChange={ e => setForm({ ...form, name: e.target.value }) } /></label>
            <button type="submit" disabled={ busy }>{saving ? "Сохранение…" : editing === null ? "Добавить" : "Сохранить"}</button>
            {editing !== null && <button type="button" disabled={ busy } onClick={ resetForm }>Отмена</button>}
        </form>
        <table><thead><tr><th>Размер</th><th>Тип</th><th>Вес от</th><th>Вес до</th><th>Название</th><th></th></tr></thead>
            <tbody>
                {items.map(item => <tr key={ item.id }><td>{item.size}</td><td>{item.type}</td><td>{item.weight_from}</td><td>{item.weight_to}</td><td>{item.name}</td><td><button disabled={ busy } onClick={ () => edit(item) }>Изменить</button><button disabled={ busy } onClick={ () => void remove(item) }>{deletingId === item.id ? "Удаление…" : "Удалить"}</button></td></tr>)}
                {!loading && items.length === 0 && <tr><td colSpan={ 6 }>Пока нет контейнеров</td></tr>}
            </tbody>
        </table>
    </div>;
}
