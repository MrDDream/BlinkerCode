package io.github.mrddream.blinkercode.ui

import android.content.ActivityNotFoundException
import android.content.Intent
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.core.net.toUri
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*
import kotlinx.coroutines.delay

/** Applications de Coolify ou Dokploy : leur état, leurs déploiements, leurs journaux. */
@Composable
fun DeploysScreen(vm: AppViewModel) {
    var turn by remember { mutableIntStateOf(0) }
    var loaded by remember { mutableStateOf(false) }
    val apps by produceState<List<DeployApp>?>(null, turn) { vm.deployApps(turn > 0)?.let { value = it }; loaded = true }
    var query by rememberSaveable { mutableStateOf("") }
    var open by rememberSaveable { mutableStateOf<String?>(null) }
    Screen(vm, stringResource(R.string.deploys), null, lead = { BackButton(vm::back) }, actions = { Round(rememberVectorPainter(Icons.Default.Refresh), stringResource(R.string.refresh), { turn++ }) }) {
        Offline(vm.offline)
        val all = apps
        if (all == null) {
            if (!loaded) Skeleton(8, Modifier.padding(24.dp)) else Text(stringResource(R.string.deploys_failed), Modifier.padding(24.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            return@Screen
        }
        if (all.size > 8) SearchField(query, { query = it }, stringResource(R.string.search), Modifier.fillMaxWidth().padding(16.dp, 16.dp, 16.dp, 0.dp))
        val list = all.filter { it.name.contains(query.trim(), true) }.sortedWith(compareBy({ it.running }, { it.name.lowercase() }))
        if (list.isEmpty()) Text(stringResource(if (all.isEmpty()) R.string.deploys_none else R.string.no_result), Modifier.padding(24.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        LazyColumn(contentPadding = PaddingValues(12.dp, 12.dp)) {
            items(list, { it.uuid }) { a -> Entry(a.name, listOf(appState(a), sites(a.fqdn).firstOrNull()?.substringAfter("://") ?: a.source).filter(String::isNotEmpty).joinToString(" · "), { open = a.uuid }) { AppDot(a) } }
        }
    }
    apps?.firstOrNull { it.uuid == open }?.let { a -> AppSheet(vm, a, { turn++ }) { open = null } }
}

@Composable
private fun appState(a: DeployApp) = when {
    a.status.startsWith("running") && a.status.endsWith("unhealthy") -> stringResource(R.string.app_unhealthy)
    a.running -> stringResource(R.string.app_running)
    a.status.startsWith("exited") || a.status.startsWith("stopped") -> stringResource(R.string.app_stopped)
    else -> a.status
}

@Composable
private fun AppDot(a: DeployApp) = Box(Modifier.size(12.dp).background(when {
    a.running && !a.status.endsWith("unhealthy") -> Color(0xFF2E9E57)
    a.running || a.status.startsWith("restarting") || a.status.startsWith("starting") -> Color(0xFFE08A00)
    else -> MaterialTheme.colorScheme.error
}, CircleShape))

@Composable
private fun AppSheet(vm: AppViewModel, a: DeployApp, onChange: () -> Unit, onClose: () -> Unit) {
    var logs by rememberSaveable { mutableStateOf(false) }
    var ask by rememberSaveable { mutableStateOf("") }
    var turn by remember { mutableIntStateOf(0) }
    Sheet(a.name, onClose, if (logs) ({ logs = false }) else null) {
        if (logs) {
            var ready by remember { mutableStateOf(false) }
            val text by produceState<String?>(null) { value = vm.deployLogs(a.uuid); ready = true }
            val t = text
            if (t == null) { if (!ready) Skeleton(8) } else CodeBlock(t.trim().lines().takeLast(200).joinToString("\n").ifEmpty { stringResource(R.string.no_logs) }, lang = stringResource(R.string.logs), copy = true)
            return@Sheet
        }
        Row(Modifier.padding(horizontal = 4.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) { AppDot(a); Text(listOf(appState(a), a.source).filter(String::isNotEmpty).joinToString(" · "), style = MaterialTheme.typography.bodyMedium) }
        val context = LocalContext.current
        for (url in sites(a.fqdn)) Entry(url.substringAfter("://"), "", { try { context.startActivity(Intent(Intent.ACTION_VIEW, url.toUri())) } catch (_: ActivityNotFoundException) { } }, tail = { Icon(painterResource(R.drawable.ic_open), stringResource(R.string.open_site), Modifier.size(20.dp)) }) {
            Icon(painterResource(R.drawable.ic_globe), null, Modifier.size(22.dp))
        }
        Row(Modifier.height(IntrinsicSize.Max), Arrangement.spacedBy(8.dp)) {
            Button({ ask = "deploy" }, Modifier.weight(1f).fillMaxHeight().heightIn(min = 48.dp), !vm.busy) { Text(stringResource(R.string.redeploy), textAlign = TextAlign.Center) }
            FilledTonalButton({ ask = "restart" }, Modifier.weight(1f).fillMaxHeight().heightIn(min = 48.dp), !vm.busy) { Text(stringResource(R.string.restart_app), textAlign = TextAlign.Center) }
        }
        TextButton({ logs = true }) { Text(stringResource(R.string.see_logs)) }
        SheetLabel(stringResource(R.string.deploys))
        var ready by remember { mutableStateOf(false) }
        val list by produceState<List<Deployment>?>(null, turn) {
            // Tant que l'un d'eux avance, on le suit
            while (true) {
                value = vm.deployments(a.uuid) ?: value
                ready = true
                if (value?.any { it.status in setOf("in_progress", "queued", "running") } != true) { if (turn > 0) onChange(); break }
                delay(4_000)
            }
        }
        val l = list
        if (l == null) { if (!ready) Skeleton(4) } else if (l.isEmpty()) Text(stringResource(R.string.no_deploy), color = MaterialTheme.colorScheme.onSurfaceVariant)
        for (d in l.orEmpty()) Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(d.label.ifEmpty { d.commit }, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium)
                Text(listOf(d.commit, isoSeconds(d.created)?.let { ago(it) }.orEmpty()).filter(String::isNotEmpty).joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Text(d.status_label.ifEmpty { d.status }, style = MaterialTheme.typography.labelLarge, color = when (d.status) { "finished", "done" -> plusColor(); "failed", "error" -> MaterialTheme.colorScheme.error; else -> MaterialTheme.colorScheme.onSurfaceVariant })
        }
    }
    if (ask.isNotEmpty()) Confirm(a.name, stringResource(if (ask == "deploy") R.string.redeploy_text else R.string.restart_app_text), stringResource(if (ask == "deploy") R.string.redeploy else R.string.restart_app), { ask = "" }) {
        val restart = ask == "restart"
        vm.deploy(a, restart) { turn++; onChange() }
    }
}
