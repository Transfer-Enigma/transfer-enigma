import logo from "@/resources/images/transfer-enigma-mark.svg";
import menuIcon from "@/resources/images/menu-icon.svg";
import closeIcon from "@/resources/images/close-icon.svg";
import "rsuite/Button/styles/index.css";
import "@/resources/scss/sidebar_style.scss";
import { ROUTES } from "@/constants";
import { logout, getUserName, isAuth } from "@/services/Auth";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { NavLink } from "react-router-dom";

export default function Sidebar() {
    const [ currentUser, setCurrentUser ] = useState(getUserName);
    const [ show, setShow ] = useState(false);

    useEffect(() => {
        if (isAuth()) setCurrentUser(getUserName());
    }, []);

    const handleLogout = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        await logout();
        setCurrentUser(null);
    };

    const closeMenu = () => setShow(false);
    const navClass = ({ isActive }: { isActive: boolean }) => isActive ? "nav-btn active" : "nav-btn";

    return (
        <>
            <button
                id="navToggler"
                type="button"
                aria-label={ show ? "Закрыть меню" : "Открыть меню" }
                aria-expanded={ show }
                onClick={ () => setShow(!show) }
            >
                <img src={ show ? closeIcon : menuIcon } width="22" height="22" alt="" />
            </button>
            {show && <button className="sidebar-backdrop" type="button" aria-label="Закрыть меню" onClick={ closeMenu } />}
            <aside className={ show ? "sidebar show" : "sidebar" }>
                <NavLink to={ ROUTES.DASHBOARD } className="admin-brand" onClick={ closeMenu }>
                    <img src={ logo } alt="" className="admin-brand__mark" />
                    <span className="admin-brand__copy">
                        <strong>Transfer Enigma</strong>
                        <small>Панель управления</small>
                    </span>
                </NavLink>

                <div className="sidebar-section-label">Рабочее пространство</div>
                <nav className="nav-block" aria-label="Основная навигация">
                    <NavLink to={ ROUTES.DASHBOARD } className={ navClass } onClick={ closeMenu }>Обзор</NavLink>
                    <NavLink to={ ROUTES.DATA_IMPORT } className={ navClass } onClick={ closeMenu }>Загрузка данных</NavLink>
                    <NavLink to={ ROUTES.DEMO_GUESTS } className={ navClass } onClick={ closeMenu }>Демо-доступ</NavLink>
                    <NavLink to={ ROUTES.SYNONYMS } className={ navClass } onClick={ closeMenu }>Синонимы точек</NavLink>
                    <NavLink to={ ROUTES.CONTAINERS } className={ navClass } onClick={ closeMenu }>Контейнеры</NavLink>
                    <NavLink to={ ROUTES.REFERENCE_TABLES } className={ navClass } onClick={ closeMenu }>Справочники расчёта</NavLink>
                    <NavLink to={ ROUTES.SETTINGS } className={ navClass } onClick={ closeMenu }>Настройки</NavLink>
                    <NavLink to={ ROUTES.CACHE } className={ navClass } onClick={ closeMenu }>Кэш и источники</NavLink>
                </nav>

                <div className="sidebar-footer">
                    <div className="sidebar-user">
                        <span className="sidebar-user__avatar">{(currentUser || "A").slice(0, 1).toUpperCase()}</span>
                        <span className="sidebar-user__details">
                            <strong>{currentUser || "Администратор"}</strong>
                            <small>Управление системой</small>
                        </span>
                    </div>
                    <form onSubmit={ handleLogout }>
                        <button type="submit" className="nav-btn nav-btn--logout">Выйти из аккаунта</button>
                    </form>
                    <button
                        type="button"
                        className="nav-btn nav-btn--site"
                        onClick={ () => {
                            history.pushState([], "", ROUTES.MAIN_SITE);
                            location.reload();
                        } }
                    >
                        Вернуться на сайт
                    </button>
                </div>
            </aside>
        </>
    );
}
