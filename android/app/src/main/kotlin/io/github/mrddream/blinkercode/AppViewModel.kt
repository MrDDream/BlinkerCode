package io.github.mrddream.blinkercode

import android.app.Application
import android.app.UiModeManager
import android.graphics.Bitmap
import android.os.Build
import android.util.LruCache
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.mrddream.blinkercode.data.Agent
import io.github.mrddream.blinkercode.data.AgentsInfo
import io.github.mrddream.blinkercode.data.Api
import io.github.mrddream.blinkercode.data.ApiException
import io.github.mrddream.blinkercode.data.Me
import io.github.mrddream.blinkercode.data.AppInfo
import io.github.mrddream.blinkercode.data.Cache
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Conversation
import io.github.mrddream.blinkercode.data.Delegation
import io.github.mrddream.blinkercode.data.Download
import io.github.mrddream.blinkercode.data.FREE
import io.github.mrddream.blinkercode.data.FileTooBig
import io.github.mrddream.blinkercode.data.KeystoreIdentity
import io.github.mrddream.blinkercode.data.LocalFile
import io.github.mrddream.blinkercode.data.LocalFiles
import io.github.mrddream.blinkercode.data.PairLink
import io.github.mrddream.blinkercode.data.Prefs
import io.github.mrddream.blinkercode.data.Project
import io.github.mrddream.blinkercode.data.Schedule
import io.github.mrddream.blinkercode.data.Session
import io.github.mrddream.blinkercode.data.Pin
import io.github.mrddream.blinkercode.data.Skill
import io.github.mrddream.blinkercode.data.SkillsFound
import io.github.mrddream.blinkercode.data.Transcript
import io.github.mrddream.blinkercode.data.Usage
import io.github.mrddream.blinkercode.data.parseServer
import io.github.mrddream.blinkercode.ui.isLocalServer
import io.github.mrddream.blinkercode.ui.localNetworkAllowed
import io.github.mrddream.blinkercode.data.isPrivateHost
import io.github.mrddream.blinkercode.data.typeOf
import java.io.File
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class Access { None, Waiting, Ready }

class AppViewModel(app: Application) : AndroidViewModel(app) {
    val prefs = Prefs(app)
    internal val cache = Cache(app.filesDir.resolve("etat"))
    internal val api = Api(prefs, KeystoreIdentity(), cache)
    internal fun text(id: Int) = getApplication<Application>().inLanguage(prefs.language).getString(id)

    var access by mutableStateOf(if (!api.paired) Access.None else if (prefs.code.isNotEmpty()) Access.Waiting else Access.Ready)
        internal set
    var link by mutableStateOf<PairLink?>(null)
        internal set
    var message by mutableStateOf<String?>(null)
    var busy by mutableStateOf(false)
        internal set
    var locked by mutableStateOf(prefs.lock)
    var lockOn by mutableStateOf(prefs.lock)
        internal set

    var alertsOn by mutableStateOf(prefs.alerts)
        internal set

    var place by mutableStateOf<Place>(Place.New(prefs.project.ifEmpty { null }))
        internal set
    var tab by mutableStateOf(Tab.Chat)
    var shelf by mutableStateOf(Shelf.Open)
    var archived by mutableStateOf(prefs.archived())
    internal var sharedArchives by mutableStateOf<List<Pin>?>(null) // null : pas encore lues, ou serveur plus ancien
        internal set
    var theme by mutableStateOf(prefs.theme)
    var oled by mutableStateOf(prefs.oled)
        internal set
    var language by mutableStateOf(prefs.language)
        internal set
    var sessions by mutableStateOf<List<Session>>(emptyList())
        internal set
    var recent by mutableStateOf<List<Conversation>?>(null)
        internal set
    /** Conversations passées à montrer : combien, et de quel projet (vide : tous). Propre à ce téléphone. */
    var pastCount by mutableIntStateOf(prefs.pastCount)
        private set
    private var pastProject by mutableStateOf(prefs.pastProject)
    private var pastOf by mutableStateOf<List<Conversation>?>(null)
    /** Projet supprimé depuis : le filtre ne cache pas tout. */
    val pastFilter get() = pastProject.takeIf { s -> s == FREE || projects?.any { it.slug == s } != false }.orEmpty()
    val listed get() = if (pastFilter.isEmpty()) recent else (pastOf ?: recent)?.filter { it.slug == pastFilter }
    var projects by mutableStateOf<List<Project>?>(null)
        internal set
    var agents by mutableStateOf<List<Agent>>(emptyList())
        internal set
    var delegations by mutableStateOf<List<Delegation>>(emptyList())
        internal set
    var hidden by mutableStateOf(prefs.hidden())
        internal set
    var offline by mutableStateOf(false)
        internal set
    var agent by mutableStateOf(prefs.agent)
        internal set
    var mode by mutableStateOf("")
        internal set
    var model by mutableStateOf("") // "" : celui de l'agent
        internal set
    var usages by mutableStateOf<Map<String, Usage>>(emptyMap())
        internal set
    var me by mutableStateOf<Me?>(null) // pseudo et photo ; null : serveur trop ancien pour les donner
        internal set
    var skills by mutableStateOf<List<Skill>?>(null)
    var found by mutableStateOf<SkillsFound?>(null) // skills d'un dépôt, à choisir avant l'import
        internal set
    var schedules by mutableStateOf<List<Schedule>?>(null)
        internal set
    var restart by mutableStateOf(false) // session déjà ouverte : la fermer pour repartir de zéro
    var chat by mutableStateOf<ChatUi?>(null)
        internal set
    var past by mutableStateOf<Transcript?>(null)
        internal set
    var draft by mutableStateOf(prefs.draft("new"))
        internal set
    val files = mutableStateListOf<LocalFile>()
    var trust by mutableStateOf<Pair<String, () -> Unit>?>(null) // question « faire confiance au dépôt » en attente

    var swap by mutableStateOf<Conversation?>(null) // reprise demandée alors qu'une autre conversation est ouverte

    // Messages pas encore partis, par conversation : relus à l'ouverture, envoyés au retour du réseau
    internal val queued = LinkedHashMap<ChatTarget, List<Pending>>()
    internal var draining = false

    var pins by mutableStateOf(prefs.pins)
        internal set
    var snippets by mutableStateOf(prefs.snippets)
        internal set
    var textSize by mutableStateOf(prefs.textSize)
        internal set
    var codeSize by mutableStateOf(prefs.codeSize)
        internal set
    var codeWrap by mutableStateOf(prefs.codeWrap)
        internal set
    var uploading by mutableStateOf<Float?>(null) // fichiers d'une comparaison en cours d'envoi
        internal set
    var update by mutableStateOf<AppInfo?>(null) // version plus récente proposée par le serveur
        internal set
    var gitSlug by mutableStateOf("")
        internal set
    internal var gitFrom = Tab.Chat
    var shown by mutableStateOf<String?>(null) // projet affiché dans l'onglet Projets ; null : la liste
    var versusId by mutableStateOf("") // comparaison affichée ; vide : la liste
        internal set

    init {
        if (access == Access.Ready) for ((t, l) in api.lastQueue().groupBy { ChatTarget(it.slug, it.agent, it.branch) }) queued[t] = l.map { k ->
            Pending(System.nanoTime(), k.text, k.files.zip(k.names).filter { File(it.first).exists() }.map { (f, n) -> LocalFile(File(f), n, typeOf(n)) }, key = k.key)
        }
        // Ce qu'on savait à la dernière ouverture, tout de suite ; le serveur le met à jour ensuite
        if (access == Access.Ready) viewModelScope.launch {
            val (p, a, r) = withContext(Dispatchers.IO) { Triple(api.lastProjects(), api.lastAgents(), api.lastRecent()) }
            val u = withContext(Dispatchers.IO) { a?.agents.orEmpty().mapNotNull { x -> api.lastUsage(x.id)?.let { x.id to it } }.toMap() }
            if (agents.isEmpty() && a != null) show(a)
            if (projects == null && p != null) projects = p.sortedBy { it.name.lowercase() }
            if (recent == null) recent = r
            if (me == null) me = withContext(Dispatchers.IO) { api.lastMe() }
            usages = u + usages
        }
        // Fichiers d'un envoi précédent : plus utiles après un jour
        viewModelScope.launch(Dispatchers.IO) {
            val kept = api.lastQueue().flatMap { it.files }.toSet()
            for (d in listOf("envois", "photos", "updates")) app.cacheDir.resolve(d).listFiles()?.forEach {
                if (System.currentTimeMillis() - it.lastModified() > 86_400_000 && it.path !in kept) it.delete()
            }
        }
    }

    internal val images = LruCache<String, Bitmap>(24)
    internal val logos = LruCache<String, Bitmap>(80)
    internal val noLogo = mutableSetOf<String>()
    internal var outbox = false

    internal val chats = LruCache<ChatTarget, ChatUi>(12) // conversations déjà vues : réaffichées sans attendre
    /** Projet de la conversation à commencer ; null : sans projet. */
    val project get() = projects?.firstOrNull { it.slug == (place as? Place.New)?.slug }
    fun agentOf(id: String) = agents.firstOrNull { it.id == id }
    val currentAgent get() = agents.firstOrNull { it.id == agent } ?: agents.firstOrNull()

    // --- Erreurs et actions

    internal fun explain(e: Exception): String = when {
        e is ApiException && e.status == 429 -> text(R.string.error_rate)
        e is ApiException && e.status == 401 -> text(R.string.error_unknown)
        // Sans explication, le refus vient de la passerelle ou d'un proxy ; sinon BlinkerCode dit ce qui ne répond pas (Coolify…)
        e is ApiException && e.status in listOf(502, 503, 504) && e.message?.startsWith("HTTP ") != false -> text(R.string.error_network)
        e is ApiException -> e.message.orEmpty()
        e is FileTooBig -> text(R.string.error_size)
        localBlocked -> text(R.string.error_local)
        else -> text(R.string.error_network)
    }

    /** Appareil refusé ou révoqué, preuve à l'appui : tout est effacé de ce téléphone. Un simple 401 (proxy, portail Wi-Fi) n'efface rien. */
    internal fun revoked(e: Exception): Boolean {
        if (e !is ApiException || !e.gone || access == Access.None) return false
        val waiting = access == Access.Waiting
        reset()
        message = text(if (waiting) R.string.error_refused else R.string.error_revoked)
        return true
    }

    internal fun reset() {
        api.forget()
        val watching = prefs.watching
        prefs.clear()
        prefs.watching = watching // la veille reste à arrêter
        queued.clear(); versusId = ""; pins = emptyList(); snippets = emptyList(); textSize = 1f; codeSize = 1f; codeWrap = true; update = null
        Widget.refresh(getApplication())
        alertsOn = false
        Alerts.sync(getApplication())
        Alerts.clear(getApplication())
        cache.clear()
        chats.evictAll(); usages = emptyMap(); me = null; skills = null; schedules = null; model = ""
        sessions = emptyList(); recent = null; projects = null; agents = emptyList(); delegations = emptyList(); hidden = emptySet(); archived = emptySet(); sharedArchives = null; found = null
        chat = null; past = null; link = null; locked = false; lockOn = false; agent = ""; mode = ""; draft = ""
        files.clear(); downloads.clear(); images.evictAll(); logos.evictAll(); noLogo.clear()
        LocalFiles.folder(getApplication()).deleteRecursively()
        place = Place.New(null)
        tab = Tab.Chat
        access = Access.None
    }

    internal fun action(block: suspend () -> Unit) {
        if (busy) return
        busy = true
        viewModelScope.launch {
            try {
                block()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (!revoked(e)) message = explain(e)
            } finally {
                busy = false
            }
        }
    }

    /** Un dépôt qui a sa propre configuration demande une confirmation (428), puis l'action est relancée. */
    internal fun trusting(block: suspend (Boolean) -> Unit) = action {
        try {
            block(false)
        } catch (e: ApiException) {
            if (e.status != 428) throw e
            trust = e.message.orEmpty() to { action { block(true) } }
        }
    }

    // --- Appareil

    fun openLink(text: String) {
        if (access != Access.None) { message = text(R.string.already_paired); return }
        link = PairLink.parse(text).also { if (it == null) message = text(R.string.error_link) }
    }

    fun dropLink() { link = null }

    /** Serveur à joindre : celui du QR code pendant l'ajout, sinon celui du téléphone. */
    val serverHost get() = link?.server?.host ?: parseServer(prefs.server)?.host.orEmpty()
    var localBlocked by mutableStateOf(false)
    fun checkLocal() {
        viewModelScope.launch { localBlocked = serverHost.isNotEmpty() && !localNetworkAllowed(getApplication()) && isLocalServer(serverHost) }
    }
    val cleartext get() = link?.server?.let { !it.isHttps && !isPrivateHost(it.host) } == true
    val defaultName: String get() = Build.MODEL

    fun pair(name: String) {
        val l = link ?: return
        action {
            try {
                prefs.code = api.pair(l, name.trim().ifEmpty { defaultName }, "${Build.MANUFACTURER} ${Build.MODEL}")
            } catch (e: ApiException) {
                throw if (e.status == 403) ApiException(403, text(R.string.error_expired_link)) else e
            }
            prefs.deviceName = name.trim().ifEmpty { defaultName }
            link = null
            access = Access.Waiting
        }
    }

    suspend fun waitApproval() {
        while (access == Access.Waiting) {
            try {
                if (api.approved()) { prefs.code = ""; access = Access.Ready }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (revoked(e)) return
            }
            delay(2_000)
        }
    }

    fun cancelPairing() = reset()

    fun unpair() {
        viewModelScope.launch {
            try { api.unpair() } catch (e: CancellationException) { throw e } catch (_: Exception) { message = text(R.string.unpaired_local) }
            reset()
        }
    }

    fun alert(on: Boolean) {
        prefs.alertsAsked = true
        prefs.alerts = on
        alertsOn = on
        Alerts.sync(getApplication())
    }

    fun lock(on: Boolean) { prefs.lock = on; lockOn = on; locked = false; Alerts.sync(getApplication()) }

    fun chooseTheme(v: String) {
        prefs.theme = v
        theme = v
        // Android 12 et suivants : écran de lancement, panneaux et barres du système suivent aussi
        if (Build.VERSION.SDK_INT >= 31) getApplication<Application>().getSystemService(UiModeManager::class.java)
            .setApplicationNightMode(when (v) { "light" -> UiModeManager.MODE_NIGHT_NO; "dark" -> UiModeManager.MODE_NIGHT_YES; else -> UiModeManager.MODE_NIGHT_AUTO })
    }

    fun chooseOled(v: Boolean) {
        prefs.oled = v
        oled = v
    }
    fun chooseLanguage(v: String) { prefs.language = v; language = v; Alerts.sync(getApplication()) }

    fun rename(c: Conversation, title: String) = action {
        api.rename(ChatTarget(c.slug, c.agent), c.id, title)
        val list = readRecent()
        val open = place as? Place.Past
        if (open?.conversation?.key == c.key) list.firstOrNull { it.key == c.key }?.let { place = Place.Past(it) }
    }

    fun rename(s: Session, title: String) = rename(ChatTarget(s.slug, s.agent, s.branch), title)
    fun rename(t: ChatTarget, title: String) = action {
        api.rename(t, null, title)
        sessions = sessions.map { if (it.slug == t.slug && it.agent == t.agent && it.branch == t.branch) it.copy(title = title.trim()) else it }
        readRecent()
    }

    // --- Liste et état en direct

    /** Tant que l'application est affichée : sessions et sous-tâches en direct, reconnexion automatique. */
    suspend fun watch(): Unit = coroutineScope {
        launch { load() }
        while (true) {
            try {
                api.live().collect {
                    sessions = it.repos
                    offline = false
                    Widget.show(getApplication(), it.repos)
                    if (queued.isNotEmpty()) launch { drain() }
                    if (projects == null || agents.isEmpty()) load()
                    val before = delegations.associate { d -> d.id to d.status }
                    if (it.delegations.any { d -> before[d.id] != d.status }) refreshDelegations() else {
                        val full = delegations.associateBy { d -> d.id }
                        delegations = it.delegations.map { d -> d.copy(result = full[d.id]?.result.orEmpty(), prompt = full[d.id]?.prompt ?: d.prompt) }
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (revoked(e)) return@coroutineScope
                offline = true
            }
            delay(2_500)
        }
    }

    internal suspend fun refreshDelegations() {
        delegations = api.delegations()
    }

    internal suspend fun load() {
        try {
            coroutineScope {
                val p = async { api.projects() }
                val a = async { api.agents() }
                // Chacun s'affiche dès qu'il arrive : les projets sont les plus longs à lire
                launch { show(a.await()); loadUsage() }
                launch { readRecent(); quietly { syncShared() } }
                launch { checkUpdate() }
                launch { loadMe() }
                projects = p.await().sortedBy { it.name.lowercase() }
                (place as? Place.New)?.let { n -> if (n.slug != FREE && projects?.none { it.slug == n.slug } == true) place = Place.New(null) }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (!revoked(e)) offline = true
        }
    }

    internal fun show(info: AgentsInfo) {
        agents = info.agents.filter { it.available }
        if (agents.none { it.id == agent }) agent = agents.firstOrNull { it.id == info.default_agent }?.id ?: agents.firstOrNull()?.id.orEmpty()
        pickMode()
    }

    /** Quotas de chaque agent ; ceux qui ne répondent pas gardent leur dernier relevé. */
    suspend fun loadUsage() = coroutineScope {
        for (a in agents) launch {
            try { val u = api.usage(a.id); usages = usages + (a.id to u) } catch (e: CancellationException) { throw e } catch (_: Exception) { }
        }
    }

    fun refreshRecent() {
        viewModelScope.launch { try { readRecent(); syncShared() } catch (e: CancellationException) { throw e } catch (_: Exception) { } } // archives et épingles : un autre appareil a pu les changer
    }

    private suspend fun readRecent(): List<Conversation> {
        val list = api.recent(pastCount)
        recent = list
        val slug = pastFilter
        if (slug.isNotEmpty()) { val of = api.recentOf(slug, pastCount); if (slug == pastFilter) pastOf = of }
        return list
    }

    fun filterPast(count: Int, project: String) {
        if (project != pastProject) pastOf = null
        pastCount = count
        pastProject = project
        prefs.pastCount = count
        prefs.pastProject = project
        refreshRecent()
    }

    internal fun pickMode() {
        val a = currentAgent ?: return
        mode = prefs.mode(a.id)?.takeIf { m -> a.modes.any { it.id == m } } ?: a.default_mode
        model = prefs.model(a.id).takeIf(a::offers).orEmpty()
    }

    // --- Navigation

    internal fun placeKey() = when (val p = place) {
        is Place.New -> "new"
        is Place.Open -> p.target.key
        is Place.Past -> null
    }

    internal fun go(to: Place) {
        restart = false
        tab = Tab.Chat
        place = to
        draft = placeKey()?.let(prefs::draft).orEmpty()
        past = null
    }

    fun write(text: String) {
        draft = text
        placeKey()?.let { prefs.setDraft(it, text) }
    }

    fun newChat(slug: String? = null) = go(Place.New(slug ?: prefs.project.ifEmpty { null }))
    /** Crée un projet, puis ouvre une conversation dedans. */
    fun createProject(name: String, description: String, repo: String, done: () -> Unit) = action {
        val slug = try { api.createProject(name, description, repo) } catch (e: java.io.InterruptedIOException) {
            // Gros dépôt : le serveur continue de le cloner
            if (repo.isEmpty()) throw e
            message = text(R.string.clone_slow); done()
            return@action
        }
        projects = api.projects().sortedBy { it.name.lowercase() }
        done()
        tab = Tab.Chat
        chooseProject(slug)
    }

    fun chooseModel(id: String) { model = id; prefs.setModel(agent, id) }
    fun chooseProject(slug: String) { prefs.project = slug; place = Place.New(slug) }
    fun chooseAgent(id: String) { agent = id; prefs.agent = id; pickMode() }
    fun chooseMode(id: String) { mode = id; prefs.setMode(agent, id) }

    /** Autres IA possibles depuis cette conversation, et si elles en ont déjà une ouverte dans ce projet. Dans la copie
     *  d'une branche, seulement celles-là : une nouvelle conversation s'ouvre toujours dans le dossier principal. */
    fun otherAgents(t: ChatTarget) = agents.filter { it.id != t.agent }
        .map { a -> a.id to sessions.any { it.alive && it.slug == t.slug && it.agent == a.id && it.branch == t.branch } }
        .filter { (_, live) -> live || t.branch == null }

    /** Passe à une autre IA dans le même projet, en emportant le message en cours d'écriture. */
    fun switchAgent(t: ChatTarget, id: String) {
        val live = otherAgents(t).firstOrNull { it.first == id }?.second ?: return
        val text = draft
        if (text.isNotEmpty()) write("")
        if (live) openChat(ChatTarget(t.slug, id, t.branch)) else { go(Place.New(t.slug)); chooseAgent(id) }
        if (text.isNotEmpty()) write(listOf(draft.trimEnd(), text).filter(String::isNotEmpty).joinToString("\n\n"))
    }

    fun openChat(t: ChatTarget) {
        if (chat?.target != t) {
            chat?.let { chats.put(it.target, it) }
            chat = ui(t)
            // Jamais vue depuis l'ouverture : ce qu'on en avait gardé, le temps de joindre le serveur
            if (chat?.state == null) viewModelScope.launch {
                val s = withContext(Dispatchers.IO) { api.lastChat(t) } ?: return@launch
                update(t) { if (it.state == null) it.copy(state = s, messages = s.messages.orEmpty(), stale = true) else it }
            }
        }
        prefs.last = t.key
        go(Place.Open(t))
    }

    /** Notification touchée. */
    fun openAlert(what: String, slug: String, agent: String, branch: String?) {
        if (access != Access.Ready) return
        if (what.startsWith("versus:")) { what.substringAfter(':').takeIf(Regex("[0-9a-f]{10}")::matches)?.let(::openVersus); return }
        when (what) { "tasks" -> Tab.Tasks; "schedules" -> Tab.Schedules; "usage" -> Tab.Usage; "deploys" -> Tab.Deploys; "digest" -> Tab.Digest; "server" -> tab; else -> null }?.let { tab = it; return }
        if (Regex("[A-Za-z0-9][A-Za-z0-9._-]*").matches(slug) && Regex("[a-z]+").matches(agent)) openChat(ChatTarget(slug, agent, branch))
    }

    fun openPast(c: Conversation) {
        go(Place.Past(c))
        action {
            past = withContext(Dispatchers.IO) { api.lastTranscript(c) }
            try { past = api.transcript(c) } catch (e: IOException) { if (past == null || e is ApiException && e.status < 500) throw e else offline = true }
        }
    }

    /** Un agent n'a qu'une session par projet : déjà sur cette conversation, on y va ; sur une autre, on demande. */
    fun resume(c: Conversation, replace: Boolean = false) = action {
        val t = ChatTarget(c.slug, c.agent)
        val now = api.chat(t, "")
        if (now.alive && now.id != c.id && !replace) { swap = c; return@action }
        if (!now.alive || now.id != c.id) {
            if (now.alive) api.close(t)
            hideFinished(t)
            api.resume(c)
            chat = null; chats.remove(t)
        }
        openChat(t)
    }

    var closedForm by mutableStateOf("")
        internal set
    val downloads = mutableStateMapOf<String, Download>()
    val appVersion: String = app.packageManager.getPackageInfo(app.packageName, 0).versionName.orEmpty()

    companion object { const val MAX_MESSAGE = 19_000 } // limite du serveur : 20 000, chemins des fichiers compris
}
