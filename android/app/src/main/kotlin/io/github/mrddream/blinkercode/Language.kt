package io.github.mrddream.blinkercode

import android.content.Context
import android.content.res.Configuration
import android.content.res.Resources
import java.util.Locale

/** Contexte dans la langue choisie dans l'app ; vide : celle du téléphone. */
fun Context.inLanguage(language: String): Context {
    val locale = if (language.isEmpty()) Resources.getSystem().configuration.locales[0] else Locale.forLanguageTag(language)
    Locale.setDefault(locale) // dates
    if (language.isEmpty()) return this
    return createConfigurationContext(Configuration(resources.configuration).apply { setLocale(locale) })
}
