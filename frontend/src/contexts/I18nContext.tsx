import React, { createContext, useContext, useEffect, useState } from 'react'
import { Lang, translations } from '../i18n/translations'

interface I18nCtx {
  lang: Lang
  dir: 'ltr' | 'rtl'
  setLang: (l: Lang) => void
  toggleLang: () => void
  t: (typeof translations)['en'] | (typeof translations)['ar']
}

const Context = createContext<I18nCtx | null>(null)

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const saved = localStorage.getItem('voxforge_lang')
    return saved === 'ar' ? 'ar' : 'en'
  })

  const setLang = (l: Lang) => {
    setLangState(l)
    localStorage.setItem('voxforge_lang', l)
  }

  const toggleLang = () => setLang(lang === 'en' ? 'ar' : 'en')
  const dir = lang === 'ar' ? 'rtl' : 'ltr'

  useEffect(() => {
    document.documentElement.lang = lang
    document.documentElement.dir = dir
  }, [lang, dir])

  return (
    <Context.Provider value={{ lang, dir, setLang, toggleLang, t: translations[lang] }}>
      {children}
    </Context.Provider>
  )
}

export function useI18n() {
  const ctx = useContext(Context)
  if (!ctx) throw new Error('useI18n must be used within I18nProvider')
  return ctx
}
