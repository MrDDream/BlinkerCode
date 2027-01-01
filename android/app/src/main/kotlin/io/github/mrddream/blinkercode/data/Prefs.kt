package io.github.mrddream.blinkercode.data

import android.content.Context
import android.content.SharedPreferences
import androidx.core.content.edit
import kotlin.properties.ReadWriteProperty
import kotlin.reflect.KProperty
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

/** Ce que l'accès au serveur doit retenir. Les clés, elles, sont dans [Identity]. */
interface DeviceStore {
    var server: String
    var deviceId: String
    var pin: String     // empreinte du certificat du serveur, sans passerelle ; vide : passerelle et HTTPS ordinaire
    var hosts: String   // ses adresses, séparées par des virgules
}

/** Préférences privées de l'application, exclues des sauvegardes (voir le manifeste). */
class Prefs(context: Context) : DeviceStore {
    private val p = context.getSharedPreferences("blinkercode", Context.MODE_PRIVATE)
    override var server by text("server")
    override var deviceId by text("device")
    override var pin by text("pin")
    override var hosts by text("hosts")
    var deviceName by text("name")
    var code by text("code")            // code à comparer, tant que l'appareil n'est pas validé
    var project by text("project")      // derniers choix, proposés pour la conversation suivante
    var agent by text("agent")
    var theme by text("theme")          // "", light ou dark
    var localAsked: Boolean             // accès au réseau local déjà demandé (Android 17)
        get() = p.getBoolean("local_asked", false)
        set(v) = p.edit { putBoolean("local_asked", v) }
    var oled: Boolean                   // fond noir quand le thème est sombre
        get() = p.getBoolean("oled", false)
        set(v) = p.edit { putBoolean("oled", v) }
    var language by text("language")    // "", fr ou en
    var lock: Boolean
        get() = p.getBoolean("lock", false)
        set(v) = p.edit { putBoolean("lock", v) }

    var alerts: Boolean                 // prévenir quand un agent a fini ou pose une question
        get() = p.getBoolean("alerts", false)
        set(v) = p.edit { putBoolean("alerts", v) }
    var alertsAsked: Boolean            // proposé une fois
        get() = p.getBoolean("alertsAsked", false)
        set(v) = p.edit { putBoolean("alertsAsked", v) }
    var watching: Boolean               // la veille a été démarrée : à prévenir si l'on coupe les alertes
        get() = p.getBoolean("watching", alerts)
        set(v) = p.edit { putBoolean("watching", v) }

    fun mode(agent: String) = p.getString("mode:$agent", null)
    fun setMode(agent: String, mode: String) = p.edit { putString("mode:$agent", mode) }
    fun model(agent: String) = p.getString("model:$agent", "").orEmpty()
    fun setModel(agent: String, model: String) = p.edit { putString("model:$agent", model) }
    fun draft(key: String) = p.getString("draft:$key", "").orEmpty()
    fun setDraft(key: String, text: String) = p.edit { if (text.isBlank()) remove("draft:$key") else putString("draft:$key", text) }
    var codeSize: Float                 // taille du code dans les fichiers d'un projet
        get() = p.getFloat("codeSize", 1f)
        set(v) = p.edit { putFloat("codeSize", v) }
    var codeWrap: Boolean               // lignes longues repliées, sinon elles défilent
        get() = p.getBoolean("codeWrap", true)
        set(v) = p.edit { putBoolean("codeWrap", v) }
    var pastCount: Int                  // conversations passées à montrer
        get() = p.getInt("pastCount", 50)
        set(v) = p.edit { putInt("pastCount", v) }
    var pastProject by text("pastProject") // et leur projet, vide pour tous
    var textSize: Float                 // taille du texte des conversations, en plus de celle du téléphone
        get() = p.getFloat("textSize", 1f)
        set(v) = p.edit { putFloat("textSize", v) }
    /** Conversations épinglées, avec de quoi les afficher quand elles sortent de l'historique récent. */
    var pins: List<Conversation>
        get() = runCatching { Json.decodeFromString<List<Conversation>>(p.getString("pins", "[]")!!) }.getOrDefault(emptyList())
        set(v) = p.edit { putString("pins", Json.encodeToString(v)) }
    var snippets: List<String>          // messages enregistrés
        get() = runCatching { Json.decodeFromString<List<String>>(p.getString("snippets", "[]")!!) }.getOrDefault(emptyList())
        set(v) = p.edit { putString("snippets", Json.encodeToString(v)) }
    var shared: Boolean                 // épingles et messages déjà réunis avec ceux du serveur
        get() = p.getBoolean("shared", false)
        set(v) = p.edit { putBoolean("shared", v) }
    var last by text("last")            // dernière conversation ouverte, pour le raccourci de l'icône
    var widget: String                  // dernier état montré par le widget
        get() = p.getString("widget", "").orEmpty()
        set(v) = p.edit { putString("widget", v) }

    fun hidden(): Set<String> = p.getStringSet("hidden", emptySet()).orEmpty()
    fun hide(id: String) = p.edit { putStringSet("hidden", (hidden() + id).toList().takeLast(100).toSet()) }
    fun archived(): Set<String> = p.getStringSet("archived", emptySet()).orEmpty()
    fun setArchived(ids: Set<String>) = p.edit { putStringSet("archived", ids) }
    /** Archives d'avant leur mise en commun, pas encore connues du serveur. Null : rien n'a encore été mis en commun. */
    var archivesLeft: Set<String>?
        get() = p.getStringSet("archives_left", null)
        set(v) = p.edit { putStringSet("archives_left", v) }

    /** Appareil retiré : tout part, sauf l'apparence choisie. */
    fun clear() { val t = theme; val o = oled; val l = language; p.edit { clear() }; theme = t; oled = o; language = l }

    private fun text(key: String) = object : ReadWriteProperty<Any, String> {
        override fun getValue(thisRef: Any, property: KProperty<*>) = prefs().getString(key, "").orEmpty()
        override fun setValue(thisRef: Any, property: KProperty<*>, value: String) = prefs().edit { putString(key, value) }
    }

    private fun prefs(): SharedPreferences = p
}
