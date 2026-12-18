import "@/styles/bootstrap-imports.scss";
import "@/styles/app-theme.scss";
import "@/styles/print.scss";
import * as bootstrap from "bootstrap";

import { createApp } from "vue";
import { createPinia } from "pinia";

import App from "./App.vue";
import router from "./router";

const app = createApp(App);

app.use(createPinia());
app.use(router);

app.provide("bootstrap", bootstrap);

app.mount("#app");

if (import.meta.env.PROD && "serviceWorker" in navigator) {
    window.addEventListener("load", () => {
        navigator.serviceWorker.register("/sw.js").catch(() => undefined);
    });
}
