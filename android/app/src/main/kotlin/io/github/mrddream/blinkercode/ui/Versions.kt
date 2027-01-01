package io.github.mrddream.blinkercode.ui

import android.content.ActivityNotFoundException
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*
import kotlinx.coroutines.delay

// Revenir en arrière dans les fichiers, et comparer les versions de plusieurs IA.

@Composable
private fun Muted(text: String, modifier: Modifier = Modifier) = Text(text, modifier, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)

@Composable
private fun Changes(files: List<Change>, limit: Int = 60) = Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
    for (f in files.take(limit)) Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
        Text(f.path, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.MiddleEllipsis, style = MaterialTheme.typography.bodyMedium)
        when (f.status) {
            "A" -> Muted(stringResource(R.string.git_new))
            "D" -> Text(stringResource(R.string.git_deleted), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
        }
        PlusMinus(f.added, f.deleted)
    }
    if (files.size > limit) Muted(stringResource(R.string.and_more, files.size - limit))
}

/** Points gardés avant chaque message : en choisir un, voir ce qui changerait, puis confirmer. Le retour s'annule. */
@Composable
fun PointsSheet(vm: AppViewModel, target: ChatTarget, onClose: () -> Unit) {
    var picked by remember { mutableStateOf<Point?>(null) }
    var undo by remember { mutableStateOf<String?>(null) }
    var done by remember { mutableStateOf(false) }
    val p = picked
    Sheet(stringResource(R.string.go_back), onClose, if (p != null && !done) ({ picked = null }) else null) {
        if (done) {
            val undone = stringResource(R.string.back_undone)
            Text(stringResource(R.string.back_done))
            undo?.let { id -> OutlinedButton({ vm.restorePoint(target.slug, id) { onClose(); vm.message = undone } }, Modifier.fillMaxWidth().heightIn(min = 48.dp), !vm.busy) { Text(stringResource(R.string.back_undo)) } }
            Button(onClose, Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text(stringResource(R.string.close)) }
            return@Sheet
        }
        if (p == null) {
            var ready by remember { mutableStateOf(false) }
            val all by produceState<Points?>(null) { value = vm.points(target); ready = true }
            val l = all
            when {
                !ready -> Skeleton(4)
                l == null -> Muted(stringResource(R.string.error_network))
                l.points.isEmpty() -> Muted(stringResource(if (l.git) R.string.no_point else R.string.no_git))
                else -> {
                    Muted(stringResource(R.string.go_back_help))
                    Column { for (x in l.points.take(40)) Entry(x.text.lineSequence().firstOrNull().orEmpty().ifEmpty { "…" }, ago(x.at), { picked = x }, lead = if (x.back || x.agent.isEmpty()) ({ Icon(painterResource(R.drawable.ic_restore), null, Modifier.size(22.dp)) }) else ({ AgentLogo(x.agent, 22.dp) })) }
                }
            }
            return@Sheet
        }
        var ready by remember(p.id) { mutableStateOf(false) }
        val diff by produceState<PointDiff?>(null, p.id) { value = vm.point(target.slug, p.id); ready = true }
        Text(p.text, maxLines = 4, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
        val d = diff
        if (d == null) { if (ready) Muted(stringResource(R.string.error_network)) else Skeleton(4); return@Sheet }
        if (d.files.isEmpty()) { Muted(stringResource(R.string.back_same)); return@Sheet }
        SheetLabel(pluralStringResource(R.plurals.back_files, d.files.size, d.files.size))
        Changes(d.files)
        if (d.commits) Muted(stringResource(R.string.back_commits))
        Button({ vm.restorePoint(target.slug, p.id) { undo = it.ifEmpty { null }; done = true } }, Modifier.fillMaxWidth().heightIn(min = 48.dp), !vm.busy) { Text(stringResource(R.string.back_do)) }
    }
}

/** La même demande à plusieurs IA, chacune dans sa copie du projet. */
@Composable
fun CompareSheet(vm: AppViewModel, slug: String, onClose: () -> Unit) = Sheet(stringResource(R.string.compare), onClose) {
    var prompt by rememberSaveable { mutableStateOf(vm.draft) }
    var chosen by rememberSaveable { mutableStateOf(vm.agents.map { it.id }) }
    val models = remember { mutableStateMapOf<String, String>().apply { for (a in vm.agents) put(a.id, vm.prefs.model(a.id).takeIf(a::offers).orEmpty()) } }
    val modes = remember { mutableStateMapOf<String, String>().apply { for (a in vm.agents) put(a.id, a.default_mode) } }
    var pick by remember { mutableStateOf<Agent?>(null) }
    var allow by remember { mutableStateOf<Agent?>(null) }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(MAX_FILES)) { vm.attach(it) }
    val documents = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { vm.attach(it) }
    Muted(stringResource(R.string.compare_help))
    Field(prompt, { prompt = it.take(AppViewModel.MAX_MESSAGE) }, Modifier.fillMaxWidth(), label = stringResource(R.string.delegate_prompt), minLines = 3, maxLines = 10)
    if (vm.files.isNotEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) { for (f in vm.files) Attachment(f) { vm.detach(f) } }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Pill(stringResource(R.string.gallery), { gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }, icon = painterResource(R.drawable.ic_image))
        Pill(stringResource(R.string.file), { try { documents.launch(arrayOf("*/*")) } catch (_: ActivityNotFoundException) {} }, icon = painterResource(R.drawable.ic_file))
    }
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        for (a in vm.agents) {
            val on = a.id in chosen
            Column {
                Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).toggleable(on, role = Role.Checkbox) { chosen = if (it) chosen + a.id else chosen - a.id }.heightIn(min = 48.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
                    Checkbox(on, null)
                    AgentLogo(a.id, 22.dp)
                    Text(agentName(a.id), style = MaterialTheme.typography.bodyLarge)
                }
                if (on) FlowRow(Modifier.padding(start = 46.dp, bottom = 6.dp), Arrangement.spacedBy(8.dp), Arrangement.spacedBy(8.dp)) {
                    if (a.models.isNotEmpty()) Pill(modelText(a, models[a.id].orEmpty()), { pick = a }, arrow = true, lead = if (isLocal(models[a.id].orEmpty())) ({ ModelLogo(models[a.id].orEmpty(), 16.dp) }) else null)
                    a.modes.firstOrNull { it.id == modes[a.id] }?.let { m -> Pill(m.label, { allow = a }, arrow = true, icon = modeIcon(m.id)) }
                }
            }
        }
    }
    pick?.let { a -> ModelSheet(a, models[a.id].orEmpty(), { pick = null }) { models[a.id] = it } }
    allow?.let { a -> Sheet(agentName(a.id), { allow = null }) { Modes(a.modes, modes[a.id].orEmpty()) { modes[a.id] = it; allow = null } } }
    Button({ vm.compare(slug, prompt.trim(), vm.agents.filter { it.id in chosen }.map { VersusAsk(it.id, models[it.id].orEmpty(), modes[it.id].orEmpty()) }, onClose) },
        Modifier.fillMaxWidth().heightIn(min = 48.dp), prompt.isNotBlank() && chosen.size > 1 && !vm.busy) {
        val sent = vm.uploading
        Text(if (sent != null) stringResource(R.string.compare_sending, (sent * 100).toInt()) else stringResource(R.string.compare_start))
    }
}

@Composable
fun VersusScreen(vm: AppViewModel) {
    val id = vm.versusId
    if (id.isNotEmpty()) return VersusDetail(vm, id)
    // Le projet d'abord : chaque IA travaille dans une copie de ses fichiers
    var step by rememberSaveable { mutableStateOf("") }
    var slug by rememberSaveable { mutableStateOf("") }
    val can = vm.agents.size > 1
    when (step) {
        "project" -> ProjectSheet(vm, vm.project?.slug, { if (step == "project") step = "" }, free = false) { slug = it; step = "ask" }
        "ask" -> CompareSheet(vm, slug) { step = "" }
    }
    Screen(vm, stringResource(R.string.comparisons), null, lead = { BackButton(vm::back) }, actions = { if (can) AddButton(stringResource(R.string.compare)) { step = "project" } }) {
        var ready by remember { mutableStateOf(false) }
        var list by remember { mutableStateOf<List<Versus>?>(null) }
        WhileVisible("versus") { while (true) { vm.comparisons()?.let { list = it }; ready = true; delay(5_000) } }
        val l = list
        when {
            l == null -> if (ready) Muted(stringResource(R.string.error_network), Modifier.padding(28.dp)) else Skeleton(6, Modifier.padding(24.dp))
            l.isEmpty() && can -> EmptyAction(R.drawable.ic_swap, stringResource(R.string.no_comparison), stringResource(R.string.compare_help), stringResource(R.string.compare), { step = "project" })
            l.isEmpty() -> Muted(stringResource(R.string.compare_two), Modifier.padding(28.dp))
            else -> LazyColumn(contentPadding = PaddingValues(12.dp, 16.dp)) {
                items(l, { it.id }) { v -> Entry(v.prompt.lineSequence().first(), v.name + " · " + versusState(v), { vm.openVersus(v.id) }, end = ago(v.created)) { Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) { for (a in v.agents) AgentLogo(a, 18.dp) } } }
            }
        }
    }
}

@Composable
private fun versusState(v: Versus) = when {
    v.kept.isNotEmpty() -> if (v.kind == "fix") stringResource(R.string.fix_kept) else stringResource(R.string.compare_kept, agentName(v.kept))
    v.closed -> stringResource(R.string.compare_dropped)
    v.running > 0 || v.runs.any { it.status == "running" } -> stringResource(R.string.d_running)
    else -> stringResource(if (v.kind == "fix") R.string.fix_review else R.string.compare_choose)
}

@Composable
private fun VersusDetail(vm: AppViewModel, id: String) {
    var v by remember(id) { mutableStateOf<Versus?>(null) }
    var ready by remember(id) { mutableStateOf(false) }
    var turn by remember { mutableIntStateOf(0) }
    var keep by remember { mutableStateOf<VersusRun?>(null) }
    var drop by remember { mutableStateOf(false) }
    var diff by remember { mutableStateOf<VersusRun?>(null) }
    WhileVisible("$id$turn") {
        do { vm.comparison(id)?.let { v = it }; ready = true; delay(3_000) } while (v?.runs.isNullOrEmpty() || v?.runs?.any { it.status == "running" } == true)
    }
    val c = v
    Screen(vm, c?.name ?: stringResource(R.string.comparisons), null, { if (c != null) Muted(versusState(c)) }, lead = { BackButton(vm::back) },
        actions = { if (c != null && !c.closed) Round(painterResource(R.drawable.ic_trash), stringResource(R.string.compare_drop), { drop = true }) }) {
        if (c == null) { if (ready) Muted(stringResource(R.string.error_network), Modifier.padding(28.dp)) else Skeleton(6, Modifier.padding(24.dp)); return@Screen }
        LazyColumn(contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item {
                var whole by rememberSaveable { mutableStateOf(false) }
                Text(c.prompt, Modifier.clip(MaterialTheme.shapes.small).clickable { whole = !whole }.padding(horizontal = 6.dp), maxLines = if (whole) Int.MAX_VALUE else 4, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
            }
            items(c.runs, { it.branch.ifEmpty { it.agent } }) { r ->
                val running = r.status == "running"
                var open by rememberSaveable(r.branch) { mutableStateOf(false) }
                Panel {
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        AgentLogo(r.agent, 24.dp)
                        Column(Modifier.weight(1f)) {
                            Text(agentName(r.agent), style = MaterialTheme.typography.titleMedium)
                            Muted(listOfNotNull(if (r.model.isEmpty()) null else modelText(vm.agentOf(r.agent), r.model), when {
                                running -> stringResource(R.string.d_running)
                                r.status == "ok" -> if (r.started > 0 && r.finished > 0) clock((r.finished - r.started).toLong()) else stringResource(R.string.d_done)
                                r.status == "gone" -> stringResource(R.string.compare_dropped)
                                else -> stringResource(R.string.d_error)
                            }).joinToString(" · "))
                        }
                        if (running) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
                    }
                    if (running && r.last.isNotEmpty()) Text(r.last, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
                    if (r.text.isNotEmpty()) {
                        val long = r.text.length > 400 || r.text.count { it == '\n' } > 8
                        MarkdownText(if (long && !open) r.text.lines().take(8).joinToString("\n").take(400) + "…" else r.text)
                        if (long && !open) TextButton({ open = true }) { Text(stringResource(R.string.see_all)) }
                    }
                    if (!running && r.copy) {
                        if (r.files.isEmpty()) Muted(stringResource(R.string.no_change)) else {
                            Changes(r.files, 12)
                            OutlinedButton({ diff = r }, Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text(stringResource(R.string.see_changes)) }
                        }
                    }
                    if (!c.closed && r.copy && c.runs.none { it.status == "running" } && r.files.isNotEmpty()) Button({ keep = r }, Modifier.fillMaxWidth().heightIn(min = 48.dp), !vm.busy) { Text(stringResource(R.string.keep_version)) }
                }
            }
        }
    }
    keep?.let { r ->
        if ((c?.dirty ?: 0) == 0) Confirm(stringResource(R.string.keep_title, agentName(r.agent)), stringResource(R.string.keep_text), stringResource(R.string.keep_version), { keep = null }) { vm.keepVersion(id, r.branch, "") { turn++ } }
        else Sheet(stringResource(R.string.keep_title, agentName(r.agent)), { keep = null }) {
            var mine by remember { mutableStateOf("aside") }
            Muted(stringResource(R.string.keep_text))
            SheetLabel(pluralStringResource(R.plurals.keep_dirty, c!!.dirty, c.dirty))
            Column {
                Choice(stringResource(R.string.keep_put_aside), mine == "aside", stringResource(R.string.keep_put_aside_help)) { mine = "aside" }
                Choice(stringResource(R.string.keep_commit), mine == "commit", stringResource(R.string.keep_commit_help)) { mine = "commit" }
            }
            Button({ keep = null; vm.keepVersion(id, r.branch, mine) { turn++ } }, Modifier.fillMaxWidth().heightIn(min = 48.dp), !vm.busy) { Text(stringResource(R.string.keep_version)) }
        }
    }
    if (drop) Confirm(stringResource(R.string.compare_drop), stringResource(R.string.drop_text), stringResource(R.string.compare_drop), { drop = false }) { vm.dropComparison(id) { turn++ } }
    diff?.let { r ->
        Sheet(agentName(r.agent), { diff = null }) {
            var done by remember { mutableStateOf(false) }
            val got by produceState<VersusDiff?>(null, r.branch) { value = vm.comparisonDiff(id, r.branch); done = true }
            val t = got?.diff
            if (t == null) { if (done) Muted(stringResource(R.string.error_network)) else Skeleton(6) } else {
                val lines = remember(t) { t.lines() }
                CodeBlock(lines.take(1500).joinToString("\n").take(100_000), lang = "diff", copy = true)
                if (lines.size > 1500) Muted(stringResource(R.string.diff_cut))
                got?.hidden?.takeIf { it.isNotEmpty() }?.let { Muted(stringResource(R.string.diff_hidden, it.joinToString(", "))) }
            }
        }
    }
}
