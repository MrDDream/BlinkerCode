package io.github.mrddream.blinkercode.ui

import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.AppViewModel
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.runtime.produceState
import androidx.compose.material.icons.filled.Search
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.foundation.Image
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.os.Build
import android.widget.Toast
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.window.DialogWindowProvider
import androidx.compose.ui.platform.LocalView
import io.github.mrddream.blinkercode.data.Model
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.activity.compose.BackHandler
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import android.text.format.DateUtils
import androidx.compose.foundation.clickable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.runtime.remember
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.Agent
import io.github.mrddream.blinkercode.effortsOf
import io.github.mrddream.blinkercode.modelChoice
import io.github.mrddream.blinkercode.modelEffort
import io.github.mrddream.blinkercode.modelId
import io.github.mrddream.blinkercode.offers
import io.github.mrddream.blinkercode.data.FREE
import io.github.mrddream.blinkercode.data.Me
import io.github.mrddream.blinkercode.data.Mode

fun agentName(id: String) = when (id) {
    "claude" -> "Claude"
    "codex" -> "Codex"
    "antigravity" -> "Antigravity"
    else -> id.replaceFirstChar(Char::uppercase)
}

fun Context.copy(text: String) {
    getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText(null, text))
    // Android 13 et suivants confirment déjà la copie
    if (Build.VERSION.SDK_INT < 33) Toast.makeText(this, R.string.copied, Toast.LENGTH_SHORT).show()
}

fun Context.shareText(text: String) =
    startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), null))

@Composable
fun statusText(alive: Boolean, status: String) = stringResource(
    when {
        !alive -> R.string.status_closed
        status == "waiting" -> R.string.status_waiting
        status == "busy" -> R.string.status_busy
        status == "idle" -> R.string.status_idle
        else -> R.string.status_starting
    },
)

@Composable
fun StatusDot(alive: Boolean, status: String, modifier: Modifier = Modifier) {
    val color = when {
        !alive || status.isEmpty() -> MaterialTheme.colorScheme.outline
        status == "waiting" -> Color(0xFFE08A00)
        status == "busy" -> MaterialTheme.colorScheme.secondary
        else -> Color(0xFF2E9E57)
    }
    Box(modifier.size(10.dp).background(color, CircleShape))
}

/** Lance `block` tant que l'écran est visible ; arrêté en arrière-plan pour ne pas user la batterie. */
@Composable
fun WhileVisible(key: Any, block: suspend () -> Unit) {
    val owner = LocalLifecycleOwner.current
    LaunchedEffect(key, owner) { owner.repeatOnLifecycle(Lifecycle.State.STARTED) { block() } }
}

/** Lignes grises animées, le temps du chargement. */
@Composable
fun Skeleton(lines: Int, modifier: Modifier = Modifier) {
    val pulse by rememberInfiniteTransition(label = "").animateFloat(.35f, .9f, infiniteRepeatable(tween(800), RepeatMode.Reverse), label = "")
    Column(modifier.fillMaxWidth().alpha(pulse), Arrangement.spacedBy(14.dp)) {
        repeat(lines) {
            Box(Modifier.fillMaxWidth(listOf(.9f, .7f, .8f, .45f)[it % 4]).height(16.dp).background(MaterialTheme.colorScheme.surfaceContainerHighest, MaterialTheme.shapes.small))
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Sheet(title: String, onClose: () -> Unit, onBack: (() -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) =
    ModalBottomSheet(onClose, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        // Boutons Android du bas sur la couleur du panneau, sans voile par-dessus
        val window = (LocalView.current.parent as? DialogWindowProvider)?.window
        if (Build.VERSION.SDK_INT >= 29) SideEffect { window?.isNavigationBarContrastEnforced = false }
        Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 20.dp), Arrangement.spacedBy(12.dp)) {
            Box(Modifier.fillMaxWidth().padding(bottom = 4.dp), Alignment.Center) {
                // Panneau en plusieurs étapes : retour à la précédente
                Round(rememberVectorPainter(if (onBack != null) Icons.AutoMirrored.Filled.ArrowBack else Icons.Default.Close), stringResource(if (onBack != null) R.string.back else R.string.close), onBack ?: onClose,
                    Modifier.align(Alignment.CenterStart), color = MaterialTheme.colorScheme.surfaceContainerHigh)
                Text(title, Modifier.padding(horizontal = 56.dp).semantics { heading() }, style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center)
            }
            content()
        }
    }

@Composable
fun SheetLabel(text: String) = Text(text, Modifier.padding(top = 4.dp).semantics { heading() }, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)

/** Choix dans une liste : celui qui est retenu est sur une pastille grise. */
@Composable
fun Choice(label: String, selected: Boolean, hint: String = "", icon: (@Composable () -> Unit)? = null, next: Boolean = false, onClick: () -> Unit) = Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(28.dp)).background(if (selected) MaterialTheme.colorScheme.surfaceContainerHigh else Color.Transparent)
        .selectable(selected, role = Role.RadioButton, onClick = onClick).heightIn(min = 56.dp).padding(20.dp, 10.dp),
    Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
) {
    icon?.invoke()
    Column(Modifier.weight(1f)) {
        Text(label, style = MaterialTheme.typography.titleMedium)
        if (hint.isNotEmpty()) Text(hint, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    if (selected) Icon(Icons.Default.Check, null, Modifier.size(20.dp))
    if (next) Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, Modifier.size(22.dp), MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
fun effortName(id: String): String = when (id) {
    "none" -> stringResource(R.string.effort_none); "low" -> stringResource(R.string.effort_low); "medium" -> stringResource(R.string.effort_medium)
    "high" -> stringResource(R.string.effort_high); "xhigh" -> stringResource(R.string.effort_xhigh); "max" -> stringResource(R.string.effort_max)
    else -> id.replaceFirstChar(Char::uppercase)
}

/** « Opus 5.6 · Élevé ». `unset` et `level` : ce que l'agent annonce quand rien n'est choisi ici. */
@Composable
fun modelText(agent: Agent?, choice: String, unset: String = stringResource(R.string.model_default), level: String = ""): String {
    val id = modelId(choice)
    val effort = modelEffort(choice).ifEmpty { level }
    val name = if (id.isEmpty()) unset else agent?.models?.firstOrNull { it.id == id }?.label ?: id
    return if (effort.isEmpty()) name else "$name · ${effortName(effort)}"
}

/** Modèle, puis version, puis niveau d'effort : un écran chacun, toucher avance et le dernier choix valide.
 *  Une étape sans choix à faire est sautée. */
@Composable
fun ModelSheet(agent: Agent?, selected: String, onClose: () -> Unit, onPick: (String) -> Unit) {
    val start = selected.takeIf { agent?.offers(it) == true }.orEmpty()
    val nowId = modelId(start)
    val nowEffort = modelEffort(start)
    var group by rememberSaveable { mutableStateOf<String?>(null) }
    var id by rememberSaveable { mutableStateOf<String?>(null) }
    val models = agent?.models.orEmpty()
    val now = models.firstOrNull { it.id == nowId }
    val groups = models.groupBy { it.group }
    val split = groups.isNotEmpty() && "" !in groups
    val done = { x: String -> onPick(x); onClose() }
    val pick = { m: Model -> if (agent?.effortsOf(m.id).orEmpty().isEmpty()) done(m.id) else id = m.id }
    val back = { if (id != null) { id = null; if (groups[group]?.size == 1) group = null } else group = null }
    val m = models.firstOrNull { it.id == id }
    val g = groups[group]
    Sheet(m?.let { if (it.latest) stringResource(R.string.model_latest_of, it.label) else it.label.ifEmpty { it.id } } ?: group ?: stringResource(R.string.model), onClose, back.takeIf { m != null || g != null }) {
        BackHandler(m != null || g != null) { back() }
        when {
            m != null -> Column {
                SheetLabel(stringResource(R.string.effort))
                val auto = m.default_effort
                val on = nowEffort.takeIf { m.id == nowId }
                Choice(if (auto.isEmpty()) stringResource(R.string.effort_auto) else stringResource(R.string.effort_auto_is, effortName(auto).lowercase()), on == "") { done(m.id) }
                for (e in agent?.effortsOf(m.id).orEmpty()) Choice(effortName(e), on == e) { done(modelChoice(m.id, e)) }
            }
            g != null -> Column {
                SheetLabel(stringResource(R.string.version))
                for (x in g) Choice(if (x.latest) stringResource(R.string.model_latest) else x.label.removePrefix(x.group).trim(), x.id == nowId, icon = if (isLocal(x.id)) ({ ModelLogo(x.id, 22.dp) }) else null, next = agent?.effortsOf(x.id).orEmpty().isNotEmpty()) { pick(x) }
            }
            else -> Column {
                Choice(stringResource(R.string.model_default), nowId.isEmpty(), stringResource(R.string.model_default_help)) { done("") }
                if (split) for ((name, list) in groups) Choice(name, now?.group == name, if (now?.group == name) modelText(agent, start) else "", next = true) { group = name; list.singleOrNull()?.let(pick) }
                else for (x in models) Choice(x.label.ifEmpty { x.id }, x.id == nowId, icon = if (isLocal(x.id)) ({ ModelLogo(x.id, 22.dp) }) else null, next = agent?.effortsOf(x.id).orEmpty().isNotEmpty()) { pick(x) }
            }
        }
    }
}

/** Icône d'un mode de permission, la même que dans l'interface web. */
@Composable
fun modeIcon(id: String) = painterResource(
    when (id) {
        "acceptEdits", "accept-edits" -> R.drawable.ic_mode_edit
        "plan" -> R.drawable.ic_mode_plan
        "auto" -> R.drawable.ic_mode_auto
        "dontAsk" -> R.drawable.ic_mode_deny
        "read-only" -> R.drawable.ic_mode_read
        "full-access" -> R.drawable.ic_mode_full
        else -> R.drawable.ic_mode_ask
    },
)

/** L'accès complet se choisit depuis l'interface web : absent de la liste ici, il garde son nom quand une session l'utilise. */
@Composable
fun modeLabel(agent: Agent?, id: String) = agent?.modes?.firstOrNull { it.id == id }?.label ?: if (id == "full-access") stringResource(R.string.full_access) else ""

@Composable
fun Modes(modes: List<Mode>, selected: String, onSelect: (String) -> Unit) {
    SheetLabel(stringResource(R.string.permissions))
    Column { for (m in modes) Choice(m.label, m.id == selected, m.hint, { Icon(modeIcon(m.id), null, Modifier.size(22.dp)) }) { onSelect(m.id) } }
}

@Composable
fun Toggle(label: String, hint: String, on: Boolean, onChange: (Boolean) -> Unit) = Row(
    Modifier.fillMaxWidth().heightIn(min = 48.dp).padding(horizontal = 4.dp).toggleable(on, role = Role.Switch, onValueChange = onChange),
    Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
) {
    Column(Modifier.weight(1f)) {
        Text(label, style = MaterialTheme.typography.bodyLarge)
        if (hint.isNotEmpty()) Text(hint, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    Switch(on, null)
}

@Composable
fun Confirm(title: String, text: String, action: String, onClose: () -> Unit, onConfirm: () -> Unit) = AlertDialog(
    onClose,
    confirmButton = { TextButton({ onClose(); onConfirm() }) { Text(action) } },
    dismissButton = { TextButton(onClose) { Text(stringResource(R.string.cancel)) } },
    title = { Text(title) }, text = { Text(text) },
)

val FieldShape = RoundedCornerShape(16.dp)

/** Le fond et la bordure de la zone de saisie des conversations. */
@Composable
fun fieldColors() = MaterialTheme.colorScheme.let { c ->
    OutlinedTextFieldDefaults.colors(focusedContainerColor = c.surfaceContainerLow, unfocusedContainerColor = c.surfaceContainerLow, focusedBorderColor = c.outline, unfocusedBorderColor = c.outlineVariant)
}

/** Champ de saisie, arrondi comme celui des conversations. L'intitulé est au-dessus : sur un bord aussi rond, il serait mal coupé. */
@Composable
fun Field(
    value: String, onValueChange: (String) -> Unit, modifier: Modifier = Modifier, label: String = "", placeholder: String = "", supportingText: String = "", singleLine: Boolean = false, minLines: Int = 1,
    maxLines: Int = if (singleLine) 1 else Int.MAX_VALUE, isError: Boolean = false, trailingIcon: (@Composable () -> Unit)? = null, keyboardOptions: KeyboardOptions = KeyboardOptions.Default, keyboardActions: KeyboardActions = KeyboardActions.Default,
) = Column(modifier, Arrangement.spacedBy(6.dp)) {
    if (label.isNotEmpty()) Text(label, Modifier.padding(start = 16.dp).clearAndSetSemantics {}, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
    val name = label.ifEmpty { placeholder }
    OutlinedTextField(value, onValueChange, Modifier.fillMaxWidth().semantics { contentDescription = name }, singleLine = singleLine, minLines = minLines, maxLines = maxLines, isError = isError, shape = if (minLines > 2) RoundedCornerShape(28.dp) else FieldShape, colors = fieldColors(),
        placeholder = if (placeholder.isEmpty()) null else ({ Text(placeholder) }), supportingText = if (supportingText.isEmpty()) null else ({ Text(supportingText) }), trailingIcon = trailingIcon,
        keyboardOptions = keyboardOptions, keyboardActions = keyboardActions)
}

/** Nouveau nom d'une conversation ; vide, elle reprend son nom automatique. */
@Composable
fun RenameDialog(name: String, onClose: () -> Unit, title: String = stringResource(R.string.rename_chat), hint: String = stringResource(R.string.rename_hint), max: Int = 120, onRename: (String) -> Unit) {
    var text by rememberSaveable(stateSaver = TextFieldValue.Saver) { mutableStateOf(TextFieldValue(name, TextRange(0, name.length))) }
    val focus = remember { FocusRequester() }
    val done = { onClose(); if (text.text.trim() != name) onRename(text.text.trim()) }
    AlertDialog(onClose, confirmButton = { TextButton(done) { Text(stringResource(R.string.rename)) } },
        dismissButton = { TextButton(onClose) { Text(stringResource(R.string.cancel)) } },
        title = { Text(title) },
        text = {
            OutlinedTextField(text, { if (it.text.length <= max) text = it }, Modifier.fillMaxWidth().focusRequester(focus), singleLine = true, shape = FieldShape, colors = fieldColors(),
                supportingText = { Text(hint) },
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Done), keyboardActions = KeyboardActions { done() })
            LaunchedEffect(Unit) { focus.requestFocus() }
        })
}

/** Bouton rond posé sur le cadre, comme tous ceux des barres. */
@Composable
fun Round(
    icon: Painter, label: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, shape: Shape = CircleShape,
    color: Color = MaterialTheme.colorScheme.surfaceContainerLow, tint: Color = MaterialTheme.colorScheme.onSurface,
) = Surface(onClick, modifier.size(48.dp), enabled, shape, color) {
    Box(contentAlignment = Alignment.Center) { Icon(icon, label, Modifier.size(22.dp), if (enabled) tint else tint.copy(alpha = .38f)) }
}

/** Deux boutons accolés : grands arrondis dehors, petits au milieu. */
val PairStart = RoundedCornerShape(24.dp, 6.dp, 6.dp, 24.dp)
val PairMiddle = RoundedCornerShape(6.dp)
val PairEnd = RoundedCornerShape(6.dp, 24.dp, 24.dp, 6.dp)

@Composable
fun Pill(text: String, onClick: () -> Unit, enabled: Boolean = true, shape: Shape = CircleShape, soft: Boolean = false, arrow: Boolean = false, selected: Boolean = false, icon: Painter? = null, lead: (@Composable () -> Unit)? = null) =
    Surface(onClick, Modifier.heightIn(min = 40.dp), enabled, shape, if (selected) MaterialTheme.colorScheme.surfaceContainerHighest else MaterialTheme.colorScheme.surfaceContainerHigh) {
        Row(Modifier.padding(14.dp, 8.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically) {
            lead?.invoke()
            if (icon != null) Icon(icon, null, Modifier.size(16.dp))
            Text(text, Modifier.widthIn(max = 170.dp), if (soft) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface,
                maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.labelLarge)
            if (arrow) Icon(Icons.Default.KeyboardArrowDown, null, Modifier.size(16.dp), MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }

@Composable
fun AgentLogo(id: String, size: Dp, tint: Color = MaterialTheme.colorScheme.onSurface) {
    val logo = when (id) { "claude" -> R.drawable.logo_claude; "codex" -> R.drawable.logo_codex; "antigravity" -> R.drawable.logo_antigravity; else -> R.drawable.ic_sessions }
    Icon(painterResource(logo), null, Modifier.size(size), if (id == "claude" || id == "antigravity") Color.Unspecified else tint)
}

/** Logo de qui a fait un modèle local, comme sur le web ; un ordinateur si on ne le reconnaît pas. */
private fun modelLogo(model: String) = when (maker(model)) {
    "qwen" -> R.drawable.model_qwen; "mistral" -> R.drawable.model_mistral; "deepseek" -> R.drawable.model_deepseek; "gemma" -> R.drawable.model_gemma; "openai" -> R.drawable.model_openai
    "llama" -> R.drawable.model_llama; "phi" -> R.drawable.model_phi; "glm" -> R.drawable.model_glm; "kimi" -> R.drawable.model_kimi; "granite" -> R.drawable.model_granite
    "nemotron" -> R.drawable.model_nemotron; "cohere" -> R.drawable.model_cohere; "minimax" -> R.drawable.model_minimax; else -> null
}

@Composable
fun ModelLogo(model: String, size: Dp) {
    val logo = modelLogo(model)
    val flat = logo == null || logo == R.drawable.model_openai || logo == R.drawable.model_kimi // d'une seule teinte : celle du texte
    Icon(painterResource(logo ?: R.drawable.ic_model), null, Modifier.size(size), if (flat) MaterialTheme.colorScheme.onSurface else Color.Unspecified)
}

/** Logo seul : le nom de l'IA reste dit aux lecteurs d'écran. */
@Composable
fun NamedLogo(id: String, size: Dp) = Box(Modifier.semantics { contentDescription = agentName(id) }) { AgentLogo(id, size) }

/** Logo du projet (dossier s'il n'en a pas), avec l'agent en pastille et, au besoin, l'état de la session. */
@Composable
fun ProjectLogo(vm: AppViewModel, slug: String, size: Dp, agent: String? = null) {
    val p = vm.projects?.firstOrNull { it.slug == slug }
    val bmp by produceState(p?.let(vm::cachedLogo), p?.slug, p?.icon) { value = p?.let { vm.logo(it) } }
    val shape = RoundedCornerShape(size * .26f)
    Box {
        val b = bmp
        if (slug == FREE) Box(Modifier.size(size).background(MaterialTheme.colorScheme.surfaceContainerHighest, shape), Alignment.Center) {
            Icon(painterResource(R.drawable.ic_chats), null, Modifier.size(size * .5f), MaterialTheme.colorScheme.onSurfaceVariant)
        } else if (b != null) Image(b.asImageBitmap(), null, Modifier.size(size).clip(shape), contentScale = ContentScale.Fit)
        else Box(Modifier.size(size).background(MaterialTheme.colorScheme.surfaceContainerHighest, shape), Alignment.Center) {
            Icon(painterResource(R.drawable.ic_folder), null, Modifier.size(size * .5f), MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if (agent != null) Box(Modifier.align(Alignment.BottomEnd).offset(5.dp, 5.dp).size(size * .5f).background(MaterialTheme.colorScheme.surfaceContainerLow, CircleShape), Alignment.Center) {
            AgentLogo(agent, size * .34f)
        }
    }
}

/** Photo du compte, ou l'initiale du pseudo. */
@Composable
fun Avatar(vm: AppViewModel, me: Me, size: Dp) {
    val bmp by produceState(vm.cachedAvatar(), me.avatar) { value = vm.avatar(me.avatar) }
    val b = bmp
    if (b != null && me.avatar != 0L) Image(b.asImageBitmap(), null, Modifier.size(size).border(1.dp, MaterialTheme.colorScheme.outlineVariant, CircleShape).clip(CircleShape), contentScale = ContentScale.Crop)
    else Box(Modifier.size(size).background(MaterialTheme.colorScheme.primary, CircleShape).clearAndSetSemantics {}, Alignment.Center) {
        Text(me.user.take(me.user.offsetByCodePoints(0, minOf(1, me.user.length))).uppercase(), color = MaterialTheme.colorScheme.onPrimary, fontSize = (size.value * .42f).sp, fontWeight = FontWeight.SemiBold)
    }
}

/** Bouton réduit à un logo : l'agent choisi, sa façon de travailler. */
@Composable
fun LogoButton(label: String, onClick: () -> Unit, shape: Shape = CircleShape, logo: @Composable () -> Unit) =
    Surface(onClick, Modifier.size(52.dp, 44.dp).semantics { contentDescription = label }, shape = shape, color = MaterialTheme.colorScheme.surfaceContainerHigh) {
        Box(contentAlignment = Alignment.Center) { logo() }
    }

/** Champ de recherche. */
@Composable
fun SearchField(query: String, onQuery: (String) -> Unit, hint: String, modifier: Modifier = Modifier, color: Color = MaterialTheme.colorScheme.surfaceContainerHigh) = Surface(modifier.height(48.dp), FieldShape, color) {
    val colors = MaterialTheme.colorScheme
    Row(Modifier.padding(start = 16.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
        Icon(Icons.Default.Search, null, Modifier.size(20.dp))
        BasicTextField(query, onQuery, Modifier.weight(1f), singleLine = true, cursorBrush = SolidColor(colors.onSurface),
            textStyle = MaterialTheme.typography.bodyLarge.copy(color = colors.onSurface), decorationBox = { field ->
                Box { if (query.isEmpty()) Text(hint, color = colors.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis); field() }
            })
        if (query.isNotEmpty()) IconButton({ onQuery("") }) { Icon(Icons.Default.Close, stringResource(R.string.close), Modifier.size(20.dp)) }
    }
}

/** Choix court sur une ligne : la valeur retenue ressort en clair. */
@Composable
fun Segments(options: List<Pair<String, String>>, selected: String, icon: (@Composable (String, Color) -> Unit)? = null, onSelect: (String) -> Unit) =
    Row(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surfaceContainerHigh, CircleShape).padding(4.dp), Arrangement.spacedBy(4.dp)) {
        for ((id, label) in options) {
            val on = id == selected
            Box(Modifier.weight(1f).heightIn(min = 44.dp).clip(CircleShape).background(if (on) MaterialTheme.colorScheme.primary else Color.Transparent)
                .selectable(on, role = Role.RadioButton) { onSelect(id) }.padding(8.dp, 6.dp), Alignment.Center) {
                // Un logo à la place du mot, qui reste dit aux lecteurs d'écran
                if (icon != null && id.isNotEmpty()) Box(Modifier.semantics { contentDescription = label }) { icon(id, if (on) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface) }
                // Très grande police : le mot rétrécit juste assez pour rester entier
                else BasicText(label, style = MaterialTheme.typography.labelLarge.copy(if (on) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface), maxLines = 1, overflow = TextOverflow.Ellipsis,
                    autoSize = TextAutoSize.StepBased(8.sp, MaterialTheme.typography.labelLarge.fontSize, .5.sp))
            }
        }
    }

/** Filtre rapide au-dessus d'une liste : un texte et un choix. */
@Composable
fun QuickFilter(query: String, onQuery: (String) -> Unit, hint: String, picks: List<Pair<String, String>>, pick: String, icon: (@Composable (String, Color) -> Unit)? = null, onPick: (String) -> Unit) =
    Column(Modifier.padding(16.dp, 16.dp, 16.dp, 4.dp), Arrangement.spacedBy(10.dp)) {
        SearchField(query, onQuery, hint, Modifier.fillMaxWidth())
        Segments(picks, pick, icon, onPick)
    }

/** Ligne de liste : titre, précision, et au bout l'heure. `find` : passages mis en gras (recherche). */
@Composable
fun Entry(title: String, sub: String, onClick: () -> Unit, selected: Boolean = false, end: String = "", find: String = "", tail: (@Composable () -> Unit)? = null, lead: (@Composable () -> Unit)? = null) = Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).background(if (selected) MaterialTheme.colorScheme.surfaceContainerHighest else Color.Transparent)
        .clickable(onClick = onClick).heightIn(min = 56.dp).padding(16.dp, 8.dp),
    Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
) {
    lead?.invoke()
    Column(Modifier.weight(1f)) {
        Text(remember(title, find) { bold(title, find) }, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
        if (sub.isNotEmpty()) Text(sub, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    tail?.invoke()
    if (end.isNotEmpty()) Text(end, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

fun bold(text: String, find: String) = buildAnnotatedString {
    append(text)
    if (find.isBlank()) return@buildAnnotatedString
    var at = text.indexOf(find, ignoreCase = true)
    while (at >= 0) {
        addStyle(SpanStyle(fontWeight = FontWeight.Bold), at, at + find.length)
        at = text.indexOf(find, at + find.length, true)
    }
}

/** « 12 min », « 3 h », puis la date. */
@Composable
fun ago(seconds: Double): String {
    val min = ((System.currentTimeMillis() / 1000.0 - seconds) / 60).toInt()
    return when {
        min < 1 -> stringResource(R.string.now)
        min < 60 -> "$min min"
        min < 24 * 60 -> "${min / 60} h"
        else -> DateUtils.formatDateTime(LocalContext.current, (seconds * 1000).toLong(), DateUtils.FORMAT_SHOW_DATE or DateUtils.FORMAT_ABBREV_MONTH)
    }
}
