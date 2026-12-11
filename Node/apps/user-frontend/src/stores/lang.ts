import { ref } from "vue";
import { defineStore } from "pinia";

export type Lang = "ru" | "en";

export const useLang = defineStore("lang", () => {
    const lang = ref<Lang>("ru");
    const setLang = (newLang: Lang) => (lang.value = newLang);

    return { lang, setLang };
});
