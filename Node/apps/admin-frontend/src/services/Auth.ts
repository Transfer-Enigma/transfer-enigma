import { ILoginCredentials } from "@/interfaces/Auth";
import * as AuthAPI from "@/api/Auth";
import { ADMIN_PANEL_PERMISSIONS, ROUTES } from "@/constants";
import router from "@/router";

async function updateUserInfo() {
    try {
        await refresh();

        const response = await AuthAPI.me();
        if (getUserName() !== response.username)
            localStorage.setItem("username", response.username);
        const roleName = response.role_name || response.role || "";
        if (getRoleName() !== roleName)
            localStorage.setItem("roleName", roleName);
        localStorage.setItem("userPermissions", JSON.stringify(response.permissions ?? []));
    } catch {
        await logout();
    }
}

function startUserInfoUpdateInterval(interval: number) {
    const intervalId = localStorage.getItem("userInfoUpdateIntervalId");
    if (intervalId)
        return false;

    localStorage.setItem("userInfoUpdateIntervalId", String(setInterval(updateUserInfo, interval)));
    localStorage.setItem("userInfoUpdateInterval", String(interval));
    return true;
}

function stopUserInfoUpdateIntervalId() {
    const intervalId = localStorage.getItem("userInfoUpdateIntervalId");
    if (!intervalId)
        return false;

    clearInterval(Number(intervalId));
    localStorage.removeItem("userInfoUpdateIntervalId");
    return true;
}

export const onStartup = () =>
    updateUserInfo().then(() => {
        stopUserInfoUpdateIntervalId();

        const interval = localStorage.getItem("userInfoUpdateInterval");
        if (!interval)
            return;

        startUserInfoUpdateInterval(Number(interval));
    });

export async function refresh() {
    try {
        const response = await AuthAPI.refresh();
        if (response.status !== "OK")
            await logout();
    } catch (e) {
        console.error(e);
        await logout();
    }
}

export async function login(credentials: ILoginCredentials) {
    try {
        const response = await AuthAPI.login(credentials);

        if (response.status !== "OK")
            return false;

        await updateUserInfo();

        if (getUserName() && !hasAnyPermission(ADMIN_PANEL_PERMISSIONS)) {
            window.location.href = ROUTES.MAIN_SITE;
            return false;
        }

        if (response.accessTokenExpiredIn)
            startUserInfoUpdateInterval(Math.floor(response.accessTokenExpiredIn * 60 * 1000 / 2));

        return true;
    } catch (e) {
        const error = e as Error;
        if (error.message === "Unauthorized")
            return false;

        throw e;
    }
}

export async function logout() {
    try {
        await AuthAPI.logout();
    } catch {
        /** @suppress no-empty due to we don't need to log this error */
    } finally {
        localStorage.removeItem("username");
        localStorage.removeItem("roleName");
        localStorage.removeItem("userPermissions");
        stopUserInfoUpdateIntervalId();

        await router.navigate(ROUTES.LOGIN);
    }
}

export const getUserName = () => localStorage.getItem("username") || null;

export const getRoleName = () => localStorage.getItem("roleName") || null;

export const getPermissions = (): string[] => {
    try {
        const parsed: unknown = JSON.parse(localStorage.getItem("userPermissions") || "[]");
        return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
    } catch {
        return [];
    }
};

export const hasPermission = (permission: string) => getPermissions().includes(permission);

export const hasAnyPermission = (permissions: readonly string[]) =>
    permissions.some((permission) => hasPermission(permission));

export const isAuth = () => !!getUserName();
