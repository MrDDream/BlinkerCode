package io.github.mrddream.blinkercode.ui

import io.github.mrddream.blinkercode.*
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.offers
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Delegation

/** Sous-tâche dans le fil : son état, son résultat, et ce qu'on peut en faire. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun DelegationCard(vm: AppViewModel, target: ChatTarget, d: Delegation, inThread: Boolean = true) {
    var open by rememberSaveable(d.id) { mutableStateOf(false) }
    var review by remember { mutableStateOf(false) }
    val pending = d.status == "pending"
    Surface(Modifier.fillMaxWidth().animateContentSize(), MaterialTheme.shapes.extraLarge,
        if (pending) MaterialTheme.colorScheme.tertiaryContainer else MaterialTheme.colorScheme.surfaceContainerHigh) {
        Column(Modifier.clickable { open = !open }.padding(16.dp), Arrangement.spacedBy(8.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                AgentLogo(d.agent, 22.dp)
                Column(Modifier.weight(1f)) {
                    Text(if (pending) stringResource(R.string.wants_delegate, agentName(d.source), agentName(d.agent)) else stringResource(R.string.subtask, agentName(d.agent)),
                        style = MaterialTheme.typography.titleSmall)
                    Text(stringResource(when (d.status) { "pending" -> R.string.d_pending; "running" -> R.string.d_running; "done" -> R.string.d_done; else -> R.string.d_error }) +
                        d.work_branch?.let { " · " + stringResource(R.string.on_branch, it) }.orEmpty(), style = MaterialTheme.typography.bodySmall)
                }
                if (d.status == "running") CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
            }
            Text(d.prompt, maxLines = if (open) Int.MAX_VALUE else 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium)
            if (d.status == "running" && d.last.isNotEmpty()) Text(d.last, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
            if (!d.error.isNullOrEmpty()) Text(d.error, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
            if (d.result.isNotEmpty()) if (open) MarkdownText(d.result) else
                Text(d.result, maxLines = 4, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                val intro = stringResource(R.string.result_of, agentName(d.agent))
                when (d.status) {
                    "pending" -> Button({ review = true }) { Text(stringResource(R.string.review)) }
                    "running" -> OutlinedButton({ vm.stop(d) }, enabled = !vm.busy) { Text(stringResource(R.string.stop)) }
                    else -> {
                        // Même demandée par l'agent : il a pu rendre la main avant la fin
                        if (d.result.isNotEmpty()) FilledTonalButton({ vm.forward(target, d, intro) }) { Text(stringResource(R.string.send_to, agentName(target.agent))) }
                        if (inThread) TextButton({ vm.hide(d) }) { Text(stringResource(R.string.hide)) }
                    }
                }
            }
        }
    }
    if (review) ReviewSheet(vm, d) { review = false }
}

@Composable
private fun ReviewSheet(vm: AppViewModel, d: Delegation, onClose: () -> Unit) = Sheet(stringResource(R.string.wants_delegate, agentName(d.source), agentName(d.agent)), onClose) {
    var mode by remember { mutableStateOf(d.mode) }
    var isolated by remember { mutableStateOf(d.isolated) }
    CodeBlock(d.prompt, wrap = true) // consigne complète, telle qu'elle sera donnée
    Modes(d.modes, mode) { mode = it }
    Toggle(stringResource(R.string.isolated), stringResource(R.string.isolated_help), isolated) { isolated = it }
    Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(12.dp)) {
        OutlinedButton({ vm.refuse(d, onClose) }, Modifier.weight(1f), !vm.busy) { Text(stringResource(R.string.refuse)) }
        Button({ vm.approve(d, mode, isolated, onClose) }, Modifier.weight(1f), !vm.busy) { Text(stringResource(R.string.start)) }
    }
}

@Composable
fun DelegateSheet(vm: AppViewModel, target: ChatTarget, text: String, onClose: () -> Unit) = Sheet(stringResource(R.string.delegate_title), onClose) {
    var id by rememberSaveable { mutableStateOf(vm.agents.firstOrNull { it.id != target.agent }?.id ?: vm.agents.firstOrNull()?.id.orEmpty()) }
    val agent = vm.agents.firstOrNull { it.id == id } ?: return@Sheet
    var mode by rememberSaveable(id) { mutableStateOf(agent.report_mode.ifEmpty { agent.default_mode }) }
    var model by rememberSaveable(id) { mutableStateOf(vm.prefs.model(id)) }
    var models by remember { mutableStateOf(false) }
    var prompt by rememberSaveable { mutableStateOf(text) }
    var isolated by rememberSaveable { mutableStateOf(false) }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        for (a in vm.agents) Pill(agentName(a.id), { id = a.id }, selected = a.id == id)
    }
    Field(prompt, { prompt = it }, Modifier.fillMaxWidth(), label = stringResource(R.string.delegate_prompt),
        supportingText = stringResource(R.string.delegate_help), minLines = 3, maxLines = 10)
    if (agent.models.isNotEmpty()) Pill(modelText(agent, model), { models = true }, arrow = true, icon = painterResource(R.drawable.ic_model))
    if (models) ModelSheet(agent, model, { models = false }) { model = it }
    Modes(agent.modes, mode) { mode = it }
    Toggle(stringResource(R.string.isolated), stringResource(R.string.isolated_help), isolated) { isolated = it }
    Button({ vm.delegate(target, id, prompt.trim(), mode, isolated, model.takeIf(agent::offers).orEmpty(), onClose) }, Modifier.fillMaxWidth(), prompt.isNotBlank() && !vm.busy) { Text(stringResource(R.string.start)) }
}
