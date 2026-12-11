import type { Lang } from "@/stores/lang";

/** First occurrence of any bracket: a bracketed suffix ("(port)", "[companies]")
 *  is not what the user typed, so detection stops there. The check is stateless:
 *  once the bracket is gone from the text, the whole text counts again.
 */
const FIRST_BRACKET = /[()[\]]/;

/**
 * Detect the language of a search string by its letters:
 * mostly Cyrillic → "ru", mostly Latin → "en", no letters → null.
 * Latin is matched case-insensitively, so all-caps input counts too.
 * Only the text before the first bracket is counted.
 */
export function detectLang(text: string): Lang | null {
    const bracket = text.search(FIRST_BRACKET);
    const sample = bracket === -1 ? text : text.slice(0, bracket);
    const cyrillic = (sample.match(/[\u0400-\u04ff]/g) ?? []).length;
    const latin = (sample.match(/[a-z]/gi) ?? []).length;
    if (!cyrillic && !latin) return null;
    return cyrillic > latin ? "ru" : "en";
}
