// 新增語言：在 locales/ 放一個同名 JSON，並在這裡加一行。缺的字串會自動退回英文。
import en from "./locales/en.json";
import ja from "./locales/ja.json";
import ko from "./locales/ko.json";
import zhHans from "./locales/zh-Hans.json";
import zhHant from "./locales/zh-Hant.json";

export type Key = keyof typeof en;

export const LANGUAGES: Record<string, { name: string; strings: Partial<Record<Key, string>> }> = {
  "zh-Hant": { name: "繁體中文", strings: zhHant },
  "zh-Hans": { name: "简体中文", strings: zhHans },
  en: { name: "English", strings: en },
  ja: { name: "日本語", strings: ja },
  ko: { name: "한국어", strings: ko },
};

let current = "en";

export function detectLanguage(): string {
  const tag = navigator.language.toLowerCase();
  if (tag.startsWith("zh")) return /hans|cn|sg/.test(tag) ? "zh-Hans" : "zh-Hant";
  return Object.keys(LANGUAGES).find((code) => tag.startsWith(code)) ?? "en";
}

export function setLanguage(code: string): void {
  current = code in LANGUAGES ? code : "en";
  document.documentElement.lang = current;
}

export function t(key: Key, values: Record<string, string | number> = {}): string {
  const text = LANGUAGES[current].strings[key] ?? en[key];
  return text.replace(/\{(\w+)\}/g, (match, name: string) => String(values[name] ?? match));
}
