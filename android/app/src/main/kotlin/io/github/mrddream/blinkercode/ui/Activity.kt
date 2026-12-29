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
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*
import kotlinx.coroutines.delay

private val Orange = Color(0xFFD97757)

@Composable
fun plusColor() = if (MaterialTheme.colorScheme.surface.red < .5f) Color(0xFF7EDB9A) else Color(0xFF1B7A3A)

@Composable
fun PlusMinus(add: Int, del: Int) {
    if (add > 0) Text("+$add", color = plusColor(), style = MaterialTheme.typography.bodyMedium)
    if (del > 0) Text("−$del", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
}

@Composable
private fun partText(p: Part): String = when (p.action) {
    "edit" -> when (p.count) { 1 -> stringResource(R.string.edited_1, p.names[0]); 2 -> stringResource(R.string.edited_2, p.names[0], p.names[1]); else -> pluralStringResource(R.plurals.did_edit, p.count, p.count) }
    "create" -> when (p.count) { 1 -> stringResource(R.string.created_1, p.names[0]); 2 -> stringResource(R.string.created_2, p.names[0], p.names[1]); else -> pluralStringResource(R.plurals.did_create, p.count, p.count) }
    "run" -> pluralStringResource(R.plurals.did_run, p.count, p.count)
    "read" -> pluralStringResource(R.plurals.did_read, p.count, p.count)
    "search" -> pluralStringResource(R.plurals.did_search, p.count, p.count)
    "web" -> pluralStringResource(R.plurals.did_web, p.count, p.count)
    "agent" -> pluralStringResource(R.plurals.did_agent, p.count, p.count)
    else -> if (p.count == 1) stringResource(R.string.used_1, p.names.firstOrNull().orEmpty()) else pluralStringResource(R.plurals.did_other, p.count, p.count)
}

@Composable
private fun actionIcon(action: String) = painterResource(when (action) {
    "edit" -> R.drawable.ic_edit; "create" -> R.drawable.ic_create; "run" -> R.drawable.ic_term; "read" -> R.drawable.ic_file; "search" -> R.drawable.ic_find
    "web" -> R.drawable.ic_globe; "agent" -> R.drawable.ic_delegate; else -> R.drawable.ic_spark
})

/** Une suite d'actions sur une ligne grise ; touchée, elle montre chacune. */
@Composable
fun Tools(vm: AppViewModel, calls: List<Message>) {
    var open by rememberSaveable { mutableStateOf(false) }
    val s = remember(calls) { summary(calls) }
    val grey = MaterialTheme.colorScheme.onSurfaceVariant
    val parts = s.parts.map { partText(it) }
    val failed = if (s.failed > 0) ", " + pluralStringResource(R.plurals.failed, s.failed, s.failed) else ""
    val line = (s.title ?: parts.mapIndexed { i, x -> if (i == 0) x else x.replaceFirstChar(Char::lowercase) }.joinToString(", ")) + failed
    Column(Modifier.fillMaxWidth().animateContentSize()) {
        Row(Modifier.clip(RoundedCornerShape(10.dp)).clickable { open = !open }.heightIn(min = 36.dp).padding(vertical = 4.dp), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
            Text(line, Modifier.weight(1f, false), grey, maxLines = if (open) 6 else 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
            PlusMinus(s.add, s.del)
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, Modifier.size(20.dp).rotate(if (open) 90f else 0f), grey)
        }
        if (open) Column(Modifier.padding(start = 2.dp, top = 6.dp).drawBehind { drawLine(grey.copy(alpha = .3f), Offset(0f, 0f), Offset(0f, size.height), 2.dp.toPx()) }.padding(start = 16.dp), Arrangement.spacedBy(12.dp)) {
            for (c in calls) Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                val tint = if (c.error) MaterialTheme.colorScheme.error else grey
                Icon(actionIcon(c.action), null, Modifier.padding(top = 1.dp).size(18.dp), tint)
                Column(Modifier.weight(1f)) {
                    if (c.desc.isNotEmpty() || c.detail.isEmpty()) Text(c.desc.ifEmpty { c.text }, style = MaterialTheme.typography.bodyMedium)
                    val detail = c.shownDetail
                    if (detail.isNotEmpty()) Text(detail, color = tint, style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace)
                }
                PlusMinus(c.add, c.del)
            }
        }
        val shots = remember(calls) { calls.flatMap { it.images } }
        if (shots.isNotEmpty()) Row(Modifier.padding(top = 6.dp).horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
            for (f in shots) Remote(vm, f, 112.dp)
        }
    }
}

/** Quatre points qui tournent : l'agent travaille. */
@Composable
fun Dots(size: Int = 18) {
    val t = rememberInfiniteTransition(label = "")
    val turn by t.animateFloat(0f, 360f, infiniteRepeatable(tween(2400, easing = FastOutSlowInEasing)), label = "")
    val beat by t.animateFloat(0f, 1f, infiniteRepeatable(tween(1200, easing = LinearEasing)), label = "")
    Canvas(Modifier.size(size.dp).rotate(turn)) {
        val r = this.size.minDimension * .19f
        for ((i, o) in listOf(Offset(r, r), Offset(this.size.width - r, r), Offset(this.size.width - r, this.size.height - r), Offset(r, this.size.height - r)).withIndex()) {
            val phase = ((beat + i * .25f) % 1f).let { if (it < .5f) it * 2 else (1 - it) * 2 }
            drawCircle(Orange.copy(alpha = .4f + .6f * phase), r, o)
        }
    }
}

/** Dernière ligne du fil pendant le travail : ce que l'agent fait, et depuis combien de temps. */
@Composable
fun LiveLine(d: Doing?, elapsedAtReceipt: Long?) {
    val file = d?.detail?.substringAfterLast('/').orEmpty()
    val text = if (d == null) stringResource(R.string.l_think) else d.desc.ifEmpty {
        when (d.kind) {
            "think" -> stringResource(R.string.l_think)
            "edit" -> stringResource(R.string.l_edit, file)
            "create" -> stringResource(R.string.l_create, file)
            "run" -> stringResource(R.string.l_run, d.detail)
            "read" -> stringResource(R.string.l_read, file)
            "search" -> stringResource(R.string.l_search)
            "web" -> stringResource(R.string.l_web)
            "agent" -> stringResource(R.string.l_agent)
            else -> stringResource(R.string.l_use, d.text)
        }
    }
    // Repart du temps donné par le serveur : l'horloge du téléphone peut être décalée
    val turn = d?.turn
    val since by produceState(elapsedAtReceipt, turn, elapsedAtReceipt == null) {
        val base = elapsedAtReceipt ?: return@produceState
        val t0 = System.nanoTime()
        while (true) { value = base + (System.nanoTime() - t0) / 1_000_000_000; delay(1_000) }
    }
    Row(Modifier.fillMaxWidth().heightIn(min = 36.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
        Dots()
        Text(text, Modifier.weight(1f, false).semantics { liveRegion = LiveRegionMode.Polite }, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
        since?.let { Text(clock(it), Modifier.clearAndSetSemantics {}, MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium) }
    }
}

/** Journal d'une tâche de fond, avec les mêmes lignes que dans une conversation. */
@Composable
fun TaskSheet(vm: AppViewModel, id: String, onClose: () -> Unit) {
    var tk by remember { mutableStateOf<TaskState?>(null) }
    WhileVisible(id) { do { tk = vm.task(id) ?: tk; delay(2_500) } while (tk == null || tk?.status == "running") }
    val t = tk
    Sheet(t?.title?.ifEmpty { null } ?: t?.prompt?.lineSequence()?.firstOrNull()?.take(60) ?: "…", onClose) {
        if (t == null) return@Sheet Skeleton(4, Modifier.padding(vertical = 20.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            StatusChip(t.status)
            Text(listOf(t.name, if (t.agent.isEmpty()) stringResource(R.string.command) else agentName(t.agent), clock(((t.finished ?: (System.currentTimeMillis() / 1000.0)) - t.started).toLong())).joinToString(" · "),
                color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
        }
        CodeBlock(t.prompt, wrap = true)
        val rows = remember(t.events, t.result) {
            chatRows(t.events.filter { it.k != "text" || it.t.trim() != t.result?.text?.trim() }.map {
                if (it.k == "tool") Message("tool", it.name, it.detail, kind = it.kind, desc = it.desc, add = it.add, del = it.del, paths = it.paths) else Message(if (it.k == "out") "out" else "assistant", it.t)
            })
        }
        for (r in rows) when (r) {
            is ChatRow.Tools -> Tools(vm, r.calls)
            is ChatRow.Reply -> if (t.agent.isEmpty()) CodeBlock(r.text, wrap = true) else MarkdownText(r.text)
            else -> Unit
        }
        if (t.status == "running") LiveLine(null, null)
        t.result?.text?.ifBlank { null }?.let { MarkdownText(it) }
    }
}

@Composable
fun StatusChip(status: String) {
    val c = MaterialTheme.colorScheme
    val (label, bg, fg) = when (status) {
        "running" -> Triple(R.string.d_running, c.surfaceContainerHigh, c.onSurface)
        "ok" -> Triple(R.string.d_done, plusColor().copy(alpha = .16f), plusColor())
        "skipped" -> Triple(R.string.skipped, c.tertiaryContainer, c.onTertiaryContainer)
        "missed" -> Triple(R.string.missed, c.tertiaryContainer, c.onTertiaryContainer)
        else -> Triple(R.string.d_error, c.errorContainer, c.onErrorContainer)
    }
    Row(Modifier.background(bg, CircleShape).padding(10.dp, 4.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically) {
        if (status == "running") Dots(10)
        Text(stringResource(label), color = fg, maxLines = 1, style = MaterialTheme.typography.labelMedium)
    }
}
