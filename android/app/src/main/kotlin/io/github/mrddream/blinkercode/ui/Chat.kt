package io.github.mrddream.blinkercode.ui

import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.key
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.material.icons.filled.Add
import androidx.compose.foundation.border
import androidx.compose.ui.unit.Density
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.ChatRow
import io.github.mrddream.blinkercode.Place
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.Message
import io.github.mrddream.blinkercode.data.FREE
import io.github.mrddream.blinkercode.Stage
import io.github.mrddream.blinkercode.chatRows
import io.github.mrddream.blinkercode.data.ChatFile
import io.github.mrddream.blinkercode.data.ChatState
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Conversation
import io.github.mrddream.blinkercode.endsTurn
import io.github.mrddream.blinkercode.isRefusal
import io.github.mrddream.blinkercode.of
import kotlinx.coroutines.launch

@Composable
fun Offline(on: Boolean) = AnimatedVisibility(on) {
    if (LocalBlocked.current) {
        val context = LocalContext.current
        TextButton({ context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null))) }, Modifier.fillMaxWidth()) {
            Text(stringResource(R.string.error_local), textAlign = TextAlign.Center)
        }
    } else Text(stringResource(R.string.offline), Modifier.fillMaxWidth().padding(4.dp).semantics { liveRegion = LiveRegionMode.Polite },
        style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center)
}

// --- Nouvelle conversation

@Composable
fun NewScreen(vm: AppViewModel, place: Place.New, onMenu: (() -> Unit)?, onSearch: () -> Unit) {
    var sheet by rememberSaveable { mutableStateOf("") }
    val agent = vm.currentAgent
    val open = vm.sessions.any { it.alive && it.slug == (vm.project?.slug ?: FREE) && it.agent == agent?.id && it.branch == null }
    val mode = if (!open || vm.restart) agent?.modes?.firstOrNull { it.id == vm.mode } else null
    Screen(vm, "", onMenu, actions = { Round(rememberVectorPainter(Icons.Default.Search), stringResource(R.string.search), onSearch) }, footer = {
        // Au-dessus de la saisie : le projet à gauche ; à droite l'agent et sa façon de travailler, en logos seulement
        Composer(vm, agent?.let { stringResource(R.string.message_to, agentName(it.id)) } ?: stringResource(R.string.message), agent != null, settings = buildList {
            if (vm.agents.size > 1 && vm.project != null) add(Setting(painterResource(R.drawable.ic_swap), R.string.compare, "") { sheet = "compare" })
            if (agent == null || open && !vm.restart) return@buildList
            if (mode != null) add(Setting(modeIcon(mode.id), R.string.mode, mode.label) { sheet = "mode" })
            if (agent.models.isNotEmpty()) add(Setting(painterResource(R.drawable.ic_model), R.string.model_effort, modelText(agent, vm.model), vm.model) { sheet = "model" })
        }, above = {
            Row(horizontalArrangement = Arrangement.spacedBy(2.dp), verticalAlignment = Alignment.CenterVertically) {
                val p = vm.project
                Box(Modifier.weight(1f)) {
                    Pill(p?.name ?: stringResource(R.string.no_project_choice), { sheet = "project" }, arrow = true, icon = if (p == null) painterResource(R.drawable.ic_chats) else null,
                        lead = p?.let { { ProjectLogo(vm, it.slug, 22.dp) } })
                }
                if (agent != null) {
                    LogoButton(stringResource(R.string.agent) + " : " + agentName(agent.id), { sheet = "agent" }, if (mode != null) PairStart else CircleShape) { AgentLogo(agent.id, 22.dp) }
                    if (mode != null) LogoButton(stringResource(R.string.permissions) + " : " + mode.label, { sheet = "mode" }, PairEnd) { Icon(modeIcon(mode.id), null, Modifier.size(22.dp)) }
                }
            }
        })
    }) {
        Offline(vm.offline)
        Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(32.dp), Arrangement.spacedBy(14.dp, Alignment.CenterVertically), Alignment.CenterHorizontally) {
            if (agent != null) AgentLogo(agent.id, 40.dp)
            Text(stringResource(R.string.hello), Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineMedium, fontFamily = FontFamily.Serif, textAlign = TextAlign.Center)
            val note = when {
                vm.projects != null && vm.agents.isEmpty() -> stringResource(R.string.no_agent)
                open && agent != null -> stringResource(if (vm.restart) R.string.restart_help else R.string.already_open, agentName(agent.id))
                else -> null
            }
            if (note != null) Text(note, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center)
            if (open) FilterChip(vm.restart, { vm.restart = !vm.restart }, { Text(stringResource(R.string.restart)) }, shape = CircleShape)
        }
    }
    when (sheet) {
        "compare" -> vm.project?.let { CompareSheet(vm, it.slug) { sheet = "" } }
        "project" -> ProjectSheet(vm, vm.project?.slug ?: FREE, { sheet = "" }, true, onPick = vm::chooseProject)
        "model" -> ModelSheet(agent, vm.model, { sheet = "" }, vm::chooseModel)
        "agent" -> Sheet(stringResource(R.string.agent), { sheet = "" }) {
            Column { for (a in vm.agents) Choice(agentName(a.id), a.id == agent?.id, icon = { AgentLogo(a.id, 22.dp) }) { vm.chooseAgent(a.id); sheet = "" } }
        }
        "mode" -> Sheet(stringResource(R.string.permissions), { sheet = "" }) {
            Column { for (m in agent?.modes.orEmpty()) Choice(m.label, m.id == vm.mode, m.hint, { Icon(modeIcon(m.id), null, Modifier.size(22.dp)) }) { vm.chooseMode(m.id); sheet = "" } }
        }
    }
}

@Composable
fun ProjectSheet(vm: AppViewModel, selected: String?, onClose: () -> Unit, canCreate: Boolean = false, free: Boolean = true, onPick: (String) -> Unit) = Sheet(stringResource(R.string.choose_project), onClose) {
    var query by remember { mutableStateOf("") }
    var create by rememberSaveable { mutableStateOf(false) }
    if (create) NewProjectSheet(vm) { create = false; onClose() }
    val all = vm.projects.orEmpty()
    if (all.size > 8) SearchField(query, { query = it }, stringResource(R.string.search_project), Modifier.fillMaxWidth())
    val list = all.filter { it.name.contains(query.trim(), true) || it.slug.contains(query.trim(), true) }
    if (free && query.isBlank()) Choice(stringResource(R.string.no_project_choice), selected == FREE, stringResource(R.string.no_project_help), { ProjectLogo(vm, FREE, 36.dp) }) { onPick(FREE); onClose() }
    if (canCreate && query.isBlank()) Choice(stringResource(R.string.new_project), false, "", { Box(Modifier.size(36.dp), Alignment.Center) { Icon(Icons.Default.Add, null, Modifier.size(22.dp)) } }) { create = true }
    if (list.isEmpty()) Text(stringResource(if (all.isEmpty()) R.string.no_project else R.string.no_result))
    Column { for (p in list) Choice(p.name, p.slug == selected, "", { ProjectLogo(vm, p.slug, 36.dp) }) { onPick(p.slug); onClose() } }
}

// --- Conversation

@Composable
fun ChatScreen(vm: AppViewModel, target: ChatTarget, onMenu: (() -> Unit)?) {
    val ui = vm.chat?.takeIf { it.target == target } ?: return
    val st = ui.state
    var menu by remember { mutableStateOf(false) }
    var confirm by remember { mutableStateOf(false) }
    var naming by rememberSaveable { mutableStateOf(false) }
    var sheet by rememberSaveable(target.key) { mutableStateOf("") }
    var delegate by rememberSaveable(target.key) { mutableStateOf<String?>(null) }
    val context = LocalContext.current
    val agent = vm.agentOf(target.agent)
    val haptic = LocalHapticFeedback.current
    LaunchedEffect(st?.status == "waiting") { if (st?.status == "waiting") haptic.performHapticFeedback(HapticFeedbackType.LongPress) }
    Screen(
        vm, (st?.own_title?.ifEmpty { null } ?: st?.name?.ifEmpty { null } ?: target.slug) + target.branch?.let { " · $it" }.orEmpty(), onMenu, {
            if (st != null) Row(Modifier.semantics(true) { liveRegion = LiveRegionMode.Polite }, verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.semantics { contentDescription = agentName(target.agent) }) { AgentLogo(target.agent, 15.dp) }
                StatusDot(st.alive, st.status, Modifier.padding(start = 8.dp, end = 6.dp).size(8.dp))
                Text(statusText(st.alive, st.status) + st.context?.let { " · " + stringResource(R.string.context_used, it.used.toInt()) }.orEmpty(),
                    maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        },
        actions = {
            QuotaRing(vm, target.agent) { sheet = "quota" }
            Round(painterResource(R.drawable.ic_file), stringResource(R.string.files), { sheet = "files" }, shape = PairMiddle)
            Box {
                Round(rememberVectorPainter(Icons.Default.MoreVert), stringResource(R.string.more), { menu = true }, shape = PairEnd)
                DropdownMenu(menu, { menu = false }, shape = MaterialTheme.shapes.large) {
                    @Composable
                    fun entry(icon: Int, label: Int, color: Color = MaterialTheme.colorScheme.onSurface, run: () -> Unit) = DropdownMenuItem({ Text(stringResource(label)) }, { menu = false; run() },
                        leadingIcon = { Icon(painterResource(icon), null, Modifier.size(20.dp)) }, colors = MenuDefaults.itemColors(textColor = color, leadingIconColor = color))
                    if (st?.exists == true) entry(R.drawable.ic_edit, R.string.rename) { naming = true }
                    entry(R.drawable.ic_new_chat, R.string.new_chat) { vm.newChat(target.slug) }
                    if (vm.otherAgents(target).isNotEmpty()) entry(R.drawable.ic_swap, R.string.change_ai) { sheet = "agent" }
                    if (target.slug != FREE && ui.messages.isNotEmpty() && vm.otherAgents(target).isNotEmpty()) entry(R.drawable.ic_send, R.string.relay) { sheet = "relay" }
                    if (target.slug != FREE && target.branch == null) entry(R.drawable.ic_globe, R.string.site) { vm.openSite(target.slug) }
                    if (target.slug != FREE && target.branch == null) entry(R.drawable.ic_git, R.string.changes) { vm.openGit(target.slug) }
                    if (ui.messages.isNotEmpty()) entry(R.drawable.ic_share, R.string.share_chat) { context.shareText(ui.messages.asText()) }
                    if (st?.exists == true) {
                        HorizontalDivider(Modifier.padding(vertical = 4.dp), color = MaterialTheme.colorScheme.outlineVariant)
                        entry(R.drawable.ic_stop, R.string.close_session, MaterialTheme.colorScheme.error) { confirm = true }
                    }
                }
            }
        },
        footer = {
            when {
                st == null -> Unit
                !st.alive -> Closed(vm, target)
                st.form != null && st.form.id != vm.closedForm -> FormCard(vm, target, st.form)
                st.status == "waiting" -> if (st.form == null) { if (st.menu?.plan != null) PlanCard(vm, target, st, st.menu, st.menu.plan) else Question(vm, target, st) }
                else -> Composer(vm, stringResource(R.string.message_to, agentName(target.agent)), true,
                    if (st.status == "busy") { { vm.key(target, "Escape") } } else null, { delegate = "" }, settings = buildList {
                        if (target.slug != FREE && vm.agents.size > 1) add(Setting(painterResource(R.drawable.ic_swap), R.string.compare, "") { sheet = "compare" })
                        // Mode inconnu d'ici (réglé au terminal) : on peut quand même en choisir un autre
                        if (agent?.modes?.isNotEmpty() == true) add(Setting(modeIcon(st.mode), R.string.mode, modeLabel(agent, st.mode)) { sheet = "mode" })
                        if (agent?.models?.isNotEmpty() == true) add(Setting(painterResource(R.drawable.ic_model), R.string.model_effort,
                            modelText(agent, st.model, st.model_name.ifEmpty { stringResource(R.string.model_default) }, st.effort), st.model) { sheet = "model" })
                    }, onBack = if (target.slug != FREE) ({ sheet = "points" }) else null, above = { RelayOffer(vm, target) { sheet = "relay" } })
            }
        },
    ) {
        Offline(ui.offline)
        if (st == null) Skeleton(6, Modifier.padding(20.dp)) else {
            val tasks = remember(vm.delegations, vm.hidden) { vm.delegations.of(target, vm.hidden, System.currentTimeMillis() / 1000.0) }
            val rows = remember(ui.messages, ui.pending, tasks, st.status == "busy") { chatRows(ui.messages, ui.pending, tasks, st.status == "busy") }
            ChatText(vm) { Thread(vm, target, rows, stringResource(R.string.empty_chat), st.status == "busy", st, ui.offline) { delegate = it } }
        }
    }
    if (naming) RenameDialog(st?.own_title?.ifEmpty { null } ?: st?.name.orEmpty(), { naming = false }) { vm.rename(target, it) }
    delegate?.let { DelegateSheet(vm, target, it) { delegate = null } }
    when (sheet) {
        "quota" -> QuotaSheet(vm, target, st) { sheet = "" }
        "files" -> FilesSheet(vm, target, "") { sheet = "" }
        "points" -> PointsSheet(vm, target) { sheet = "" }
        "compare" -> CompareSheet(vm, target.slug) { sheet = "" }
        "relay" -> RelaySheet(vm, target) { sheet = "" }
        "mode" -> Sheet(stringResource(R.string.mode), { sheet = "" }) {
            Column { for (m in agent?.modes.orEmpty()) Choice(m.label, m.id == st?.mode, m.hint, { Icon(modeIcon(m.id), null, Modifier.size(22.dp)) }) { sheet = ""; if (m.id != st?.mode) vm.switchMode(target, m.id) } }
        }
        // Une conversation appartient à son IA : en choisir une autre mène à la sienne dans ce projet, celle-ci reste ouverte
        "agent" -> Sheet(stringResource(R.string.change_ai), { sheet = "" }) {
            Column {
                Choice(agentName(target.agent), true, stringResource(R.string.ai_here), { AgentLogo(target.agent, 22.dp) }) { sheet = "" }
                for ((id, live) in vm.otherAgents(target)) Choice(agentName(id), false, stringResource(if (live) R.string.ai_open else R.string.ai_new), { AgentLogo(id, 22.dp) }) { sheet = ""; vm.switchAgent(target, id) }
            }
        }
        "model" -> ModelSheet(agent, st?.model.orEmpty(), { sheet = "" }) { if (it != st?.model) vm.switchModel(target, it) }
    }
    if (confirm) Confirm(stringResource(R.string.close_title), stringResource(R.string.close_text), stringResource(R.string.close_session), { confirm = false }) { vm.close(target) }
}

/** Conversation passée, en lecture ; « Reprendre » la rouvre dans une session. */
@Composable
fun PastScreen(vm: AppViewModel, c: Conversation, onMenu: (() -> Unit)?) {
  var files by rememberSaveable(c.id) { mutableStateOf(false) }
  if (files) FilesSheet(vm, ChatTarget(c.slug, c.agent), c.id) { files = false }
  Screen(
    vm, c.title, onMenu, { Text("${c.project} · ${agentName(c.agent)}", maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) },
    actions = {
        val kept = c.key in vm.archived
        Round(painterResource(R.drawable.ic_file), stringResource(R.string.files), { files = true }, shape = PairStart)
        Round(painterResource(if (kept) R.drawable.ic_restore else R.drawable.ic_archive), stringResource(if (kept) R.string.unarchive else R.string.archive), { vm.archive(c, !kept) }, shape = PairMiddle)
        Round(painterResource(R.drawable.ic_new_chat), stringResource(R.string.new_chat), { vm.newChat(c.slug) }, shape = PairEnd)
    },
    footer = { Button({ vm.resume(c) }, Modifier.fillMaxWidth().padding(16.dp, 8.dp).height(52.dp), enabled = !vm.busy) { Text(stringResource(R.string.resume)) } },
) {
    val t = vm.past
    if (t == null) { if (vm.busy) Skeleton(6, Modifier.padding(20.dp)) } else
        ChatText(vm) { Thread(vm, null, remember(t) { chatRows(t.messages) }, stringResource(R.string.no_message), false) {} }
  }
}

/** Conversation en texte, pour la partager. */
private fun List<Message>.asText() = filter { it.role != "tool" && it.text.isNotBlank() }.joinToString("\n\n") { (if (it.role == "user") "> " else "") + it.text.trim() }.takeLast(100_000)

// --- Fil

/** Texte à la taille choisie dans les réglages, en plus de celle du téléphone. */
@Composable
fun ChatText(vm: AppViewModel, content: @Composable () -> Unit) {
    val d = LocalDensity.current
    CompositionLocalProvider(LocalDensity provides Density(d.density, d.fontScale * vm.textSize), content = content)
}

@Composable
private fun Thread(vm: AppViewModel, target: ChatTarget?, rows: List<ChatRow>, empty: String, busy: Boolean, st: ChatState? = null, offline: Boolean = false, onDelegate: (String) -> Unit) {
    if (rows.isEmpty() && !busy) {
        Box(Modifier.fillMaxSize().padding(32.dp), Alignment.Center) { Text(empty, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        return
    }
    var picked by remember { mutableStateOf<String?>(null) }
    val haptic = LocalHapticFeedback.current
    val pick = { s: String -> haptic.performHapticFeedback(HapticFeedbackType.LongPress); picked = s }
    // Liste inversée : elle reste calée sur le dernier message, clavier ouvert compris
    val list = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val mine = rows.count { it is ChatRow.User || it is ChatRow.Local }
    LaunchedEffect(mine) { list.scrollToItem(0) }
    val away by remember { derivedStateOf { list.firstVisibleItemIndex > 0 || list.firstVisibleItemScrollOffset > 400 } }
    // En bas, la conversation suit les nouveautés, même quand la carte d'un plan ou d'une question vient de se refermer ;
    // remontée au doigt, elle ne bouge plus
    var follow by remember { mutableStateOf(true) }
    LaunchedEffect(list) { snapshotFlow { list.isScrollInProgress }.collect { if (!it) follow = !away } }
    LaunchedEffect(rows, busy) { if (follow) list.scrollToItem(0) }
    val pictures = remember(rows) { rows.flatMap { it.pictures() } }
    CompositionLocalProvider(LocalPictures provides pictures) { Box(Modifier.fillMaxSize(), Alignment.TopCenter) {
        LazyColumn(Modifier.fillMaxSize(), list, PaddingValues(20.dp, 20.dp), reverseLayout = true,
            verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.Bottom), horizontalAlignment = Alignment.CenterHorizontally) {
            if (busy) item("busy") { Box(Modifier.widthIn(max = 760.dp).fillMaxWidth()) {
                val turn = st?.doing?.turn ?: 0.0
                LiveLine(st?.doing, if (turn > 0 && st != null && st.now > 0) (st.now - turn).toLong() else null)
            } }
            itemsIndexed(rows.asReversed(), { i, r -> if (r is ChatRow.Delegated) r.delegation.id else rows.size - i }) { i, r ->
                Box(Modifier.widthIn(max = 760.dp).fillMaxWidth()) {
                    when (r) {
                        is ChatRow.User -> Bubble(r.message.text, { pick(r.message.text) }) { for (f in r.message.files) Remote(vm, f) }
                        is ChatRow.Local -> {
                            val p = r.pending
                            Bubble(p.text, { pick(p.text) }, when (p.stage) { Stage.Queued -> stringResource(if (offline) R.string.queued_offline else R.string.queued); Stage.Sending -> stringResource(R.string.sending); else -> null }, p.progress.takeIf { p.stage == Stage.Sending && p.files.isNotEmpty() }) {
                                for (f in p.files) if (f.isImage) Thumb(f, Modifier.size(120.dp)) else FileChip(f.name)
                            }
                        }
                        is ChatRow.Reply -> Column {
                            MarkdownText(r.text, Modifier.fillMaxWidth().combinedClickable(null, null, onLongClickLabel = stringResource(R.string.more), onLongClick = { pick(r.text) }) {})
                            if (rows.endsTurn(rows.lastIndex - i, busy)) Actions(r.text, if (target == null) null else onDelegate)
                        }
                        ChatRow.Interrupted -> Text(stringResource(R.string.interrupted), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        is ChatRow.Tools -> Tools(vm, r.calls)
                        is ChatRow.Given -> GivenFiles(vm, r.message)
                        is ChatRow.Delegated -> if (target != null) DelegationCard(vm, target, r.delegation)
                    }
                }
            }
        }
        androidx.compose.animation.AnimatedVisibility(away, Modifier.align(Alignment.BottomCenter).padding(12.dp), fadeIn(), fadeOut()) {
            SmallFloatingActionButton({ scope.launch { list.animateScrollToItem(0) } }, shape = CircleShape, containerColor = MaterialTheme.colorScheme.surfaceContainerLow, contentColor = MaterialTheme.colorScheme.onSurface) {
                Icon(painterResource(R.drawable.ic_down), stringResource(R.string.to_bottom))
            }
        }
    } }
    picked?.let { text -> MessageSheet(text, if (target == null) null else onDelegate) { picked = null } }
}

/** Sous la dernière réponse de l'agent : les actions courantes, à portée de pouce. */
@Composable
private fun Actions(text: String, onDelegate: ((String) -> Unit)?) = Row(Modifier.offset(x = (-14).dp)) {
    val context = LocalContext.current
    @Composable
    fun action(icon: Painter, label: Int, run: () -> Unit) =
        IconButton(run, Modifier.size(44.dp)) { Icon(icon, stringResource(label), Modifier.size(18.dp), MaterialTheme.colorScheme.onSurfaceVariant) }
    action(painterResource(R.drawable.ic_copy), R.string.copy) { context.copy(text) }
    action(rememberVectorPainter(Icons.Default.Share), R.string.share) { context.shareText(text) }
    if (onDelegate != null) action(painterResource(R.drawable.ic_delegate), R.string.delegate) { onDelegate(text) }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Bubble(text: String, onLong: () -> Unit, note: String? = null, progress: Float? = null, files: @Composable () -> Unit) =
    Column(Modifier.fillMaxWidth().alpha(if (note != null) .7f else 1f), Arrangement.spacedBy(6.dp), Alignment.End) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.End), verticalArrangement = Arrangement.spacedBy(6.dp)) { files() }
        if (text.isNotBlank()) Surface(Modifier.padding(start = 48.dp).widthIn(max = 560.dp), RoundedCornerShape(24.dp), MaterialTheme.colorScheme.secondaryContainer) {
            Text(text, Modifier.combinedClickable(onLongClickLabel = stringResource(R.string.more), onLongClick = onLong) {}.padding(16.dp, 10.dp), style = MaterialTheme.typography.bodyLarge)
        }
        if (progress != null) LinearProgressIndicator({ progress }, Modifier.width(120.dp))
        if (note != null) Text(note, style = MaterialTheme.typography.labelSmall)
    }

/** Fichier du fil : vignette pour une image (touchée, elle s'ouvre en grand), nom pour le reste. */
@Composable
fun Remote(vm: AppViewModel, f: ChatFile, size: Dp = 180.dp) {
    if (!f.isImage) return FileChip(f.name)
    val bmp by produceState(vm.thumb(f.id), f.id) { value = vm.image(f.id) }
    var big by rememberSaveable(f.id) { mutableStateOf(false) }
    val b = bmp
    if (b == null) return FileChip(f.name)
    Image(b.asImageBitmap(), stringResource(R.string.image, f.name), Modifier.size(size).clip(MaterialTheme.shapes.large).border(1.dp, MaterialTheme.colorScheme.outlineVariant, MaterialTheme.shapes.large)
        .clickable(role = androidx.compose.ui.semantics.Role.Button) { big = true }, contentScale = ContentScale.Crop, alignment = Alignment.TopCenter)
    if (big) ImageViewer(vm, f) { big = false }
}

@Composable
private fun MessageSheet(text: String, onDelegate: ((String) -> Unit)?, onClose: () -> Unit) = Sheet(stringResource(R.string.message), onClose) {
    val context = LocalContext.current
    var select by remember { mutableStateOf(false) }
    if (select) { SelectionContainer { Text(text) }; return@Sheet }
    @Composable
    fun entry(label: Int, run: () -> Unit) =
        Text(stringResource(label), Modifier.fillMaxWidth().clickable(onClick = run).heightIn(min = 48.dp).padding(vertical = 12.dp), style = MaterialTheme.typography.bodyLarge)
    Column {
        entry(R.string.copy) { context.copy(text); onClose() }
        entry(R.string.select_text) { select = true }
        entry(R.string.share) { context.shareText(text); onClose() }
        if (onDelegate != null) entry(R.string.delegate) { onClose(); onDelegate(text) }
    }
}

// --- Questions de l'agent

/** L'agent attend une réponse : la question et ses choix, sinon l'écran du terminal et quelques touches. */
@Composable
private fun Question(vm: AppViewModel, target: ChatTarget, st: ChatState) = Surface(
    Modifier.fillMaxWidth().padding(12.dp, 4.dp, 12.dp, 8.dp), RoundedCornerShape(28.dp), MaterialTheme.colorScheme.surfaceContainerLow,
    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant), shadowElevation = 6.dp,
) {
    val menu = st.menu
    Column(Modifier.padding(16.dp), Arrangement.spacedBy(10.dp)) {
        Text(stringResource(R.string.needs_answer, agentName(target.agent)), Modifier.padding(horizontal = 4.dp).semantics { heading(); liveRegion = LiveRegionMode.Assertive }, style = MaterialTheme.typography.titleMedium)
        // À la ligne : une commande à approuver doit se lire en entier
        val read = rememberScrollState()
        Column(Modifier.heightIn(max = 240.dp).verticalScroll(read)) { CodeBlock(menu?.question?.ifEmpty { null } ?: st.screen, wrap = true) }
        // Une fin cachée peut être la partie dangereuse : le dire tant qu'elle n'est pas à l'écran
        if (read.canScrollForward) Row(Modifier.padding(horizontal = 4.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically) {
            Icon(painterResource(R.drawable.ic_down), null, Modifier.size(18.dp))
            Text(stringResource(R.string.more_below), style = MaterialTheme.typography.labelLarge)
        }
        if (menu != null) Column(Modifier.heightIn(max = 300.dp).verticalScroll(rememberScrollState()), Arrangement.spacedBy(6.dp)) {
            val main = menu.options.indexOfFirst { !isRefusal(it) }
            menu.options.forEachIndexed { i, o ->
                val wide = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                val go = { vm.answer(target, menu.id, i) }
                when {
                    i == main -> Button(go, wide, !vm.busy) { Text(o) }
                    isRefusal(o) -> OutlinedButton(go, wide, !vm.busy, colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error)) { Text(o) }
                    else -> FilledTonalButton(go, wide, !vm.busy) { Text(o) }
                }
            }
        }
        Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp)) {
            if (menu == null) for ((k, l) in listOf("Up" to "↑", "Down" to "↓", "Enter" to stringResource(R.string.enter))) FilledTonalButton({ vm.key(target, k) }, enabled = !vm.busy) { Text(l) }
            TextButton({ vm.key(target, "Escape") }, enabled = !vm.busy) { Text(stringResource(R.string.cancel_question)) }
        }
    }
}

@Composable
private fun Closed(vm: AppViewModel, target: ChatTarget) = Column(Modifier.padding(16.dp, 8.dp), Arrangement.spacedBy(8.dp)) {
    Text(stringResource(R.string.closed_text, agentName(target.agent)))
    Button({ vm.reopen(target) }, Modifier.fillMaxWidth(), enabled = !vm.busy) { Text(stringResource(R.string.reopen)) }
}
