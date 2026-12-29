package io.github.mrddream.blinkercode.ui

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*

// Relais vers une autre IA et résumé du jour.

/** Au-dessus de la saisie quand le quota de cette IA est presque épuisé. */
@Composable
fun RelayOffer(vm: AppViewModel, target: ChatTarget, onOpen: () -> Unit) {
    var hidden by rememberSaveable(target.key) { mutableStateOf(false) }
    val used = vm.usages[target.agent]?.main()?.used ?: 0.0
    if (hidden || used < 90 || target.slug == FREE || vm.otherAgents(target).isEmpty()) return
    Surface(Modifier.fillMaxWidth(), RoundedCornerShape(20.dp), MaterialTheme.colorScheme.surfaceContainerHigh) {
        Row(Modifier.padding(start = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.quota_near, agentName(target.agent), used.toInt()), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
            TextButton(onOpen) { Text(stringResource(R.string.relay)) }
            IconButton({ hidden = true }) { Icon(Icons.Default.Close, stringResource(R.string.hide), Modifier.size(18.dp)) }
        }
    }
}

/** Le résumé à relire, puis l'autre IA s'ouvre avec lui dans la saisie. Rien ne part sans la personne. */
@Composable
fun RelaySheet(vm: AppViewModel, target: ChatTarget, onClose: () -> Unit) = Sheet(stringResource(R.string.relay_title), onClose) {
    val others = vm.otherAgents(target)
    var to by rememberSaveable { mutableStateOf(others.firstOrNull()?.first.orEmpty()) }
    var ready by remember { mutableStateOf(false) }
    var text by rememberSaveable { mutableStateOf("") }
    val h by produceState<Handover?>(null) { value = vm.handover(target)?.also { if (text.isEmpty()) text = it.text.take(AppViewModel.MAX_MESSAGE) }; ready = true }
    Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) { for ((id, _) in others) Pill(agentName(id), { to = id }, selected = id == to) }
    val got = h
    if (got == null) { if (ready) Text(stringResource(R.string.relay_none), color = MaterialTheme.colorScheme.onSurfaceVariant) else Skeleton(6); return@Sheet }
    Field(text, { text = it.take(AppViewModel.MAX_MESSAGE) }, Modifier.fillMaxWidth(), label = stringResource(R.string.relay_summary),
        supportingText = stringResource(R.string.relay_help), minLines = 6, maxLines = 14)
    FileChip(got.file.name)
    Button({ vm.relay(target, to, text, got, onClose) }, Modifier.fillMaxWidth().heightIn(min = 48.dp), to.isNotEmpty() && text.isNotBlank() && !vm.busy) { Text(stringResource(R.string.relay_open, agentName(to))) }
}

@Composable
fun DigestScreen(vm: AppViewModel) {
    var ready by remember { mutableStateOf(false) }
    var all by remember { mutableStateOf<Digests?>(null) }
    var setting by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(Unit) { all = vm.digests(); ready = true }
    all?.let { d -> if (setting) DigestSheet(vm, d.settings, { setting = false }) { all = it } }
    Screen(vm, stringResource(R.string.digest), null, lead = { BackButton(vm::back) }, actions = {
        if (all != null) Round(painterResource(R.drawable.ic_edit), stringResource(R.string.settings), { setting = true })
    }) { DigestList(vm, all, ready) { setting = true } }
}

/** Réglages du résumé, les mêmes que sur le web. Chaque changement est enregistré aussitôt. */
@Composable
private fun DigestSheet(vm: AppViewModel, s: DigestSettings, onClose: () -> Unit, onSaved: (Digests) -> Unit) = Sheet(stringResource(R.string.digest), onClose) {
    fun save(n: DigestSettings) = vm.saveDigest(n, onSaved)
    Toggle(stringResource(R.string.digest_on), stringResource(R.string.digest_on_help), s.on) { save(s.copy(on = it)) }
    if (!s.on) return@Sheet
    var clock by remember { mutableStateOf(false) }
    Pick(stringResource(R.string.time), timeText(s.time)) { clock = true }
    if (clock) TimeDialog(java.time.LocalTime.parse(s.time), { clock = false }) { save(s.copy(time = it)) }
    // Au moins un jour et un contenu : le serveur refuserait un résumé qui n'arrive jamais ou qui est vide
    Days(s.days) { if (it.isNotEmpty()) save(s.copy(days = it)) }
    SheetLabel(stringResource(R.string.digest_parts))
    Column {
        for ((id, label) in listOf("done" to R.string.digest_done, "waiting" to R.string.digest_waiting, "failed" to R.string.digest_failed, "quota" to R.string.usage)) {
            val on = id in s.parts
            Toggle(stringResource(label), "", on) { val p = if (on) s.parts - id else s.parts + id; if (p.isNotEmpty()) save(s.copy(parts = p)) }
        }
    }
    Toggle(stringResource(R.string.digest_notify), stringResource(R.string.digest_notify_help), s.notify) { save(s.copy(notify = it)) }
    Toggle(stringResource(R.string.digest_always), "", s.empty) { save(s.copy(empty = it)) }
}

@Composable
private fun DigestList(vm: AppViewModel, d: Digests?, ready: Boolean, onSettings: () -> Unit) {
    var open by rememberSaveable { mutableStateOf<String?>(null) }
    if (d == null || d.items.isEmpty()) {
        if (!ready) Skeleton(6, Modifier.padding(24.dp))
        else Text(stringResource(if (d == null) R.string.error_network else if (d.settings.on) R.string.digest_none else R.string.digest_off), Modifier.padding(28.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (d != null && !d.settings.on) Button(onSettings, Modifier.padding(horizontal = 28.dp)) { Text(stringResource(R.string.digest_turn_on)) }
        return
    }
    val shown = open ?: d.items.first().id
    LazyColumn(contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        items(d.items, { it.id }) { x ->
            Panel {
                Text(day(x.to), Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable { open = if (shown == x.id) "" else x.id }.heightIn(min = 40.dp).wrapContentHeight().semantics { heading() }, style = MaterialTheme.typography.titleMedium)
                if (shown == x.id) DigestBody(vm, x)
            }
        }
    }
}

@Composable
private fun day(seconds: Double) = android.text.format.DateUtils.formatDateTime(androidx.compose.ui.platform.LocalContext.current, (seconds * 1000).toLong(),
    android.text.format.DateUtils.FORMAT_SHOW_WEEKDAY or android.text.format.DateUtils.FORMAT_SHOW_DATE or android.text.format.DateUtils.FORMAT_SHOW_TIME)

@Composable
private fun DigestBody(vm: AppViewModel, x: Digest) = Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
    @Composable
    fun line(agent: String, title: String, text: String, onClick: (() -> Unit)? = null) = Row(
        Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier).heightIn(min = 48.dp).padding(vertical = 6.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        if (agent.isNotEmpty()) AgentLogo(agent, 20.dp) else Icon(painterResource(R.drawable.ic_sessions), null, Modifier.size(20.dp), MaterialTheme.colorScheme.onSurfaceVariant)
        Column(Modifier.weight(1f)) {
            Text(title, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
            if (text.isNotEmpty()) Text(text, maxLines = 3, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
    val tasks = { vm.tab = Tab.Tasks }
    if (x.waiting.isNotEmpty()) SheetLabel(stringResource(R.string.digest_waiting))
    for (w in x.waiting) line(w.agent, w.name, w.text) { if (w.kind == "versus") vm.openVersus(w.id) else if (w.kind == "delegate") tasks() else vm.openAlert("chat", w.slug, w.agent, w.branch) }
    if (x.failed.isNotEmpty()) SheetLabel(stringResource(R.string.digest_failed))
    for (f in x.failed) line(f.agent, f.name, f.text)
    if (x.quota.isNotEmpty()) SheetLabel(stringResource(R.string.usage))
    for (q in x.quota) line(q.agent, "${agentName(q.agent)} · ${q.used.toInt()} %", q.label) { vm.tab = Tab.Usage }
    if (x.done.isNotEmpty()) SheetLabel(stringResource(R.string.digest_done))
    for (p in x.done) {
        Text(p.name + if (p.commits > 0) " · " + pluralStringResource(R.plurals.commits, p.commits, p.commits) else "", Modifier.padding(top = 4.dp), style = MaterialTheme.typography.titleSmall)
        for (c in p.conversations) line(c.agent, c.title, c.last) { vm.openPast(Conversation(c.id, c.title, x.to, c.agent, p.slug, p.name)) }
        for (t in p.tasks) line(t.agent, t.title, t.last, tasks)
    }
    if (x.waiting.isEmpty() && x.failed.isEmpty() && x.done.isEmpty() && x.quota.isEmpty()) Text(stringResource(R.string.digest_empty), color = MaterialTheme.colorScheme.onSurfaceVariant)
}
