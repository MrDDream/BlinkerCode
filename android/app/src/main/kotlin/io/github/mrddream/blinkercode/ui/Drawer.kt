package io.github.mrddream.blinkercode.ui

import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.key
import io.github.mrddream.blinkercode.shelf
import io.github.mrddream.blinkercode.data.Session
import io.github.mrddream.blinkercode.data.FREE
import io.github.mrddream.blinkercode.data.Conversation
import io.github.mrddream.blinkercode.Shelf
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.background
import androidx.compose.foundation.Image
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import androidx.compose.ui.platform.LocalDensity
import io.github.mrddream.blinkercode.Age
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.Place
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.Tab
import io.github.mrddream.blinkercode.age
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.ordered
import java.time.LocalDate
import java.time.ZoneId

@Composable
fun Drawer(vm: AppViewModel, onSearch: () -> Unit, closed: Boolean = false, onDone: () -> Unit) {
    val list = rememberLazyListState()
    // Refermé, il revient en haut : il s'ouvre toujours sur les conversations les plus récentes
    LaunchedEffect(closed) { if (closed) list.requestScrollToItem(0) }
    // En haut, il y reste quand une ligne arrive au-dessus (sinon la liste suit l'ancienne première ligne)
    DisposableEffect(vm.sessions, vm.listed, vm.delegations, vm.archived, vm.pins, vm.update) {
        if (list.firstVisibleItemIndex == 0 && list.firstVisibleItemScrollOffset == 0) list.requestScrollToItem(0)
        onDispose { }
    }
    Column(Modifier.fillMaxHeight().padding(horizontal = 12.dp)) {
        // Le b du logo se lit comme une lettre : posé sur la même ligne que le nom, à la même hauteur
        Row(Modifier.padding(16.dp, 20.dp, 16.dp, 12.dp), Arrangement.spacedBy(10.dp)) {
            val h = with(LocalDensity.current) { 21.sp.toDp() }
            Box(Modifier.size(h * (80f / 72f), h).alignBy { it.measuredHeight }) {
                Icon(painterResource(R.drawable.logo_mark), null, Modifier.fillMaxSize())
                Image(painterResource(R.drawable.logo_dot), null, Modifier.fillMaxSize())
            }
            Text("BlinkerCode", Modifier.alignByBaseline(), style = MaterialTheme.typography.headlineSmall, fontFamily = Brand, fontWeight = FontWeight.Bold, letterSpacing = (-0.03).em)
        }
        Surface(onSearch, Modifier.fillMaxWidth().padding(bottom = 8.dp).height(48.dp), shape = FieldShape, color = MaterialTheme.colorScheme.surfaceContainerLow) {
            Row(Modifier.padding(horizontal = 16.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
                Icon(Icons.Default.Search, null, Modifier.size(20.dp))
                Text(stringResource(R.string.search), color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Entry(stringResource(R.string.new_chat), "", { vm.newChat(); onDone() }, vm.tab == Tab.Chat && vm.place is Place.New) { Icon(painterResource(R.drawable.ic_new_chat), null, Modifier.size(22.dp)) }
        LazyColumn(Modifier.weight(1f), list) { news(vm); subtasks(vm, onDone); pinned(vm, onDone); conversations(vm, "", onDone) }
        // En bas : le compte, et les réglages au bout, avec la même icône que sur le web
        val settings = { vm.tab = Tab.Settings; onDone() }
        Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
            val me = vm.me
            if (me == null) Spacer(Modifier.weight(1f)) else Box(Modifier.weight(1f)) { Entry(me.user, "", settings) { Avatar(vm, me, 36.dp) } }
            Round(painterResource(R.drawable.ic_sliders), stringResource(R.string.settings), settings)
        }
    }
}

private fun LazyListScope.news(vm: AppViewModel) {
    val u = vm.update ?: return
    item("update") {
        val progress = vm.downloads["update"]?.progress
        Entry(stringResource(R.string.update_to, u.version), if (progress != null) "${(progress * 100).toInt()} %" else stringResource(R.string.update_tap), vm::installUpdate) { Icon(painterResource(R.drawable.ic_download), null, Modifier.size(22.dp)) }
    }
}

/** Conversations épinglées ; celle qui est ouverte sur le serveur s'ouvre directement. */
fun LazyListScope.pinned(vm: AppViewModel, onDone: () -> Unit) {
    if (vm.pins.isEmpty()) return
    item("pins") { Section(stringResource(R.string.pinned)) }
    items(vm.pins, { "p" + it.key }) { c ->
        val s = vm.sessions.firstOrNull { it.alive && it.id == c.id && it.agent == c.agent }
        val t = s?.let { ChatTarget(it.slug, it.agent, it.branch) }
        val selected = vm.tab == Tab.Chat && if (t != null) (vm.place as? Place.Open)?.target == t else (vm.place as? Place.Past)?.conversation?.key == c.key
        PastRow(vm, c, selected, "", true, c.key in vm.archived, true) { if (t != null) vm.openChat(t) else vm.openPast(c); onDone() }
    }
}

/** Sous-tâches du moment : celles qui attendent un accord, celles qui tournent, puis les dernières finies. */
private fun LazyListScope.subtasks(vm: AppViewModel, onDone: () -> Unit) {
    val all = vm.delegations.filter { it.status !in setOf("refused", "expired") }
    val list = all.filter { it.status in setOf("pending", "running") || System.currentTimeMillis() / 1000.0 - it.created < 86_400 }
        .sortedWith(compareBy({ when (it.status) { "pending" -> 0; "running" -> 1; else -> 2 } }, { -it.created })).take(4)
    if (list.isEmpty()) return
    item("subtasks") { Section(stringResource(R.string.subtasks)) }
    items(list, { "d" + it.id }) { d ->
        val state = stringResource(when (d.status) { "pending" -> R.string.d_pending; "running" -> R.string.d_running; "done" -> R.string.d_done; else -> R.string.d_error })
        Entry(d.prompt.lineSequence().first(), "${d.name} · $state", { vm.tab = Tab.Tasks; onDone() }, tail = if (d.status == "running") { { Dots(14) } } else null) { AgentLogo(d.agent, 22.dp) }
    }
    if (all.size > list.size) item("alltasks") { TextButton({ vm.tab = Tab.Tasks; onDone() }) { Text(stringResource(R.string.see_all)) } }
}

/** Sessions ouvertes, historique par date, puis archives. `slug` : celles d'un seul projet. `query` : cherche partout. `none` : le dire s'il n'y a rien. */
fun LazyListScope.conversations(vm: AppViewModel, query: String, onDone: () -> Unit, slug: String? = null, none: Boolean = true) {
    val q = query.trim()
    val open = openSessions(vm, q, onDone, slug, true)
    val past = pastConversations(vm, q, onDone, slug, false)
    val kept = vm.archives.filter { slug == null || it.slug == slug }
    var found = open + past
    if (q.isNotEmpty() || slug != null) found += pastConversations(vm, q, onDone, slug, true)
    else if (kept.isNotEmpty()) item("archives") {
        Entry(stringResource(R.string.archived), "", { vm.tab = Tab.Sessions; vm.shelf = Shelf.Archived; onDone() }, end = "${kept.size}") {
            Icon(painterResource(R.drawable.ic_archive), null, Modifier.size(22.dp), MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
    if (found == 0 && none && vm.recent != null) item { Text(stringResource(if (q.isEmpty()) R.string.no_recent else R.string.no_result), Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant) }
}

private fun found(q: String, vararg s: String) = s.any { it.contains(q, true) }

/** Sessions ouvertes, celles qui attendent une réponse d'abord. Renvoie leur nombre. */
fun LazyListScope.openSessions(vm: AppViewModel, q: String, onDone: () -> Unit, slug: String?, titled: Boolean): Int {
    val list = vm.sessions.ordered().filter { (slug == null || it.slug == slug) && found(q, it.name, it.title, agentName(it.agent), it.branch.orEmpty()) }
    if (list.isEmpty()) return 0
    if (titled) item("open") { Section(stringResource(R.string.sessions)) }
    items(list, { "s" + it.slug + it.agent + it.branch }) { s ->
        val t = ChatTarget(s.slug, s.agent, s.branch)
        SessionRow(vm, s, vm.tab == Tab.Chat && (vm.place as? Place.Open)?.target == t, q, titled && q.isEmpty() && slug == null) { vm.openChat(t); onDone() }
    }
    return list.size
}

/** Conversations passées, rangées par date. Appui long : renommer, archiver ou ressortir. Renvoie leur nombre. */
fun LazyListScope.pastConversations(vm: AppViewModel, q: String, onDone: () -> Unit, slug: String?, archives: Boolean): Int {
    val drawer = q.isEmpty() && slug == null && vm.tab != Tab.Sessions // les épinglées y sont déjà, plus haut
    // Le nombre et le projet choisis valent pour la liste entière, pas pour une recherche ni pour la page d'un projet
    val chosen = q.isEmpty() && slug == null && !archives
    val all = if (chosen) vm.listed else if (archives && vm.recent != null) vm.archives else vm.recent
    if (all == null) { if (!archives) item { if (!vm.offline) Skeleton(8, Modifier.padding(16.dp)) }; return 0 }
    val list = all.shelf(vm.archived, archives).filter { (slug == null || it.slug == slug) && found(q, it.title, it.project, agentName(it.agent)) && (!drawer || vm.pins.none { p -> p.key == it.key }) }
        .let { if (chosen) it.take(vm.pastCount) else it }
    if (chosen && (list.isNotEmpty() || vm.pastFilter.isNotEmpty())) item("filter") { PastFilter(vm) }
    if (list.isEmpty()) {
        if (!chosen || vm.pastFilter.isEmpty()) return 0
        item("nopast") { Text(stringResource(R.string.no_past_project), Modifier.padding(16.dp, 8.dp), color = MaterialTheme.colorScheme.onSurfaceVariant) }
        return 1
    }
    if (archives && vm.tab != Tab.Sessions) item("kept") { Section(stringResource(R.string.archived)) }
    for ((a, some) in list.groupBy { age(it.mtime, LocalDate.now(), ZoneId.systemDefault()) }.toSortedMap()) {
        item("$archives$a") { Section(stringResource(when (a) { Age.Today -> R.string.today; Age.Yesterday -> R.string.yesterday; Age.Week -> R.string.week; else -> R.string.older })) }
        items(some, { "r" + it.agent + it.slug + it.id }) { c ->
            PastRow(vm, c, vm.tab == Tab.Chat && (vm.place as? Place.Past)?.conversation?.id == c.id, q, slug == null, archives, drawer) { vm.openPast(c); onDone() }
        }
    }
    return list.size
}

/** Titre de l'historique, et son filtre : combien en montrer, et de quel projet. */
@Composable
private fun PastFilter(vm: AppViewModel) {
    var open by rememberSaveable { mutableStateOf(false) }
    val slug = vm.pastFilter
    val name = when (slug) { "" -> ""; FREE -> stringResource(R.string.no_project_choice); else -> vm.projects?.firstOrNull { it.slug == slug }?.name?.ifEmpty { null } ?: slug }
    Row(Modifier.fillMaxWidth().padding(start = 16.dp, top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(name.ifEmpty { stringResource(R.string.history) }, Modifier.weight(1f).semantics { heading() }, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleSmall)
        IconButton({ open = true }) {
            Icon(painterResource(R.drawable.ic_filter), stringResource(R.string.filter_past), Modifier.size(20.dp), if (slug.isEmpty()) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.primary)
        }
    }
    if (open) Sheet(stringResource(R.string.filter_past), { open = false }) {
        SheetLabel(stringResource(R.string.past_count))
        Segments(listOf(5, 10, 20, 50, 100).map { "$it" to "$it" }, "${vm.pastCount}") { vm.filterPast(it.toInt(), slug) }
        SheetLabel(stringResource(R.string.project))
        Column {
            Choice(stringResource(R.string.all_projects), slug.isEmpty(), icon = { Box(Modifier.size(32.dp), Alignment.Center) { Icon(painterResource(R.drawable.ic_folder), null, Modifier.size(22.dp)) } }) { vm.filterPast(vm.pastCount, "") }
            Choice(stringResource(R.string.no_project_choice), slug == FREE, icon = { ProjectLogo(vm, FREE, 32.dp) }) { vm.filterPast(vm.pastCount, FREE) }
            for (p in vm.projects.orEmpty()) Choice(p.name.ifEmpty { p.slug }, slug == p.slug, icon = { ProjectLogo(vm, p.slug, 32.dp) }) { vm.filterPast(vm.pastCount, p.slug) }
        }
    }
}

/** Session en cours : logo du projet et de l'agent, état en couleur, question si elle attend une réponse. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun SessionRow(vm: AppViewModel, s: Session, selected: Boolean, q: String, short: Boolean, onClick: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    val waiting = s.status == "waiting"
    var menu by remember { mutableStateOf(false) }
    var naming by rememberSaveable { mutableStateOf(false) }
    val name = s.title.ifEmpty { s.name }
    if (naming) RenameDialog(s.title, { naming = false }) { vm.rename(s, it) }
    Box {
        DropdownMenu(menu, { menu = false }, shape = MaterialTheme.shapes.large) {
            if (s.id.isNotEmpty()) PinItem(vm, Conversation(s.id, name, System.currentTimeMillis() / 1000.0, s.agent, s.slug, s.name)) { menu = false }
            RenameItem { menu = false; naming = true }
        }
        Surface(Modifier.fillMaxWidth().padding(vertical = 3.dp).clip(RoundedCornerShape(20.dp))
            .combinedClickable(onLongClickLabel = stringResource(R.string.more), onLongClick = { menu = true }, onClick = onClick), shape = RoundedCornerShape(20.dp),
            color = if (waiting) colors.tertiaryContainer else if (selected) colors.surfaceContainerHighest else colors.surfaceContainerLow,
            border = if (waiting) null else BorderStroke(1.dp, colors.outlineVariant)) {
            Row(Modifier.heightIn(min = 48.dp).padding(12.dp, if (short) 8.dp else 11.dp, 16.dp, if (short) 8.dp else 11.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically) {
                Box(Modifier.semantics { contentDescription = agentName(s.agent) }) { ProjectLogo(vm, s.slug, if (short) 27.dp else 40.dp, s.agent) }
                Column(Modifier.weight(1f)) {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(remember(name, q) { bold(name, q) }, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis, style = if (short) MaterialTheme.typography.bodyLarge else MaterialTheme.typography.titleMedium)
                        if (short) {
                            Text(s.branch ?: statusText(true, s.status), Modifier.widthIn(max = 110.dp), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall,
                                color = if (waiting) colors.onTertiaryContainer else colors.onSurfaceVariant)
                            StatusDot(true, s.status, Modifier.size(8.dp))
                        }
                    }
                    if (!short) Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                        StatusDot(true, s.status, Modifier.size(8.dp))
                        Text(statusText(true, s.status) + (if (s.title.isEmpty()) s.branch else s.name)?.let { " · $it" }.orEmpty(), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall,
                            color = if (waiting) colors.onTertiaryContainer else colors.onSurfaceVariant)
                    }
                    if (waiting && s.question.isNotBlank()) Text(s.question.trim().lines().joinToString(" ") { it.trim() }, Modifier.padding(top = 4.dp), color = colors.onTertiaryContainer,
                        maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun PastRow(vm: AppViewModel, c: Conversation, selected: Boolean, q: String, logo: Boolean, kept: Boolean, short: Boolean = false, onClick: () -> Unit) {
    var menu by remember { mutableStateOf(false) }
    var naming by rememberSaveable { mutableStateOf(false) }
    val label = stringResource(if (kept) R.string.unarchive else R.string.archive)
    if (naming) RenameDialog(c.title, { naming = false }) { vm.rename(c, it) }
    Box {
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(if (selected) MaterialTheme.colorScheme.surfaceContainerHighest else Color.Transparent)
            .combinedClickable(onLongClickLabel = stringResource(R.string.more), onLongClick = { menu = true }, onClick = onClick).heightIn(min = 48.dp).padding(12.dp, if (short) 7.dp else 9.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically) {
            if (logo) Box(Modifier.semantics { contentDescription = agentName(c.agent) }) { ProjectLogo(vm, c.slug, if (short) 24.dp else 36.dp, c.agent) } else AgentLogo(c.agent, 22.dp)
            Column(Modifier.weight(1f)) {
                Text(remember(c.title, q) { bold(c.title, q) }, maxLines = if (short) 1 else 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
                if (!short) Text(listOfNotNull(c.project.takeIf { logo }, c.mtime.takeIf { it > 0 }?.let { ago(it) }).joinToString(" · "), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            // Projet sans logo : son nom, sinon rien ne dirait lequel c'est
            if (short) Text(if (c.slug != FREE && vm.projects?.firstOrNull { it.slug == c.slug }?.icon == 0L) c.project else if (c.mtime > 0) ago(c.mtime) else "", Modifier.widthIn(max = 96.dp), maxLines = 1, overflow = TextOverflow.Ellipsis,
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        DropdownMenu(menu, { menu = false }, shape = MaterialTheme.shapes.large) {
            PinItem(vm, c) { menu = false }
            RenameItem { menu = false; naming = true }
            DropdownMenuItem({ Text(label) }, { menu = false; vm.archive(c, !kept) }, leadingIcon = { Icon(painterResource(if (kept) R.drawable.ic_restore else R.drawable.ic_archive), null, Modifier.size(20.dp)) })
        }
    }
}

@Composable
private fun PinItem(vm: AppViewModel, c: Conversation, onDone: () -> Unit) {
    val on = vm.pinned(c.key)
    DropdownMenuItem({ Text(stringResource(if (on) R.string.unpin else R.string.pin)) }, { onDone(); vm.pin(c, !on) }, leadingIcon = { Icon(painterResource(R.drawable.ic_pin), null, Modifier.size(20.dp)) })
}

@Composable
private fun RenameItem(onClick: () -> Unit) = DropdownMenuItem({ Text(stringResource(R.string.rename)) }, onClick, leadingIcon = { Icon(painterResource(R.drawable.ic_edit), null, Modifier.size(20.dp)) })

@Composable
fun Section(text: String) = Text(text, Modifier.padding(16.dp, 12.dp, 16.dp, 4.dp).semantics { heading() },
    style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
