package io.github.mrddream.blinkercode.ui

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*

/** Réponses en cours, gardées si l'écran tourne ou si l'on change d'application. */
private val Answers = listSaver<List<FormAnswer>, Any>({ l -> l.flatMap { listOf(it.options.joinToString(","), it.text) } },
    { l -> l.chunked(2).map { (o, t) -> FormAnswer((o as String).split(",").filter(String::isNotEmpty).map(String::toInt), t as String) } })

/** Questions à choix de l'agent, une par une : cocher, écrire autre chose, passer ou revenir, puis tout envoyer. */
@Composable
fun FormCard(vm: AppViewModel, target: ChatTarget, form: AgentForm) = Surface(
    Modifier.fillMaxWidth().padding(12.dp, 8.dp), RoundedCornerShape(28.dp), MaterialTheme.colorScheme.surfaceContainerLow,
    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant), shadowElevation = 6.dp,
) {
    val colors = MaterialTheme.colorScheme
    var at by rememberSaveable(form.id) { mutableIntStateOf(0) }
    var answers by rememberSaveable(form.id, stateSaver = Answers) { mutableStateOf(form.questions.map { FormAnswer() }) }
    val q = form.questions.getOrNull(at) ?: return@Surface
    val a = answers[at]
    val last = at == form.questions.lastIndex
    fun set(x: FormAnswer) { answers = answers.mapIndexed { i, old -> if (i == at) x else old } }
    fun go() { if (last) vm.answerForm(target, form, answers.map { it.copy(text = it.text.trim()) }) else at++ }
    Column(Modifier.padding(16.dp, 10.dp, 16.dp, 16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            val total = form.step.getOrNull(1) ?: form.questions.size
            if (form.questions.size > 1) IconButton({ at-- }, enabled = at > 0) { Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, stringResource(R.string.previous)) }
            if (total > 1) Text(stringResource(R.string.form_step, form.step.firstOrNull() ?: (at + 1), total), Modifier.padding(horizontal = 4.dp).semantics { liveRegion = LiveRegionMode.Polite }, colors.onSurfaceVariant, style = MaterialTheme.typography.titleSmall)
            if (form.questions.size > 1) IconButton({ at++ }, enabled = !last) { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, stringResource(R.string.next)) }
            if (total == 1) Text(stringResource(R.string.form_title, agentName(target.agent)), Modifier.padding(start = 4.dp), colors.onSurfaceVariant, style = MaterialTheme.typography.titleSmall)
            Spacer(Modifier.weight(1f))
            // Fermer : l'agent en est averti, sauf s'il n'attend pas
            IconButton({ if (form.reply) vm.dropForm(target, form) else vm.key(target, "Escape") }, enabled = !vm.busy) { Icon(Icons.Default.Close, stringResource(R.string.cancel_question)) }
        }
        Column(Modifier.heightIn(max = (LocalConfiguration.current.screenHeightDp * .5f).dp).weight(1f, false).verticalScroll(remember(at) { ScrollState(0) })) {
            Text(q.question, Modifier.padding(4.dp, 4.dp, 4.dp, 10.dp).semantics { heading() }, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            q.options.forEachIndexed { i, o ->
                val on = i in a.options
                Line(on, q.multi, { set(if (q.multi) a.copy(options = if (on) a.options - i else (a.options + i).sorted()) else FormAnswer(if (on) emptyList() else listOf(i))) }) {
                    Text(o.label, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium)
                    if (o.description.isNotEmpty()) Text(o.description, color = colors.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
                    if (on && o.preview.isNotEmpty()) CodeBlock(o.preview, Modifier.padding(top = 6.dp))
                }
                HorizontalDivider(Modifier.padding(horizontal = 4.dp), color = colors.outlineVariant)
            }
            val other = stringResource(R.string.form_other)
            val speak = rememberDictation { said -> set(FormAnswer(if (q.multi) a.options else emptyList(), listOf(a.text.trimEnd(), said).filter(String::isNotEmpty).joinToString(" ").take(1000))) }
            Line(a.text.isNotEmpty(), q.multi, null, speak?.let { go -> { IconButton(go) { Icon(painterResource(R.drawable.ic_mic), stringResource(R.string.dictate), Modifier.size(22.dp), colors.onSurfaceVariant) } } }) {
                BasicTextField(a.text, { v -> set(FormAnswer(if (q.multi || v.isEmpty()) a.options else emptyList(), v.take(1000))) }, Modifier.fillMaxWidth().padding(vertical = 6.dp),
                    textStyle = MaterialTheme.typography.bodyLarge.copy(color = colors.onSurface), cursorBrush = SolidColor(colors.onSurface), maxLines = 5,
                    keyboardOptions = KeyboardOptions(KeyboardCapitalization.Sentences),
                    decorationBox = { field -> Box { if (a.text.isEmpty()) Text(other, color = colors.onSurfaceVariant, style = MaterialTheme.typography.bodyLarge); field() } })
            }
        }
        val count = a.options.size + if (a.text.isNotBlank()) 1 else 0
        if (q.multi) Text(pluralStringResource(R.plurals.form_count, count, count), Modifier.padding(4.dp, 8.dp, 4.dp, 0.dp), colors.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
        Row(Modifier.fillMaxWidth().padding(top = 12.dp), Arrangement.spacedBy(10.dp)) {
            val some = answers.any { !it.empty }
            if (form.questions.size > 1) FilledTonalButton({ set(FormAnswer()); go() }, Modifier.weight(1f).heightIn(min = 48.dp), !vm.busy && (!last || answers.dropLast(1).any { !it.empty }),
                colors = ButtonDefaults.filledTonalButtonColors(colors.surfaceContainerHighest, colors.onSurface)) { Text(stringResource(R.string.form_skip)) }
            val more = !last || form.step.size == 2 && form.step[0] < form.step[1]
            Button({ go() }, Modifier.weight(1f).heightIn(min = 48.dp), !vm.busy && !a.empty && some) { Text(stringResource(if (more) R.string.next else R.string.send)) }
        }
    }
}

@Composable
private fun Line(on: Boolean, multi: Boolean, onClick: (() -> Unit)?, tail: (@Composable () -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) = Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).then(if (onClick != null) Modifier.toggleable(on, role = if (multi) Role.Checkbox else Role.RadioButton) { onClick() } else Modifier)
        .heightIn(min = 52.dp).padding(4.dp, 10.dp), Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
) {
    if (multi) Checkbox(on, null, Modifier.size(24.dp)) else RadioButton(on, null, Modifier.size(24.dp))
    Column(Modifier.weight(1f), content = content)
    tail?.invoke()
}
