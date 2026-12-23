import { createRole, deleteRole, listPermissionCatalog, listRoles, updateRole } from "@/api/Roles";
import type { IPermissionCatalogItem, IRole } from "@/interfaces/Role";
import { hasPermission } from "@/services/Auth";
import { FormEvent, useEffect, useState } from "react";

const emptyForm = { slug: "", name: "", permissions: [] as string[] };

export default function Roles() {
    const [ roles, setRoles ] = useState<IRole[]>([]);
    const [ catalog, setCatalog ] = useState<IPermissionCatalogItem[]>([]);
    const [ form, setForm ] = useState(emptyForm);
    const [ editingId, setEditingId ] = useState<number | null>(null);
    const [ loading, setLoading ] = useState(false);
    const [ message, setMessage ] = useState<string | null>(null);
    const [ error, setError ] = useState<string | null>(null);
    const canWrite = hasPermission("roles.write");

    const loadRoles = async () => {
        setLoading(true);
        setError(null);
        try {
            const [ roleData, catalogData ] = await Promise.all([ listRoles(), listPermissionCatalog() ]);
            setRoles(roleData);
            setCatalog(catalogData);
        } catch (e) {
            setError((e as Error).message || "Не удалось загрузить роли");
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        void loadRoles();
    }, []);

    const resetForm = () => {
        setEditingId(null);
        setForm(emptyForm);
    };

    const togglePermission = (code: string, checked: boolean) => {
        setForm(prev => ({
            ...prev,
            permissions: checked
                ? [ ...prev.permissions, code ]
                : prev.permissions.filter(item => item !== code),
        }));
    };

    const handleSubmit = async (event: FormEvent) => {
        event.preventDefault();
        setMessage(null);
        setError(null);

        if (!form.slug.trim() || !form.name.trim()) {
            setError("Slug и название обязательны");
            return;
        }

        try {
            if (editingId)
                await updateRole(editingId, { name: form.name.trim(), permissions: form.permissions });
            else
                await createRole({ slug: form.slug.trim(), name: form.name.trim(), permissions: form.permissions });
            setMessage(editingId ? "Роль обновлена" : "Роль создана");
            resetForm();
            await loadRoles();
        } catch (e) {
            setError((e as Error).message || "Ошибка сохранения");
        }
    };

    const handleEdit = (role: IRole) => {
        setEditingId(role.id);
        setForm({ slug: role.slug, name: role.name, permissions: [ ...role.permissions ] });
    };

    const handleDelete = async (role: IRole) => {
        if (!window.confirm(`Удалить роль ${role.name} (${role.slug})?`))
            return;
        setMessage(null);
        setError(null);
        try {
            await deleteRole(role.id);
            setMessage("Роль удалена");
            await loadRoles();
        } catch (e) {
            setError((e as Error).message || "Ошибка удаления");
        }
    };

    const groups = new Map<string, { label: string; items: IPermissionCatalogItem[] }>();
    for (const item of catalog) {
        const group = groups.get(item.group) ?? { label: item.group_label, items: [] };
        group.items.push(item);
        groups.set(item.group, group);
    }

    return (
        <div className="data-import-page">
            <h1>Роли</h1>

            {loading && <p>Загрузка…</p>}
            {message && <div className="message success">{ message }</div>}
            {error && <div className="message error">{ error }</div>}

            {canWrite && (
                <form onSubmit={ handleSubmit } className="button-group">
                    <label>
                        Slug
                        <input
                            value={ form.slug }
                            onChange={ e => setForm({ ...form, slug: e.target.value }) }
                            disabled={ editingId !== null }
                            placeholder="analyst"
                        />
                    </label>
                    <label>
                        Название
                        <input
                            value={ form.name }
                            onChange={ e => setForm({ ...form, name: e.target.value }) }
                        />
                    </label>
                    <fieldset>
                        <legend>Разрешения</legend>
                        {Array.from(groups.entries()).map(([ group, data ]) => (
                            <div key={ group }>
                                <strong>{ data.label }</strong>
                                {data.items.map(item => (
                                    <label key={ item.code } style={ { display: "block" } }>
                                        <input
                                            type="checkbox"
                                            checked={ form.permissions.includes(item.code) }
                                            onChange={ e => togglePermission(item.code, e.target.checked) }
                                        /> { item.label } <code>({ item.code })</code>
                                    </label>
                                ))}
                            </div>
                        ))}
                    </fieldset>
                    <button type="submit">{ editingId ? "Сохранить" : "Добавить" }</button>
                    {editingId && <button type="button" onClick={ resetForm }>Отмена</button>}
                </form>
            )}

            <table>
                <thead>
                    <tr>
                        <th>Slug</th>
                        <th>Название</th>
                        <th>Системная</th>
                        <th>Разрешения</th>
                        <th>Пользователей</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                    {roles.map(role => (
                        <tr key={ role.id }>
                            <td>{ role.slug }</td>
                            <td>{ role.name }</td>
                            <td>{ role.is_system ? "Да" : "Нет" }</td>
                            <td>
                                {role.permissions.includes("*")
                                    ? "Все разрешения"
                                    : role.permissions.length
                                        ? role.permissions.join(", ")
                                        : "—"}
                            </td>
                            <td>{ role.user_count }</td>
                            <td>
                                {canWrite && role.slug !== "admin" && (
                                    <>
                                        <button type="button" onClick={ () => handleEdit(role) }>Изменить</button>
                                        {!role.is_system && role.user_count === 0 && (
                                            <button type="button" onClick={ () => void handleDelete(role) }>Удалить</button>
                                        )}
                                    </>
                                )}
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}
