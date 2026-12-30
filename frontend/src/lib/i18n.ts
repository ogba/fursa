/** English and Arabic. The English sentence is the key, and ar.ts holds the Arabic one.
 *  TypeScript stops the build when a sentence has no translation. */
import ar from "./ar";

type Lang = "en" | "ar";
type Text = keyof typeof ar;
type Values = Record<string, string | number>;

let lang: Lang = localStorage.getItem("lang") === "ar" ? "ar" : "en";
export const getLang = () => lang;

export function setLang(next: Lang) {
  lang = next;
  localStorage.setItem("lang", next);
  document.documentElement.lang = next;
  document.documentElement.dir = next === "ar" ? "rtl" : "ltr";
}
setLang(lang);

/** Put values into a sentence. In Arabic, names are wrapped so that mixed directions stay readable. */
const fill = (text: string, values: Values) =>
  text.replace(/\{(\w+)\}/g, (_, key) => {
    const value = values[key] ?? "";
    return lang === "ar" && typeof value === "string" ? `\u2068${value}\u2069` : String(value);
  });

/** Our own text. */
export const t = (text: Text, values: Values = {}) => fill(lang === "ar" ? ar[text] : text, values);

/** Text that comes from data, such as a job title. If we have no translation, it stays as it is.
 *  "We don't meet M3." is looked up as "We don't meet {n}." */
export function tx(text: string): string {
  if (lang === "en") return text;
  const all = ar as Record<string, string>,
    n = text.match(/M\d+/)?.[0] ?? "";
  return all[text] ?? (n && all[text.replace(n, "{n}")] ? fill(all[text.replace(n, "{n}")], { n }) : text);
}
/** Data that has both languages: name and name_ar. */
export const both = (of: any, name: string): string => (lang === "ar" && of[`${name}_ar`]) || of[name];

// Western digits and the Gregorian calendar in both languages.
const locale = () => (lang === "ar" ? "ar-SA-u-ca-gregory-nu-latn" : "en-GB");
export const num = (n: number) => n.toLocaleString("en-US");
/** Keeps signs next to their number: -5 and 22%, also inside Arabic text. */
const figure = (text: string) => (lang === "ar" ? `\u2066${text}\u2069` : text);
export const sar = (n: number) => {
  const amount = figure(num(Math.round(n)));
  return lang === "ar" ? `${amount} ر.س` : `SAR ${amount}`;
};
export const pct = (n: number) => figure(`${n}%`.replace("-", "−"));
/** Text that keeps its own direction inside a sentence, such as a name or "M3". */
export const own = (text: string) => `\u2068${text}\u2069`;
export const day = (iso: string) =>
  new Date(iso).toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" });
/** Whole days from today until a date. */
export const daysUntil = (iso: string) => {
  const now = new Date();
  return Math.round((Date.parse(iso) - Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) / 86_400_000);
};
export const time = (iso: string) =>
  new Date(iso).toLocaleString(locale(), {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
export const list = (items: string[]) => items.join(lang === "ar" ? "، " : ", ");
