package io.github.mrddream.blinkercode.ui

import io.github.mrddream.blinkercode.*
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import io.github.mrddream.blinkercode.data.FREE
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.Access
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.Place
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.Tab
import io.github.mrddream.blinkercode.parent
import kotlinx.coroutines.launch

@Composable
fun App(vm: AppViewModel) {
    val snack = remember { SnackbarHostState() }
    val context = LocalContext.current
    // Projet du raccourci : celui de la première conversation épinglée, sinon le dernier utilisé
    val slug = vm.pins.firstOrNull { it.slug != FREE }?.slug ?: vm.prefs.project.takeIf { it.isNotEmpty() && it != FREE }
    val project = if (vm.lockOn) null else vm.projects?.firstOrNull { it.slug == slug }?.let { it.slug to it.name.ifEmpty { it.slug } }
    LaunchedEffect(vm.access, vm.lockOn, vm.projects == null, project, vm.language) {
        when { vm.access == Access.None -> Shortcuts.clear(context); vm.access == Access.Ready && (vm.lockOn || vm.projects != null) -> Shortcuts.show(context, project) }
    }
    LaunchedEffect(vm.message) {
        vm.message?.let { snack.showSnackbar(it); vm.message = null }
    }
    WhileVisible(vm.access) { vm.checkLocal() } // aussi au retour des réglages d'Android
    Surface(Modifier.fillMaxSize()) {
        CompositionLocalProvider(LocalBlocked provides vm.localBlocked) { Box {
            when {
                vm.access == Access.None -> if (vm.link != null) { BackHandler(onBack = vm::dropLink); PairConfirm(vm) } else PairScreen(vm)
                vm.locked -> LockScreen { vm.locked = false }
                vm.access == Access.Waiting -> WaitScreen(vm)
                else -> Main(vm)
            }
            SnackbarHost(snack, Modifier.align(Alignment.TopCenter).statusBarsPadding().padding(top = 56.dp))
        } }
    }
}

@Composable
private fun Main(vm: AppViewModel) {
    WhileVisible("live") { vm.watch() }
    val allow = rememberLocalNetwork(vm) {}
    LaunchedEffect(vm.localBlocked) { if (vm.localBlocked && !vm.prefs.localAsked) allow(vm.serverHost) } // téléphone relié avant Android 17
    AlertsOffer(vm)
    val place = vm.place
    if (place is Place.Open && vm.tab == Tab.Chat) WhileVisible(place.target) { vm.watchChat(place.target) }
    val drawer = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    var search by rememberSaveable { mutableStateOf(false) }
    BackHandler(place !is Place.New) { vm.newChat() }
    BackHandler(vm.tab != Tab.Chat) { vm.back() }
    BackHandler(drawer.isOpen) { scope.launch { drawer.close() } }
    BoxWithConstraints {
        val frame = MaterialTheme.colorScheme.surfaceContainer
        val find = { vm.refreshRecent(); search = true }
        // Tablette ou pliable ouvert : la liste reste affichée
        if (maxWidth >= 840.dp) PermanentNavigationDrawer({
            PermanentDrawerSheet(Modifier.width(320.dp), drawerContainerColor = frame) { Drawer(vm, find) {} }
        }) { Current(vm, place, null, find) } else ModalNavigationDrawer({
            ModalDrawerSheet(drawer, Modifier.widthIn(max = 340.dp).then(if (frame == Color.Black) Modifier.border(1.dp, MaterialTheme.colorScheme.outlineVariant, DrawerDefaults.shape) else Modifier), drawerContainerColor = frame) {
                Drawer(vm, { scope.launch { drawer.close() }; find() }, drawer.isClosed) { scope.launch { drawer.close() } }
            }
        }, drawerState = drawer) { Current(vm, place, { vm.refreshRecent(); scope.launch { drawer.open() } }, find) }
        if (search) SearchScreen(vm) { search = false }
    }
    vm.swap?.let { c ->
        Confirm(stringResource(R.string.swap_title), stringResource(R.string.swap_text, agentName(c.agent)), stringResource(R.string.resume), { vm.swap = null }) { vm.resume(c, true) }
    }
    vm.trust?.let { (text, go) -> Confirm(stringResource(R.string.trust_title), text, stringResource(R.string.trust), { vm.trust = null }, go) }
}

@Composable
private fun Current(vm: AppViewModel, place: Place, onMenu: (() -> Unit)?, onSearch: () -> Unit) = when (vm.tab) {
    Tab.Projects -> ProjectsScreen(vm, onMenu)
    Tab.Sessions -> SessionsScreen(vm, onMenu)
    Tab.Tasks -> TasksScreen(vm, onMenu)
    Tab.Usage -> UsageScreen(vm, onMenu)
    Tab.Settings -> SettingsScreen(vm)
    Tab.Skills -> SkillsScreen(vm)
    Tab.Schedules -> SchedulesScreen(vm)
    Tab.Deploys -> DeploysScreen(vm)
    Tab.Git -> GitScreen(vm)
    Tab.Versus -> VersusScreen(vm)
    Tab.Digest -> DigestScreen(vm)
    Tab.Site -> SiteScreen(vm)
    Tab.Files -> BrowseScreen(vm)
    Tab.Chat -> when (place) {
        is Place.New -> NewScreen(vm, place, onMenu, onSearch)
        is Place.Open -> ChatScreen(vm, place.target, onMenu)
        is Place.Past -> PastScreen(vm, place.conversation, onMenu)
    }
}

/** Cadre commun : boutons ronds sur fond gris, puis un panneau arrondi qui porte le contenu, la saisie et les onglets. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun Screen(
    vm: AppViewModel, title: String, onMenu: (() -> Unit)?, sub: (@Composable () -> Unit)? = null, lead: (@Composable () -> Unit)? = null,
    actions: @Composable RowScope.() -> Unit = {}, footer: @Composable () -> Unit = {}, content: @Composable ColumnScope.() -> Unit,
) = Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer).statusBarsPadding()) {
    Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).padding(horizontal = 12.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
        if (lead != null) lead() else if (onMenu != null) Round(painterResource(R.drawable.ic_menu), stringResource(R.string.menu), onMenu)
        Column(Modifier.weight(1f)) {
            if (title.isNotEmpty()) Text(title, Modifier.semantics { heading() }, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleMedium)
            sub?.invoke()
        }
        Row(horizontalArrangement = Arrangement.spacedBy(2.dp), content = actions)
    }
    // Noir OLED : cadre et panneau se confondent, un trait garde l'arrondi
    val edge = if (MaterialTheme.colorScheme.surface == Color.Black) BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant) else null
    Surface(Modifier.weight(1f).fillMaxWidth(), RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp), MaterialTheme.colorScheme.surface, border = edge) {
        Column(Modifier.navigationBarsPadding().imePadding()) {
            Column(Modifier.weight(1f).fillMaxWidth(), content = content)
            footer()
            if (!WindowInsets.isImeVisible) Tabs(vm)
        }
    }
}

@Composable
private fun Tabs(vm: AppViewModel) = Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), Arrangement.Center) {
    val waiting = vm.sessions.count { it.alive && it.status == "waiting" }
    for ((tab, icon, label) in listOf(
        Triple(Tab.Chat, R.drawable.ic_chats, R.string.tab_chat), Triple(Tab.Sessions, R.drawable.ic_sessions, R.string.menu),
        Triple(Tab.Projects, R.drawable.ic_folder, R.string.projects), Triple(Tab.Usage, R.drawable.ic_usage, R.string.usage),
    )) {
        val on = vm.tab == tab
        val count = when (tab) { Tab.Sessions -> waiting; else -> 0 }
        Box(
            Modifier.widthIn(max = 96.dp).weight(1f).height(48.dp).padding(horizontal = 8.dp, vertical = 4.dp).clip(CircleShape)
                .background(if (on) MaterialTheme.colorScheme.surfaceContainerHigh else Color.Transparent)
                .selectable(on, role = Role.Tab) { if (tab == Tab.Projects) vm.shown = null; vm.tab = tab },
            Alignment.Center,
        ) {
            BadgedBox({ if (count > 0) Badge { Text("$count") } }) {
                Icon(painterResource(icon), stringResource(label), Modifier.size(22.dp), if (on) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.outline)
            }
        }
    }
}
