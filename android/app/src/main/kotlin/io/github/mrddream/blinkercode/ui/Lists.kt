package io.github.mrddream.blinkercode.ui

import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.shelf
import io.github.mrddream.blinkercode.Shelf
import io.github.mrddream.blinkercode.matching
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import io.github.mrddream.blinkercode.repoName
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.filled.Add
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Conversation
import io.github.mrddream.blinkercode.data.Found
import kotlinx.coroutines.delay
import io.github.mrddream.blinkercode.data.Session
import io.github.mrddream.blinkercode.ordered

private val Pad = PaddingValues(12.dp, 16.dp)

@Composable
private fun Empty(text: String) = Box(Modifier.fillMaxSize().padding(32.dp), Alignment.Center) {
    Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center)
}

@Composable
private fun NewButton(onClick: () -> Unit) =
    Round(painterResource(R.drawable.ic_new_chat), stringResource(R.string.new_chat), onClick, color = MaterialTheme.colorScheme.primary, tint = MaterialTheme.colorScheme.onPrimary)

@Composable
private fun Back(onClick: () -> Unit) = Round(rememberVectorPainter(Icons.AutoMirrored.Filled.ArrowBack), stringResource(R.string.back), onClick)

/** Projets, puis pour chacun ses conversations. */
@Composable
fun ProjectsScreen(vm: AppViewModel, onMenu: (() -> Unit)?) {
    val p = vm.projects?.firstOrNull { it.slug == vm.shown }
    BackHandler(p != null) { vm.shown = null }
    if (p != null) return Screen(vm, p.name, null, lead = { Back { vm.shown = null } }, actions = { NewButton { vm.newChat(p.slug) } }) {
        Offline(vm.offline)
        LazyColumn(contentPadding = Pad) {
            item { Entry(stringResource(R.string.changes), "", { vm.openGit(p.slug) }) { Icon(painterResource(R.drawable.ic_git), null, Modifier.size(22.dp)) } }
            item { Entry(stringResource(R.string.files), "", { vm.openFiles(p.slug) }) { Icon(painterResource(R.drawable.ic_folder), null, Modifier.size(22.dp)) } }
            item { Entry(stringResource(R.string.site), "", { vm.openSite(p.slug) }) { Icon(painterResource(R.drawable.ic_globe), null, Modifier.size(22.dp)) } }
            if (p.description.isNotEmpty()) item { Text(p.description, Modifier.padding(16.dp, 0.dp, 16.dp, 8.dp), color = MaterialTheme.colorScheme.onSurfaceVariant) }
            conversations(vm, "", {}, p.slug)
        }
    }
    var query by rememberSaveable { mutableStateOf("") }
    var create by rememberSaveable { mutableStateOf(false) }
    if (create) NewProjectSheet(vm) { create = false }
    Screen(vm, stringResource(R.string.projects), onMenu, actions = {
        Round(rememberVectorPainter(Icons.Default.Add), stringResource(R.string.new_project), { create = true }, color = MaterialTheme.colorScheme.primary, tint = MaterialTheme.colorScheme.onPrimary)
    }) {
        Offline(vm.offline)
        val all = vm.projects
        if (all == null) { if (!vm.offline) Skeleton(8, Modifier.padding(24.dp)); return@Screen }
        if (all.isEmpty()) return@Screen Empty(stringResource(R.string.no_project))
        SearchField(query, { query = it }, stringResource(R.string.search_project), Modifier.fillMaxWidth().padding(horizontal = 16.dp).padding(top = 16.dp))
        val list = all.matching(query)
        if (list.isEmpty()) return@Screen Empty(stringResource(R.string.no_result))
        LazyColumn(contentPadding = PaddingValues(12.dp, 10.dp, 12.dp, 16.dp)) {
            items(list, { it.slug }) { x ->
                val s = vm.sessions.ordered().firstOrNull { it.slug == x.slug }
                Entry(x.name, "", { vm.shown = x.slug }, find = query.trim(), tail = s?.let { { StatusDot(true, it.status) } }) { ProjectLogo(vm, x.slug, 40.dp) }
            }
        }
    }
}

/** Nouveau projet : un dossier vide, ou un dépôt Git à cloner. */
@Composable
fun NewProjectSheet(vm: AppViewModel, onClose: () -> Unit) = Sheet(stringResource(R.string.new_project), onClose) {
    var name by rememberSaveable { mutableStateOf("") }
    var about by rememberSaveable { mutableStateOf("") }
    var repo by rememberSaveable { mutableStateOf("") }
    var git by rememberSaveable { mutableStateOf("") }
    Segments(listOf("" to stringResource(R.string.empty_folder), "git" to stringResource(R.string.git_repo)), git) { git = it }
    if (git.isNotEmpty()) Field(repo, { v ->
        // Nom proposé d'après l'adresse, tant qu'il n'a pas été écrit à la main
        if (name.isEmpty() || name == repoName(repo)) name = repoName(v)
        repo = v.trim()
    }, Modifier.fillMaxWidth(), label = stringResource(R.string.repo_url), placeholder = "https://…", supportingText = stringResource(R.string.repo_help),
        singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, autoCorrectEnabled = false))
    Field(name, { name = it.take(80) }, Modifier.fillMaxWidth(), label = stringResource(R.string.name), singleLine = true, keyboardOptions = KeyboardOptions(KeyboardCapitalization.Sentences))
    Field(about, { about = it.take(2000) }, Modifier.fillMaxWidth(), label = stringResource(R.string.description_optional), minLines = 2, maxLines = 6, keyboardOptions = KeyboardOptions(KeyboardCapitalization.Sentences))
    Button({ vm.createProject(name.trim(), about.trim(), if (git.isEmpty()) "" else repo.trim(), onClose) }, Modifier.fillMaxWidth().height(52.dp), name.isNotBlank() && (git.isEmpty() || repo.isNotBlank()) && !vm.busy) {
        if (vm.busy) CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 3.dp) else Text(stringResource(R.string.create_project))
    }
}

/** Conversations : en cours, historique, archives. */
@Composable
fun SessionsScreen(vm: AppViewModel, onMenu: (() -> Unit)?) = Screen(vm, stringResource(R.string.menu), onMenu, actions = { NewButton { vm.newChat() } }) {
    LaunchedEffect(Unit) { vm.refreshRecent() }
    Offline(vm.offline)
    Box(Modifier.padding(16.dp, 16.dp, 16.dp, 4.dp)) {
        Segments(listOf(Shelf.Open.name to stringResource(R.string.sessions), Shelf.Past.name to stringResource(R.string.history), Shelf.Archived.name to stringResource(R.string.archived)), vm.shelf.name) { vm.shelf = Shelf.valueOf(it) }
    }
    val shelf = vm.shelf
    val none = when (shelf) {
        Shelf.Open -> vm.sessions.none { it.alive }
        Shelf.Past -> vm.pastFilter.isEmpty() && vm.recent?.shelf(vm.archived, false)?.isEmpty() == true
        Shelf.Archived -> vm.recent?.shelf(vm.archived, true)?.isEmpty() == true
    }
    if (none) return@Screen Empty(stringResource(when (shelf) { Shelf.Open -> R.string.no_session; Shelf.Past -> R.string.no_recent; Shelf.Archived -> R.string.no_archive }))
    LazyColumn(contentPadding = Pad) {
        if (shelf == Shelf.Open) openSessions(vm, "", {}, null, false) else pastConversations(vm, "", {}, null, shelf == Shelf.Archived)
    }
}

/** Toutes les sous-tâches, demandes en attente comprises. */
@Composable
fun TasksScreen(vm: AppViewModel, onMenu: (() -> Unit)?) = Screen(vm, stringResource(R.string.subtasks), onMenu) {
    val list = vm.delegations.filter { it.status !in setOf("refused", "expired") }
        .sortedWith(compareBy({ when (it.status) { "pending" -> 0; "running" -> 1; else -> 2 } }, { -it.created }))
    Offline(vm.offline)
    if (list.isEmpty()) return@Screen Empty(stringResource(R.string.no_task))
    LazyColumn(contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        items(list, { it.id }) { d ->
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("${d.name} · ${ago(d.created)}", Modifier.clickable { vm.openChat(ChatTarget(d.slug, d.source, d.branch)) }.padding(8.dp, 4.dp),
                    style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                DelegationCard(vm, ChatTarget(d.slug, d.source, d.branch), d, inThread = false)
            }
        }
    }
}

/** Message trouvé : la conversation, puis le passage. */
@Composable
private fun FoundRow(vm: AppViewModel, c: Conversation, q: String, onClick: () -> Unit) = Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).clickable(onClick = onClick).padding(12.dp, 9.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically,
) {
    ProjectLogo(vm, c.slug, 36.dp, c.agent)
    Column(Modifier.weight(1f)) {
        Text(c.title, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
        Text(remember(c.snippet, q) { bold(c.snippet, q) }, maxLines = 3, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
fun SearchScreen(vm: AppViewModel, onClose: () -> Unit) {
    var query by rememberSaveable { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { focus.requestFocus() }
    BackHandler(onBack = onClose)
    // Dans le texte des messages : sur le serveur, une fois la saisie posée
    var searching by remember { mutableStateOf(false) }
    val inside by produceState<Found?>(null, query.trim()) {
        value = null
        searching = query.trim().length >= 3
        if (!searching) return@produceState
        delay(500)
        try { value = vm.search(query.trim()) } finally { searching = false }
    }
    val colors = MaterialTheme.colorScheme
    Column(Modifier.fillMaxSize().background(colors.surfaceContainer).clickable(null, null) {}.statusBarsPadding()) {
        Row(Modifier.fillMaxWidth().height(64.dp).padding(horizontal = 12.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
            Back(onClose)
            Surface(Modifier.weight(1f).height(48.dp), FieldShape, colors.surfaceContainerLow) {
                Row(Modifier.padding(start = 16.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
                    Icon(Icons.Default.Search, null, Modifier.size(20.dp))
                    BasicTextField(query, { query = it }, Modifier.weight(1f).focusRequester(focus), singleLine = true, cursorBrush = SolidColor(colors.onSurface),
                        textStyle = MaterialTheme.typography.bodyLarge.copy(color = colors.onSurface), decorationBox = { field ->
                            Box { if (query.isEmpty()) Text(stringResource(R.string.search_hint), color = colors.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis); field() }
                        })
                    if (query.isNotEmpty()) IconButton({ query = "" }) { Icon(Icons.Default.Close, stringResource(R.string.close), Modifier.size(20.dp)) }
                }
            }
        }
        Surface(Modifier.weight(1f).fillMaxWidth(), RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp), colors.surface) {
            LazyColumn(Modifier.navigationBarsPadding().imePadding(), contentPadding = Pad) {
                val found = inside
                if (query.isBlank()) pinned(vm, onClose)
                conversations(vm, query, onClose, none = !searching && found?.found.isNullOrEmpty())
                if (searching || found?.found?.isNotEmpty() == true) item("inside") { Section(stringResource(R.string.in_messages)) }
                if (searching) item("searching") { Skeleton(3, Modifier.padding(16.dp)) }
                items(found?.found.orEmpty(), { "m" + it.agent + it.slug + it.id }) { c -> FoundRow(vm, c, query.trim()) { vm.openPast(c); onClose() } }
                if (found?.partial == true) item("partial") { Text(stringResource(R.string.search_partial), Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant) }
            }
        }
    }
}
