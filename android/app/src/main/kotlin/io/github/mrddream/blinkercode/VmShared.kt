package io.github.mrddream.blinkercode

// Épingles, messages enregistrés et recherche.

import io.github.mrddream.blinkercode.data.Conversation
import io.github.mrddream.blinkercode.data.ChatTarget
import android.graphics.Bitmap
import android.net.Uri
import io.github.mrddream.blinkercode.data.ApiException
import io.github.mrddream.blinkercode.data.Tokens
import io.github.mrddream.blinkercode.data.DigestSettings
import io.github.mrddream.blinkercode.data.Digests
import io.github.mrddream.blinkercode.data.Fetch
import io.github.mrddream.blinkercode.data.Found
import io.github.mrddream.blinkercode.data.Handover
import io.github.mrddream.blinkercode.data.LocalFile
import io.github.mrddream.blinkercode.data.LocalFiles
import io.github.mrddream.blinkercode.data.Personal
import io.github.mrddream.blinkercode.data.PointDiff
import io.github.mrddream.blinkercode.data.Points
import io.github.mrddream.blinkercode.data.Site
import io.github.mrddream.blinkercode.data.Versus
import io.github.mrddream.blinkercode.data.VersusAsk
import io.github.mrddream.blinkercode.data.VersusDiff
import io.github.mrddream.blinkercode.data.typeOf
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.CancellationException

// --- Épingles, messages enregistrés, taille du texte

fun AppViewModel.pinned(key: String) = pins.any { it.key == key }
fun AppViewModel.pin(c: Conversation, on: Boolean) = share { p ->
    val rest = p.pins.filter { it.agent != c.agent || it.id != c.id }
    p.copy(pins = if (on) listOf(c.asPin()) + rest else rest)
}
fun AppViewModel.keepSnippet(text: String) = share { it.copy(snippets = listOf(text.trim()) + (it.snippets - text.trim())) }
fun AppViewModel.dropSnippet(text: String) = share { it.copy(snippets = it.snippets - text) }

/** Le serveur fait foi : on repart de ce qu'il a, le web a pu le changer entre-temps. */
private fun AppViewModel.share(change: (Personal) -> Personal) = action { syncShared(); take(api.savePersonal(change(api.personal()))) }

/** Archives communes à tous les appareils ; avec un serveur plus ancien, propres à ce téléphone. */
fun AppViewModel.archive(c: Conversation, on: Boolean) = action {
    syncShared() // celles de ce téléphone d'abord, si ce n'est pas déjà fait
    val left = prefs.archivesLeft.orEmpty()
    val p = if (on) api.archive(listOf(c.asPin())) else api.unarchive(c.asPin())
    if (p.archived == null) keepArchived(if (on) archived + c.key else archived - c.key)
    else { if (c.key in left) prefs.archivesLeft = left - c.key; take(p) }
}
val AppViewModel.archives get() = archives(sharedArchives, recent.orEmpty() + listed.orEmpty(), archived, projects.orEmpty())
private fun AppViewModel.keepArchived(keys: Set<String>) { archived = keys; prefs.setArchived(keys) }

/** Ce que ce téléphone avait archivé rejoint le serveur. Il faut savoir de quel projet : les introuvables restent ici, et seront réessayées. */
private suspend fun AppViewModel.shareArchives(p: Personal): Personal {
    val left = prefs.archivesLeft ?: prefs.archived()
    if (left.isEmpty()) { prefs.archivesLeft = left; return p }
    val known = (recent.orEmpty() + listed.orEmpty() + if (prefs.archivesLeft == null) api.recent(100) else emptyList()).filter { it.key in left }.distinctBy { it.key }
    val got = if (known.isEmpty()) p else api.archive(known.map { it.asPin() })
    prefs.archivesLeft = left - known.map { it.key }.toSet()
    return got
}

internal fun AppViewModel.take(p: Personal) {
    p.archived?.let { l -> sharedArchives = l; keepArchived(l.map { "${it.agent}:${it.id}" }.toSet() + prefs.archivesLeft.orEmpty()) }
    pins = p.pins.shown(recent.orEmpty() + pins, projects.orEmpty())
    snippets = p.snippets
    prefs.pins = pins
    prefs.snippets = snippets
}

internal suspend fun AppViewModel.syncShared() {
    val p = api.personal().let { if (it.archived != null) shareArchives(it) else it }
    if (prefs.shared) return take(p)
    val all = merged(p, pins, snippets)
    take(if (all.pins == p.pins && all.snippets == p.snippets) p else api.savePersonal(all))
    prefs.shared = true
}
fun AppViewModel.chooseCodeSize(v: Float) { codeSize = v; prefs.codeSize = v }
fun AppViewModel.chooseCodeWrap(on: Boolean) { codeWrap = on; prefs.codeWrap = on }
fun AppViewModel.chooseTextSize(v: Float) { textSize = v; prefs.textSize = v }

/** Recherche dans le texte des messages, sur le serveur. Null : pas de réponse. */
suspend fun AppViewModel.search(q: String): Found? = try { api.search(q) } catch (e: CancellationException) { throw e } catch (e: Exception) { revoked(e); null }

// --- Compte et jetons

suspend fun AppViewModel.loadMe() {
    try { me = api.me() } catch (e: CancellationException) { throw e } catch (e: Exception) { if (e is ApiException && e.status == 404) me = null }
}
fun AppViewModel.saveName(name: String) = action { me = api.saveName(name.trim()) }
fun AppViewModel.saveAvatar(uri: Uri) = action {
    val image = LocalFiles.square(getApplication(), uri)
    if (image == null) message = text(R.string.photo_bad) else { api.saveAvatar(image); me = api.me() }
}
fun AppViewModel.dropAvatar() = action { api.dropAvatar(); me = api.me() }
fun AppViewModel.cachedAvatar(): Bitmap? = me?.let { images.get("me:${it.avatar}") }
suspend fun AppViewModel.avatar(version: Long): Bitmap? = if (version == 0L) null else images.get("me:$version") ?: try {
    val raw = api.avatar()
    withContext(Dispatchers.Default) { LocalFiles.decode(raw, 256) }?.also { images.put("me:$version", it) }
} catch (e: CancellationException) {
    throw e
} catch (_: Exception) {
    null
}

/** Null : pas de réponse. `missing` : ce serveur ne donne pas encore l'historique. */
suspend fun AppViewModel.tokens(days: Int, missing: () -> Unit): Tokens? = try {
    api.tokens(days)
} catch (e: CancellationException) {
    throw e
} catch (e: Exception) {
    if (e is ApiException && e.status == 404) missing() else revoked(e)
    null
}
suspend fun AppViewModel.lastTokens(days: Int): Tokens? = withContext(Dispatchers.IO) { api.lastTokens(days) }

// --- Retour en arrière

suspend fun AppViewModel.points(t: ChatTarget): Points? = quietly { api.points(t) }
suspend fun AppViewModel.point(slug: String, id: String): PointDiff? = quietly { api.point(slug, id) }
/** `done` reçoit le point qui annule ce retour. */
fun AppViewModel.restorePoint(slug: String, id: String, done: (String) -> Unit) = action { done(api.restore(slug, id).undo) }

// --- Comparaisons

suspend fun AppViewModel.comparisons(): List<Versus>? = quietly { api.comparisons() }
suspend fun AppViewModel.comparison(id: String): Versus? = quietly { api.comparison(id) }
suspend fun AppViewModel.comparisonDiff(id: String, branch: String): VersusDiff? = quietly { api.comparisonDiff(id, branch) }
/** Les fichiers joints à la saisie partent avec la demande. Déjà envoyés, ils ne le sont pas deux fois si le serveur demande confirmation. */
fun AppViewModel.compare(slug: String, prompt: String, runs: List<VersusAsk>, done: () -> Unit) {
    val joined = files.toList()
    val sent = mutableListOf<String>()
    trusting { ok ->
        try {
            for ((i, f) in joined.withIndex()) if (i >= sent.size) sent += api.upload(ChatTarget(slug, runs[0].agent), f.file, f.name) { uploading = (i + it) / joined.size }.id
        } finally {
            uploading = null
        }
        val v = api.compare(slug, prompt, runs, sent, ok)
        if (draft.trim() == prompt) write("")
        joined.forEach(::detach)
        done()
        openVersus(v.id)
    }
}
fun AppViewModel.openVersus(id: String) { versusId = id; tab = Tab.Versus }
fun AppViewModel.keepVersion(id: String, branch: String, mine: String, done: () -> Unit) = action {
    try { if (api.keepVersion(id, branch, mine)) message = text(R.string.keep_aside) } finally { done() }
}
fun AppViewModel.dropComparison(id: String, done: () -> Unit) = action { api.dropComparison(id); done() }

// --- Relais vers une autre IA, résumé du jour

suspend fun AppViewModel.handover(t: ChatTarget): Handover? = quietly { api.handover(t) }

/** Ouvre l'autre IA avec le résumé dans la saisie et la conversation jointe. Rien n'est envoyé. */
fun AppViewModel.relay(t: ChatTarget, agent: String, text: String, h: Handover, done: () -> Unit) = action {
    val f = java.io.File(LocalFiles.folder(getApplication()), UUID.randomUUID().toString())
    val data = api.file(h.file.id)
    withContext(Dispatchers.IO) { f.writeBytes(data) }
    done()
    switchAgent(t, agent)
    write(listOf(text.trim(), draft.trim()).filter(String::isNotEmpty).joinToString("\n\n"))
    files += LocalFile(f, h.file.name, typeOf(h.file.name))
}

suspend fun AppViewModel.digests(): Digests? = quietly { api.digests() }
fun AppViewModel.saveDigest(s: DigestSettings, done: (Digests) -> Unit) = action { done(api.saveDigest(s.copy(tz = java.util.TimeZone.getDefault().id))) }

// --- Fichiers d'un projet

fun AppViewModel.openFiles(slug: String) { gitSlug = slug; if (tab != Tab.Files) gitFrom = tab; tab = Tab.Files }

/** Le résultat, ou l'explication du serveur : la lecture est fermée tant qu'elle n'est pas activée sur le web. */
internal suspend fun <T> AppViewModel.told(what: suspend () -> T): Pair<T?, String> = try { what() to "" } catch (e: CancellationException) { throw e } catch (e: Exception) { revoked(e); null to explain(e) }
suspend fun AppViewModel.tree(slug: String, path: String) = told { api.tree(slug, path) }
suspend fun AppViewModel.projectFile(slug: String, path: String) = told { api.projectFile(slug, path) }
suspend fun AppViewModel.projectImage(slug: String, path: String): Pair<Bitmap?, String> = told { api.projectImage(slug, path).let { raw -> withContext(Dispatchers.Default) { LocalFiles.decode(raw, 1600) } } }
fun AppViewModel.fetchOf(slug: String, path: String) = Fetch("projet:$slug:$path", path.substringAfterLast('/'), typeOf(path), "m/api/projects/$slug/file", mapOf("path" to path, "raw" to "1"))

// --- Aperçu du site

fun AppViewModel.openSite(slug: String) { gitSlug = slug; if (tab != Tab.Site) gitFrom = tab; tab = Tab.Site }

/** L'état du site, ou l'explication du serveur : l'aperçu est fermé tant qu'il n'est pas activé sur le web. */
suspend fun AppViewModel.site(slug: String): Pair<Site?, String> = told { api.site(slug) }
fun AppViewModel.showSite(slug: String, port: Int?, folder: String?, done: (String) -> Unit) = action { done(api.openSite(slug, port, folder)) }
fun AppViewModel.startSite(slug: String, done: () -> Unit) = action { api.startSite(slug); done() }
fun AppViewModel.stopSite(slug: String, done: () -> Unit) = action { api.stopSite(slug); done() }
suspend fun AppViewModel.sitePage(slug: String, token: String, path: String, accept: String) = api.sitePage(slug, token, path, accept)

// --- Raccourcis de l'icône

/** Touché sur l'écran d'accueil : ouvre un écran, n'envoie jamais rien. */
fun AppViewModel.openShortcut(what: String, slug: String) {
    if (access != Access.Ready) return
    when (what) {
        "last" -> chatTarget(prefs.last)?.let { openChat(it) } ?: newChat()
        "project" -> newChat(slug.takeIf { chatTarget("$it|claude|") != null })
        else -> newChat()
    }
}
