package io.github.mrddream.blinkercode.ui

import android.icu.text.CompactDecimalFormat
import android.icu.text.NumberFormat
import android.text.format.DateFormat
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.delay

/** Mêmes couleurs que le graphique du web : une par IA, jamais selon le rang. */
@Composable
private fun tint(agent: String): Color {
    val dark = MaterialTheme.colorScheme.surface.luminance() < .5f
    return if (agent == "codex") Color(if (dark) 0xFF338CED else 0xFF257DE0) else Color(if (dark) 0xFFE76624 else 0xFFF47230)
}

private fun short(n: Long, l: Locale): String = CompactDecimalFormat.getInstance(l, CompactDecimalFormat.CompactStyle.SHORT).apply { maximumSignificantDigits = 3 }.format(n)
private fun day(text: String, l: Locale, skeleton: String): String =
    runCatching { LocalDate.parse(text).format(DateTimeFormatter.ofPattern(DateFormat.getBestDateTimePattern(l, skeleton), l)) }.getOrDefault(text)

/** Jetons par jour ou par semaine, par projet et par modèle : la page Utilisation du web, à la taille du téléphone. */
@Composable
fun TokenHistory(vm: AppViewModel) = Column(Modifier.fillMaxWidth(), Arrangement.spacedBy(12.dp)) {
    val locale = LocalConfiguration.current.locales[0]
    var days by rememberSaveable { mutableIntStateOf(30) }
    var only by rememberSaveable { mutableStateOf("") }
    var view by rememberSaveable { mutableStateOf("") }
    var missing by remember { mutableStateOf(false) }
    var data by remember { mutableStateOf<Pair<Int, Tokens>?>(null) }
    WhileVisible(days) {
        if (data?.first != days) vm.lastTokens(days)?.let { data = days to it }
        while (true) {
            val d = vm.tokens(days) { missing = true }
            if (d != null) { data = days to d; missing = false }
            delay(if (d?.scanning == true) 2_000 else 120_000)
        }
    }
    if (missing) { Panel { Text(stringResource(R.string.tokens_old), style = MaterialTheme.typography.bodyMedium) }; return@Column }
    val tabs = listOf("" to stringResource(if (days > 30) R.string.per_week else R.string.per_day), "p" to stringResource(R.string.projects), "m" to stringResource(R.string.models))
    SecondaryTabRow(tabs.indexOfFirst { it.first == view }, containerColor = Color.Transparent, divider = { HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant) }) {
        for ((id, label) in tabs) Tab(id == view, { view = id }, selectedContentColor = MaterialTheme.colorScheme.onSurface, unselectedContentColor = MaterialTheme.colorScheme.onSurfaceVariant,
            text = { Text(label, maxLines = 1, overflow = TextOverflow.Ellipsis) })
    }
    val d = data?.takeIf { it.first == days }?.second
    val shown = d?.agents.orEmpty().filter { it == only && view == "" }.ifEmpty { d?.agents.orEmpty() }
    val sum = { f: (List<Long>) -> Long -> shown.sumOf { a -> d?.total?.get(a)?.takeIf { it.size >= 4 }?.let(f) ?: 0 } }
    Panel {
        // Le total et la période valent pour les trois onglets
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Figure(stringResource(R.string.tokens_new), if (d == null) "…" else short(sum(::fresh), locale), Modifier.weight(1f), MaterialTheme.typography.headlineMedium)
            Period(days) { days = it }
        }
        when {
            d == null -> Skeleton(4)
            d.agents.isEmpty() -> Text(stringResource(if (d.scanning) R.string.tokens_scan else R.string.tokens_none), color = MaterialTheme.colorScheme.onSurfaceVariant)
            view == "" -> {
                Bars(d.series, shown, d.agents, days > 30, locale) { only = if (only == it) "" else it }
                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                    Figure(stringResource(R.string.tokens_out), short(sum { it[3] }, locale), Modifier.weight(1f))
                    Figure(stringResource(R.string.tokens_cache), short(sum { it[2] }, locale), Modifier.weight(1f))
                }
            }
            view == "p" -> {
                val l = d.projects.filter { it.agent in shown }.grouped { it.slug }.take(20)
                for ((p, v) in l) Share(p.name.ifEmpty { stringResource(if (p.slug == FREE) R.string.no_project else R.string.outside) }, v, l.first().second, MaterialTheme.colorScheme.onSurfaceVariant, locale) {
                    if (p.slug.isEmpty()) Icon(painterResource(R.drawable.ic_folder), null, Modifier.size(24.dp), MaterialTheme.colorScheme.onSurfaceVariant) else ProjectLogo(vm, p.slug, 32.dp)
                }
            }
            else -> {
                val l = d.models.filter { it.agent in shown }.grouped { it.agent + "|" + it.model }
                for ((m, v) in l) Share(m.model.ifEmpty { stringResource(R.string.unknown) }, v, l.first().second, tint(m.agent), locale) { NamedLogo(m.agent, 22.dp) }
            }
        }
    }
    Text(stringResource(R.string.tokens_help), Modifier.padding(horizontal = 4.dp), color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
}

@Composable
private fun periodName(days: Int) = if (days == 365) stringResource(R.string.months_12) else stringResource(R.string.days_n, days)

@Composable
private fun Period(days: Int, onPick: (Int) -> Unit) = Box {
    var open by remember { mutableStateOf(false) }
    Pill(periodName(days), { open = true }, arrow = true)
    DropdownMenu(open, { open = false }, shape = RoundedCornerShape(20.dp)) {
        for (n in listOf(7, 30, 90, 365)) DropdownMenuItem({ Text(periodName(n), fontWeight = if (n == days) FontWeight.SemiBold else null) }, { open = false; onPick(n) }, Modifier.semantics { selected = n == days })
    }
}

@Composable
private fun Figure(label: String, value: String, modifier: Modifier, style: TextStyle = MaterialTheme.typography.titleLarge) = Column(modifier) {
    Text(label, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    Text(value, style = style)
}

/** Part d'un projet ou d'un modèle. */
@Composable
private fun Share(name: String, v: Long, max: Long, color: Color, locale: Locale, icon: @Composable () -> Unit) = Row(Modifier.semantics(true) { }, Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
    Box(Modifier.size(32.dp), Alignment.Center) { icon() }
    Column(Modifier.weight(1f), Arrangement.spacedBy(6.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(name, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium)
            Text(short(v, locale), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
        }
        Box(Modifier.fillMaxWidth().height(4.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceContainerHighest)) {
            Box(Modifier.fillMaxHeight().fillMaxWidth((v.toFloat() / max).coerceIn(.01f, 1f)).background(color, CircleShape))
        }
    }
}

/** Barres empilées. Toucher ou glisser choisit un jour, détaillé au-dessus ; le tableau dit la même chose sans l'image. */
@Composable
private fun Bars(series: List<TokenDay>, agents: List<String>, all: List<String>, week: Boolean, locale: Locale, onOnly: (String) -> Unit) {
    if (series.isEmpty()) return
    var picked by remember(series.size, week) { mutableIntStateOf(series.indexOfLast { s -> agents.any { fresh(s.agents[it]) > 0 } }.coerceAtLeast(0)) }
    var table by rememberSaveable { mutableStateOf(false) }
    val full = remember(locale) { NumberFormat.getIntegerInstance(locale) }
    fun label(s: TokenDay, long: Boolean) = day(s.day, locale, if (week) (if (long) "dMMMM" else "dMMM") else "EEEdMMM")
    val one = series[picked.coerceIn(series.indices)]
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(if (week) stringResource(R.string.week_of, label(one, true)) else label(one, true), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        // Couleur, logo et chiffre du jour choisi ; à plusieurs, toucher une IA la montre seule
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (a in all) {
                val line: @Composable (Modifier) -> Unit = { m ->
                    Row(m, Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
                        Box(Modifier.size(10.dp).background(tint(a), CircleShape))
                        NamedLogo(a, 20.dp)
                        Text(short(fresh(one.agents[a]), locale), style = MaterialTheme.typography.titleSmall)
                    }
                }
                if (all.size == 1) line(Modifier) else {
                    val on = agents.size == 1 && a in agents
                    Surface({ onOnly(a) }, Modifier.semantics { selected = on }, shape = CircleShape, color = MaterialTheme.colorScheme.surfaceContainerHigh, border = if (on) BorderStroke(2.dp, MaterialTheme.colorScheme.primary) else null) {
                        line(Modifier.heightIn(min = 44.dp).padding(horizontal = 14.dp))
                    }
                }
            }
        }
    }
    val top = roundTop(series.maxOf { s -> agents.sumOf { fresh(s.agents[it]) } })
    val colors = agents.map { tint(it) }
    val grid = MaterialTheme.colorScheme.outlineVariant
    val band = MaterialTheme.colorScheme.surfaceContainerHighest
    val ink = MaterialTheme.typography.labelSmall.copy(MaterialTheme.colorScheme.onSurfaceVariant)
    val measure = rememberTextMeasurer()
    val name = stringResource(if (week) R.string.chart_week else R.string.chart_day)
    var width by remember { mutableIntStateOf(1) }
    val marks = listOf(0f, .5f, 1f).map { it to measure.measure(short((top * it).toLong(), locale), ink) }
    val left = marks.maxOf { it.second.size.width } + with(LocalDensity.current) { 8.dp.toPx() }
    fun at(x: Float) { picked = ((x - left) / (width - left).coerceAtLeast(1f) * series.size).toInt().coerceIn(series.indices) }
    Canvas(Modifier.fillMaxWidth().height(180.dp).semantics { contentDescription = name }
        .pointerInput(series.size, left) { detectTapGestures { at(it.x) } }
        .pointerInput(series.size, left) { detectHorizontalDragGestures { c, _ -> at(c.position.x) } }) {
        width = size.width.toInt().coerceAtLeast(1)
        val foot = ink.fontSize.toPx() * 1.8f
        val head = 8.dp.toPx()
        val h = size.height - foot - head
        val step = (size.width - left) / series.size
        val w = minOf(24.dp.toPx(), maxOf(2.dp.toPx(), step - 2.dp.toPx()))
        drawRoundRect(band, Offset(left + step * picked + minOf(0f, (step - w) / 2), head), Size(maxOf(step, w), h), CornerRadius(4.dp.toPx()))
        for ((k, t) in marks) {
            val y = head + h * (1 - k)
            drawLine(grid, Offset(left, y), Offset(size.width, y), 1.dp.toPx())
            drawText(t, topLeft = Offset(left - 8.dp.toPx() - t.size.width, y - t.size.height / 2))
        }
        for ((i, s) in series.withIndex()) {
            val on = agents.indices.filter { fresh(s.agents[agents[it]]) > 0 }
            var y = head + h
            for ((n, a) in on.withIndex()) {
                val tall = maxOf(1f, h * fresh(s.agents[agents[a]]) / top)
                val gap = if (n > 0) minOf(2.dp.toPx(), tall / 2) else 0f
                val r = if (n == on.lastIndex) CornerRadius(minOf(4.dp.toPx(), w / 2, tall)) else CornerRadius.Zero
                val x = left + step * i + (step - w) / 2
                drawPath(Path().apply { addRoundRect(RoundRect(Rect(x, y - tall, x + w, y - gap), topLeft = r, topRight = r)) }, colors[a])
                y -= tall
            }
        }
        // Premier et dernier jour, et ceux qui tiennent entre les deux
        val every = maxOf(1, Math.ceil(series.size / maxOf(1.0, ((size.width - left) / maxOf(72.dp.toPx(), measure.measure(day(series[0].day, locale, "dMMM"), ink).size.width * 1.7f)).toDouble())).toInt())
        for (i in series.indices step every) {
            val t = measure.measure(day(series[i].day, locale, "dMMM"), ink)
            val x = (left + step * i + step / 2 - t.size.width / 2).coerceAtLeast(left)
            if (x + t.size.width <= size.width) drawText(t, topLeft = Offset(x, size.height - t.size.height))
        }
    }
    Text(stringResource(if (table) R.string.hide_table else R.string.show_table), Modifier.clip(RoundedCornerShape(12.dp)).clickable { table = !table }.heightIn(min = 48.dp).wrapContentHeight().padding(horizontal = 4.dp),
        style = MaterialTheme.typography.labelLarge)
    if (table) Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        for (s in series.asReversed().filter { s -> agents.any { fresh(s.agents[it]) > 0 } }) Row(Modifier.semantics(true) { }, Arrangement.spacedBy(12.dp)) {
            Text(label(s, false), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Column(horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                for (a in agents) if (fresh(s.agents[a]) > 0) Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(full.format(fresh(s.agents[a])), style = MaterialTheme.typography.bodyMedium)
                    NamedLogo(a, 16.dp)
                }
            }
        }
    }
}
