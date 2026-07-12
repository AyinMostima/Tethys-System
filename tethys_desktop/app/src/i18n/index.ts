/**
 * i18n Configuration
 * 
 * Vue I18n setup for Chinese/English language support.
 */
import { createI18n } from 'vue-i18n'
import zhCN from './locales/zh-CN.json'
import enUS from './locales/en-US.json'

// Get saved locale or default to English
const savedLocale = localStorage.getItem('tethys-locale') || 'en-US'

export const i18n = createI18n({
  legacy: false,  // Use Composition API
  locale: savedLocale,
  fallbackLocale: 'en-US',
  messages: {
    'zh-CN': zhCN,
    'en-US': enUS
  }
})

// Helper to change locale and persist
export function setLocale(locale: 'zh-CN' | 'en-US') {
  i18n.global.locale.value = locale
  localStorage.setItem('tethys-locale', locale)
}

// Get current locale
export function getLocale(): string {
  return i18n.global.locale.value
}

export default i18n
