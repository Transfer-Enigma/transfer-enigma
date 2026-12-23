import { ROUTES } from "@/constants";
import { hasAnyPermission, hasPermission, isAuth } from "@/services/Auth";
import { Navigate } from "react-router-dom";
import React from "react";
import Element = React.JSX.Element;


interface IRequireAuthProps {
    fallbackURL: string;
    children: Element;
    permission?: string;
    anyPermission?: readonly string[];
}

export default function RequireAuth({ fallbackURL, children, permission, anyPermission }: IRequireAuthProps) {
    if (!isAuth())
        return <Navigate to={ fallbackURL } replace />;

    let allowed = true;
    if (permission)
        allowed = hasPermission(permission);
    else if (anyPermission)
        allowed = hasAnyPermission(anyPermission);
    if (!allowed) {
        return (
            <div className="data-import-page">
                <h1>Нет доступа</h1>
                <p>У вашей роли нет прав для этой страницы.</p>
                <p><a href={ ROUTES.MAIN_SITE }>Перейти в калькулятор</a></p>
            </div>
        );
    }

    return <>{ children }</>;
}
