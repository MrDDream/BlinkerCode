package io.github.mrddream.blinkercode.data

import java.io.File
import java.io.IOException
import java.io.OutputStream
import kotlinx.coroutines.ensureActive
import java.io.RandomAccessFile
import java.util.Base64
import java.util.UUID
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response

/** `gone` : BlinkerCode a prouvé qu'il a retiré ou refusé cet appareil. */
class ApiException(val status: Int, message: String, val gone: Boolean = false) : IOException(message)

private val JSON_TYPE = "application/json".toMediaType()
private val BINARY = "application/octet-stream".toMediaType()
const val CHUNK = 900_000

/**
 * Accès à BlinkerCode, par la passerelle mobile ou directement (voir [direct]). L'appareil ouvre une session en signant un défi, puis signe chaque
 * requête : ce qui passe par le réseau ne permet pas d'agir à sa place.
 */
class Api(private val store: DeviceStore, private val identity: Identity, private val cache: Cache? = null) {
    private class Auth(val id: String, val key: ByteArray, val clockOffset: Long)

    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true; explicitNulls = false; encodeDefaults = true }
    private val lock = Mutex()
    @Volatile private var auth: Auth? = null

    // Pas de redirection : rien ne part vers une autre adresse que celle du QR code
    private val base = OkHttpClient.Builder().followRedirects(false)
        .connectTimeout(8, TimeUnit.SECONDS).readTimeout(40, TimeUnit.SECONDS).writeTimeout(60, TimeUnit.SECONDS).build()
    private class Line(val pin: String, val hosts: String, val client: OkHttpClient)
    @Volatile private var line = Line("", "", base)
    private val http: OkHttpClient get() {
        val (pin, hosts) = store.pin to store.hosts
        val now = line.takeIf { it.pin == pin && it.hosts == hosts } ?: Line(pin, hosts, if (pin.isEmpty()) base else base.direct(pin, hosts.split(','))).also { line = it }
        return now.client
    }
    private val patient get() = http.newBuilder().readTimeout(85, TimeUnit.SECONDS).build()  // un peu moins que la passerelle

    val paired get() = store.deviceId.isNotEmpty() && store.server.isNotEmpty()

    // --- Appareil

    /** Demande l'ajout de cet appareil. Renvoie le code à comparer avec celui affiché dans BlinkerCode. */
    suspend fun pair(link: PairLink, name: String, model: String): String = withContext(Dispatchers.Default) {
        auth = null
        val pub = identity.create()
        val body = buildJsonObject {
            put("pub", pub); put("name", name); put("model", model)
            put("mac", hmac(link.secret, "helmshell-pair", pub, name, model).hex())
        }
        store.server = link.server.toString()
        store.pin = link.pin
        store.hosts = link.hosts.joinToString(",")
        val reply = json.parseToJsonElement(plain("m/pair", body)) as JsonObject
        identity.remember(hmac(link.secret, "helmshell-key", pub))
        store.deviceId = (reply["id"] as JsonPrimitive).content
        val n = hmac(link.secret, "helmshell-code", pub).hex().take(12).toLong(16) % 1_000_000
        n.toString().padStart(6, '0')
    }

    /** Vrai si BlinkerCode a validé l'appareil ; exception `gone` s'il l'a refusé ou révoqué. */
    suspend fun approved(): Boolean = session() != null

    private suspend fun session(): Auth? = lock.withLock {
        auth?.let { return it }
        val c: Challenge = json.decodeFromString(plain("m/challenge", JsonObject(emptyMap())))
        val offset = c.time - System.currentTimeMillis()
        val sig = withContext(Dispatchers.Default) { identity.sign("helmshell-session\n${store.deviceId}\n${c.nonce}") }
        val r: SessionReply = json.decodeFromString(plain("m/session", buildJsonObject {
            put("id", store.deviceId); put("nonce", c.nonce); put("sig", Base64.getEncoder().encodeToString(sig))
        }))
        if (store.pin.isNotEmpty()) PairLink.directHosts(r.desk, store.server.toHttpUrlOrNull()?.port ?: 0)?.let { store.hosts = it.joinToString(",") }
        if (r.session.isEmpty()) null else Auth(r.session, identity.sessionKey(c.nonce), offset).also { auth = it }
    }

    suspend fun unpair() {
        try { bytes("m/device", "DELETE") } finally { forget() }
    }

    fun forget() {
        auth = null
        store.deviceId = ""
        identity.forget()
    }

    // --- Requêtes

    private fun url(path: String, query: Map<String, String?> = emptyMap()): HttpUrl {
        val base = store.server.toHttpUrlOrNull() ?: throw IOException("server")
        return base.newBuilder().apply { if (store.pin.isNotEmpty()) host(DIRECT_HOST) }.addPathSegments(path).apply {
            for ((k, v) in query) if (!v.isNullOrEmpty()) addQueryParameter(k, v)
        }.build()
    }

    private suspend fun plain(path: String, body: JsonObject): String =
        http.newCall(Request.Builder().url(url(path)).kind().post(body.toString().toRequestBody(JSON_TYPE)).build()).await()
            .use { String(read(it)) }

    /** Un téléphone s'annonce à l'entrée directe, qui sert aussi aux PC. */
    private fun Request.Builder.kind() = apply { if (store.pin.isNotEmpty()) header("X-Helm-App", "phone") }

    private fun signed(a: Auth, url: HttpUrl, method: String, body: ByteArray, binary: Boolean): Request {
        val target = url.encodedPath + (url.encodedQuery?.let { "?$it" } ?: "")
        val time = (System.currentTimeMillis() + a.clockOffset).toString()
        val nonce = UUID.randomUUID().toString()
        val sig = hmac(a.key, method, target, time, nonce, sha256(body).hex()).hex()
        return Request.Builder().url(url).kind().header("X-Helm-Session", a.id).header("X-Helm-Time", time)
            .header("X-Helm-Nonce", nonce).header("X-Helm-Sig", sig)
            .method(method, if (method == "GET") null else body.toRequestBody(if (binary) BINARY else JSON_TYPE)).build()
    }

    /** Requête signée. Session expirée : rouverte une fois (un refus 401 n'a rien exécuté, on peut renvoyer). */
    private suspend fun open(path: String, method: String, body: ByteArray, query: Map<String, String?>, binary: Boolean, client: OkHttpClient = http): Response {
        repeat(2) { attempt ->
            val a = session() ?: throw ApiException(401, "")
            val r = client.newCall(signed(a, url(path, query), method, body, binary)).await()
            if (r.code != 401 || attempt == 1) return r
            r.close()
            lock.withLock { if (auth === a) auth = null }
        }
        error("unreachable")
    }

    private suspend fun bytes(
        path: String, method: String = "GET", body: ByteArray = ByteArray(0), query: Map<String, String?> = emptyMap(), binary: Boolean = false, client: OkHttpClient = http,
    ): ByteArray = open(path, method, body, query, binary, client).use { read(it) }

    private suspend fun read(r: Response): ByteArray = withContext(Dispatchers.IO) {
        val b = r.body?.bytes() ?: ByteArray(0)
        if (!r.isSuccessful) throw error(r.code, String(b))
        b
    }

    private fun error(status: Int, text: String): ApiException {
        val o = runCatching { json.parseToJsonElement(text) as? JsonObject }.getOrNull()
        val proof = (o?.get("gone") as? JsonPrimitive)?.contentOrNull.orEmpty()
        return ApiException(status, (o?.get("error") as? JsonPrimitive)?.contentOrNull.orEmpty().ifEmpty { "HTTP $status" },
            status == 401 && proof.isNotEmpty() && runCatching { identity.goneProof().hex() }.getOrNull() == proof)
    }

    private suspend inline fun <reified T> get(path: String, query: Map<String, String?> = emptyMap()): T =
        json.decodeFromString(String(bytes(path, query = query)))

    /** Comme [get], en gardant la réponse sur le téléphone. */
    private suspend inline fun <reified T> kept(name: String, path: String, query: Map<String, String?> = emptyMap()): T {
        val text = String(bytes(path, query = query))
        return json.decodeFromString<T>(text).also { withContext(Dispatchers.IO) { cache?.put(name, text) } }
    }

    private inline fun <reified T> last(name: String): T? = cache?.get(name)?.let { runCatching { json.decodeFromString<T>(it) }.getOrNull() }

    fun lastProjects(): List<Project>? = last("projects")
    fun lastAgents(): AgentsInfo? = last("agents")
    fun lastRecent(): List<Conversation>? = last("recent")
    fun lastUsage(agent: String): Usage? = last("usage-$agent")

    private suspend fun post(path: String, body: JsonObject = JsonObject(emptyMap()), query: Map<String, String?> = emptyMap()): String =
        String(bytes(path, "POST", body.toString().toByteArray(), query))

    // --- Projets, agents, conversations

    suspend fun projects(): List<Project> = kept("projects", "m/api/projects")
    /** Alertes après la dernière reçue. Le serveur garde la requête jusqu'à en avoir une, `wait` secondes au plus. */
    /** `sent` : la demande est partie, il ne reste qu'à attendre. Le téléphone peut dormir. */
    suspend fun alerts(after: Long, wait: Int = 50, sent: () -> Unit = {}): AlertPage {
        val client = http.newBuilder().readTimeout(wait + 25L, TimeUnit.SECONDS)
            .eventListener(object : okhttp3.EventListener() { override fun requestHeadersEnd(call: okhttp3.Call, request: okhttp3.Request) = sent() }).build()
        return json.decodeFromString(String(bytes("m/api/alerts", query = mapOf("after" to "$after", "wait" to "$wait"), client = client)))
    }

    /** Dossier vide, ou dépôt cloné si `repo` est rempli. Renvoie l'identifiant du projet. */
    suspend fun createProject(name: String, description: String, repo: String): String {
        val body = buildJsonObject { put("name", name); put("description", description); put("source", if (repo.isEmpty()) "vide" else "git"); put("repo", repo) }
        val text = open("m/api/projects", "POST", body.toString().toByteArray(), emptyMap(), false, patient).use { String(read(it)) }
        return (json.parseToJsonElement(text) as JsonObject).getValue("slug").let { (it as JsonPrimitive).content }
    }
    suspend fun icon(slug: String): ByteArray = bytes("m/api/projects/$slug/icon")
    suspend fun agents(): AgentsInfo = kept("agents", "m/api/agents")
    suspend fun recent(limit: Int): List<Conversation> = kept("recent", "m/api/claude/history", mapOf("limit" to "${limit.coerceAtLeast(60)}"))
    /** Celles d'un projet ; un serveur plus ancien les renvoie toutes. */
    suspend fun recentOf(slug: String, limit: Int): List<Conversation> =
        kept<List<Conversation>>("recent-of", "m/api/claude/history", mapOf("limit" to "$limit", "project" to slug)).filter { it.slug == slug }
    suspend fun transcript(c: Conversation): Transcript =
        kept<Transcript>("past-" + name(c.agent + c.id), "m/api/projects/${c.slug}/agents/history/${c.id}", mapOf("agent" to c.agent)).also { trim("past-") }
    fun lastTranscript(c: Conversation): Transcript? = last("past-" + name(c.agent + c.id))

    suspend fun chat(t: ChatTarget, known: String): ChatState = get("m/api/projects/${t.slug}/chat", t.query + ("known" to known))
    suspend fun commands(t: ChatTarget, stage: String): List<Command> = get("m/api/projects/${t.slug}/chat/commands", t.query + ("stage" to stage))

    /** Conversation gardée pour la relire hors connexion : ses derniers messages, sans question en cours. */
    suspend fun keepChat(t: ChatTarget, s: ChatState, messages: List<Message>) = withContext(Dispatchers.IO) {
        cache?.put("chat-" + name(t.key), json.encodeToString(s.copy(messages = messages.takeLast(200), sig = "", menu = null, form = null, screen = "", doing = null)))
        trim("chat-")
    }
    fun lastChat(t: ChatTarget): ChatState? = last("chat-" + name(t.key))
    fun keepQueue(l: List<Kept>) { cache?.put("queue", json.encodeToString(l)) }
    fun lastQueue(): List<Kept> = last("queue") ?: emptyList()

    private fun name(key: String) = sha256(key.toByteArray()).hex().take(24)
    private suspend fun trim(prefix: String) = withContext(Dispatchers.IO) { cache?.trim(prefix, 20) }

    suspend fun search(q: String): Found = json.decodeFromString(String(bytes("m/api/search", query = mapOf("q" to q), client = patient)))
    suspend fun appInfo(): AppInfo = get("m/api/app")

    // --- Code et déploiements

    suspend fun git(slug: String): GitInfo = get("m/api/projects/$slug/git")
    suspend fun diff(slug: String, path: String): String = field(String(bytes("m/api/projects/$slug/git/diff", query = mapOf("path" to path))), "diff")
    suspend fun suggest(slug: String): String = field(slow("m/api/projects/$slug/git/suggest", JsonObject(emptyMap())), "message")
    suspend fun commit(slug: String, message: String, paths: List<String>, push: Boolean) {
        slow("m/api/projects/$slug/git/commit", buildJsonObject { put("message", message); put("paths", JsonArray(paths.map(::JsonPrimitive))); put("push", push) })
    }

    suspend fun deployApps(fresh: Boolean): List<DeployApp> = get("m/api/deploy/apps", mapOf("fresh" to if (fresh) "1" else null))
    suspend fun deployments(uuid: String): List<Deployment> = get("m/api/deploy/apps/$uuid/deployments")
    suspend fun deployLogs(uuid: String): String = field(String(bytes("m/api/deploy/apps/$uuid/logs", query = mapOf("lines" to "200"))), "logs")
    suspend fun deploy(uuid: String) { slow("m/api/deploy/deploy", buildJsonObject { put("uuid", uuid) }) }
    suspend fun restart(uuid: String) { slow("m/api/deploy/apps/$uuid/restart", JsonObject(emptyMap())) }

    private fun field(text: String, name: String) = ((json.parseToJsonElement(text) as? JsonObject)?.get(name) as? JsonPrimitive)?.contentOrNull.orEmpty()
    private suspend fun slow(path: String, body: JsonObject) = open(path, "POST", body.toString().toByteArray(), emptyMap(), false, patient).use { String(read(it)) }

    suspend fun answerForm(t: ChatTarget, id: String, answers: List<FormAnswer>) {
        post("m/api/projects/${t.slug}/chat/form", buildJsonObject { put("id", id); put("answers", json.encodeToJsonElement(answers)) }, t.query)
    }

    suspend fun answer(t: ChatTarget, menu: String, option: Int, text: String = ""): ChatState = json.decodeFromString(
        post("m/api/projects/${t.slug}/chat/answer", buildJsonObject { put("menu", menu); put("option", option); if (text.isNotEmpty()) put("text", text) }, t.query),
    )

    /** `key` : le même message envoyé deux fois (réponse perdue en route) n'arrive qu'une fois à l'agent. */
    suspend fun send(t: ChatTarget, text: String, files: List<String>, key: String) {
        post("m/api/projects/${t.slug}/chat/send", buildJsonObject {
            put("text", text); put("files", JsonArray(files.map(::JsonPrimitive))); put("key", key)
        }, t.query)
    }

    suspend fun key(t: ChatTarget, key: String) {
        post("m/api/projects/${t.slug}/claude/repo/send", buildJsonObject { put("key", key) }, t.query)
    }

    suspend fun open(t: ChatTarget, mode: String?, cont: Boolean, model: String = "") {
        post("m/api/projects/${t.slug}/claude/repo/open", buildJsonObject { if (mode != null) put("mode", mode); put("continue", cont); put("model", model) }, t.query)
    }

    suspend fun resume(c: Conversation) {
        post("m/api/projects/${c.slug}/claude/repo/resume", buildJsonObject { put("id", c.id) }, mapOf("agent" to c.agent))
    }

    /** `id` null : la conversation ouverte. Titre vide : retour au nom automatique. */
    suspend fun rename(t: ChatTarget, id: String?, title: String) {
        post("m/api/projects/${t.slug}/chat/title", buildJsonObject { put("title", title); if (id != null) put("id", id) }, t.query)
    }
    suspend fun mode(t: ChatTarget, mode: String) { post("m/api/projects/${t.slug}/chat/model", buildJsonObject { put("mode", mode) }, t.query) }
    suspend fun model(t: ChatTarget, model: String) { post("m/api/projects/${t.slug}/chat/model", buildJsonObject { put("model", model) }, t.query) }
    suspend fun usage(agent: String): Usage = kept("usage-$agent", "m/api/agents/$agent/usage")

    /** `sid` : conversation passée ; vide : celle qui est ouverte. */
    suspend fun chatFiles(t: ChatTarget, sid: String): ChatFiles = get("m/api/projects/${t.slug}/chat/files", t.query + ("sid" to sid))
    suspend fun chatFile(t: ChatTarget, sid: String, path: String): FileText = get("m/api/projects/${t.slug}/chat/file", t.query + mapOf("sid" to sid, "path" to path))

    // --- Skills et tâches planifiées

    suspend fun skills(): List<Skill> = get("m/api/skills")
    suspend fun saveSkill(old: String?, s: Skill) {
        // Seulement ce qui se modifie ici : d'où il vient et ses fichiers restent au serveur
        val body = buildJsonObject {
            put("name", s.name); put("description", s.description); put("body", s.body); put("all", s.all)
            put("projects", names(s.projects)); put("agents", names(s.agents))
        }.toString().toByteArray()
        if (old == null) bytes("m/api/skills", "POST", body) else bytes("m/api/skills/$old", "PUT", body)
    }
    private fun names(l: List<String>) = JsonArray(l.map(::JsonPrimitive))

    /** Ce que contient un dépôt : son adresse, ou les commandes d'installation de l'auteur, lues sans être lancées. */
    suspend fun findSkills(text: String): SkillsFound = json.decodeFromString(slow("m/api/skills/import", buildJsonObject { put("text", text) }))
    suspend fun findSkills(from: SkillSource): SkillsFound = json.decodeFromString(slow("m/api/skills/import", buildJsonObject { put("source", json.encodeToJsonElement(from)) }))
    /** À la version exacte qui a été montrée : si le dépôt a changé depuis, le serveur refuse. */
    suspend fun importSkills(picks: List<FoundSkill>, all: Boolean, projects: List<String>, agents: List<String>): List<String> =
        json.decodeFromString<SkillsImported>(slow("m/api/skills/import", buildJsonObject {
            put("picks", JsonArray(picks.map { json.encodeToJsonElement(SkillSource(it.url, it.branch, it.path, it.commit)) }))
            put("all", all); put("projects", names(projects)); put("agents", names(agents))
        })).imported
    suspend fun deleteSkill(name: String) { bytes("m/api/skills/$name", "DELETE") }

    suspend fun schedules(): List<Schedule> = get("m/api/schedules")
    suspend fun saveSchedule(s: Schedule, tz: String, trust: Boolean) {
        val body = buildJsonObject {
            put("title", s.title); put("kind", s.kind); put("slug", s.slug); put("text", s.text); put("agent", s.agent); put("mode", s.mode); put("model", s.model)
            put("when", json.encodeToJsonElement(s.timing)); put("tz", tz); put("enabled", s.enabled); put("trust", trust)
        }.toString().toByteArray()
        if (s.id.isEmpty()) bytes("m/api/schedules", "POST", body) else bytes("m/api/schedules/${s.id}", "PATCH", body)
    }
    suspend fun enableSchedule(id: String, on: Boolean) { bytes("m/api/schedules/$id", "PATCH", buildJsonObject { put("enabled", on) }.toString().toByteArray()) }
    suspend fun runSchedule(id: String) { post("m/api/schedules/$id/run") }
    suspend fun deleteSchedule(id: String) { bytes("m/api/schedules/$id", "DELETE") }
    suspend fun task(id: String): TaskState = get("m/api/tasks/$id")

    suspend fun close(t: ChatTarget) { post("m/api/projects/${t.slug}/claude/repo/kill", query = t.query) }

    // --- Fichiers

    /** Envoie un fichier par morceaux ; une coupure de réseau reprend là où elle s'est produite. */
    suspend fun upload(t: ChatTarget, file: File, name: String, progress: (Float) -> Unit): ChatFile {
        val size = file.length()
        val created: ChatFile = json.decodeFromString(post("m/api/projects/${t.slug}/attachments",
            buildJsonObject { put("name", name); put("size", size) }, mapOf("branch" to t.branch)))
        var at = 0L
        var failures = 0
        while (at < size) {
            val chunk = withContext(Dispatchers.IO) {
                RandomAccessFile(file, "r").use { f -> f.seek(at); ByteArray(minOf(CHUNK.toLong(), size - at).toInt()).also(f::readFully) }
            }
            try {
                val r = bytes("m/api/attachments/${created.id}", "PUT", chunk, mapOf("offset" to at.toString()), true)
                val state: ChatFile = json.decodeFromString(String(r))
                at = state.received
                failures = 0
                progress(at.toFloat() / size)
            } catch (e: IOException) {
                if (e is ApiException && e.status in listOf(400, 401, 403, 404, 413) || ++failures > 5) throw e
                delay(700L * failures)
                runCatching { get<ChatFile>("m/api/attachments/${created.id}", mapOf("status" to "1")) }.onSuccess { at = it.received }
            }
        }
        return created
    }

    suspend fun file(id: String): ByteArray = bytes("m/api/attachments/$id")

    /** Gros fichier : écrit au fil de l'eau, jamais entier en mémoire. `progress` : octets reçus, taille totale. */
    suspend fun download(f: Fetch, out: OutputStream, progress: (Long, Long) -> Unit) = open(f.path, "GET", ByteArray(0), f.query, false).use { r ->
        withContext(Dispatchers.IO) {
            val body = r.body ?: throw IOException("empty")
            if (!r.isSuccessful) throw error(r.code, body.string())
            val total = body.contentLength()
            val buffer = ByteArray(64 * 1024)
            var got = 0L
            body.byteStream().use { input ->
                while (true) {
                    ensureActive()
                    val n = input.read(buffer)
                    if (n < 0) break
                    out.write(buffer, 0, n)
                    got += n
                    progress(got, total)
                }
            }
            if (total >= 0 && got != total) throw IOException("cut")
        }
    }

    // --- Compte et jetons

    suspend fun me(): Me = kept("me", "m/api/me")
    fun lastMe(): Me? = last("me")
    suspend fun saveName(name: String): Me = json.decodeFromString(String(bytes("m/api/me", "PUT", buildJsonObject { put("display_name", name) }.toString().toByteArray())))
    suspend fun avatar(): ByteArray = bytes("m/api/me/avatar")
    suspend fun saveAvatar(image: ByteArray) { bytes("m/api/me/avatar", "PUT", image, binary = true) }
    suspend fun dropAvatar() { bytes("m/api/me/avatar", "DELETE") }
    /** Un an ou un trimestre par semaine, sinon par jour : autant de barres qu'un téléphone peut en montrer. */
    suspend fun tokens(days: Int): Tokens =
        kept("tokens-$days", "m/api/usage/history", mapOf("days" to "$days", "per" to if (days > 30) "week" else "day", "tz" to java.util.TimeZone.getDefault().id))
    fun lastTokens(days: Int): Tokens? = last("tokens-$days")

    // --- Partagé avec le web

    suspend fun personal(): Personal = get("m/api/personal")
    /** Range des conversations dans les archives communes, ou en ressort une. Un serveur plus ancien répond sans `archived`. */
    suspend fun archive(pins: List<Pin>): Personal = personal(buildJsonObject { put("archive", json.encodeToJsonElement(pins)) })
    suspend fun unarchive(pin: Pin): Personal = personal(buildJsonObject { put("unarchive", json.encodeToJsonElement(pin)) })
    private suspend fun personal(change: JsonObject): Personal = json.decodeFromString(String(bytes("m/api/personal", "PUT", change.toString().toByteArray())))
    suspend fun savePersonal(p: Personal): Personal = json.decodeFromString(String(bytes("m/api/personal", "PUT", json.encodeToString(p).toByteArray())))
    suspend fun digests(): Digests = get("m/api/digest")
    suspend fun saveDigest(s: DigestSettings): Digests = json.decodeFromString(String(bytes("m/api/digest", "PUT", json.encodeToString(s).toByteArray())))
    suspend fun handover(t: ChatTarget): Handover =
        json.decodeFromString(slow("m/api/projects/${t.slug}/chat/handover", buildJsonObject { put("agent", t.agent); if (t.branch != null) put("branch", t.branch) }))

    // --- Versions : retour en arrière et comparaisons

    suspend fun points(t: ChatTarget): Points = get("m/api/projects/${t.slug}/points", mapOf("branch" to t.branch))
    suspend fun point(slug: String, id: String): PointDiff = get("m/api/projects/$slug/points/$id")
    suspend fun restore(slug: String, id: String): Restored = json.decodeFromString(slow("m/api/projects/$slug/points/$id", JsonObject(emptyMap())))

    suspend fun comparisons(): List<Versus> = get("m/api/versus")
    suspend fun comparison(id: String): Versus = get("m/api/versus/$id")
    suspend fun compare(slug: String, prompt: String, runs: List<VersusAsk>, files: List<String>, trust: Boolean): Versus =
        json.decodeFromString(slow("m/api/projects/$slug/versus", buildJsonObject {
            put("prompt", prompt); put("trust", trust)
            put("runs", JsonArray(runs.map { (agent, model, mode) -> buildJsonObject { put("agent", agent); put("model", model); put("mode", mode) } }))
            put("files", JsonArray(files.map(::JsonPrimitive)))
        }))
    suspend fun comparisonDiff(id: String, branch: String): VersusDiff = json.decodeFromString(String(bytes("m/api/versus/$id/diff", query = mapOf("branch" to branch))))
    /** `mine` : le travail en cours du projet, « commit » ou « aside » (de côté, puis remis). Vrai : il est resté de côté. */
    suspend fun keepVersion(id: String, branch: String, mine: String): Boolean =
        json.decodeFromString<KeptVersion>(slow("m/api/versus/$id/keep", buildJsonObject { put("branch", branch); put("mine", mine) })).aside
    suspend fun dropComparison(id: String) { bytes("m/api/versus/$id", "DELETE") }

    // --- Fichiers d'un projet, en lecture

    suspend fun tree(slug: String, path: String): Tree = get("m/api/projects/$slug/tree", mapOf("path" to path))
    suspend fun projectFile(slug: String, path: String): FileText = get("m/api/projects/$slug/file", mapOf("path" to path))
    suspend fun projectImage(slug: String, path: String): ByteArray = bytes("m/api/projects/$slug/file", query = mapOf("path" to path, "raw" to "1"))

    // --- Aperçu du site

    suspend fun site(slug: String): Site = get("m/api/projects/$slug/site")
    suspend fun openSite(slug: String, port: Int?, folder: String?): String = json.decodeFromString<SiteToken>(
        post("m/api/projects/$slug/site", buildJsonObject { if (port != null) put("port", port); if (folder != null) put("folder", folder) })).token
    suspend fun startSite(slug: String) { post("m/api/projects/$slug/site/server") }
    suspend fun stopSite(slug: String) { bytes("m/api/projects/$slug/site/server", "DELETE") }

    /** Une page ou un fichier du site : ses en-têtes sur la première ligne, puis son contenu. */
    suspend fun sitePage(slug: String, token: String, path: String, accept: String): Pair<SiteHead, ByteArray> {
        val query = mapOf("t" to token, "path" to path, "accept" to accept.take(300))
        var wait = 300L
        while (true) try {
            val b = open("m/api/projects/$slug/site/page", "GET", ByteArray(0), query, false, patient).use { read(it) }
            val cut = b.indexOf('\n'.code.toByte())
            if (cut < 0) throw IOException("site")
            return json.decodeFromString<SiteHead>(String(b, 0, cut)) to b.copyOfRange(cut + 1, b.size)
        } catch (e: ApiException) {
            // Une page lit beaucoup de fichiers d'un coup : la passerelle peut demander d'attendre
            if (e.status != 429 || wait > 5_000) throw e
            delay(wait)
            wait *= 2
        }
    }

    // --- Délégations

    suspend fun delegations(): List<Delegation> = get("m/api/delegations")

    suspend fun delegate(t: ChatTarget, agent: String, prompt: String, mode: String, isolated: Boolean, trust: Boolean, model: String = "") {
        post("m/api/projects/${t.slug}/delegations", buildJsonObject {
            put("source", t.agent); put("agent", agent); put("prompt", prompt); put("mode", mode); put("model", model); put("isolated", isolated); put("trust", trust)
        }, mapOf("branch" to t.branch))
    }

    suspend fun approve(id: String, mode: String, isolated: Boolean, trust: Boolean) {
        post("m/api/delegations/$id/approve", buildJsonObject { put("mode", mode); put("isolated", isolated); put("trust", trust) })
    }

    suspend fun refuse(id: String) { post("m/api/delegations/$id/refuse") }
    suspend fun stop(id: String) { post("m/api/delegations/$id/stop") }

    /** État en direct (Server-Sent Events). Se termine par une erreur si la connexion tombe : à relancer. */
    fun live(): Flow<LiveState> = callbackFlow {
        val r = open("m/api/events", "GET", ByteArray(0), emptyMap(), false)
        val reader = Thread {
            try {
                r.use {
                    if (!it.isSuccessful) throw error(it.code, it.body?.string().orEmpty())
                    val source = it.body!!.source()
                    while (true) {
                        val line = source.readUtf8Line() ?: break
                        if (line.startsWith("data:")) trySend(json.decodeFromString<LiveState>(line.substring(5)))
                    }
                }
                close(IOException("closed"))
            } catch (e: Exception) {
                close(e)
            }
        }.apply { isDaemon = true; start() }
        awaitClose { Thread { r.close() }.start(); reader.interrupt() }
    }.flowOn(Dispatchers.IO)
}

private suspend fun Call.await(): Response = suspendCancellableCoroutine { cont ->
    cont.invokeOnCancellation { cancel() }
    enqueue(object : Callback {
        override fun onFailure(call: Call, e: IOException) { if (cont.isActive) cont.resumeWithException(e) }
        override fun onResponse(call: Call, response: Response) { cont.resume(response) { _, r, _ -> r.close() } }
    })
}
