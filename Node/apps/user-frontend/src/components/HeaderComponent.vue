<script setup lang="ts">
import { computed } from "vue";
import type { RatesMap } from "@/stores/rates";
import { useUser } from "@/stores/user.ts";
import { logout } from "@/services/auth.ts";

const props = defineProps<{ rates: RatesMap }>();

const USD = computed(() => props.rates.get("USD"));
const EUR = computed(() => props.rates.get("EUR"));
const CNY = computed(() => props.rates.get("CNY"));
</script>

<template>
    <nav class="navbar navbar-expand-lg app-navbar">
        <div class="container app-navbar__inner">
            <a class="navbar-brand app-brand" href="/" aria-label="Transfer Enigma — главная">
                <img src="/transfer-enigma-mark.svg" alt="" class="app-brand__mark" />
                <span class="app-brand__name">Transfer <span>Enigma</span></span>
            </a>

            <div class="app-navbar__actions">
                <div class="header-rates" aria-label="Курсы валют">
                    <div v-if="USD"><span class="symbol">$</span> {{ USD }}</div>
                    <div v-if="EUR"><span class="symbol">€</span> {{ EUR }}</div>
                    <div v-if="CNY"><span class="symbol">¥</span> {{ CNY }}</div>
                </div>
                <button class="btn btn-outline-danger app-logout" v-if="useUser().isAuth()" @click.stop="logout()">
                    Выйти
                </button>
            </div>
        </div>
    </nav>
</template>

<style scoped>
.app-navbar {
    min-height: 76px;
    border-bottom: 1px solid var(--bs-border-color);
    background: var(--bs-body-bg);
}
.app-navbar__inner, .app-navbar__actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1.25rem;
}
.app-brand {
    display: inline-flex;
    align-items: center;
    gap: .7rem;
    margin: 0;
    font-weight: 750;
    letter-spacing: -.035em;
}
.app-brand__mark { width: 42px; height: 42px; flex: 0 0 auto; }
.app-brand__name { color: var(--bs-emphasis-color); font-size: 1.12rem; }
.app-brand__name span { color: var(--bs-primary); }
.header-rates {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: .9rem;
    color: var(--bs-secondary-color);
    font-size: .875rem;
    font-variant-numeric: tabular-nums;
}
.header-rates .symbol { color: var(--bs-primary); font-weight: 700; }
.app-logout { border-radius: 999px; padding-inline: 1rem; }
@media (max-width: 575.98px) {
    .app-navbar { min-height: 64px; }
    .app-brand__mark { width: 36px; height: 36px; }
    .app-brand__name { font-size: 1rem; }
    .app-navbar__inner { padding-inline: 1rem; }
    .app-navbar__actions { gap: .65rem; }
    .header-rates { gap: .4rem; font-size: .75rem; }
    .app-logout { padding: .3rem .65rem; font-size: .8rem; }
}
</style>
