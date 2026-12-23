import { createUser, listUsers, revokeApiKey, rotateApiKey, updateUser } from "@/api/Users";
import { listRoles } from "@/api/Roles";
import type { IRole } from "@/interfaces/Role";
import type { AuthMethod, IUser } from "@/interfaces/User";
import { getUserName, hasPermission } from "@/services/Auth";
import { FormEvent, useEffect, useState } from "react";

const emptyForm = { login: "", auth_method: "password" as AuthMethod, password: "", role_id: 0, is_active: true };

export default function Users() {
    const [ users, setUsers ] = useState<IUser[]>([]);
    const [ roles, setRoles ] = useState<IRole[]>([]);
    const [ form, setForm ] = useState(emptyForm);
    const [ editingId, setEditingId ] = useState<number | null>(null);
    const [ loading, setLoading ] = useState(false);
    const [ message, setMessage ] = useState<string | null>(null);
    const [ error, setError ] = useState<string | null>(null);
    const [ generatedKey, setGeneratedKey ] = useState<{ login: string; key: string } | null>(null);
    const canWrite = hasPermission("users.write");

    const loadUsers = async () => {
        setLoading(true);
        setError(null);
        try {
            const [ userData, roleData ] = await Promise.all([ listUsers(), listRoles() ]);
            setUsers(userData);
            setRoles(roleData);
            setForm(prev => (prev.role_id ? prev : { ...prev, role_id: roleData[0]?.id ?? 0 }));
        } catch (e) {
            setError((e as Error).message || "Не удалось загрузить пользователей");
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        void loadUsers();
    }, []);

    const resetForm = () => {
        setEditingId(null);
        setForm(prev => ( { ...emptyForm, role_id: roles[0]?.id ?? prev.role_id } ));
    };

    const editingUser = editingId ? users.find(u => u.id === editingId) : null;
    const isEditingSelf = Boolean(editingUser && editingUser.login === getUserName());

    const handleSubmit = async (event: FormEvent) => {
        event.preventDefault();
        setMessage(null);
        setError(null);

        const login = form.login.trim();
        if (!login) {
            setError("Логин обязателен");
            return;
        }
        if (!form.role_id) {
            setError("Выберите роль");
            return;
        }
        if (form.auth_method === "password" && !form.password && (!editingId || editingUser?.auth_method === "api_key")) {
            setError("Пароль обязателен");
            return;
        }
        if (editingUser && editingUser.auth_method !== form.auth_method) {
            const text = form.auth_method === "api_key"
                ? "Сменить метод на API-ключ? Пароль и все текущие сессии пользователя будут отозваны."
                : "Сменить метод на пароль? Текущий API-ключ перестанет работать.";
            if (!window.confirm(text))
                return;
        }

        try {
            const result = editingId
                ? await updateUser(editingId, {
                    auth_method: form.auth_method,
                    password: form.password || null,
                    role_id: form.role_id,
                    is_active: form.is_active,
                })
                : await createUser({
                    login,
                    auth_method: form.auth_method,
                    password: form.auth_method === "password" ? form.password : null,
                    role_id: form.role_id,
                    is_active: form.is_active,
                });
            if (result.api_key)
                setGeneratedKey({ login, key: result.api_key });
            setMessage(editingId ? "Пользователь обновлён" : "Пользователь создан");
            resetForm();
            await loadUsers();
        } catch (e) {
            setError((e as Error).message || "Ошибка сохранения");
        }
    };

    const handleEdit = (user: IUser) => {
        setEditingId(user.id);
        setForm({
            login: user.login,
            auth_method: user.auth_method,
            password: "",
            role_id: user.role_id,
            is_active: user.is_active,
        });
    };

    const handleRotate = async (user: IUser) => {
        if (!window.confirm(`Ротировать API-ключ пользователя ${user.login}? Старый ключ сразу перестанет работать.`))
            return;
        setMessage(null);
        setError(null);
        try {
            const result = await rotateApiKey(user.id);
            setGeneratedKey({ login: user.login, key: result.api_key });
            await loadUsers();
        } catch (e) {
            setError((e as Error).message || "Ошибка ротации ключа");
        }
    };

    const handleRevoke = async (user: IUser) => {
        if (!window.confirm(`Отозвать API-ключ пользователя ${user.login}? Пользователь потеряет доступ до выдачи нового ключа.`))
            return;
        setMessage(null);
        setError(null);
        try {
            await revokeApiKey(user.id);
            setMessage("API-ключ отозван");
            await loadUsers();
        } catch (e) {
            setError((e as Error).message || "Ошибка отзыва ключа");
        }
    };

    return (
        <div className="data-import-page">
            <h1>Пользователи</h1>

            {loading && <p>Загрузка…</p>}
            {message && <div className="message success">{ message }</div>}
            {error && <div className="message error">{ error }</div>}

            {generatedKey && (
                <div className="message success">
                    <p>API-ключ пользователя { generatedKey.login } — показывается только один раз, сохраните его сейчас:</p>
                    <code>{ generatedKey.key }</code>
                    <div className="button-group" style={ { marginTop: "0.5rem", gap: "0.5rem" } }>
                        <button
                            type="button"
                            onClick={ () => void navigator.clipboard?.writeText(generatedKey.key) }
                        >
                            Копировать
                        </button>
                        <button type="button" onClick={ () => setGeneratedKey(null) }>Закрыть</button>
                    </div>
                </div>
            )}

            {canWrite && (
                <form onSubmit={ handleSubmit } className="button-group">
                    <label>
                        Логин
                        <input
                            value={ form.login }
                            onChange={ e => setForm({ ...form, login: e.target.value }) }
                            disabled={ editingId !== null }
                        />
                    </label>
                    <label>
                        Роль
                        <select
                            value={ form.role_id }
                            onChange={ e => setForm({ ...form, role_id: Number(e.target.value) }) }
                        >
                            <option value={ 0 } disabled>Выберите роль</option>
                            {roles.map(role => (
                                <option key={ role.id } value={ role.id }>{ role.name } ({ role.slug })</option>
                            ))}
                        </select>
                    </label>
                    <label>
                        Метод входа
                        <span>
                            <label>
                                <input
                                    type="radio"
                                    name="auth-method"
                                    checked={ form.auth_method === "password" }
                                    disabled={ isEditingSelf }
                                    onChange={ () => setForm({ ...form, auth_method: "password" }) }
                                /> Пароль (JWT)
                            </label>{" "}
                            <label>
                                <input
                                    type="radio"
                                    name="auth-method"
                                    checked={ form.auth_method === "api_key" }
                                    disabled={ isEditingSelf }
                                    onChange={ () => setForm({ ...form, auth_method: "api_key" }) }
                                /> API-ключ
                            </label>
                        </span>
                    </label>
                    {form.auth_method === "password" && (
                        <label>
                            { editingId ? "Новый пароль (пусто — не менять)" : "Пароль" }
                            <input
                                type="password"
                                value={ form.password }
                                onChange={ e => setForm({ ...form, password: e.target.value }) }
                            />
                        </label>
                    )}
                    <label>
                        Активен
                        <input
                            type="checkbox"
                            checked={ form.is_active }
                            disabled={ isEditingSelf }
                            onChange={ e => setForm({ ...form, is_active: e.target.checked }) }
                        />
                    </label>
                    <button type="submit">{ editingId ? "Сохранить" : "Добавить" }</button>
                    {editingId && <button type="button" onClick={ resetForm }>Отмена</button>}
                </form>
            )}

            <table>
                <thead>
                    <tr>
                        <th>Логин</th>
                        <th>Роль</th>
                        <th>Метод входа</th>
                        <th>Активен</th>
                        <th>API-ключ</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                    {users.map(user => (
                        <tr key={ user.id }>
                            <td>{ user.login }</td>
                            <td>{ user.role_name } ({ user.role_slug })</td>
                            <td>{ user.auth_method === "api_key" ? "API-ключ" : "Пароль (JWT)" }</td>
                            <td>{ user.is_active ? "Да" : "Нет" }</td>
                            <td>{ user.auth_method === "api_key" ? (user.api_key_hint ? `••••${user.api_key_hint}` : "не выдан") : "—" }</td>
                            <td>
                                {canWrite && (
                                    <>
                                        <button type="button" onClick={ () => handleEdit(user) }>Изменить</button>
                                        {user.auth_method === "api_key" && (
                                            <>
                                                <button type="button" onClick={ () => void handleRotate(user) }>Ротировать ключ</button>
                                                {user.api_key_hint && (
                                                    <button type="button" onClick={ () => void handleRevoke(user) }>Отозвать ключ</button>
                                                )}
                                            </>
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
