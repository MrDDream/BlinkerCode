package io.github.mrddream.blinkercode

import android.content.Context
import android.content.Intent
import android.util.Log
import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat

/** Raccourcis montrés en restant appuyé sur l'icône : nouvelle conversation, la dernière, un projet. */
object Shortcuts {
    const val OPEN = "io.github.mrddream.blinkercode.SHORTCUT"

    /** `project` : identifiant et nom ; null si l'application est verrouillée, son nom se lirait sur l'écran d'accueil. */
    fun show(c: Context, project: Pair<String, String>?) = quietly {
        ShortcutManagerCompat.setDynamicShortcuts(c, listOfNotNull(
            item(c, "new", c.getString(R.string.new_chat), R.drawable.ic_new_chat),
            item(c, "last", c.getString(R.string.last_chat), R.drawable.ic_chats),
            project?.let { (slug, name) -> item(c, "project", name, R.drawable.ic_folder, slug) },
        ))
    }

    /** Appareil retiré : plus rien à ouvrir. */
    fun clear(c: Context) = quietly { ShortcutManagerCompat.removeAllDynamicShortcuts(c) }

    private fun item(c: Context, what: String, label: String, icon: Int, slug: String = "") = ShortcutInfoCompat.Builder(c, what)
        .setShortLabel(label.take(40)).setIcon(IconCompat.createWithResource(c, icon))
        .setIntent(Intent(c, MainActivity::class.java).setAction(OPEN).putExtra("what", what).putExtra("slug", slug)).build()

    // Certains lanceurs n'en veulent pas, et Android limite le nombre de mises à jour
    private fun quietly(run: () -> Unit) = try { run() } catch (e: IllegalStateException) { note(e) } catch (e: IllegalArgumentException) { note(e) }
    private fun note(e: Exception) { Log.w("BlinkerCode", "raccourcis : ${e.message}") }
}
