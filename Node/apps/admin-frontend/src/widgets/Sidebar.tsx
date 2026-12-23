import menuIcon from "@/resources/images/menu-icon.svg";
import closeIcon from "@/resources/images/close-icon.svg";
import "rsuite/Button/styles/index.css";
import "rsuite/Col/styles/index.css";
import "rsuite/Row/styles/index.css";
import "@/resources/scss/sidebar_style.scss";
import { ADMIN_PANEL_PERMISSIONS, DATA_IMPORT_PERMISSIONS, ROUTES } from "@/constants";
import { logout, getUserName, getRoleName, hasAnyPermission, hasPermission, isAuth } from "@/services/Auth";
import { useEffect, useState, FormEvent } from "react";
import { NavLink } from "react-router-dom";
import { Col, Row } from "rsuite";


export default function Sidebar() {
    const [ currentUser, setCurrentUser ] = useState(getUserName);
    const [ currentRole, setCurrentRole ] = useState(getRoleName);
    const [ show, setShow ] = useState(false);

    useEffect(() => {
        if (isAuth()) {
            setCurrentUser(getUserName());
            setCurrentRole(getRoleName());
        }
    }, []);

    const handleSubmit = async (e: FormEvent) => {
        e.preventDefault();
        await logout();
        setCurrentUser(null);
        setCurrentRole(null);
    };


    return (
        <div className={ show ? "sidebar show" : "sidebar" }>
            <div id="navToggler" onClick={ () => setShow(!show) }>
                <img src={ show ? closeIcon : menuIcon } width="30" alt="Toggle Sidebar" />
            </div>

            <div className="mobile-space"></div>

            <div className="nav-block">
                {hasAnyPermission(ADMIN_PANEL_PERMISSIONS) && <NavLink to={ ROUTES.DASHBOARD } className="nav-btn">Панель инструментов</NavLink>}
                <div className="nav-btn disabled">Управление маршрутами</div>
                <div className="nav-btn disabled">Управление точками</div>
                {hasAnyPermission(DATA_IMPORT_PERMISSIONS) && <NavLink to={ ROUTES.DATA_IMPORT } className="nav-btn">Загрузка данных</NavLink>}
                {hasPermission("demo.read") && <NavLink to={ ROUTES.DEMO_GUESTS } className="nav-btn">Демо-ссылки</NavLink>}
                {hasPermission("data.read") && <NavLink to={ ROUTES.SYNONYMS } className="nav-btn">Синонимы точек</NavLink>}
                {hasPermission("settings.read") && <NavLink to={ ROUTES.SETTINGS } className="nav-btn">Настройки</NavLink>}
                {hasPermission("cache.read") && <NavLink to={ ROUTES.CACHE } className="nav-btn">Кэш</NavLink>}
                {hasPermission("users.read") && <NavLink to={ ROUTES.USERS } className="nav-btn">Пользователи</NavLink>}
                {hasPermission("roles.read") && <NavLink to={ ROUTES.ROLES } className="nav-btn">Роли</NavLink>}
            </div>

            <div>
                <Row className="authentication-block">
                    <Col><div className="nav-btn">{ currentUser }{ currentRole ? ` (${currentRole})` : "" }</div></Col>
                    <Col><button onClick={ handleSubmit } className="nav-btn">Выйти</button></Col>
                </Row>

                <div className="back_to_site-wrapper">
                    <button onClick={ () => {
                        history.pushState([], "", ROUTES.MAIN_SITE);
                        location.reload();
                    } } className="nav-btn">Вернуться на сайт</button>
                </div>
            </div>
        </div>
    );
}
