import { createContext, useContext, useEffect, useState } from "react";
import { en, type TranslationKey } from "./en";
import { id } from "./id";

export type Locale = "en" | "id";

interface I18nContextValue {
  locale: Locale;
  setLocale: (loc: Locale) => void;
  t: (key: TranslationKey) => string;
}

const STORAGE_KEY = "sdife_locale";
const DICTIONARIES = { en, id } as const;

function readStoredLocale(fallback: Locale): Locale {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw === "en" || raw === "id") return raw;
  } catch {
    // ignore
  }
  return fallback;
}

const I18nContext = createContext<I18nContextValue>({
  locale: "en",
  setLocale: () => {},
  t: (key) => en[key],
});

export function I18nProvider({
  defaultLocale = "en",
  children,
}: {
  defaultLocale?: Locale;
  children: React.ReactNode;
}) {
  const [locale, setLocaleState] = useState<Locale>(() => readStoredLocale(defaultLocale));

  useEffect(() => {
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (!stored) setLocaleState(defaultLocale);
    } catch {
      // ignore
    }
  }, [defaultLocale]);

  const setLocale = (loc: Locale) => {
    setLocaleState(loc);
    try {
      localStorage.setItem(STORAGE_KEY, loc);
    } catch {
      // ignore
    }
  };

  const t = (key: TranslationKey): string => DICTIONARIES[locale][key] ?? en[key];

  return (
    <I18nContext.Provider value={{ locale, setLocale, t }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n(): I18nContextValue {
  return useContext(I18nContext);
}
