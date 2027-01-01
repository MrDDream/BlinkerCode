package io.github.mrddream.blinkercode

import android.annotation.SuppressLint
import android.app.ActivityManager
import android.app.AlarmManager
import android.app.KeyguardManager
import android.app.Notification
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.Network
import android.net.Uri
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import androidx.core.app.NotificationChannelCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.RemoteInput
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import io.github.mrddream.blinkercode.data.DeviceStore
import io.github.mrddream.blinkercode.data.Alert
import io.github.mrddream.blinkercode.data.Api
import io.github.mrddream.blinkercode.data.ApiException
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.KeystoreIdentity
import io.github.mrddream.blinkercode.data.Prefs
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeout
import java.util.UUID

private const val WATCH = "veille"
private const val QUESTIONS = "questions"
private const val DONE = "termine"
private const val FRONT = "premier-plan"
private const val ON = "active"
// Un service sans nouvelle depuis 30 min peut être gelé : on lui en donne avant, même si Android décale l'alarme
private const val EVERY = 12 * 60_000L

/** Notifications de l'application. Elles viennent de BlinkerCode, par la passerelle : aucun service extérieur. */
object Alerts {
    private fun tag(slug: String, agent: String, branch: String?) = ChatTarget(slug, agent, branch).key

    fun allowed(c: Context) = NotificationManagerCompat.from(c).areNotificationsEnabled()

    /** Android laisse-t-il l'application joindre le serveur quand le téléphone dort ? */
    fun unrestricted(c: Context) = c.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(c.packageName)

    @SuppressLint("BatteryLife") // une connexion gardée ouverte est l'objet même de cette veille ; la personne choisit
    fun batteryRequest(c: Context) = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.fromParts("package", c.packageName, null))

    /** Démarre, met au courant ou arrête la veille selon les réglages. `visible` : conversation à l'écran, inutile d'en prévenir. */
    fun sync(c: Context, visible: String? = null) {
        val p = Prefs(c)
        val on = p.alerts && p.deviceId.isNotEmpty() && p.code.isEmpty()
        if (!on && !p.watching) return
        p.watching = on
        start(c, Intent(c, AlertService::class.java).putExtra(ON, on).putExtra("server", p.server).putExtra("device", p.deviceId).putExtra("pin", p.pin).putExtra("hosts", p.hosts)
            .putExtra("lock", p.lock).putExtra("language", p.language).putExtra("visible", visible))
    }

    fun start(c: Context, intent: Intent) {
        try {
            // Dispensée d'optimisation de batterie, la veille tourne sans notification permanente ; sinon Android en impose une
            if (unrestricted(c)) c.startService(intent) else ContextCompat.startForegroundService(c, intent.putExtra(FRONT, true))
        } catch (e: IllegalStateException) { // refusé en arrière-plan : la veille reprend à la prochaine ouverture
            Log.w("BlinkerCode", "veille : ${e.message}")
        }
    }

    fun channels(c: Context) = NotificationManagerCompat.from(c).createNotificationChannelsCompat(listOf(
        channel(QUESTIONS, NotificationManagerCompat.IMPORTANCE_HIGH, c.getString(R.string.channel_questions)),
        channel(DONE, NotificationManagerCompat.IMPORTANCE_DEFAULT, c.getString(R.string.channel_done)),
        channel(WATCH, NotificationManagerCompat.IMPORTANCE_MIN, c.getString(R.string.channel_watch), badge = false),
    ))

    private fun channel(id: String, importance: Int, name: String, badge: Boolean = true) =
        NotificationChannelCompat.Builder(id, importance).setName(name).setShowBadge(badge).build()

    fun watching(c: Context): Notification = NotificationCompat.Builder(c, WATCH).setSmallIcon(R.drawable.ic_notification)
        .setContentTitle(c.getString(R.string.watching)).setContentText(c.getString(R.string.watching_text))
        .setContentIntent(open(c, null)).setOngoing(true).setSilent(true).setPriority(NotificationCompat.PRIORITY_MIN).build()

    fun seen(c: Context, t: ChatTarget) = NotificationManagerCompat.from(c).cancel(t.key, 1)
    fun clear(c: Context) = NotificationManagerCompat.from(c).cancelAll()

    @SuppressLint("MissingPermission") // vérifiée par areNotificationsEnabled
    fun show(c: Context, a: Alert, private: Boolean, visible: String?) {
        val m = NotificationManagerCompat.from(c)
        val chat = a.key.startsWith("ask:").not() && a.open == "chat"
        val tag = if (chat && a.slug.isNotEmpty()) tag(a.slug, a.agent, a.branch) else a.key
        if (a.kind == "clear") { m.cancel(tag, 1); return }
        if (!allowed(c) || (chat && tag == visible)) return
        val who = agentLabel(a.agent)
        val title = when {
            a.title.isNotEmpty() -> a.title
            a.delegate.isNotEmpty() -> c.getString(R.string.alert_delegate, who, agentLabel(a.delegate))
            a.kind == "question" -> c.getString(R.string.alert_question, who)
            a.kind == "quota" -> c.getString(R.string.alert_quota, who, a.used)
            a.kind == "quota_reset" -> c.getString(R.string.alert_quota_reset, who)
            a.kind == "failed" -> c.getString(R.string.alert_failed)
            a.open != "chat" -> c.getString(R.string.alert_task)
            else -> c.getString(R.string.alert_done, who)
        }
        fun base() = NotificationCompat.Builder(c, if (a.kind == "question") QUESTIONS else DONE).setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title).setSubText(a.name).setColor(BRAND)
        // Écran verrouillé, ou verrou de l'application : le titre seulement
        val n = base().setContentIntent(open(c, a)).setAutoCancel(true).setWhen(a.id).setShowWhen(true)
            .setPriority(if (a.kind == "question") NotificationCompat.PRIORITY_HIGH else NotificationCompat.PRIORITY_DEFAULT)
            .setCategory(if (a.kind == "question") NotificationCompat.CATEGORY_MESSAGE else NotificationCompat.CATEGORY_STATUS)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE).setPublicVersion(base().build())
        if (!private && a.text.isNotEmpty()) n.setContentText(a.text).setStyle(NotificationCompat.BigTextStyle().bigText(a.text))
        if (!private && chat && a.slug.isNotEmpty()) answers(c, a, tag).forEach(n::addAction)
        m.notify(tag, 1, n.build())
    }

    /** Répondre sans ouvrir l'application. Android demande de déverrouiller le téléphone avant de lancer l'action. */
    private fun answers(c: Context, a: Alert, tag: String): List<NotificationCompat.Action> {
        fun intent(code: String, menu: String = "", option: Int = -1) = Intent(c, AnswerReceiver::class.java).setAction("$tag#$code")
            .putExtra("slug", a.slug).putExtra("agent", a.agent).putExtra("branch", a.branch).putExtra("name", a.name).putExtra("menu", menu).putExtra("option", option)
        val q = a.menu
        if (a.kind == "question") return if (q == null) emptyList() else quickAnswers(q.options).map { i ->
            NotificationCompat.Action.Builder(0, shortAnswer(q.options[i]), PendingIntent.getBroadcast(c, 0, intent("$i", q.id, i), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
                .setAuthenticationRequired(true).build()
        }
        if (a.kind != "done") return emptyList()
        // Modifiable : Android y range le texte écrit. L'intention vise notre propre récepteur, personne d'autre ne peut la détourner
        val pending = PendingIntent.getBroadcast(c, 0, intent("texte"), PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
        return listOf(NotificationCompat.Action.Builder(0, c.getString(R.string.reply), pending).setAuthenticationRequired(true)
            .addRemoteInput(RemoteInput.Builder(TEXT).setLabel(c.getString(R.string.message_to, agentLabel(a.agent))).build()).build())
    }

    /** Suite d'une réponse : la notification part, ou dit pourquoi rien n'a été envoyé. */
    @SuppressLint("MissingPermission")
    fun answered(c: Context, t: ChatTarget, name: String, error: String?, written: Boolean = false) {
        val m = NotificationManagerCompat.from(c)
        if (!allowed(c) || error == null && !written) { m.cancel(t.key, 1); return }
        // Après une réponse écrite, Android ignore l'effacement : il faut remplacer la notification, qui disparaît ensuite seule
        if (error == null) return m.notify(t.key, 1, NotificationCompat.Builder(c, DONE).setSmallIcon(R.drawable.ic_notification).setContentTitle(c.getString(R.string.reply_sent))
            .setSubText(name).setColor(BRAND).setSilent(true).setTimeoutAfter(3_000).build())
        m.notify(t.key, 1, NotificationCompat.Builder(c, QUESTIONS).setSmallIcon(R.drawable.ic_notification).setContentTitle(c.getString(R.string.answer_failed)).setSubText(name)
            .setContentText(error).setStyle(NotificationCompat.BigTextStyle().bigText(error)).setAutoCancel(true).setColor(BRAND)
            .setContentIntent(open(c, Alert(0, t.key, "question", t.slug, t.agent, t.branch))).build())
    }

    fun open(c: Context, a: Alert?): PendingIntent {
        val i = Intent(c, MainActivity::class.java).setAction(if (a == null) Intent.ACTION_MAIN else OPEN)
        if (a != null) i.putExtra("slug", a.slug).putExtra("agent", a.agent).putExtra("branch", a.branch).putExtra("open", a.open)
        return PendingIntent.getActivity(c, a?.key?.hashCode() ?: 0, i, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    /** Point orange du logo : Android en teinte l'icône. */
    private const val BRAND = 0xFFFF6A3D.toInt()
    const val OPEN = "io.github.mrddream.blinkercode.OPEN"
    const val TEXT = "texte"
}

private fun agentLabel(id: String) = when (id) { "codex" -> "Codex"; "antigravity" -> "Antigravity"; else -> "Claude" }

/** Ce que la veille doit savoir, dans son propre fichier : deux processus ne peuvent pas partager les réglages de l'application. */
private class WatchStore(c: Context) : DeviceStore {
    private val p = c.getSharedPreferences("veille", Context.MODE_PRIVATE)

    init {
        // Première fois après une mise à jour : les réglages de l'application, lus une seule fois
        if (!p.contains(ON)) Prefs(c).let { save(it.alerts && it.deviceId.isNotEmpty() && it.code.isEmpty(), it.server, it.deviceId, it.pin, it.hosts, it.lock, it.language) }
    }

    fun save(on: Boolean, server: String, device: String, pin: String, hosts: String, lock: Boolean, language: String) =
        p.edit(commit = true) { putBoolean(ON, on); putString("server", server); putString("device", device); putString("pin", pin); putString("hosts", hosts); putBoolean("lock", lock); putString("language", language) }

    val on get() = p.getBoolean(ON, false)
    val lock get() = p.getBoolean("lock", false)
    val language get() = p.getString("language", "").orEmpty()
    override var server get() = p.getString("server", "").orEmpty(); set(_) = Unit
    override var deviceId get() = p.getString("device", "").orEmpty(); set(_) = Unit
    override var pin get() = p.getString("pin", "").orEmpty(); set(_) = Unit
    override var hosts get() = p.getString("hosts", "").orEmpty(); set(v) = p.edit { putString("hosts", v) }
    var last: Long
        get() = p.getLong("last", 0)
        set(v) = p.edit { putLong("last", v) }
}

/**
 * Garde une requête ouverte vers BlinkerCode. Presque rien ne circule tant qu'il n'y a pas d'alerte.
 * Dans son propre processus (voir le manifeste) : Android gèle celui qui a montré un écran dès qu'on le quitte, service compris.
 */
class AlertService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private lateinit var store: WatchStore
    private var visible: String? = null
    private lateinit var api: Api
    private lateinit var wake: PowerManager.WakeLock
    private var job: Job? = null
    private var current: Network? = null
    private var known = false
    @Volatile private var heard = 0L

    private val onNetwork = object : ConnectivityManager.NetworkCallback() {
        // Wi-Fi quitté, réseau retrouvé : la connexion précédente ne vaut plus rien (le premier appel, lui, décrit l'existant)
        override fun onAvailable(network: Network) { if (current != network && known) listen(); current = network; known = true }
        override fun onLost(network: Network) { current = null }
    }

    override fun onBind(intent: Intent?): IBinder? = null
    override fun attachBaseContext(base: Context) = super.attachBaseContext(base.inLanguage(WatchStore(base).language))

    override fun onCreate() {
        super.onCreate()
        store = WatchStore(this)
        api = Api(store, KeystoreIdentity())
        wake = getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "blinkercode:alertes").apply { setReferenceCounted(false) }
        Alerts.channels(this)
        getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(onNetwork)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val quiet = Alerts.unrestricted(this)
        if (intent?.getBooleanExtra(FRONT, false) == true || !quiet) try {
            ServiceCompat.startForeground(this, 1, Alerts.watching(this), if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0)
        } catch (e: IllegalStateException) { // relancé par Android en arrière-plan, sans dispense : reprise à la prochaine ouverture
            Log.w("BlinkerCode", "veille : ${e.message}")
            stopSelf()
            return START_NOT_STICKY
        }
        if (quiet) ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        if (intent?.hasExtra(ON) == true) {
            fun text(key: String) = intent.getStringExtra(key).orEmpty()
            val other = text("device") != store.deviceId || text("server") != store.server || text("pin") != store.pin
            store.save(intent.getBooleanExtra(ON, false), text("server"), text("device"), text("pin"), text("hosts"), intent.getBooleanExtra("lock", false), text("language"))
            visible = intent.getStringExtra("visible")
            if (other) { store.last = 0; api = Api(store, KeystoreIdentity()); job?.cancel() }
        }
        if (!store.on) { stopSelf(); return START_NOT_STICKY }
        // Connexion peut-être morte sans que le téléphone l'ait vu : on la refait
        if (job?.isActive != true || SystemClock.elapsedRealtime() - heard > 2 * 60_000) listen()
        getSystemService(AlarmManager::class.java).setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, SystemClock.elapsedRealtime() + EVERY, alarm())
        return START_STICKY
    }

    @Synchronized private fun listen() {
        job?.cancel()
        wake.acquire(20_000)
        job = scope.launch {
            var pause = 3_000L
            var hold = 50 // s ; allongé tant que rien ne coupe en route : le téléphone se réveille moins
            while (true) {
                try {
                    val page = api.alerts(store.last, hold) { wake.acquire(1_000) } // remplace le délai en cours : endormi une seconde après l’envoi
                    hold = (hold * 2).coerceAtMost(240)
                    // Le temps de tout afficher et de rouvrir la requête, même téléphone en veille
                    wake.acquire(8_000)
                    heard = SystemClock.elapsedRealtime()
                    pause = 3_000L
                    for (a in page.alerts) Alerts.show(this@AlertService, a, store.lock, visible.takeIf { shown() })
                    if (page.last > store.last) store.last = page.last
                    if (page.alerts.isNotEmpty()) Widget.ask(this@AlertService)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    // Appareil révoqué, prouvé : l'application le constatera à l'ouverture. Un 401 d'un proxy ou d'un portail Wi-Fi, lui, passera
                    if (e is ApiException && e.gone) { stopSelf(); return@launch }
                    hold = 50
                    delay(pause)
                    pause = (pause * 2).coerceAtMost(5 * 60_000)
                }
            }
        }
    }

    /** L'application est-elle vraiment à l'écran ? Tuée brusquement, elle n'a pas pu dire qu'elle ne montrait plus la conversation. */
    private fun shown() = getSystemService(ActivityManager::class.java).runningAppProcesses.orEmpty()
        .any { it.processName == packageName && it.importance <= ActivityManager.RunningAppProcessInfo.IMPORTANCE_VISIBLE }

    private fun alarm() = PendingIntent.getBroadcast(this, 0, Intent(this, AlertReceiver::class.java), PendingIntent.FLAG_IMMUTABLE)

    override fun onDestroy() {
        getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(onNetwork)
        getSystemService(AlarmManager::class.java).cancel(alarm())
        scope.cancel()
        if (wake.isHeld) wake.release()
        super.onDestroy()
    }
}

/** Réponse donnée depuis une notification. */
class AnswerReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val p = Prefs(context)
        val c = context.inLanguage(p.language)
        val t = ChatTarget(intent.getStringExtra("slug") ?: return, intent.getStringExtra("agent") ?: return, intent.getStringExtra("branch"))
        val name = intent.getStringExtra("name").orEmpty()
        // Android 12 et suivants l'exigent déjà (setAuthenticationRequired) ; avant, on vérifie ici
        if (p.lock || c.getSystemService(KeyguardManager::class.java).isDeviceLocked) return Alerts.answered(c, t, name, c.getString(R.string.answer_locked))
        val text = RemoteInput.getResultsFromIntent(intent)?.getCharSequence(Alerts.TEXT)?.toString()?.trim().orEmpty()
        val option = intent.getIntExtra("option", -1)
        if (text.isEmpty() && option < 0) return Alerts.answered(c, t, name, null)
        val done = goAsync()
        CoroutineScope(Dispatchers.IO).launch {
            val error = try {
                withTimeout(9_000) {
                    val api = Api(p, KeystoreIdentity())
                    if (option >= 0) api.answer(t, intent.getStringExtra("menu").orEmpty(), option) else api.send(t, text.take(AppViewModel.MAX_MESSAGE), emptyList(), UUID.randomUUID().toString())
                }
                null
            } catch (e: ApiException) {
                e.message
            } catch (_: Exception) { // réseau absent ou trop lent
                c.getString(R.string.error_network) + if (text.isEmpty()) "" else "\n« $text »"
            }
            Alerts.answered(c, t, name, error, written = text.isNotEmpty())
            done.finish()
        }
    }
}

/** Reprend la veille : téléphone redémarré, application mise à jour, ou vérification régulière. Même processus que le service. */
class AlertReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (WatchStore(context).on) Alerts.start(context, Intent(context, AlertService::class.java))
    }
}
