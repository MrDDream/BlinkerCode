package io.github.mrddream.blinkercode

// Skills, tâches planifiées, code, déploiements, mise à jour et délégations.

import android.app.Application
import androidx.lifecycle.viewModelScope
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Delegation
import io.github.mrddream.blinkercode.data.DeployApp
import io.github.mrddream.blinkercode.data.Deployment
import io.github.mrddream.blinkercode.data.Download
import io.github.mrddream.blinkercode.data.Fetch
import io.github.mrddream.blinkercode.data.GitInfo
import io.github.mrddream.blinkercode.data.Schedule
import io.github.mrddream.blinkercode.data.Session
import io.github.mrddream.blinkercode.data.FoundSkill
import io.github.mrddream.blinkercode.data.Skill
import io.github.mrddream.blinkercode.data.SkillSource
import io.github.mrddream.blinkercode.data.fetchUpdate
import io.github.mrddream.blinkercode.data.install
import java.util.TimeZone
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

// --- Skills et tâches planifiées

suspend fun AppViewModel.loadSkills() { quietly { api.skills() }?.let { skills = it } }
fun AppViewModel.saveSkill(old: String?, s: Skill, done: () -> Unit) = action { api.saveSkill(old, s); done(); loadSkills() }
fun AppViewModel.findSkills(text: String) = action { found = api.findSkills(text) }
fun AppViewModel.findSkills(from: SkillSource, done: () -> Unit) = action { found = api.findSkills(from); done() }
fun AppViewModel.importSkills(picks: List<FoundSkill>, all: Boolean, projects: List<String>, agents: List<String>, done: () -> Unit) = action {
    val n = api.importSkills(picks, all, projects, agents).size
    message = getApplication<Application>().inLanguage(prefs.language).resources.getQuantityString(R.plurals.skills_imported, n, n)
    found = null
    done()
    loadSkills()
}
fun AppViewModel.deleteSkill(name: String) = action { api.deleteSkill(name); loadSkills() }

suspend fun AppViewModel.loadSchedules() { quietly { api.schedules() }?.let { schedules = it } }
fun AppViewModel.saveSchedule(s: Schedule, done: () -> Unit) = trusting { ok -> api.saveSchedule(s, s.tz.ifEmpty { TimeZone.getDefault().id }, ok); done(); loadSchedules() }
fun AppViewModel.enableSchedule(s: Schedule, on: Boolean) = action { try { api.enableSchedule(s.id, on) } finally { loadSchedules() } }
fun AppViewModel.runSchedule(s: Schedule) = action { try { api.runSchedule(s.id) } finally { loadSchedules() } }
fun AppViewModel.deleteSchedule(s: Schedule) = action { api.deleteSchedule(s.id); loadSchedules() }
fun AppViewModel.close(t: ChatTarget) = action { api.close(t); chat = null; chats.remove(t); queued.remove(t); remember(t); hideFinished(t); newChat(t.slug); refreshRecent() }
// --- Code et déploiements

fun AppViewModel.openGit(slug: String) { gitSlug = slug; if (tab != Tab.Git) gitFrom = tab; tab = Tab.Git }
fun AppViewModel.back() {
    if (tab == Tab.Versus && versusId.isNotEmpty()) versusId = "" // du détail à la liste
    else tab = if (tab == Tab.Git || tab == Tab.Site || tab == Tab.Files) gitFrom else tab.parent
}
suspend fun AppViewModel.git(slug: String): GitInfo? = quietly { api.git(slug) }
suspend fun AppViewModel.diff(slug: String, path: String) = told { api.diff(slug, path) }
fun AppViewModel.suggest(slug: String, done: (String) -> Unit) = action { done(api.suggest(slug)) }
fun AppViewModel.commit(slug: String, message: String, paths: List<String>, push: Boolean, done: () -> Unit) = action {
    api.commit(slug, message, paths, push)
    this.message = text(R.string.committed)
    done()
}

suspend fun AppViewModel.deployApps(fresh: Boolean): List<DeployApp>? = quietly { api.deployApps(fresh) }
suspend fun AppViewModel.deployments(uuid: String): List<Deployment>? = quietly { api.deployments(uuid) }
suspend fun AppViewModel.deployLogs(uuid: String): String? = quietly { api.deployLogs(uuid) }
fun AppViewModel.deploy(a: DeployApp, restart: Boolean, done: () -> Unit) = action { if (restart) api.restart(a.uuid) else api.deploy(a.uuid); message = text(R.string.deploy_started); done() }
// --- Mise à jour de l'application

internal suspend fun AppViewModel.checkUpdate() {
    try { update = api.appInfo().takeIf { newer(it.version, appVersion) } } catch (e: CancellationException) { throw e } catch (_: Exception) { } // serveur plus ancien
}


/** Télécharge la nouvelle version, la vérifie, puis laisse Android demander l'accord et contrôler la signature. */
fun AppViewModel.installUpdate() {
    val u = update ?: return
    val f = Fetch("update", "blinkercode-${u.version}.apk", "", "m/api/app/apk")
    if (downloads[f.key]?.running == true) return
    downloads[f.key] = Download(0f)
    viewModelScope.launch {
        try {
            val file = getApplication<Application>().fetchUpdate(u) { out -> api.download(f, out) { got, total -> if (total > 0) downloads[f.key] = Download(got.toFloat() / total) } }
            if (file == null) message = text(R.string.update_bad) else getApplication<Application>().install(file)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (!revoked(e)) message = explain(e)
        } finally {
            downloads.remove(f.key)
        }
    }
}
// --- Délégations

fun AppViewModel.delegate(t: ChatTarget, agent: String, prompt: String, mode: String, isolated: Boolean, model: String, done: () -> Unit) = trusting { ok ->
    api.delegate(t, agent, prompt, mode, isolated, ok, model)
    refreshDelegations()
    done()
}

fun AppViewModel.approve(d: Delegation, mode: String, isolated: Boolean, done: () -> Unit) = trusting { ok ->
    api.approve(d.id, mode, isolated, ok)
    refreshDelegations()
    done()
}

fun AppViewModel.refuse(d: Delegation, done: () -> Unit) = action { api.refuse(d.id); refreshDelegations(); done() }
fun AppViewModel.stop(d: Delegation) = action { api.stop(d.id); refreshDelegations() }
fun AppViewModel.hide(d: Delegation) { prefs.hide(d.id); hidden = hidden + d.id }

/** Session fermée : ses sous-tâches finies n'ont rien à faire dans la conversation suivante. */
internal fun AppViewModel.hideFinished(t: ChatTarget) =
    delegations.filter { it.slug == t.slug && it.source == t.agent && it.branch == t.branch && it.status !in setOf("pending", "running") }.forEach(::hide)

/** Résultat d'une sous-tâche transmis à l'agent principal de la conversation. */
fun AppViewModel.forward(t: ChatTarget, d: Delegation, intro: String) {
    if ((place as? Place.Open)?.target != t || tab != Tab.Chat) openChat(t)
    queueText(t, "$intro\n\n${d.result}".take(AppViewModel.MAX_MESSAGE))
    hide(d)
}

internal fun AppViewModel.queueText(t: ChatTarget, text: String) {
    update(t) { it.copy(pending = it.pending + Pending(System.nanoTime(), text)) }
    remember(t)
    viewModelScope.launch { flush(t) }
}
