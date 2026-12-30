import "@/resources/scss/main_style.scss";
import "rsuite/Row/styles/index.css";
import "rsuite/Col/styles/index.css";
import Sidebar from "@/widgets/Sidebar";
import { Outlet } from "react-router-dom";

export default function MainLayout() {
    return (
        <div className="admin-shell">
            <Sidebar />
            <main className="main-container">
                <header className="admin-topbar">
                    <div>
                        <span className="admin-topbar__eyebrow">TRANSFER ENIGMA / ADMIN</span>
                        <h1>Управление платформой</h1>
                    </div>
                    <span className="admin-topbar__status"><i /> Система управления</span>
                </header>
                <div className="admin-content">
                    <Outlet />
                </div>
            </main>
        </div>
    );
}
