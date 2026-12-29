package io.github.mrddream.blinkercode

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews
import io.github.mrddream.blinkercode.data.Alert
import io.github.mrddream.blinkercode.data.Api
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.KeystoreIdentity
import io.github.mrddream.blinkercode.data.Prefs
import io.github.mrddream.blinkercode.data.Session
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

private const val REFRESH = "io.github.mrddream.blinkercode.REFRESH"

/** Écran d'accueil : les sessions en cours, celles qui attendent une réponse d'abord. */
class Widget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) { refresh(context); fetch(context) }
    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, options: Bundle) = refresh(context)
    override fun onReceive(context: Context, intent: Intent) { if (intent.action == REFRESH) fetch(context) else super.onReceive(context, intent) }

    private fun fetch(context: Context) {
        val p = Prefs(context)
        if (p.deviceId.isEmpty() || p.code.isNotEmpty()) return
        val done = goAsync()
        CoroutineScope(Dispatchers.IO).launch { try { load(context, Api(p, KeystoreIdentity())) } finally { done.finish() } }
    }

    companion object {
        private fun ids(c: Context) = AppWidgetManager.getInstance(c).getAppWidgetIds(ComponentName(c, Widget::class.java))

        /** Depuis la veille, dans son autre processus : le widget relit lui-même l'état. */
        fun ask(c: Context) { if (ids(c).isNotEmpty()) c.sendBroadcast(Intent(c, Widget::class.java).setAction(REFRESH)) }

        /** Lit l'état actuel sur le serveur, si un widget est posé. */
        suspend fun load(c: Context, api: Api) {
            if (ids(c).isEmpty()) return
            try { show(c, withTimeout(8_000) { api.live().first() }.repos) } catch (_: Exception) { } // hors connexion : le dernier état reste, avec son heure
        }

        fun show(c: Context, sessions: List<Session>) {
            val p = Prefs(c)
            val text = Json.encodeToString(sessions.ordered().map { it.copy(question = "") })
            if (ids(c).isEmpty()) { if (p.widget.isNotEmpty()) p.widget = ""; return }
            if (text == p.widget) return
            p.widget = text
            refresh(c)
        }

        fun refresh(base: Context) {
            val ids = ids(base)
            if (ids.isEmpty()) return
            val p = Prefs(base)
            val c = base.inLanguage(p.language)
            val m = AppWidgetManager.getInstance(base)
            val all = if (p.deviceId.isEmpty()) emptyList() else runCatching { Json.decodeFromString<List<Session>>(p.widget) }.getOrDefault(emptyList())
            for (id in ids) {
                val height = m.getAppWidgetOptions(id).getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT, 110)
                m.updateAppWidget(id, views(base, c, p, all, ((height - 52) / 40).coerceIn(1, 8)))
            }
        }

        private fun views(base: Context, c: Context, p: Prefs, all: List<Session>, max: Int) = RemoteViews(base.packageName, R.layout.widget).apply {
            val waiting = all.count { it.status == "waiting" }
            setTextViewText(R.id.title, if (waiting > 0) c.resources.getQuantityString(R.plurals.widget_waiting, waiting, waiting) else c.getString(R.string.app_name))
            setOnClickPendingIntent(android.R.id.background, Alerts.open(base, null))
            setOnClickPendingIntent(R.id.refresh, PendingIntent.getBroadcast(base, 0, Intent(base, Widget::class.java).setAction(REFRESH), PendingIntent.FLAG_IMMUTABLE))
            removeAllViews(R.id.rows)
            // Verrou de l'application : des nombres, pas de noms de projets
            val rows = if (p.lock) listOf(null to c.resources.getQuantityString(R.plurals.widget_open, all.size, all.size))
                else if (all.isEmpty()) listOf(null to c.getString(R.string.no_session)) else all.take(max).map { it to it.title.ifEmpty { it.name } }
            for ((s, name) in rows) addView(R.id.rows, RemoteViews(base.packageName, R.layout.widget_row).apply {
                setTextViewText(R.id.name, name)
                setViewVisibility(R.id.dot, if (s == null) View.GONE else View.VISIBLE)
                if (s == null) return@apply
                setTextColor(R.id.dot, when (s.status) { "waiting" -> 0xFFE08A00; "busy" -> 0xFF2A9D8F; "idle" -> 0xFF2E9E57; else -> 0xFF8A8A85 }.toInt())
                setTextViewText(R.id.state, c.getString(when (s.status) { "waiting" -> R.string.status_waiting; "busy" -> R.string.status_busy; "idle" -> R.string.status_idle; else -> R.string.status_starting }))
                setOnClickPendingIntent(R.id.row, Alerts.open(base, Alert(0, "widget:" + ChatTarget(s.slug, s.agent, s.branch).key, slug = s.slug, agent = s.agent, branch = s.branch)))
            })
        }
    }
}
