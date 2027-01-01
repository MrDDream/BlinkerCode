package io.github.mrddream.blinkercode.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlin.math.roundToInt
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*
import kotlinx.coroutines.delay
import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Intent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts

/** Bloc arrondi qui rassemble des lignes. */
@Composable
fun Panel(content: @Composable ColumnScope.() -> Unit) = Surface(Modifier.fillMaxWidth(), RoundedCornerShape(24.dp), MaterialTheme.colorScheme.surfaceContainerLow, border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
    Column(Modifier.padding(18.dp), Arrangement.spacedBy(14.dp), content = content)
}

@Composable
private fun Group(title: String, content: @Composable ColumnScope.() -> Unit) = Column(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp)) {
    Text(title, Modifier.padding(start = 18.dp).semantics { heading() }, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
    Surface(Modifier.fillMaxWidth(), RoundedCornerShape(24.dp), MaterialTheme.colorScheme.surfaceContainerLow, border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) { Column(content = content) }
}

@Composable
private fun Line(icon: Int, title: String, value: String = "", onClick: (() -> Unit)? = null) = Row(
    Modifier.fillMaxWidth().then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier).heightIn(min = 60.dp).padding(18.dp, 10.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically,
) {
    Icon(painterResource(icon), null, Modifier.size(22.dp), MaterialTheme.colorScheme.onSurfaceVariant)
    Text(title, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
    if (value.isNotEmpty()) Text(value, Modifier.widthIn(max = 200.dp), MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.End, style = MaterialTheme.typography.bodyMedium)
    if (onClick != null) Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, Modifier.size(20.dp), MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun Divide() = HorizontalDivider(Modifier.padding(start = 56.dp), color = MaterialTheme.colorScheme.outlineVariant)

/** Demande l'autorisation de notifier, puis celle de rester joignable en veille. */
@Composable
fun rememberAlertsSwitch(vm: AppViewModel): (Boolean) -> Unit {
    val context = LocalContext.current
    val refused = stringResource(R.string.alerts_refused)
    val battery = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { Alerts.sync(context) } // accordé : la notification permanente s'en va
    fun on() {
        vm.alert(true)
        if (!Alerts.unrestricted(context)) try { battery.launch(Alerts.batteryRequest(context)) } catch (_: ActivityNotFoundException) {}
    }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { if (it) on() else { vm.alert(false); vm.message = refused } }
    return { want ->
        when {
            !want -> vm.alert(false)
            Alerts.allowed(context) -> on()
            android.os.Build.VERSION.SDK_INT >= 33 -> permission.launch(Manifest.permission.POST_NOTIFICATIONS)
            else -> vm.message = refused
        }
    }
}

/** Proposé une seule fois, à la première ouverture. */
@Composable
fun AlertsOffer(vm: AppViewModel) {
    var ask by rememberSaveable { mutableStateOf(!vm.prefs.alertsAsked) }
    val switch = rememberAlertsSwitch(vm)
    if (ask) Confirm(stringResource(R.string.alerts_title), stringResource(R.string.alerts_offer), stringResource(R.string.alerts_yes), { vm.prefs.alertsAsked = true; ask = false }) { switch(true) }
}

@Composable
private fun AlertsGroup(vm: AppViewModel) {
    val context = LocalContext.current
    val switch = rememberAlertsSwitch(vm)
    var allowed by remember { mutableStateOf(true) }
    var free by remember { mutableStateOf(true) }
    WhileVisible(vm.alertsOn) { while (true) { allowed = Alerts.allowed(context); free = Alerts.unrestricted(context); delay(1_000) } }
    val settings = { context.startActivity(Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, context.packageName)) }
    Group(stringResource(R.string.alerts)) {
        Box(Modifier.padding(14.dp, 8.dp)) { Toggle(stringResource(R.string.alerts_title), stringResource(R.string.alerts_help), vm.alertsOn, switch) }
        if (vm.alertsOn && !allowed) { Divide(); Line(R.drawable.ic_mode_deny, stringResource(R.string.alerts_blocked)) { settings() } }
        if (vm.alertsOn && allowed && !free) { Divide(); Line(R.drawable.ic_mode_ask, stringResource(R.string.alerts_battery)) { switch(true) } }
        if (vm.alertsOn && allowed) { Divide(); Line(R.drawable.ic_spark, stringResource(R.string.alerts_sounds)) { settings() } }
    }
}

/** Pseudo et photo : les mêmes sur le web, le PC et le téléphone. */
@Composable
private fun AccountGroup(vm: AppViewModel, me: Me) {
    var rename by rememberSaveable { mutableStateOf(false) }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { if (it != null) vm.saveAvatar(it) }
    Group(stringResource(R.string.profile)) {
        Row(Modifier.fillMaxWidth().padding(18.dp, 14.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically) {
            Avatar(vm, me, 60.dp)
            Column(Modifier.weight(1f)) {
                Text(me.user, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(stringResource(R.string.profile_help), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Divide(); Line(R.drawable.ic_edit, stringResource(R.string.change_name)) { rename = true }
        Divide(); Line(R.drawable.ic_image, stringResource(R.string.choose_photo)) { gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }
        if (me.avatar != 0L) { Divide(); Line(R.drawable.ic_trash, stringResource(R.string.remove_photo)) { vm.dropAvatar() } }
    }
    if (rename) RenameDialog(me.user, { rename = false }, stringResource(R.string.display_name), stringResource(R.string.name_hint), 60) { vm.saveName(it) }
}

@Composable
fun BackButton(onClick: () -> Unit) = Round(rememberVectorPainter(Icons.AutoMirrored.Filled.ArrowBack), stringResource(R.string.back), onClick)

@Composable
fun SettingsScreen(vm: AppViewModel) = Screen(vm, stringResource(R.string.settings), null, lead = { BackButton { vm.tab = Tab.Chat } }) {
    val context = LocalContext.current
    LaunchedEffect(Unit) { vm.loadMe() } // changés sur le web ou le PC entre-temps
    var confirm by remember { mutableStateOf(false) }
    var sheet by rememberSaveable { mutableStateOf("") }
    val auto = stringResource(R.string.auto)
    val themes = listOf("" to auto, "light" to stringResource(R.string.theme_light), "dark" to stringResource(R.string.theme_dark))
    val languages = listOf("" to auto, "fr" to "Français", "en" to "English")
    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp, 20.dp), Arrangement.spacedBy(22.dp)) {
        vm.me?.let { AccountGroup(vm, it) }
        Group(stringResource(R.string.agents)) {
            Line(R.drawable.ic_skill, stringResource(R.string.skills)) { vm.tab = Tab.Skills }; Divide()
            Line(R.drawable.ic_calendar, stringResource(R.string.schedules)) { vm.tab = Tab.Schedules }; Divide()
            Line(R.drawable.ic_delegate, stringResource(R.string.subtasks)) { vm.tab = Tab.Tasks }; Divide()
            Line(R.drawable.ic_swap, stringResource(R.string.comparisons)) { vm.openVersus("") }; Divide()
            Line(R.drawable.ic_spark, stringResource(R.string.digest)) { vm.tab = Tab.Digest }; Divide()
            Line(R.drawable.ic_deploy, stringResource(R.string.deploys)) { vm.tab = Tab.Deploys }
        }
        Group(stringResource(R.string.looks)) {
            Line(R.drawable.ic_spark, stringResource(R.string.theme), themes.first { it.first == vm.theme }.second + if (vm.oled && vm.theme != "light") " · OLED" else "") { sheet = "theme" }; Divide()
            Line(R.drawable.ic_edit, stringResource(R.string.text_size), "${(vm.textSize * 100).roundToInt()} %") { sheet = "size" }; Divide()
            Line(R.drawable.ic_globe, stringResource(R.string.language), languages.first { it.first == vm.language }.second) { sheet = "language" }
        }
        AlertsGroup(vm)
        val missing = stringResource(R.string.lock_missing)
        Group(stringResource(R.string.security)) {
            Box(Modifier.padding(14.dp, 8.dp)) {
                Toggle(stringResource(R.string.lock), stringResource(R.string.lock_help), vm.lockOn) { if (it && !context.canLock()) vm.message = missing else vm.lock(it) }
            }
        }
        Group(stringResource(R.string.about)) {
            Line(R.drawable.ic_sessions, stringResource(R.string.device), "${vm.prefs.deviceName}\nAndroid ${android.os.Build.VERSION.RELEASE}"); Divide()
            val direct = vm.prefs.pin.isNotEmpty() // sans passerelle : toutes les adresses essayées
            Line(R.drawable.ic_term, stringResource(if (direct) R.string.server_direct else R.string.server),
                if (direct) vm.prefs.hosts.replace(",", "\n") else vm.prefs.server.removePrefix("https://").trimEnd('/')); Divide()
            val u = vm.update
            val progress = vm.downloads["update"]?.progress
            if (u == null) Line(R.drawable.ic_file, stringResource(R.string.version), vm.appVersion)
            else Line(R.drawable.ic_download, stringResource(R.string.update_to, u.version), if (progress != null) "${(progress * 100).toInt()} %" else stringResource(R.string.install), vm::installUpdate)
        }
        OutlinedButton({ confirm = true }, Modifier.fillMaxWidth().height(52.dp), colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error)) { Text(stringResource(R.string.unpair)) }
    }
    // Reste ouvert : le thème et le noir OLED se voient aussitôt derrière
    if (sheet == "theme") Sheet(stringResource(R.string.theme), { sheet = "" }) {
        Column { for ((k, v) in themes) Choice(v, k == vm.theme) { vm.chooseTheme(k) } }
        if (vm.theme != "light") {
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            Box(Modifier.padding(horizontal = 16.dp)) { Toggle(stringResource(R.string.theme_oled), stringResource(R.string.theme_oled_help), vm.oled, vm::chooseOled) }
        }
    }
    if (sheet == "size") Sheet(stringResource(R.string.text_size), { sheet = "" }) {
        Text(stringResource(R.string.text_size_help), color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
        val size = stringResource(R.string.text_size)
        Slider(vm.textSize, { vm.chooseTextSize((it * 20).roundToInt() / 20f) }, Modifier.semantics { contentDescription = size }, valueRange = .8f..1.6f, steps = 15)
        ChatText(vm) { Surface(shape = RoundedCornerShape(20.dp), color = MaterialTheme.colorScheme.surfaceContainerHigh) { MarkdownText(stringResource(R.string.text_size_sample), Modifier.fillMaxWidth().padding(16.dp)) } }
    }
    if (sheet == "language") Sheet(stringResource(R.string.language), { sheet = "" }) { Column { for ((k, v) in languages) Choice(v, k == vm.language) { sheet = ""; vm.chooseLanguage(k) } } }
    if (confirm) Confirm(stringResource(R.string.unpair), stringResource(R.string.unpair_text), stringResource(R.string.unpair), { confirm = false }) { vm.unpair() }
}
