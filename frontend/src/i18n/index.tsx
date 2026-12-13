// HU/EN váltás (terv: „Felület i18n-fájlokkal; tartalomnál a magyar és az angol szöveg
// külön mező; az eredeti dokumentum mindig a saját nyelvén”).
//
// - t(kulcs, paraméterek): felületi felirat a hu.ts / en.ts szótárból.
// - pick(hu, en): tartalmi mező a választott nyelven; ha az angol hiányzik, a magyar
//   látszik (és fordítva) – a <Localized> ezt jelöli is, hogy kiderüljön.
// A választás a böngészőben marad (localStorage), szerverre nem megy.

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { en } from "./en";
import { hu, type MessageKey } from "./hu";

export type Lang = "hu" | "en";
export type { MessageKey };
const DICTIONARIES: Record<Lang, Record<MessageKey, string>> = { hu, en };
const STORAGE_KEY = "cmddeck.lang";

type Params = Record<string, string | number>;

export function format(template: string, params?: Params): string {
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, (whole, name: string) => (name in params ? String(params[name]) : whole));
}

export function translate(lang: Lang, key: MessageKey, params?: Params): string {
  return format(DICTIONARIES[lang][key], params);
}

interface I18n {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: MessageKey, params?: Params) => string;
  /** Tartalmi szöveg a választott nyelven, tartalékkal a másikra. */
  pick: (huText: string | null | undefined, enText: string | null | undefined) => string;
}

const I18nContext = createContext<I18n | null>(null);

function initialLang(): Lang {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored === "hu" || stored === "en") return stored;
  } catch {
    // Tiltott tároló (pl. szigorú böngészőbeállítás): marad az alapértelmezett magyar.
  }
  return "hu";
}

export function I18nProvider({ children, lang: fixed }: { children: ReactNode; lang?: Lang }) {
  const [lang, setLangState] = useState<Lang>(fixed ?? initialLang);
  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try { window.localStorage.setItem(STORAGE_KEY, next); } catch { /* lásd initialLang */ }
  }, []);
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  const value = useMemo<I18n>(() => ({
    lang,
    setLang,
    t: (key, params) => translate(lang, key, params),
    pick: (huText, enText) => (lang === "en" ? enText || huText || "" : huText || enText || ""),
  }), [lang, setLang]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18n {
  const context = useContext(I18nContext);
  // Provider nélkül (pl. egyedi komponensteszt) magyar a felület.
  return context ?? {
    lang: "hu", setLang: () => undefined,
    t: (key, params) => translate("hu", key, params),
    pick: (huText, enText) => huText || enText || "",
  };
}

/** Tartalmi szöveg a választott nyelven. Ha csak a másik nyelvű változat van, azt
 *  mutatja a helyes lang attribútummal és egy „HU”/„EN” jelzéssel. */
export function Localized({ hu: huText, en: enText, as: Tag = "span", className }: {
  hu: string | null | undefined; en: string | null | undefined; as?: "span" | "p" | "td"; className?: string;
}) {
  const { lang, t } = useI18n();
  const wanted = lang === "en" ? enText : huText;
  const other = lang === "en" ? huText : enText;
  if (wanted || !other) return <Tag className={className}>{wanted ?? ""}</Tag>;
  const otherLang: Lang = lang === "en" ? "hu" : "en";
  return (
    <Tag className={className} lang={otherLang}>
      {other}{" "}
      <abbr className="lang-fallback" title={t(lang === "en" ? "common.huFallback" : "common.enFallback")}>
        {otherLang.toUpperCase()}
      </abbr>
    </Tag>
  );
}
