package io.github.mrddream.blinkercode

// Conversation ouverte : suivi en direct, envoi, questions et formulaires.

import androidx.lifecycle.viewModelScope
import io.github.mrddream.blinkercode.data.AgentForm
import io.github.mrddream.blinkercode.data.ApiException
import io.github.mrddream.blinkercode.data.ChatFiles
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Command
import io.github.mrddream.blinkercode.data.Conversation
import io.github.mrddream.blinkercode.data.FREE
import io.github.mrddream.blinkercode.data.FileText
import io.github.mrddream.blinkercode.data.FormAnswer
import io.github.mrddream.blinkercode.data.Kept
import io.github.mrddream.blinkercode.data.LocalFiles
import io.github.mrddream.blinkercode.data.TaskState
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

// --- Conversation

/** Tant que la conversation est affichée : état et messages, plus souvent quand l'agent travaille. */
suspend fun AppViewModel.watchChat(t: ChatTarget) {
    Alerts.sync(getApplication(), t.key)
    Alerts.seen(getApplication(), t)
    try { follow(t) } finally { Alerts.sync(getApplication()) }
}

internal suspend fun AppViewModel.follow(t: ChatTarget) {
    while (true) {
        try {
            val s = api.chat(t, chat?.state?.sig.orEmpty())
            update(t) { it.receive(s, System.currentTimeMillis()) }
            if (s.messages != null) api.keepChat(t, s, s.messages)
            flush(t)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (revoked(e)) return
            update(t) { it.copy(offline = true) }
        }
        val c = chat
        delay(if (c?.state?.status.let { it == "busy" || it.isNullOrEmpty() } || c?.pending?.isNotEmpty() == true) 1_000 else 2_500)
    }
}

/** Conversation affichée, déjà vue, ou neuve avec ce qui lui reste à envoyer. */
internal fun AppViewModel.ui(t: ChatTarget) = chat?.takeIf { it.target == t } ?: chats.get(t) ?: ChatUi(t, pending = queued[t].orEmpty())
internal fun AppViewModel.update(t: ChatTarget, f: (ChatUi) -> ChatUi) { val now = f(ui(t)); if (chat?.target == t) chat = now else chats.put(t, now) }

/** Garde sur le téléphone les messages pas encore partis de cette conversation. */
internal fun AppViewModel.remember(t: ChatTarget) {
    val left = ui(t).pending.filter { it.stage != Stage.Sent }
    if (left.isEmpty()) queued.remove(t) else queued[t] = left
    api.keepQueue(queued.flatMap { (x, l) -> l.map { Kept(x.slug, x.agent, x.branch, it.key, it.text, it.files.map { f -> f.file.path }, it.files.map { f -> f.name }) } })
}

/** Réseau revenu, ou agent de nouveau libre : envoie ce qui attend dans les autres conversations. */
internal suspend fun AppViewModel.drain() {
    if (draining) return
    draining = true
    try {
        for (t in queued.keys.toList()) if ((place as? Place.Open)?.target != t || tab != Tab.Chat) {
            val s = api.chat(t, ui(t).state?.sig.orEmpty())
            update(t) { it.receive(s, System.currentTimeMillis()) }
            flush(t)
        }
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        revoked(e)
    } finally {
        draining = false
    }
}
internal fun AppViewModel.update(t: ChatTarget, id: Long, f: (Pending) -> Pending) =
    update(t) { c -> c.copy(pending = c.pending.map { if (it.id == id) f(it) else it }) }

fun AppViewModel.send() {
    val body = draft.trim()
    val p = Pending(System.nanoTime(), body, files.toList())
    when (val at = place) {
        is Place.Open -> { queue(at.target, p); write("") }
        is Place.New -> {
            val slug = project?.slug ?: FREE
            val t = ChatTarget(slug, currentAgent?.id ?: return)
            action {
                // Déjà ouverte sur ce projet : le message continue la conversation (l'écran l'annonce)
                // … sauf demande contraire : l'ancienne reste dans l'historique
                if (restart) { api.close(t); chat = null; chats.remove(t) }
                if (restart || !api.chat(t, "").alive) { api.open(t, mode, false, model); hideFinished(t) }
                restart = false
                prefs.project = slug
                write("")
                openChat(t)
                queue(t, p)
            }
        }
        is Place.Past -> Unit
    }
}

internal fun AppViewModel.queue(t: ChatTarget, p: Pending) {
    files.clear()
    update(t) { it.copy(pending = it.pending + p) }
    remember(t)
    viewModelScope.launch { flush(t) }
}

/** Envoie les messages en attente, dans l'ordre, dès que l'agent peut les recevoir. */
internal suspend fun AppViewModel.flush(t: ChatTarget) {
    if (outbox) return
    outbox = true
    try {
        while (true) {
            val c = ui(t).takeIf { !it.offline && !it.stale && it.state?.ready == true } ?: return
            val p = c.pending.firstOrNull { it.stage == Stage.Queued } ?: return
            update(t, p.id) { it.copy(stage = Stage.Sending, seenBefore = c.messages.countUser(p)) }
            try {
                val ids = p.sent.toMutableList()
                p.files.forEachIndexed { i, f ->
                    if (i >= p.sent.size) ids += api.upload(t, f.file, f.name) { r -> update(t, p.id) { it.copy(progress = (i + r) / p.files.size) } }.also { sent ->
                        if (f.isImage) withContext(Dispatchers.IO) { LocalFiles.decode(f.file.readBytes(), 900) }?.let { b -> images.put(sent.id, b) }
                    }.id
                    update(t, p.id) { it.copy(sent = ids.toList()) }
                }
                api.send(t, p.text, ids, p.key)
                update(t, p.id) { it.copy(stage = Stage.Sent, progress = 1f, at = System.currentTimeMillis()) }
                remember(t)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (revoked(e)) return
                // Réseau coupé : le message attend son retour
                if (e is IOException && (e !is ApiException || e.status in listOf(429, 502, 503, 504))) {
                    update(t) { it.copy(offline = true) }
                    update(t, p.id) { it.copy(stage = Stage.Queued, progress = 0f) }
                    return
                }
                // Refusé : le texte et les fichiers reviennent dans la zone de saisie, rien n'est perdu
                update(t) { it.copy(pending = it.pending.filterNot { x -> x.id == p.id }) }
                remember(t)
                if ((place as? Place.Open)?.target == t) {
                    if (draft.isBlank()) write(p.text)
                    files.addAll(p.files)
                } else if (prefs.draft(t.key).isBlank()) prefs.setDraft(t.key, p.text)
                message = explain(e)
                return
            }
        }
    } finally {
        outbox = false
    }
}

fun AppViewModel.answer(t: ChatTarget, menu: String, option: Int, text: String = "") = action {
    val s = api.answer(t, menu, option, text)
    update(t) { it.receive(s, System.currentTimeMillis()) }
}

/** Réponses à un formulaire : il disparaît dès qu'elles sont acceptées. */
fun AppViewModel.answerForm(t: ChatTarget, f: AgentForm, answers: List<FormAnswer>) = action {
    api.answerForm(t, f.id, answers)
    dropForm(t, f)
}
fun AppViewModel.dropForm(t: ChatTarget, f: AgentForm) { closedForm = f.id; update(t) { it.copy(state = it.state?.copy(form = null)) } }

fun AppViewModel.key(t: ChatTarget, key: String) = action { api.key(t, key) }
fun AppViewModel.reopen(t: ChatTarget) = action { api.open(t, null, true, chat?.takeIf { it.target == t }?.state?.model.orEmpty()) }

/** Autre modèle, même conversation : le serveur relance l'agent dans la session. */
fun AppViewModel.switchModel(t: ChatTarget, id: String) = action { api.model(t, id); prefs.setModel(t.agent, id); if (agent == t.agent) model = id }

fun AppViewModel.switchMode(t: ChatTarget, id: String) = action { api.mode(t, id) }

suspend fun AppViewModel.chatFiles(t: ChatTarget, sid: String): ChatFiles? = quietly { api.chatFiles(t, sid) }
suspend fun AppViewModel.chatFile(t: ChatTarget, sid: String, path: String): FileText? = quietly { api.chatFile(t, sid, path) }
suspend fun AppViewModel.task(id: String): TaskState? = quietly { api.task(id) }

/** Lecture pour un panneau : l'erreur s'affiche, et le panneau n'a rien à montrer. */
internal suspend fun <T> AppViewModel.quietly(block: suspend () -> T): T? = try { block() } catch (e: CancellationException) { throw e } catch (e: Exception) {
    if (!revoked(e)) message = explain(e)
    null
}

/** Skills et commandes de l'agent à qui ce message ira. Un serveur plus ancien ne les donne pas : liste vide. */
suspend fun AppViewModel.commands(): List<Command> {
    val at = place
    val t = when (at) {
        is Place.Open -> at.target
        is Place.New -> ChatTarget(project?.slug ?: FREE, currentAgent?.id ?: return emptyList())
        is Place.Past -> return emptyList()
    }
    return try { api.commands(t, if (at is Place.New) "new" else "") } catch (e: CancellationException) { throw e } catch (_: Exception) { emptyList() }
}
