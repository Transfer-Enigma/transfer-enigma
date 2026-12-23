import { createBrowserRouter } from "react-router-dom";
import { ADMIN_PANEL_PERMISSIONS, DATA_IMPORT_PERMISSIONS, ROUTES } from "./constants";
import MainLayout from "@/layouts/MainLayout";
import Dashboard from "@/pages/Dashboard";
import DataImport from "@/pages/DataImport";
import DemoGuests from "@/pages/DemoGuests";
import RequireAuth from "@/providers/RequireAuth";
import Settings from "@/pages/Settings";
import CachePolicies from "@/pages/CachePolicies";
import EmptyLayout from "@/layouts/EmptyLayout";
import Login from "@/pages/Login";
import PointSynonyms from "@/pages/PointSynonyms";
import Users from "@/pages/Users";
import Roles from "@/pages/Roles";


export const routesConfig = [
    {
        element: <EmptyLayout />,
        children: [
            { path: ROUTES.LOGIN, element: <Login /> },
        ],
    },
    {
        element: <RequireAuth fallbackURL={ ROUTES.LOGIN }><MainLayout /></RequireAuth>,
        children: [
            {
                path: ROUTES.ROOT,
                element: (
                    <RequireAuth fallbackURL={ ROUTES.LOGIN } anyPermission={ ADMIN_PANEL_PERMISSIONS }>
                        <Dashboard />
                    </RequireAuth>
                ),
            },
            {
                path: ROUTES.DASHBOARD,
                element: (
                    <RequireAuth fallbackURL={ ROUTES.LOGIN } anyPermission={ ADMIN_PANEL_PERMISSIONS }>
                        <Dashboard />
                    </RequireAuth>
                ),
            },
            {
                path: ROUTES.DATA_IMPORT,
                element: (
                    <RequireAuth fallbackURL={ ROUTES.LOGIN } anyPermission={ DATA_IMPORT_PERMISSIONS }>
                        <DataImport />
                    </RequireAuth>
                ),
            },
            {
                path: ROUTES.DEMO_GUESTS,
                element: (
                    <RequireAuth fallbackURL={ ROUTES.LOGIN } permission="demo.read">
                        <DemoGuests />
                    </RequireAuth>
                ),
            },
            {
                path: ROUTES.SYNONYMS,
                element: (
                    <RequireAuth fallbackURL={ ROUTES.LOGIN } permission="data.read">
                        <PointSynonyms />
                    </RequireAuth>
                ),
            },
            {
                path: ROUTES.SETTINGS,
                element: (
                    <RequireAuth fallbackURL={ ROUTES.LOGIN } permission="settings.read">
                        <Settings />
                    </RequireAuth>
                ),
            },
            {
                path: ROUTES.CACHE,
                element: (
                    <RequireAuth fallbackURL={ ROUTES.LOGIN } permission="cache.read">
                        <CachePolicies />
                    </RequireAuth>
                ),
            },
            {
                path: ROUTES.USERS,
                element: (
                    <RequireAuth fallbackURL={ ROUTES.LOGIN } permission="users.read">
                        <Users />
                    </RequireAuth>
                ),
            },
            {
                path: ROUTES.ROLES,
                element: (
                    <RequireAuth fallbackURL={ ROUTES.LOGIN } permission="roles.read">
                        <Roles />
                    </RequireAuth>
                ),
            },
        ],
    },
];

export default createBrowserRouter(routesConfig);
