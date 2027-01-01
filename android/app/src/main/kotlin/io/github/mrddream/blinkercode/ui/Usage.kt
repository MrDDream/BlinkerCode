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

/** Couleur d'une jauge : neutre, puis orange à 75 %, rouge à 90 %. */
@Composable
private fun level(used: Double) = if (used >= 90) MaterialTheme.colorScheme.error else if (used >= 75) Color(0xFFE08A00) else MaterialTheme.colorScheme.primary

@Composable
private fun Bar(label: String, used: Double, hint: String) = Column(Modifier.fillMaxWidth(), Arrangement.spacedBy(6.dp)) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
        Text(stringResource(R.string.used_pct, used.toInt()), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    Box(Modifier.fillMaxWidth().height(8.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceContainerHighest)) {
        Box(Modifier.fillMaxHeight().fillMaxWidth((used / 100).toFloat().coerceIn(0f, 1f)).background(level(used), CircleShape))
    }
    if (hint.isNotEmpty()) Text(hint, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun reset(l: Limit): String {
    val at = l.resets_at ?: return ""
    val ms = (at * 1000).toLong()
    val flags = android.text.format.DateUtils.FORMAT_SHOW_TIME or if (at - System.currentTimeMillis() / 1000.0 > 86_400) android.text.format.DateUtils.FORMAT_SHOW_WEEKDAY or android.text.format.DateUtils.FORMAT_SHOW_DATE or android.text.format.DateUtils.FORMAT_ABBREV_ALL else 0
    return stringResource(R.string.resets, android.text.format.DateUtils.formatDateTime(LocalContext.current, ms, flags))
}

@Composable
private fun Limits(u: Usage?) {
    if (u == null || u.limits.isEmpty()) Text(u?.error?.ifEmpty { null } ?: stringResource(R.string.no_usage), color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
    else for (l in u.limits.map { it.now() }) Bar(l.label, l.used, reset(l))
}

/** Quotas de chaque agent. */
@Composable
fun UsageScreen(vm: AppViewModel, onMenu: (() -> Unit)?) = Screen(vm, stringResource(R.string.usage), onMenu) {
    WhileVisible("usage") { while (true) { vm.loadUsage(); delay(60_000) } }
    Offline(vm.offline)
    var history by rememberSaveable { mutableStateOf(false) }
    Box(Modifier.padding(16.dp, 16.dp, 16.dp, 0.dp)) {
        Segments(listOf("" to stringResource(R.string.limits), "h" to stringResource(R.string.tokens)), if (history) "h" else "") { history = it == "h" }
    }
    if (history) Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp, 12.dp, 16.dp, 16.dp)) { TokenHistory(vm) }
    else LazyColumn(contentPadding = PaddingValues(16.dp, 12.dp, 16.dp, 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        items(vm.agents, { it.id }) { a ->
            val u = vm.usages[a.id]
            Panel {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                    NamedLogo(a.id, 28.dp)
                    Spacer(Modifier.weight(1f))
                    if (!u?.plan.isNullOrEmpty()) Text(u.plan.replaceFirstChar(Char::uppercase), color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.labelLarge)
                }
                Limits(u)
                if (u != null && u.updated > 0) Text(stringResource(R.string.updated, ago(u.updated)), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

/** Bouton de l'en-tête : quota de l'agent en anneau. */
@Composable
fun QuotaRing(vm: AppViewModel, agent: String, onClick: () -> Unit) {
    val used = vm.usages[agent]?.main()?.used
    val track = MaterialTheme.colorScheme.surfaceContainerHighest
    val color = level(used ?: 0.0)
    val label = stringResource(R.string.usage) + (used?.let { " : ${it.toInt()} %" } ?: "")
    Surface(onClick, Modifier.size(48.dp).semantics { contentDescription = label }, shape = PairStart, color = MaterialTheme.colorScheme.surfaceContainerLow) {
        Box(contentAlignment = Alignment.Center) {
            Canvas(Modifier.size(30.dp)) {
                val w = 3.dp.toPx()
                val box = Size(size.width - w, size.height - w)
                drawArc(track, 0f, 360f, false, Offset(w / 2, w / 2), box, style = Stroke(w))
                if (used != null) drawArc(color, -90f, (used * 3.6).toFloat().coerceIn(0f, 360f), false, Offset(w / 2, w / 2), box, style = Stroke(w, cap = StrokeCap.Round))
            }
            Text(used?.toInt()?.toString() ?: "–", Modifier.clearAndSetSemantics {}, fontSize = 10.sp, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
fun QuotaSheet(vm: AppViewModel, target: ChatTarget, st: ChatState?, onClose: () -> Unit) = Sheet(agentName(target.agent), onClose) {
    LaunchedEffect(target.agent) { vm.loadUsage() }
    st?.context?.let { Bar(stringResource(R.string.context), it.used, "") }
    Limits(vm.usages[target.agent])
    TextButton({ onClose(); vm.tab = Tab.Usage }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.all_usage)) }
}
