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
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.Saver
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
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*
import kotlinx.coroutines.delay
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.time.format.TextStyle

@Composable
private fun locale() = LocalConfiguration.current.locales[0]

@Composable
internal fun timeText(t: String): String = LocalTime.parse(t).format(DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withLocale(locale()))

@Composable
private fun every(minutes: Int) = if (minutes % 60 != 0) stringResource(R.string.every_min, minutes) else pluralStringResource(R.plurals.every_hours, minutes / 60, minutes / 60)

@Composable
private fun timingText(w: Timing, lang: java.util.Locale = locale()): String = when (w.type) {
    "once" -> LocalDateTime.parse(w.at).format(DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM, FormatStyle.SHORT).withLocale(locale()))
    "interval" -> every(w.minutes ?: 60)
    "weekly" -> stringResource(R.string.at_time, if (w.workdays) stringResource(R.string.workdays) else w.days.orEmpty().joinToString(", ") { d -> DayOfWeek.of(d + 1).getDisplayName(TextStyle.SHORT, lang) }, timeText(w.time ?: "09:00"))
    "monthly" -> stringResource(R.string.at_time, stringResource(R.string.day_of_month, w.day ?: 1), timeText(w.time ?: "09:00"))
    else -> stringResource(R.string.at_time, stringResource(R.string.daily), timeText(w.time ?: "09:00"))
}

@Composable
private fun nextText(at: Double) = Instant.ofEpochSecond(at.toLong()).atZone(ZoneId.systemDefault()).format(DateTimeFormatter.ofPattern(android.text.format.DateFormat.getBestDateTimePattern(locale(), "EEEdMMMjm"), locale()))

/** Tâche en cours de saisie : gardée quand l'écran tourne. */
private val draftSaver = Saver<Schedule, String>({ Json.encodeToString(it) }, { Json.decodeFromString<Schedule>(it) })
private val openSaver = Saver<Schedule?, String>({ s -> s?.let { Json.encodeToString(it) } ?: "" }, { if (it.isEmpty()) null else Json.decodeFromString<Schedule>(it) })

@Composable
fun SchedulesScreen(vm: AppViewModel) {
    var edit by rememberSaveable(stateSaver = openSaver) { mutableStateOf<Schedule?>(null) }
    var task by rememberSaveable { mutableStateOf<String?>(null) }
    var query by rememberSaveable { mutableStateOf("") }
    var pick by rememberSaveable { mutableStateOf("") }
    val new = { edit = Schedule(agent = vm.currentAgent?.id ?: "claude", mode = vm.currentAgent?.default_mode.orEmpty(), timing = Timing("daily", time = "09:00")) }
    Screen(vm, stringResource(R.string.schedules), null, lead = { BackButton { vm.tab = Tab.Settings } }, actions = { AddButton(stringResource(R.string.new_schedule), new) }) {
        WhileVisible("schedules") { while (true) { vm.loadSchedules(); delay(10_000) } }
        Offline(vm.offline)
        val list = vm.schedules ?: return@Screen Skeleton(6, Modifier.padding(24.dp))
        if (list.isEmpty()) return@Screen EmptyAction(R.drawable.ic_calendar, stringResource(R.string.no_schedule), stringResource(R.string.schedule_example), stringResource(R.string.create_schedule), new)
        if (list.size > 1) QuickFilter(query, { query = it }, stringResource(R.string.filter_schedules),
            listOf("" to stringResource(R.string.filter_all), "on" to stringResource(R.string.filter_on), "off" to stringResource(R.string.paused), "bad" to stringResource(R.string.filter_failed)), pick) { pick = it }
        val global = stringResource(R.string.global)
        val command = stringResource(R.string.command)
        val shown = if (list.size > 1) list.filter { it.fits(pick) && has(query, it.title, it.text, it.slug.ifEmpty { global }, it.name_project, if (it.agent.isEmpty()) command else agentName(it.agent)) } else list
        if (shown.isEmpty()) Text(stringResource(R.string.no_match), Modifier.padding(28.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        LazyColumn(contentPadding = PaddingValues(12.dp, 16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) { items(shown, { it.id }) { s -> ScheduleRow(vm, s, { edit = s }) { task = it } } }
    }
    edit?.let { ScheduleSheet(vm, it) { edit = null } }
    task?.let { TaskSheet(vm, it) { task = null } }
}

@Composable
private fun ScheduleRow(vm: AppViewModel, s: Schedule, onEdit: () -> Unit, onTask: (String) -> Unit) {
    var menu by remember { mutableStateOf(false) }
    var confirm by remember { mutableStateOf(false) }
    val grey = MaterialTheme.colorScheme.onSurfaceVariant
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).clickable(onClick = onEdit).padding(start = 16.dp, top = 12.dp, bottom = 12.dp, end = 4.dp), Arrangement.spacedBy(16.dp)) {
        Box(Modifier.padding(top = 2.dp)) {
            if (s.kind == "command") Icon(painterResource(R.drawable.ic_term), null, Modifier.size(28.dp), grey)
            else if (s.slug.isEmpty()) AgentLogo(s.agent, 28.dp) else ProjectLogo(vm, s.slug, 36.dp, s.agent)
        }
        Column(Modifier.weight(1f).alpha(if (s.enabled) 1f else .6f), Arrangement.spacedBy(3.dp)) {
            Text(s.title, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleMedium)
            Text((if (s.slug.isEmpty()) stringResource(R.string.global) else s.name_project) + " · " + timingText(s.timing) + if (s.tz.isEmpty() || s.tz == ZoneId.systemDefault().id) "" else " (${s.tz})", style = MaterialTheme.typography.bodyMedium, color = grey)
            Text(if (s.missing) stringResource(R.string.project_gone) else s.next?.let { stringResource(R.string.next_run, nextText(it)) } ?: stringResource(if (s.over) R.string.already_run else R.string.paused), style = MaterialTheme.typography.bodySmall, color = grey)
            s.runs.firstOrNull()?.let { r ->
                Row(Modifier.padding(top = 4.dp).clip(CircleShape).clickable(r.task != null) { r.task?.let(onTask) }, Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
                    StatusChip(r.status); Text(ago(r.at), style = MaterialTheme.typography.bodySmall, color = grey)
                }
            }
        }
        Switch(s.enabled, { vm.enableSchedule(s, it) }, enabled = !vm.busy)
        Box {
            IconButton({ menu = true }) { Icon(Icons.Default.MoreVert, stringResource(R.string.more)) }
            DropdownMenu(menu, { menu = false }, shape = MaterialTheme.shapes.large) {
                DropdownMenuItem({ Text(stringResource(R.string.run_now)) }, { menu = false; vm.runSchedule(s) }, leadingIcon = { Icon(painterResource(R.drawable.ic_play), null, Modifier.size(20.dp)) })
                // Les derniers lancements, pour relire ce que chacun a fait
                for (r in s.runs.filter { it.task != null }.take(4)) DropdownMenuItem({ Text(stringResource(R.string.run_of, nextText(r.at))) }, { menu = false; r.task?.let(onTask) }, leadingIcon = {
                    when (r.status) {
                        "ok" -> Icon(Icons.Default.Check, stringResource(R.string.d_done), Modifier.size(20.dp), plusColor())
                        "error" -> Icon(Icons.Default.Close, stringResource(R.string.filter_failed), Modifier.size(20.dp), MaterialTheme.colorScheme.error)
                        else -> Icon(painterResource(R.drawable.ic_calendar), null, Modifier.size(20.dp))
                    }
                })
                DropdownMenuItem({ Text(stringResource(R.string.delete)) }, { menu = false; confirm = true }, leadingIcon = { Icon(painterResource(R.drawable.ic_trash), null, Modifier.size(20.dp)) })
            }
        }
    }
    if (confirm) Confirm(stringResource(R.string.delete_schedule), s.title, stringResource(R.string.delete), { confirm = false }) { vm.deleteSchedule(s) }
}

/** Jours de la semaine ; 0 : lundi. */
@Composable
internal fun Days(days: List<Int>, onChange: (List<Int>) -> Unit) = Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(4.dp)) {
    for (i in 0..6) {
        val on = i in days
        val name = DayOfWeek.of(i + 1)
        val full = name.getDisplayName(TextStyle.FULL, locale())
        Box(Modifier.weight(1f).height(44.dp).clip(CircleShape).background(if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceContainerHigh)
            .clickable(role = Role.Checkbox) { onChange(if (on) days - i else (days + i).sorted()) }.semantics { contentDescription = full; selected = on }, Alignment.Center) {
            Text(name.getDisplayName(TextStyle.NARROW, locale()), color = if (on) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface)
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun TimeDialog(now: LocalTime, onClose: () -> Unit, onTime: (String) -> Unit) {
    val st = rememberTimePickerState(now.hour, now.minute, android.text.format.DateFormat.is24HourFormat(LocalContext.current))
    AlertDialog(onClose, confirmButton = { TextButton({ onTime("%02d:%02d".format(java.util.Locale.ROOT, st.hour, st.minute)); onClose() }) { Text(stringResource(R.string.save)) } },
        dismissButton = { TextButton(onClose) { Text(stringResource(R.string.cancel)) } }, text = { TimePicker(st) })
}

/** Ligne qui ouvre un choix : libellé à gauche, valeur à droite. */
@Composable
internal fun Pick(label: String, value: String, onClick: () -> Unit) = Surface(onClick, Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp), color = MaterialTheme.colorScheme.surfaceContainerHigh) {
    Row(Modifier.heightIn(min = 54.dp).padding(18.dp, 8.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f), color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value, Modifier.widthIn(max = 220.dp), maxLines = 1, overflow = TextOverflow.Ellipsis, fontWeight = FontWeight.Medium)
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
private fun ScheduleSheet(vm: AppViewModel, s: Schedule, onClose: () -> Unit) = Sheet(stringResource(if (s.id.isEmpty()) R.string.new_schedule else R.string.edit_schedule), onClose) {
    if (s.kind == "command") {
        // Lecture seule : un shell depuis le téléphone n'est pas ouvert par le serveur
        Text(s.title, style = MaterialTheme.typography.titleMedium)
        CodeBlock(s.text, wrap = true)
        Text(stringResource(R.string.command_web), color = MaterialTheme.colorScheme.onSurfaceVariant)
        return@Sheet
    }
    var d by rememberSaveable(stateSaver = draftSaver) { mutableStateOf(s) }
    var ask by rememberSaveable { mutableStateOf("") }
    val w = d.timing
    val agent = vm.agentOf(d.agent) ?: vm.currentAgent
    Field(d.title, { d = d.copy(title = it) }, Modifier.fillMaxWidth(), label = stringResource(R.string.name_optional), singleLine = true)
    Field(d.text, { d = d.copy(text = it) }, Modifier.fillMaxWidth(), label = stringResource(R.string.instructions), minLines = 3, maxLines = 10)
    Pick(stringResource(R.string.project), vm.projects?.firstOrNull { it.slug == d.slug }?.name ?: stringResource(R.string.no_project_choice)) { ask = "project" }
    Pick(stringResource(R.string.agent), agentName(d.agent)) { ask = "agent" }
    Pick(stringResource(R.string.permissions), modeLabel(agent, d.mode)) { ask = "mode" }
    if (agent?.models?.isNotEmpty() == true) Pick(stringResource(R.string.model), modelText(agent, d.model)) { ask = "model" }
    SheetLabel(stringResource(R.string.schedule_when))
    val types = listOf("once" to stringResource(R.string.once), "interval" to stringResource(R.string.interval), "daily" to stringResource(R.string.daily), "weekly" to stringResource(R.string.weekly), "monthly" to stringResource(R.string.monthly))
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        for ((k, label) in types) FilterChip(w.type == k, {
            val time = w.time ?: "09:00"
            d = d.copy(timing = when (k) {
                "once" -> Timing(k, at = LocalDateTime.now().plusHours(1).withMinute(0).format(DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm")))
                "interval" -> Timing(k, minutes = 60)
                "weekly" -> Timing(k, time = time, days = listOf(0, 1, 2, 3, 4))
                "monthly" -> Timing(k, time = time, day = 1)
                else -> Timing(k, time = time)
            })
        }, { Text(label) }, shape = CircleShape)
    }
    when (w.type) {
        "once" -> { val at = LocalDateTime.parse(w.at); Pick(stringResource(R.string.date), at.toLocalDate().format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM).withLocale(locale()))) { ask = "date" }; Pick(stringResource(R.string.time), timeText(at.toLocalTime().toString())) { ask = "time" } }
        "interval" -> Pick(stringResource(R.string.frequency), every(w.minutes ?: 60)) { ask = "every" }
        else -> {
            if (w.type == "weekly") Days(w.days.orEmpty()) { d = d.copy(timing = w.copy(days = it)) }
            if (w.type == "monthly") Pick(stringResource(R.string.day), "${w.day ?: 1}") { ask = "day" }
            Pick(stringResource(R.string.time), timeText(w.time ?: "09:00")) { ask = "time" }
        }
    }
    Button({ vm.saveSchedule(d.copy(text = d.text.trim(), agent = agent?.id.orEmpty(),
        enabled = s.id.isEmpty() || s.enabled || w.type == "once" && w != s.timing), onClose) }, Modifier.fillMaxWidth().height(52.dp),
        d.text.isNotBlank() && !vm.busy && (w.type != "weekly" || w.days.orEmpty().isNotEmpty())) { Text(stringResource(R.string.save)) }

    val close = { ask = "" }
    when (ask) {
        "project" -> ProjectSheet(vm, d.slug.ifEmpty { FREE }, close) { d = d.copy(slug = if (it == FREE) "" else it) }
        "agent" -> Sheet(stringResource(R.string.agent), close) { Column { for (a in vm.agents) Choice(agentName(a.id), a.id == d.agent, icon = { AgentLogo(a.id, 22.dp) }) { d = d.copy(agent = a.id, mode = a.default_mode, model = ""); close() } } }
        "mode" -> Sheet(stringResource(R.string.permissions), close) { Column { for (m in agent?.modes.orEmpty()) Choice(m.label, m.id == d.mode, m.hint, { Icon(modeIcon(m.id), null, Modifier.size(22.dp)) }) { d = d.copy(mode = m.id); close() } } }
        "model" -> ModelSheet(agent, d.model, close) { d = d.copy(model = it) }
        "every" -> Sheet(stringResource(R.string.frequency), close) { Column { for (n in listOf(15, 30, 60, 120, 180, 360, 720)) Choice(every(n), n == w.minutes) { d = d.copy(timing = w.copy(minutes = n)); close() } } }
        "day" -> Sheet(stringResource(R.string.day), close) { Column { for (n in 1..31) Choice("$n", n == w.day) { d = d.copy(timing = w.copy(day = n)); close() } } }
        "time" -> {
            val now = if (w.type == "once") LocalDateTime.parse(w.at).toLocalTime() else LocalTime.parse(w.time ?: "09:00")
            TimeDialog(now, close) { t -> d = d.copy(timing = if (w.type == "once") w.copy(at = w.at!!.take(11) + t) else w.copy(time = t)) }
        }
        "date" -> {
            val st = rememberDatePickerState(LocalDateTime.parse(w.at).toLocalDate().atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli())
            DatePickerDialog(close, { TextButton({
                st.selectedDateMillis?.let { d = d.copy(timing = w.copy(at = Instant.ofEpochMilli(it).atZone(ZoneOffset.UTC).toLocalDate().toString() + w.at!!.drop(10))) }; close()
            }) { Text(stringResource(R.string.save)) } }, dismissButton = { TextButton(close) { Text(stringResource(R.string.cancel)) } }) { DatePicker(st) }
        }
    }
}
