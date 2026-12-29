package io.github.mrddream.blinkercode.ui

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*

/** Ce qui a changé dans le code d'un projet : relire, choisir, valider. */
@Composable
fun GitScreen(vm: AppViewModel) {
    val slug = vm.gitSlug
    var turn by remember { mutableIntStateOf(0) }
    var loaded by remember(slug) { mutableStateOf(false) }
    val info by produceState<GitInfo?>(null, slug, turn) { value = vm.git(slug); loaded = true }
    var skipped by rememberSaveable(slug) { mutableStateOf(emptyList<String>()) }
    var message by rememberSaveable(slug) { mutableStateOf("") }
    var push by rememberSaveable(slug) { mutableStateOf(false) }
    var open by rememberSaveable(slug) { mutableStateOf<String?>(null) }
    val g = info
    val paths = g?.changes.orEmpty().map { it.path }.filter { it !in skipped }
    Screen(vm, vm.projects?.firstOrNull { it.slug == slug }?.name ?: slug, null, {
        if (g?.repo == true) Text(listOfNotNull(g.branch, g.ahead.takeIf { it > 0 }?.let { "↑$it" }, g.behind.takeIf { it > 0 }?.let { "↓$it" }).joinToString(" · "),
            maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }, lead = { BackButton(vm::back) }, actions = { Round(rememberVectorPainter(Icons.Default.Refresh), stringResource(R.string.refresh), { turn++ }) }, footer = {
        if (g?.repo == true && g.changes.isNotEmpty()) Column(Modifier.padding(16.dp, 8.dp), Arrangement.spacedBy(8.dp)) {
            Field(message, { message = it.take(2000) }, Modifier.fillMaxWidth(), placeholder = stringResource(R.string.commit_message), maxLines = 4, trailingIcon = {
                IconButton({ vm.suggest(slug) { message = it } }, enabled = !vm.busy) { Icon(painterResource(R.drawable.ic_spark), stringResource(R.string.suggest)) }
            })
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                if (g.remote.isNotEmpty()) Row(Modifier.weight(1f).heightIn(min = 48.dp).toggleable(push, role = Role.Checkbox) { push = it }, Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
                    Checkbox(push, null)
                    Text(stringResource(R.string.push_too), style = MaterialTheme.typography.bodyMedium)
                }
                Button({ vm.commit(slug, message.trim(), paths, push && g.remote.isNotEmpty()) { message = ""; skipped = emptyList(); turn++ } }, Modifier.weight(1f).heightIn(min = 48.dp), !vm.busy && message.isNotBlank() && paths.isNotEmpty()) {
                    if (vm.busy) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 3.dp) else Text(pluralStringResource(R.plurals.commit_files, paths.size, paths.size), textAlign = TextAlign.Center)
                }
            }
        }
    }) {
        if (g == null) { if (!loaded) Skeleton(6, Modifier.padding(24.dp)); return@Screen }
        LazyColumn(contentPadding = PaddingValues(12.dp, 16.dp)) {
            if (!g.repo || g.changes.isEmpty()) item { Text(stringResource(if (g.repo) R.string.no_change else R.string.no_git), Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant) }
            items(g.changes, { it.path }) { c ->
                val on = c.path !in skipped
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).clickable { open = c.path }.heightIn(min = 56.dp).padding(end = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(on, { skipped = if (on) skipped + c.path else skipped - c.path })
                    Column(Modifier.weight(1f)) {
                        Text(c.path.substringAfterLast('/'), maxLines = 1, overflow = TextOverflow.MiddleEllipsis, style = MaterialTheme.typography.bodyLarge)
                        val dir = c.path.substringBeforeLast('/', "")
                        Text(listOfNotNull(stringResource(when (c.kind) { "A" -> R.string.git_new; "D" -> R.string.git_deleted; "R" -> R.string.git_renamed; else -> R.string.git_changed }), dir.ifEmpty { null }).joinToString(" · "),
                            maxLines = 1, overflow = TextOverflow.MiddleEllipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Spacer(Modifier.width(8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) { PlusMinus(c.add, c.del) }
                }
            }
            if (g.log.isNotEmpty()) item { Text(stringResource(R.string.last_commits), Modifier.padding(16.dp, 20.dp, 16.dp, 6.dp), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            items(g.log, { "c" + it.hash }) { c ->
                Column(Modifier.fillMaxWidth().padding(16.dp, 8.dp)) {
                    Text(c.msg, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium)
                    Text("${c.hash} · ${ago(c.at.toDoubleOrNull() ?: 0.0)}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
    open?.let { path ->
        Sheet(path.substringAfterLast('/'), { open = null }) {
            val got by produceState<Pair<String?, String>?>(null, path) { value = vm.diff(slug, path) }
            Text(path, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            val t = got?.first
            if (t == null) { if (got == null) Skeleton(6) else Text(got!!.second, color = MaterialTheme.colorScheme.onSurfaceVariant) } else {
                // L'en-tête de Git ne dit rien de plus que le nom du fichier
                val body = remember(t) { t.lines().dropWhile { !it.startsWith("@@") }.ifEmpty { t.lines() } }
                CodeBlock(body.take(1500).joinToString("\n").take(100_000), lang = "diff", copy = true)
                if (body.size > 1500) Text(stringResource(R.string.diff_cut), color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}
