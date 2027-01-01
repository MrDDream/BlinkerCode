package io.github.mrddream.blinkercode.data

import kotlinx.serialization.EncodeDefault
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** Dossier des conversations sans projet, tel que le serveur le nomme. */
const val FREE = "conversation-libre"

@Serializable
data class Challenge(val nonce: String, val time: Long)

@Serializable
data class SessionReply(val status: String = "", val session: String = "", val desk: List<String> = emptyList())  // desk : adresses de l'entrée directe

@Serializable
data class Project(
    val slug: String, val name: String = "", val description: String = "",
    val icon: Long = 0,                 // version du logo ; 0 : pas de logo
    val platforms: List<String> = emptyList(),
    val git: Git? = null,
)

@Serializable
data class Git(val branch: String = "", val changes: Int = 0)

@Serializable
data class Mode(val id: String, val label: String = "", val hint: String = "")

@Serializable
data class Agent(
    val id: String,
    val label: String = "",
    val short: String = "",
    val available: Boolean = false,
    val modes: List<Mode> = emptyList(),
    val default_mode: String = "",
    val report_mode: String = "",
    val models: List<Model> = emptyList(),
    val efforts: List<String> = emptyList(), // quand aucun modèle n'est choisi
)

@Serializable
data class Model(val id: String, val label: String = "", val group: String = "", val latest: Boolean = false, val efforts: List<String> = emptyList(), val default_effort: String = "")

/** Limites du forfait d'un agent. */
@Serializable
data class Usage(val limits: List<Limit> = emptyList(), val plan: String = "", val updated: Double = 0.0, val error: String = "", val refreshing: Boolean = false)

@Serializable
data class Limit(val id: String = "", val label: String = "", val used: Double = 0.0, val resets_at: Double? = null, val window: Double = 0.0) {
    /** Période terminée depuis le relevé : elle est repartie de zéro, l'ancien pourcentage ne vaut plus. */
    fun now(at: Double = System.currentTimeMillis() / 1000.0) = if (resets_at != null && resets_at < at) copy(used = 0.0, resets_at = null) else this
}

/** Ce qu'on peut taper après « / » : `text` est à écrire tel quel. */
@Serializable
data class Command(val name: String, val description: String = "", val hint: String = "", val text: String = "", val own: Boolean = false)

@Serializable
data class Skill(
    val name: String, val description: String = "", val body: String = "", val all: Boolean = false, val projects: List<String> = emptyList(),
    val agents: List<String> = emptyList(),              // IA à qui il est réservé ; vide : toutes
    val source: SkillSource? = null, val files: List<String> = emptyList(), val options: Map<String, String> = emptyMap(),
)

/** Dépôt d'où vient un skill importé, à la version lue. */
@Serializable
data class SkillSource(val url: String = "", val branch: String = "", val path: String = "", val commit: String = "")

/** Skill trouvé dans un dépôt. `known` : « same » s'il vient déjà d'ici, « other » si un autre porte son nom. */
@Serializable
data class FoundSkill(
    val name: String = "", val path: String = "", val url: String = "", val branch: String = "", val commit: String = "", val description: String = "", val body: String = "",
    val files: List<String> = emptyList(), val error: String = "", val known: String = "", val options: Map<String, String> = emptyMap(),
)

@Serializable
data class SkillsFound(val skills: List<FoundSkill> = emptyList(), val plugin: Boolean = false, val agents: List<String> = emptyList())

@Serializable
data class SkillsImported(val imported: List<String> = emptyList())

@OptIn(ExperimentalSerializationApi::class)
@Serializable
data class Timing(
    @EncodeDefault val type: String = "daily", val at: String? = null, val minutes: Int? = null, val time: String? = null, val days: List<Int>? = null, val day: Int? = null,
)

@Serializable
data class Run(val at: Double = 0.0, val task: String? = null, val status: String = "", val last: String = "")

@Serializable
data class Schedule(
    val id: String = "", val title: String = "", val kind: String = "prompt", val slug: String = "", val text: String = "", val agent: String = "",
    val mode: String = "", val model: String = "", @SerialName("when") val timing: Timing = Timing(), val tz: String = "", val enabled: Boolean = true, val next: Double? = null,
    val name_project: String = "", val missing: Boolean = false, val runs: List<Run> = emptyList(),
)

/** Tâche de fond et ce qu'elle a fait. */
@Serializable
data class TaskState(
    val id: String = "", val name: String = "", val title: String = "", val prompt: String = "", val agent: String = "", val status: String = "",
    val started: Double = 0.0, val finished: Double? = null, val events: List<TaskEvent> = emptyList(), val result: TaskResult? = null,
)

@Serializable
data class TaskEvent(val k: String = "", val t: String = "", val name: String = "", val detail: String = "", val kind: String = "", val desc: String = "",
    val add: Int = 0, val del: Int = 0, val paths: List<String> = emptyList())

@Serializable
data class TaskResult(val text: String = "", val error: Boolean = false)

/** Fichiers d'une conversation : remis par l'agent, joints par la personne, ou écrits par l'agent. */
@Serializable
data class ChatFiles(val given: List<ChatFile> = emptyList(), val sent: List<ChatFile> = emptyList(), val edited: List<EditedFile> = emptyList())

@Serializable
data class EditedFile(val path: String, val add: Int = 0, val del: Int = 0, val created: Boolean = false, val exists: Boolean = true)

@Serializable
data class FileText(val path: String = "", val text: String = "", val truncated: Boolean = false, val binary: Boolean = false, val size: Long = 0)

@Serializable
data class AgentsInfo(val default_agent: String = "claude", val agents: List<Agent> = emptyList())

/** Session d'un agent ouverte sur le serveur (tmux). */
@Serializable
data class Session(
    val slug: String,
    val id: String = "",                // conversation ouverte ; vide si l'agent ne la donne pas
    val branch: String? = null,
    val key: String = "",
    val agent: String = "claude",
    val name: String = "",
    val alive: Boolean = false,
    val status: String = "",
    val question: String = "",
    // Nom donné par la personne
    val title: String = "",
)

/** Sous-tâche confiée à un autre agent. */
@Serializable
data class Delegation(
    val id: String,
    val slug: String = "",
    val name: String = "",
    val branch: String? = null,
    val source: String = "claude",
    val agent: String = "claude",
    val prompt: String = "",
    val mode: String = "",
    val modes: List<Mode> = emptyList(),
    val isolated: Boolean = false,
    val work_branch: String? = null,
    val by: String = "user",
    val status: String = "",
    val created: Double = 0.0,
    val last: String = "",
    val result: String = "",
    val error: String? = null,
)

@Serializable
data class LiveState(val repos: List<Session> = emptyList(), val delegations: List<Delegation> = emptyList())

/** Alerte du serveur : « question », « done », « failed », ou « clear » quand elle n'a plus lieu d'être. */
@Serializable
data class Alert(
    val id: Long, val key: String, val kind: String = "", val slug: String = "", val agent: String = "", val branch: String? = null,
    val name: String = "", val text: String = "", val open: String = "chat", val delegate: String = "",
    val menu: Menu? = null,             // question assez courte pour y répondre depuis la notification
    val title: String = "",              // alertes du serveur : déjà rédigées par BlinkerCode
    val used: Int = 0,                  // quotas : % utilisé
)

@Serializable
data class AlertPage(val last: Long = 0, val alerts: List<Alert> = emptyList())

/** Conversation passée. */
@Serializable
data class Conversation(
    val id: String,
    val title: String = "",
    val mtime: Double = 0.0,
    val agent: String = "claude",
    val slug: String = "",
    val project: String = "",
    val snippet: String = "",           // recherche dans les messages : le passage trouvé
)

@Serializable
data class Found(val found: List<Conversation> = emptyList(), val partial: Boolean = false)

/** Pseudo et photo du compte. `avatar` : version de la photo, 0 s'il n'y en a pas. */
@Serializable
data class Me(val user: String = "", val avatar: Long = 0)

/** Jetons d'une période : [envoyés, écrits en cache, relus du cache, écrits par l'IA] par agent. */
@Serializable
data class Tokens(
    val scanning: Boolean = false, val total: Map<String, List<Long>> = emptyMap(), val series: List<TokenDay> = emptyList(),
    val projects: List<TokenRow> = emptyList(), val models: List<TokenRow> = emptyList(),
) {
    /** Agents qui ont compté sur la période, toujours dans le même ordre : leur couleur ne change pas. */
    val agents get() = listOf("claude", "codex").filter { it in total }
}

@Serializable
data class TokenDay(val day: String = "", val agents: Map<String, List<Long>> = emptyMap())

@Serializable
data class TokenRow(val slug: String = "", val name: String = "", val agent: String = "", val model: String = "", val tokens: List<Long> = emptyList())

/** Relire le cache coûte dix fois moins et gonfle les totaux : compté à part, comme sur le web. */
fun fresh(v: List<Long>?): Long = if (v == null || v.size < 4) 0 else v[0] + v[1] + v[3]

/** Lignes réunies par `key`, de la plus grosse à la plus petite ; celles sans jeton neuf ne sont pas montrées. */
fun List<TokenRow>.grouped(key: (TokenRow) -> String): List<Pair<TokenRow, Long>> =
    groupBy(key).values.map { l -> l.first() to l.sumOf { fresh(it.tokens) } }.filter { it.second > 0 }.sortedByDescending { it.second }

/** Haut d'un graphique : le premier chiffre rond au-dessus de la plus haute barre. */
fun roundTop(max: Long): Long {
    var p = 1L
    while (p * 10 <= max) p *= 10
    return listOf(p, p * 2, p * 5 / 2, p * 5, p * 10).firstOrNull { it >= max && it > 0 } ?: 1
}

/** Version de l'application proposée par le serveur ; vide : aucune. */
@Serializable
data class AppInfo(val version: String = "", val size: Long = 0, val sha256: String = "")

@Serializable
data class GitChange(val kind: String = "", val path: String = "", val add: Int = 0, val del: Int = 0)

@Serializable
data class GitCommit(val hash: String = "", val msg: String = "", @SerialName("when") val at: String = "")

@Serializable
data class GitInfo(
    val repo: Boolean = false, val branch: String = "", val remote: String = "", val ahead: Int = 0, val behind: Int = 0,
    val changes: List<GitChange> = emptyList(), val log: List<GitCommit> = emptyList(),
)

/** Application déployée par Coolify ou Dokploy. `status` : « running:healthy », « exited »… */
@Serializable
data class DeployApp(val uuid: String = "", val name: String = "", val status: String = "", val source: String = "", val fqdn: String = "", val project: String = "") {
    val running get() = status.startsWith("running")
}

@Serializable
data class Deployment(val uuid: String = "", val status: String = "", val status_label: String = "", val label: String = "", val commit: String = "", val created: String = "")

/** Message pas encore parti, gardé même si l'application se ferme. */
@Serializable
data class Kept(val slug: String, val agent: String, val branch: String? = null, val key: String, val text: String, val files: List<String> = emptyList(), val names: List<String> = emptyList())

@Serializable
data class ChatFile(val id: String = "", val name: String = "", val type: String = "", val received: Long = 0, val size: Long = 0, val exists: Boolean = true) {
    val isImage get() = type.startsWith("image/") && type != "image/svg+xml"
}

@Serializable
data class Message(val role: String, val text: String = "", val detail: String = "", val files: List<ChatFile> = emptyList(),
    // Actions seulement : nature, intention, lignes changées, fichiers touchés
    val kind: String = "", val desc: String = "", val add: Int = 0, val del: Int = 0, val paths: List<String> = emptyList(), val done: Boolean = false, val error: Boolean = false,
    // Fichiers remis par l'agent ; `desc` : son commentaire
    val given: List<ChatFile> = emptyList(),
    // Images que l'agent a regardées
    val images: List<ChatFile> = emptyList())

/** Ce que l'agent fait en ce moment ; `turn` : début du tour, à l'heure du serveur. */
@Serializable
data class Doing(val kind: String = "", val desc: String = "", val text: String = "", val detail: String = "", val turn: Double = 0.0)

@Serializable
data class Transcript(val title: String = "", val messages: List<Message> = emptyList())

@Serializable
data class Menu(val id: String, val question: String = "", val options: List<String> = emptyList(), val plan: Plan? = null)

/** Plan à approuver, en entier (vide : le serveur n'a pas pu le lire) ; `change` : le choix qui sert à demander autre chose. */
@Serializable
data class Plan(val text: String = "", val change: Int = -1)

@Serializable
data class ContextUse(val used: Double = 0.0)

/** Session ouverte et ses messages ; `messages` vaut null quand rien n'a changé depuis `sig`. */
@Serializable
data class ChatState(
    val id: String = "",
    val name: String = "",
    val exists: Boolean = false,
    val alive: Boolean = false,
    val status: String = "",
    val context: ContextUse? = null,
    val menu: Menu? = null,
    val form: AgentForm? = null,
    val screen: String = "",
    val title: String = "",
    val own_title: String = "",
    val messages: List<Message>? = emptyList(),
    val sig: String = "",
    val doing: Doing? = null,
    val now: Double = 0.0,
    val mode: String = "",
    val model: String = "",
    val model_name: String = "",
    val effort: String = "",
)

@Serializable
data class FormOption(val label: String = "", val description: String = "", val preview: String = "")

@Serializable
data class FormQuestion(val question: String = "", val header: String = "", val multi: Boolean = false, val options: List<FormOption> = emptyList())

/** Questions à choix de l'agent. `step` : [n°, total] quand il les pose une à une. `reply` : la réponse part comme un message. */
@Serializable
data class AgentForm(val id: String = "", val questions: List<FormQuestion> = emptyList(), val step: List<Int> = emptyList(), val reply: Boolean = false)

@Serializable
data class FormAnswer(val options: List<Int> = emptyList(), val text: String = "") {
    val empty get() = options.isEmpty() && text.isBlank()
}

/** Session visée : projet, agent et, au besoin, copie d'une branche. */
data class ChatTarget(val slug: String, val agent: String, val branch: String? = null) {
    val query get() = mapOf("agent" to agent, "branch" to branch)
    val key get() = "$slug|$agent|${branch.orEmpty()}"
}

// --- Partagé avec le web (0.8)

@Serializable
data class Pin(val slug: String = "", val agent: String = "claude", val id: String = "", val title: String = "")

/** Épingles, messages enregistrés et archives, gardés par le serveur. `archived` null : serveur d'avant les archives communes. */
@Serializable
data class Personal(val pins: List<Pin> = emptyList(), val snippets: List<String> = emptyList(), val archived: List<Pin>? = null)

/** État des fichiers d'un projet avant un message, auquel on peut revenir. */
@Serializable
data class Point(val id: String, val text: String = "", val agent: String = "", val back: Boolean = false, val at: Double = 0.0)

@Serializable
data class Points(val git: Boolean = false, val points: List<Point> = emptyList())

@Serializable
data class Change(val path: String = "", val status: String = "", val added: Int = 0, val deleted: Int = 0)

/** `hidden` : fichiers de secrets, nommés mais pas montrés. */
@Serializable
data class VersusDiff(val diff: String = "", val hidden: List<String> = emptyList())

@Serializable
data class PointDiff(val files: List<Change> = emptyList(), val commits: Boolean = false)

@Serializable
data class Restored(val undo: String = "")

/** Une IA d'une comparaison, dans sa copie du projet. */
@Serializable
data class VersusRun(
    val agent: String = "", val model: String = "", val branch: String = "", val status: String = "", val files: List<Change> = emptyList(),
    val text: String = "", val started: Double = 0.0, val finished: Double = 0.0, val last: String = "", val copy: Boolean = false,
)

/** Ce qu'on demande à une IA : son modèle et ses permissions. */
data class VersusAsk(val agent: String, val model: String, val mode: String)

/** `kind` : « fix » pour la correction d'un déploiement, demandée à une seule IA. `kept` : l'IA dont la version a été gardée. La liste donne `agents` et `running`, le détail donne `runs`. */
@Serializable
data class Versus(
    val id: String, val kind: String = "", val slug: String = "", val name: String = "", val prompt: String = "", val created: Double = 0.0, val kept: String = "", val closed: Boolean = false,
    val runs: List<VersusRun> = emptyList(), val agents: List<String> = emptyList(), val running: Int = 0,
    val dirty: Int = 0, // fichiers du projet modifiés et pas encore validés
)

/** Fichier ou dossier d'un projet. `locked` : peut contenir un secret, le serveur ne l'ouvre pas ici. */
@Serializable
data class TreeEntry(val name: String, val path: String, val dir: Boolean = false, val size: Long = 0, val modified: Boolean = false, val locked: Boolean = false)

/** Contenu d'un dossier ; `more` : ce qui n'a pas été listé, au-delà de la limite. */
@Serializable
data class Tree(val entries: List<TreeEntry> = emptyList(), val more: Int = 0)

@Serializable
data class KeptVersion(val aside: Boolean = false)

@Serializable
data class Handover(val text: String = "", val file: ChatFile = ChatFile())

@Serializable
data class DigestLine(
    val slug: String = "", val name: String = "", val agent: String = "", val branch: String? = null, val kind: String = "", val id: String = "",
    val title: String = "", val text: String = "", val last: String = "", val label: String = "", val used: Double = 0.0, val resets: Double = 0.0,
)

@Serializable
data class DigestProject(val slug: String = "", val name: String = "", val conversations: List<DigestLine> = emptyList(), val tasks: List<DigestLine> = emptyList(), val commits: Int = 0)

@Serializable
data class Digest(
    val id: String = "", val to: Double = 0.0, val done: List<DigestProject> = emptyList(), val waiting: List<DigestLine> = emptyList(),
    val failed: List<DigestLine> = emptyList(), val quota: List<DigestLine> = emptyList(),
)

@Serializable
data class DigestSettings(
    val on: Boolean = false, val time: String = "18:00", val days: List<Int> = (0..6).toList(), val tz: String = "UTC",
    val parts: List<String> = listOf("done", "waiting", "failed", "quota"), val notify: Boolean = true, val empty: Boolean = false,
)

@Serializable
data class Digests(val settings: DigestSettings = DigestSettings(), val items: List<Digest> = emptyList())

@Serializable
data class SitePort(val port: Int = 0, val cmd: String = "")

@Serializable
data class SiteServer(val running: Boolean = false, val code: Int? = null, val output: String = "")

/** Ce qui peut être affiché pour un projet : ses serveurs lancés, ses pages toutes faites, la commande qui le lance. */
@Serializable
data class Site(val here: List<SitePort> = emptyList(), val folders: List<String> = emptyList(), val error: String = "", val command: String = "", val server: SiteServer? = null)

@Serializable
data class SiteToken(val token: String = "")

@Serializable
data class SiteHead(val status: Int = 200, val type: String = "")
