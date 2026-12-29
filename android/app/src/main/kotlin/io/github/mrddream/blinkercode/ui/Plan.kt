package io.github.mrddream.blinkercode.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.answer
import io.github.mrddream.blinkercode.data.ChatState
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Menu
import io.github.mrddream.blinkercode.data.Plan
import io.github.mrddream.blinkercode.key

/** Plan proposé par l'agent : son début, le plan entier à la demande, puis approuver ou dire ce qu'il faut changer. */
@Composable
fun PlanCard(vm: AppViewModel, target: ChatTarget, st: ChatState, menu: Menu, plan: Plan) = Surface(
    Modifier.fillMaxWidth().padding(12.dp, 4.dp, 12.dp, 8.dp), RoundedCornerShape(28.dp), MaterialTheme.colorScheme.surfaceContainerLow,
    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant), shadowElevation = 6.dp,
) {
    val colors = MaterialTheme.colorScheme
    var more by rememberSaveable(menu.id) { mutableStateOf(false) }
    var full by rememberSaveable(menu.id) { mutableStateOf(false) }
    var edit by rememberSaveable(menu.id) { mutableStateOf(false) }
    var text by rememberSaveable(menu.id) { mutableStateOf("") }
    // Tout doit rester accessible sur un petit écran, clavier ouvert compris
    Column(Modifier.heightIn(max = (LocalConfiguration.current.screenHeightDp * .72f).dp).verticalScroll(rememberScrollState()).padding(16.dp), Arrangement.spacedBy(12.dp)) {
        Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
            Box(Modifier.size(40.dp).background(colors.surfaceContainerHigh, RoundedCornerShape(12.dp)), Alignment.Center) { Icon(painterResource(R.drawable.ic_mode_plan), null, Modifier.size(22.dp)) }
            Text(stringResource(R.string.plan_ready, agentName(target.agent)), Modifier.weight(1f).semantics { heading(); liveRegion = LiveRegionMode.Assertive }, style = MaterialTheme.typography.titleMedium)
            IconButton({ vm.key(target, "Escape") }, enabled = !vm.busy) { Icon(Icons.Default.Close, stringResource(R.string.cancel_question)) }
        }
        if (plan.text.isEmpty()) {
            Text(stringResource(R.string.plan_unread), color = colors.onSurfaceVariant)
            CodeBlock(st.screen, wrap = true)
        } else {
            Box(if (more) Modifier else Modifier.heightIn(max = if (edit) 72.dp else 180.dp).clipToBounds()) {
                MarkdownText(plan.text)
                if (!more) Box(Modifier.matchParentSize().background(Brush.verticalGradient(.6f to Color.Transparent, 1f to colors.surfaceContainerLow)))
            }
            Column {
                Link(stringResource(if (more) R.string.plan_less else R.string.plan_more), if (more) Icons.Default.KeyboardArrowUp else Icons.Default.KeyboardArrowDown) { more = !more }
                Link(stringResource(R.string.plan_open), Icons.AutoMirrored.Filled.KeyboardArrowRight) { full = true }
            }
        }
        val wide = Modifier.fillMaxWidth().heightIn(min = 48.dp)
        val quiet = ButtonDefaults.filledTonalButtonColors(colors.surfaceContainerHighest, colors.onSurface)
        // Pendant qu'on écrit, le champ prend la place des choix : clavier ouvert, tout ne tiendrait pas
        if (edit) {
            val focus = remember { FocusRequester() }
            LaunchedEffect(Unit) { focus.requestFocus() }
            OutlinedTextField(text, { text = it.take(8000) }, Modifier.fillMaxWidth().focusRequester(focus), label = { Text(stringResource(R.string.plan_change)) }, minLines = 2, maxLines = 6,
                shape = RoundedCornerShape(16.dp), keyboardOptions = KeyboardOptions(KeyboardCapitalization.Sentences))
            Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(10.dp)) {
                FilledTonalButton({ edit = false }, Modifier.weight(1f).heightIn(min = 48.dp), colors = quiet) { Text(stringResource(R.string.back)) }
                Button({ vm.answer(target, menu.id, plan.change, text.trim()) }, Modifier.weight(1f).heightIn(min = 48.dp), !vm.busy && text.isNotBlank()) { Text(stringResource(R.string.send)) }
            }
        } else menu.options.forEachIndexed { i, o ->
            val go = { if (i == plan.change) edit = true else vm.answer(target, menu.id, i) }
            if (i == 0) Button(go, wide, !vm.busy) { Text(o) } else FilledTonalButton(go, wide, !vm.busy, colors = quiet) { Text(o) }
        }
    }
    if (full) Sheet(stringResource(R.string.plan_title), { full = false }) { MarkdownText(plan.text, Modifier.fillMaxWidth()) }
}

@Composable
private fun Link(text: String, icon: ImageVector, onClick: () -> Unit) = TextButton(onClick) {
    val quiet = MaterialTheme.colorScheme.onSurfaceVariant
    Text(text, color = quiet)
    Icon(icon, null, Modifier.padding(start = 4.dp).size(20.dp), quiet)
}
