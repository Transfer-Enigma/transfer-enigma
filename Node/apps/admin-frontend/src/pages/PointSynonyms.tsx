import axios from "axios";
import { createPointSynonym, deletePointSynonym, listPointSynonyms, updatePointSynonym } from "@/api/PointSynonyms";
import type { IPointSynonym, IPointSynonymPayload, PointSynonymApplyMode } from "@/interfaces/PointSynonym";
import { hasPermission } from "@/services/Auth";
import { FormEvent, useEffect, useRef, useState } from "react";

const blank: IPointSynonymPayload = { lang: "RU", origin: "", synonyms: [], apply_mode: "SEARCH" };

const MODE_LABELS: Record<PointSynonymApplyMode, string> = {
    LOAD: "При загрузке",
    SEARCH: "При поиске",
    SEARCH_MERGE: "При поиске (объединение)",
};

const modeLabel = (mode: PointSynonymApplyMode) => MODE_LABELS[mode];

const FIELD_LABELS: Record<string, string> = {
    lang: "Язык",
    origin: "Оригинал",
    synonyms: "Синонимы",
    apply_mode: "Применение",
};

function formatSaveError(e: unknown): string {
    if (!axios.isAxiosError(e))
        return (e as Error).message || "Не удалось сохранить запись";
    const status = e.response?.status;
    const detail: unknown = e.response?.data?.detail;
    if (status === 409)
        return "Запись с таким языком, оригиналом и режимом применения уже существует.";
    if (status === 422 && Array.isArray(detail)) {
        const parts = (detail as { loc?: unknown[]; msg?: string }[]).map(item => {
            const field = Array.isArray(item?.loc) ? String(item.loc[item.loc.length - 1]) : "";
            const label = FIELD_LABELS[field];
            // Model-level errors (loc ends in "body" or is empty) have no field to name here.
            return label ? `${label}: ${item?.msg ?? "невалидное значение"}` : `${item?.msg ?? ""}`;
        }).filter(Boolean);
        return parts.length ? `Проверьте поля: ${parts.join("; ")}` : "Проверьте правильность заполнения полей.";
    }
    if (typeof detail === "string" && detail)
        return `Ошибка ${status}: ${detail}`;
    return status ? `Не удалось сохранить запись (ошибка ${status}).` : "Не удалось сохранить запись: нет связи с сервером.";
}

/** Mirror the name rules so common failures never reach the API. */
function validateSynonyms(origin: string, synonyms: string[]): string | null {
    if (!origin)
        return "Оригинал обязателен и не может состоять только из пробелов.";
    if (Array.from(origin).length > 100)
        return "Оригинал длиннее 100 символов (после удаления краевых пробелов).";
    if (/[()]/.test(origin))
        return "Оригинал не должен содержать скобок: имя указывается без портового суффикса.";
    const bracketed = synonyms.find(item => /[()]/.test(item));
    if (bracketed)
        return `Синонимы не должны содержать скобок: «${bracketed}».`;
    const sameAsOrigin = synonyms.find(item => item.toLowerCase() === origin.toLowerCase());
    if (sameAsOrigin)
        return `Синоним не должен совпадать с оригиналом: «${sameAsOrigin}» будет проигнорирован при загрузке и поиске.`;
    return null;
}

export default function PointSynonyms() {
    const canWrite = hasPermission("data.write");
    const [ items, setItems ] = useState<IPointSynonym[]>([]);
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
            const data = await listPointSynonyms();
            if (seq !== loadSeq.current) return;
            setItems(data);
            setError("");
            setLoadFailed(false);
        } catch {
            if (seq !== loadSeq.current) return;
            setLoadFailed(true);
            setError(afterSave ? "Сохранено, но список не обновился." : "Не удалось загрузить синонимы.");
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

        const payload = {
            ...form,
            origin: form.origin.trim(),
            synonyms: Array.from(new Set(form.synonyms.map(v => v.trim()).filter(Boolean))),
        };

        const validationError = validateSynonyms(payload.origin, payload.synonyms);
        if (validationError) {
            setError(validationError);
            return;
        }

        savingRef.current = true;
        setSaving(true);

        try {
            const saved = editing === null
                ? await createPointSynonym(payload)
                : await updatePointSynonym(editing, payload);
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
    const edit = (item: IPointSynonym) => {
        // save/delete interlock
        if (savingRef.current || deletingRef.current) return;

        let dirty: boolean;
        if (editing === null)
            dirty = Boolean(
                form.origin.trim()
                || form.synonyms.some(v => v.trim())
                || form.lang !== blank.lang
                || form.apply_mode !== blank.apply_mode,
            );
        else {
            const current = items.find(i => i.id === editing);
            dirty = !current
                || form.lang !== current.lang
                || form.origin !== current.origin
                || form.apply_mode !== current.apply_mode
                || form.synonyms.join("\n") !== current.synonyms.join("\n");
        }

        if (dirty && !window.confirm("Несохранённые изменения будут потеряны. Продолжить?"))
            return;

        setError("");
        const { id, ...payload } = item;
        setEditing(id);
        setForm(payload);
    };

    const remove = async (item: IPointSynonym) => {
        // save/delete interlock
        if (deletingRef.current || savingRef.current) return;

        if (!window.confirm(`Удалить «${item.origin}»?`)) return;

        deletingRef.current = true;
        setDeletingId(item.id);

        try {
            await deletePointSynonym(item.id);
        } catch {
            setError("Не удалось удалить запись");
            return;
        } finally {
            deletingRef.current = false;
            setDeletingId(null);
        }

        setItems(prev => prev.filter(i => i.id !== item.id));
        if (editing === item.id) resetForm();
        await load();
    };

    return <div className="data-import-page">
        <h1>Синонимы точек</h1>
        {loading && <p>Загрузка…</p>}
        {error && <div className="message error">{error}{loadFailed && <button type="button" onClick={ () => void load() } style={ { marginLeft: "0.5rem" } }>Повторить</button>}</div>}
        {canWrite && (<form className="button-group" onSubmit={ submit }>
            <label>Язык<select disabled={ saving || deletingId !== null } value={ form.lang } onChange={ e => setForm({ ...form, lang: e.target.value as "RU" | "EN" }) }><option>RU</option><option>EN</option></select></label>
            <label>Оригинал (без скобок)<input required disabled={ saving || deletingId !== null } value={ form.origin } onChange={ e => setForm({ ...form, origin: e.target.value }) } /></label>
            <label>Синонимы (по одному на строку, без скобок)<textarea disabled={ saving || deletingId !== null } value={ form.synonyms.join("\n") } onChange={ e => setForm({ ...form, synonyms: e.target.value.split("\n") }) } /></label>
            <label>Применение<select disabled={ saving || deletingId !== null } value={ form.apply_mode } onChange={ e => setForm({ ...form, apply_mode: e.target.value as PointSynonymApplyMode }) }>{Object.entries(MODE_LABELS).map(([ value, label ]) => <option key={ value } value={ value }>{label}</option>)}</select></label>
            <button type="submit" disabled={ saving || deletingId !== null }>{saving ? "Сохранение…" : editing === null ? "Добавить" : "Сохранить"}</button>
            {editing !== null && <button type="button" disabled={ saving || deletingId !== null } onClick={ resetForm }>Отмена</button>}
        </form>)}
        <table><thead><tr><th>Язык</th><th>Оригинал</th><th>Синонимы</th><th>Применение</th><th></th></tr></thead>
            <tbody>
                {items.map(item => <tr key={ item.id }><td>{item.lang}</td><td>{item.origin}</td><td>{item.synonyms.join(", ")}</td><td>{modeLabel(item.apply_mode)}</td><td>{canWrite && <><button disabled={ saving || deletingId !== null } onClick={ () => edit(item) }>Изменить</button><button disabled={ saving || deletingId !== null } onClick={ () => void remove(item) }>{deletingId === item.id ? "Удаление…" : "Удалить"}</button></>}</td></tr>)}
                {!loading && items.length === 0 && <tr><td colSpan={ 5 }>Пока нет синонимов</td></tr>}
            </tbody>
        </table>
    </div>;
}
