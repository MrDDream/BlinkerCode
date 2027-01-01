package io.github.mrddream.blinkercode

import io.github.mrddream.blinkercode.data.Project
import io.github.mrddream.blinkercode.data.ChatFile
import io.github.mrddream.blinkercode.data.ChatState
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Command
import io.github.mrddream.blinkercode.data.Conversation
import io.github.mrddream.blinkercode.data.Delegation
import io.github.mrddream.blinkercode.data.LocalFile
import io.github.mrddream.blinkercode.data.Message
import io.github.mrddream.blinkercode.data.Session
import io.github.mrddream.blinkercode.data.Agent
import io.github.mrddream.blinkercode.data.Limit
import io.github.mrddream.blinkercode.data.Usage
import io.github.mrddream.blinkercode.data.Personal
import io.github.mrddream.blinkercode.data.Pin
import io.github.mrddream.blinkercode.data.FoundSkill
import io.github.mrddream.blinkercode.data.Schedule
import io.github.mrddream.blinkercode.data.Skill
import io.github.mrddream.blinkercode.data.SkillsFound
import io.github.mrddream.blinkercode.data.Timing
import java.text.Normalizer
import java.time.Instant
import java.util.UUID
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.ZoneOffset

/** Ce qui occupe l'écran principal. */
sealed interface Place {
    data class New(val slug: String?) : Place
    data class Open(val target: ChatTarget) : Place
    data class Past(val conversation: Conversation) : Place
}

/** Les quatre premiers sont dans la barre du bas ; les autres s'ouvrent depuis le tiroir ou les réglages. */
enum class Tab { Chat, Sessions, Projects, Usage, Tasks, Settings, Skills, Schedules, Deploys, Git, Versus, Digest, Site, Files }

val Tab.parent get() = if (this in setOf(Tab.Skills, Tab.Schedules, Tab.Deploys, Tab.Versus, Tab.Digest)) Tab.Settings else Tab.Chat

/** Ce que montre l'onglet des conversations. */
enum class Shelf { Open, Past, Archived }

val Conversation.key get() = "$agent:$id"

/** Conversations passées, sans (ou seulement) celles rangées dans les archives. */
fun List<Conversation>.shelf(archived: Set<String>, inArchive: Boolean) = filter { (it.key in archived) == inArchive }

/** Conversations archivées : ce que le serveur en garde, complété par l'historique. Sans liste du serveur, celles de ce téléphone. */
fun archives(shared: List<Pin>?, recent: List<Conversation>?, here: Set<String>, projects: List<Project>): List<Conversation> {
    val known = recent.orEmpty()
    val list = shared?.shown(known, projects).orEmpty()
    return (list + known.shelf(here, true)).distinctBy { it.key }.sortedByDescending { it.mtime }
}

// --- Filtres des skills et des tâches planifiées, les mêmes que sur le web

/** Sans accents ni majuscules. */
fun plain(s: String) = Normalizer.normalize(s, Normalizer.Form.NFD).replace(Regex("\\p{Mn}+"), "").lowercase()

/** Chaque mot cherché est quelque part dans ces textes. */
fun has(q: String, vararg texts: String): Boolean { val all = plain(texts.joinToString(" ")); return plain(q.trim()).split(Regex("\\s+")).all { it in all } }

fun Schedule.fits(pick: String) = when (pick) { "on" -> enabled; "off" -> !enabled; "bad" -> missing || runs.firstOrNull()?.status == "error"; else -> true }
val Schedule.over get() = next == null && timing.type == "once" && runs.isNotEmpty()
val Timing.workdays get() = type == "weekly" && days?.sorted() == listOf(0, 1, 2, 3, 4)

// --- Skills

/** Toutes les IA cochées : aucune limite. Vide se lit de la même façon. */
val AGENTS = listOf("claude", "codex", "antigravity")
fun Skill.usedBy(agent: String) = agent.isEmpty() || agents.isEmpty() || agent in agents
val FoundSkill.free get() = error.isEmpty() && known != "other"
/** L'auteur ne veut pas que l'IA le charge d'elle-même. */
val BY_NAME = "disable-model-invocation"
/** Cochés d'avance : tout pour un plugin demandé par son nom ou un seul skill, sinon ceux à mettre à jour. */
fun SkillsFound.preset(): Set<Int> { val ok = skills.indices.filter { skills[it].free }; return ok.filter { plugin || ok.size == 1 || skills[it].known == "same" }.toSet() }

// --- Divers

/** Adresses d'une application déployée, à ouvrir dans le navigateur : http et https seulement. */
fun sites(fqdn: String) = fqdn.split(',').map(String::trim).filter(String::isNotEmpty).map { if ("://" in it) it else "https://$it" }
    .filter { Regex("https?://[^\\s/@]+(/\\S*)?", RegexOption.IGNORE_CASE).matches(it) }

/** Qui a fait un modèle local, d'après son nom : le premier reconnu l'emporte (MAKERS, dans static/ui/agents.js). */
private val MAKERS = listOf("qwen" to "qwen|qwq|qvq", "mistral" to "mi[sx]tral|devstral|codestral|magistral|ministral|pixtral", "deepseek" to "deepseek", "gemma" to "gemma", "openai" to "gpt-?oss",
    "llama" to "llama", "phi" to "(?:^|[/_-])phi-?\\d", "glm" to "(?:^|[/_-])(?:chat)?glm", "kimi" to "kimi", "granite" to "granite", "nemotron" to "nemotron", "cohere" to "command-?[ar]|(?:^|[/_-])aya",
    "minimax" to "minimax").map { (id, re) -> id to Regex(re) }
fun isLocal(model: String) = model.startsWith("local/")
fun maker(model: String): String? {
    val name = modelId(model).removePrefix("local/").lowercase()
    return MAKERS.mapNotNull { (id, re) -> re.find(name)?.let { id to it.range.first } }.minByOrNull { it.second }?.first
}

/**
 * Première fois : ce que ce téléphone avait gardé rejoint ce qu'a le serveur, sans rien perdre du serveur.
 * Ses limites : 30 épingles, 60 messages de 8 000 caractères.
 */
fun merged(server: Personal, pins: List<Conversation>, snippets: List<String>) = Personal(
    (server.pins + pins.map { it.asPin() }).distinctBy { it.agent to it.id }.take(30),
    (server.snippets + snippets.map(String::trim).filter { it.isNotEmpty() && it.length <= 8_000 }).distinct().take(60),
)

fun Conversation.asPin() = Pin(slug, agent, id, title.take(200))

/** Épingles du serveur, complétées par ce que l'historique sait d'elles. */
fun List<Pin>.shown(known: List<Conversation>, projects: List<Project>) = map { p ->
    known.firstOrNull { it.agent == p.agent && it.id == p.id }?.copy(snippet = "")
        ?: Conversation(p.id, p.title, 0.0, p.agent, p.slug, projects.firstOrNull { it.slug == p.slug }?.name?.ifEmpty { null } ?: p.slug)
}

/** « slug|agent|branche » → la conversation, si le texte est bien formé. */
fun chatTarget(key: String): ChatTarget? {
    val (slug, agent, branch) = key.split('|', limit = 3).takeIf { it.size == 3 } ?: return null
    return if (Regex("[A-Za-z0-9][A-Za-z0-9._-]*").matches(slug) && Regex("[a-z]+").matches(agent)) ChatTarget(slug, agent, branch.ifEmpty { null }) else null
}

/** Recherche de l'onglet Projets. */
fun List<Project>.matching(query: String): List<Project> {
    val q = query.trim()
    return filter { p -> q.isEmpty() || p.name.contains(q, true) || p.slug.contains(q, true) || p.description.contains(q, true) }
}

enum class Stage { Queued, Sending, Sent }

/** Message écrit ici, pas encore relu dans la conversation de l'agent. */
data class Pending(
    val id: Long, val text: String, val files: List<LocalFile> = emptyList(),
    val stage: Stage = Stage.Queued, val progress: Float = 0f, val seenBefore: Int = 0, val at: Long = 0,
    val key: String = UUID.randomUUID().toString(), val sent: List<String> = emptyList(), // fichiers déjà sur le serveur
)

data class ChatUi(
    val target: ChatTarget,
    val state: ChatState? = null,
    val messages: List<Message> = emptyList(),
    val pending: List<Pending> = emptyList(),
    val offline: Boolean = false,
    val stale: Boolean = false, // relue sur le téléphone, pas encore confirmée par le serveur
)

fun List<Message>.countUser(p: Pending) =
    count { it.role == "user" && if (p.text.isBlank()) it.files.size == p.files.size && it.files.isNotEmpty() else it.text.trim() == p.text.trim() }

/** Applique un état reçu : garde les messages si rien n'a changé, retire les envois maintenant visibles. */
fun ChatUi.receive(s: ChatState, now: Long): ChatUi {
    val msgs = s.messages ?: messages
    return copy(
        state = s, messages = msgs, offline = false, stale = false,
        // Une commande comme /clear n'apparaît jamais dans la conversation : on l'oublie quand l'agent est au repos
        pending = pending.filterNot { it.stage == Stage.Sent && (msgs.countUser(it) > it.seenBefore || (s.status == "idle" && now - it.at > 8_000)) },
    )
}

/** L'agent peut recevoir un message (pas en train de démarrer, ni devant une question). */
val ChatState.ready get() = alive && (status == "idle" || status == "busy")

sealed interface ChatRow {
    data class User(val message: Message) : ChatRow
    data class Local(val pending: Pending) : ChatRow
    data class Reply(val text: String) : ChatRow
    data object Interrupted : ChatRow
    data class Tools(val calls: List<Message>) : ChatRow
    /** Fichiers remis par l'agent. */
    data class Given(val message: Message) : ChatRow
    data class Delegated(val delegation: Delegation) : ChatRow
}

/** Images affichées par cette ligne, dans l'ordre. */
fun ChatRow.pictures(): List<ChatFile> = when (this) {
    is ChatRow.User -> message.files
    is ChatRow.Tools -> calls.flatMap { it.images }
    is ChatRow.Given -> message.given.filter { it.exists }
    else -> emptyList()
}.filter { it.isImage }

private val EDITS = setOf("Edit", "MultiEdit", "NotebookEdit", "replace_file_content", "multi_replace_file_content", "edit_file", "Fichiers", "Files")

/** Nature d'une action ; un serveur plus ancien ne la donne pas. */
val Message.action get() = kind.ifEmpty {
    when (text) {
        in EDITS -> "edit"
        "Write", "write_to_file", "write_file" -> "create"
        "Bash", "run_command", "Commande", "Command" -> "run"
        "Read", "view_file", "read_file" -> "read"
        else -> "other"
    }
}

/** Fichier : son nom et ses deux derniers dossiers, le début du chemin n'apprend rien. Autre action : telle quelle. */
val Message.shownDetail: String get() {
    if (action !in setOf("edit", "create", "read") || detail.count { it == '/' } < 3 || ' ' in detail) return detail
    return "…/" + detail.split('/').takeLast(3).joinToString("/")
}

/** Morceau du résumé : « modifié 6 fichiers ». `names` : les fichiers, pour les citer quand il y en a peu. */
data class Part(val action: String, val count: Int, val names: List<String> = emptyList())

/** Une suite d'actions en une ligne. `title` : l'intention, quand il n'y a qu'une action qui la donne. */
data class Summary(val title: String?, val parts: List<Part>, val failed: Int, val add: Int, val del: Int)

private fun List<Message>.names() = flatMap { m -> m.paths.ifEmpty { listOf(m.detail).filter(String::isNotEmpty) } }.map { it.substringAfterLast('/') }.distinct()

fun summary(calls: List<Message>): Summary {
    val by = calls.groupBy { it.action }
    val created = by["create"].orEmpty().names()
    val edited = by["edit"].orEmpty().names() - created.toSet()
    val parts = buildList {
        if (edited.isNotEmpty()) add(Part("edit", edited.size, edited))
        if (created.isNotEmpty()) add(Part("create", created.size, created))
        by["run"]?.let { add(Part("run", it.size)) }
        by["read"]?.let { add(Part("read", it.names().size.coerceAtLeast(1))) }
        for (k in listOf("search", "web", "agent")) by[k]?.let { add(Part(k, it.size)) }
        by["other"]?.let { l -> add(Part("other", l.size, l.map { it.text }.distinct())) }
    }
    return Summary(calls.singleOrNull()?.desc?.ifEmpty { null }, parts, calls.count { it.error }, calls.sumOf { it.add }, calls.sumOf { it.del })
}

/** 45s, 9min 49s, 1h 05min. */
fun clock(seconds: Long): String {
    val s = seconds.coerceAtLeast(0)
    return when {
        s < 60 -> "${s}s"
        s < 3600 -> "${s / 60}min ${"%02d".format(s % 60)}s"
        else -> "${s / 3600}h ${"%02d".format(s % 3600 / 60)}min"
    }
}

/** Un choix s'écrit « modèle@effort » ; vide : ceux réglés dans l'agent. */
fun modelId(choice: String) = choice.substringBefore('@')
fun modelEffort(choice: String) = choice.substringAfter('@', "")
fun modelChoice(id: String, effort: String) = if (effort.isEmpty()) id else "$id@$effort"
fun Agent.effortsOf(id: String) = if (id.isEmpty()) efforts else models.firstOrNull { it.id == id }?.efforts.orEmpty()
fun Agent.offers(choice: String) = (modelId(choice).isEmpty() || models.any { it.id == modelId(choice) }) &&
    (modelEffort(choice).isEmpty() || modelEffort(choice) in effortsOf(modelId(choice)))

/** Limite à surveiller : la session de 5 h pour Claude, la fenêtre la plus courte pour les autres. */
fun Usage.main(): Limit? = (limits.firstOrNull { it.id == "session" } ?: limits.minByOrNull { if (it.window > 0) it.window else Double.MAX_VALUE })?.now()

/**
 * Fil affiché : actions qui se suivent regroupées, puis messages en route et sous-tâches.
 * `busy` : l'action en cours est montrée par la ligne animée, pas encore dans le résumé.
 */
fun chatRows(messages: List<Message>, pending: List<Pending> = emptyList(), delegations: List<Delegation> = emptyList(), busy: Boolean = false): List<ChatRow> {
    val out = mutableListOf<ChatRow>()
    val now = messages.lastOrNull()?.takeIf { busy && it.role == "tool" && !it.done }
    for (m in if (now != null) messages.dropLast(1) else messages) when (m.role) {
        "user" -> out += if (m.text.startsWith("[Request interrupted by user")) ChatRow.Interrupted else ChatRow.User(m.copy(text = m.text.trim()))
        "tool" -> if (m.given.isNotEmpty()) out += ChatRow.Given(m) else {
            val last = out.lastOrNull()
            if (last is ChatRow.Tools) out[out.lastIndex] = ChatRow.Tools(last.calls + m) else out += ChatRow.Tools(listOf(m))
        }
        else -> if (m.text.isNotBlank()) out += ChatRow.Reply(m.text.trim())
    }
    return out + pending.map(ChatRow::Local) + delegations.map(ChatRow::Delegated)
}

/** Sous-tâches montrées dans une conversation : celles d'aujourd'hui, demandes en attente comprises. */
fun List<Delegation>.of(t: ChatTarget, hidden: Set<String>, nowSeconds: Double) =
    filter { it.slug == t.slug && it.source == t.agent && it.branch == t.branch && it.id !in hidden && it.status !in setOf("refused", "expired") && nowSeconds - it.created < 86_400 }
        .sortedBy { it.created }

/** Dernière réponse d'un tour : c'est sous elle que se placent « Copier », « Partager »… */
fun List<ChatRow>.endsTurn(i: Int, busy: Boolean) = this[i] is ChatRow.Reply && when (getOrNull(i + 1)) {
    null -> !busy
    is ChatRow.Reply, is ChatRow.Tools -> false
    else -> true
}

enum class Age { Today, Yesterday, Week, Older }

fun age(seconds: Double, today: LocalDate, zone: ZoneId): Age {
    val days = today.toEpochDay() - Instant.ofEpochSecond(seconds.toLong()).atZone(zone).toLocalDate().toEpochDay()
    return if (days <= 0) Age.Today else if (days == 1L) Age.Yesterday else if (days < 7) Age.Week else Age.Older
}

/** Sessions du tiroir : celles qui attendent une réponse d'abord. */
fun List<Session>.ordered() = filter { it.alive }.sortedWith(compareBy({ when (it.status) { "waiting" -> 0; "busy" -> 1; else -> 2 } }, { it.name.lowercase() }))

/** « 2026-12-28T17:00:00Z » ou « 2026-12-28 17:00:00 » (UTC) en secondes. */
fun isoSeconds(text: String): Double? = runCatching {
    val t = text.trim().replace(' ', 'T')
    (if (Regex("(Z|[+-]\\d\\d:?\\d\\d)$").containsMatchIn(t)) OffsetDateTime.parse(t).toInstant() else LocalDateTime.parse(t).toInstant(ZoneOffset.UTC)).epochSecond.toDouble()
}.getOrNull()

/** Vrai si `offered` (« 0.10.0 ») est plus récente que `mine` (« 0.9.2-debug »). */
fun newer(offered: String, mine: String): Boolean {
    fun parts(v: String) = Regex("\\d+").findAll(v.substringBefore('-')).map { it.value.toInt() }.toList()
    val a = parts(offered)
    val b = parts(mine)
    if (a.isEmpty()) return false
    for (i in 0 until maxOf(a.size, b.size)) { val d = a.getOrElse(i) { 0 } - b.getOrElse(i) { 0 }; if (d != 0) return d > 0 }
    return false
}

/** Réponses proposées dans une notification : la première qui accepte et celle qui refuse, jamais « toujours autoriser ». */
fun quickAnswers(options: List<String>): List<Int> = listOf(options.indexOfFirst { !isRefusal(it) }, options.indexOfFirst(::isRefusal)).filter { it >= 0 }

/** Libellé d'un bouton de notification : « No, and tell Claude what to do » → « No ». */
fun shortAnswer(option: String) = option.substringBefore(',').trim().ifEmpty { option }.take(40)

/** Réponse qui refuse ou annule : présentée à part, jamais comme action principale. */
fun isRefusal(option: String) = Regex("^(no|non|deny|reject|cancel|annuler|refuser|exit|quit|back)\\b", RegexOption.IGNORE_CASE).containsMatchIn(option.trim())

/** Nom d'un dépôt d'après son adresse : « git@hote:groupe/mon-app.git » → « mon-app ». */
fun repoName(url: String) = url.trim().trimEnd('/').removeSuffix(".git").let { if ('/' in it || ':' in it) it.substringAfterLast('/').substringAfterLast(':') else "" }

/** « / » en début de message : les commandes de l'IA, puis les skills ; dans chaque groupe, le début du nom d'abord, puis un morceau du nom, puis la description. Null : ce n'est pas une commande en cours d'écriture. */
fun slashQuery(draft: String) = Regex("^/([\\w:.-]*)$").find(draft)?.groupValues?.get(1)

fun suggest(rows: List<Command>, typed: String): List<Command> {
    fun plain(s: String) = java.text.Normalizer.normalize(s, java.text.Normalizer.Form.NFD).replace(Regex("\\p{M}+"), "").lowercase()
    val q = plain(typed)
    fun rank(c: Command) = plain(c.name).let { n ->
        when {
            n.startsWith(q) || n.substringAfterLast(':').startsWith(q) -> 0
            q in n -> 1
            q.length > 2 && q in plain(c.description) -> 2
            else -> 3
        }
    }
    return rows.filter { rank(it) < 3 }.sortedWith(compareBy({ !it.own }, ::rank))
}
