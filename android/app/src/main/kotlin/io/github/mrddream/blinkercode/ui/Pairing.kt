package io.github.mrddream.blinkercode.ui

import io.github.mrddream.blinkercode.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.R

@Composable
private fun Page(content: @Composable ColumnScope.() -> Unit) = Box(Modifier.fillMaxSize().safeDrawingPadding(), Alignment.TopCenter) {
    Column(Modifier.widthIn(max = 480.dp).fillMaxHeight().verticalScroll(rememberScrollState()).padding(24.dp),
        Arrangement.spacedBy(16.dp, Alignment.CenterVertically), Alignment.CenterHorizontally, content)
}

@Composable
private fun Title(text: String) =
    Text(text, Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineMedium, fontFamily = FontFamily.Serif, textAlign = TextAlign.Center)

@Composable
fun PairScreen(vm: AppViewModel) {
    var text by rememberSaveable { mutableStateOf("") }
    Page {
        Icon(painterResource(R.drawable.ic_foreground), null, Modifier.size(112.dp), MaterialTheme.colorScheme.secondary)
        Title(stringResource(R.string.pair_title))
        Text(stringResource(R.string.pair_intro), color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center)
        Column(Modifier.fillMaxWidth().padding(vertical = 8.dp), Arrangement.spacedBy(14.dp)) {
            for ((i, s) in listOf(R.string.pair_step1, R.string.pair_step2, R.string.pair_step3).withIndex()) Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Surface(Modifier.size(28.dp), MaterialTheme.shapes.extraLarge, MaterialTheme.colorScheme.primaryContainer) {
                    Box(contentAlignment = Alignment.Center) { Text("${i + 1}", style = MaterialTheme.typography.labelLarge) }
                }
                Text(stringResource(s), style = MaterialTheme.typography.bodyLarge)
            }
        }
        Field(text, { text = it }, Modifier.fillMaxWidth(), label = stringResource(R.string.pair_manual),
            placeholder = "blinkercode://pair?…", singleLine = true)
        Button({ vm.openLink(text) }, Modifier.fillMaxWidth(), enabled = text.isNotBlank()) { Text(stringResource(R.string.pair_continue)) }
    }
}

@Composable
fun PairConfirm(vm: AppViewModel) {
    val link = vm.link ?: return
    var name by rememberSaveable { mutableStateOf(vm.defaultName) }
    val pair = rememberLocalNetwork(vm) { vm.pair(name) }
    Page {
        Title(stringResource(R.string.pair_confirm))
        Text(link.hosts.joinToString("\n").ifEmpty { link.server.toString() }, fontFamily = FontFamily.Monospace, textAlign = TextAlign.Center)
        if (vm.cleartext) Text(stringResource(R.string.warn_cleartext), color = MaterialTheme.colorScheme.error)
        Field(name, { name = it.take(60) }, Modifier.fillMaxWidth(), label = stringResource(R.string.pair_name), singleLine = true)
        Button({ pair(link.server.host) }, Modifier.fillMaxWidth(), enabled = !vm.busy) { Text(stringResource(R.string.pair_do)) }
        TextButton(vm::dropLink, enabled = !vm.busy) { Text(stringResource(R.string.cancel)) }
    }
}

@Composable
fun WaitScreen(vm: AppViewModel) {
    WhileVisible("wait") { vm.waitApproval() }
    val code = vm.prefs.code
    Page {
        Title(stringResource(R.string.wait_title))
        Text(code.chunked(3).joinToString(" "), Modifier.semantics { contentDescription = code.toList().joinToString(" ") },
            fontFamily = FontFamily.Monospace, fontSize = 44.sp, color = MaterialTheme.colorScheme.primary)
        Text(stringResource(R.string.wait_text), textAlign = TextAlign.Center)
        LinearProgressIndicator(Modifier.fillMaxWidth())
        TextButton(vm::cancelPairing) { Text(stringResource(R.string.cancel)) }
    }
}
