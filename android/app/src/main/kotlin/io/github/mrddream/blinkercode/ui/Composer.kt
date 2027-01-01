package io.github.mrddream.blinkercode.ui

import io.github.mrddream.blinkercode.*
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.Command
import io.github.mrddream.blinkercode.data.LocalFile
import io.github.mrddream.blinkercode.data.LocalFiles
import io.github.mrddream.blinkercode.data.MAX_FILES
import java.io.File
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** Réglage proposé dans le « + » : sa valeur actuelle, et le panneau qui la change. */
class Setting(val icon: Painter, val label: Int, val value: String, val model: String = "", val onClick: () -> Unit)

/** Dictée du téléphone ; null s'il n'en a pas. */
@Composable
fun rememberDictation(onText: (String) -> Unit): (() -> Unit)? {
    val context = LocalContext.current
    val speech = remember { Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM) }
    val can = remember { speech.resolveActivity(context.packageManager) != null }
    val listen = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        r.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.let(onText)
    }
    return if (can) ({ listen.launch(speech) }) else null
}

/** Zone de saisie : une pilule au repos ; dès qu'on écrit, le texte prend toute la largeur et les boutons passent dessous. */
@Composable
fun Composer(
    vm: AppViewModel, hint: String, enabled: Boolean, onStop: (() -> Unit)? = null, onDelegate: (() -> Unit)? = null, settings: List<Setting> = emptyList(), onBack: (() -> Unit)? = null, above: (@Composable () -> Unit)? = null,
) {
    val haptic = LocalHapticFeedback.current
    val colors = MaterialTheme.colorScheme
    var add by remember { mutableStateOf(false) }
    var focused by remember { mutableStateOf(false) }
    val dictate = rememberDictation { vm.write(listOf(vm.draft.trimEnd(), it).filter(String::isNotEmpty).joinToString(" ")) }
    val tooLong = vm.draft.length > AppViewModel.MAX_MESSAGE
    val filled = vm.draft.isNotBlank() || vm.files.isNotEmpty()
    val tall = focused || filled
    val plus = @Composable { Round(rememberVectorPainter(Icons.Default.Add), stringResource(R.string.options), { add = true }, Modifier.size(44.dp), color = colors.surfaceContainerHigh) }
    val right = @Composable {
        if (dictate != null) Round(painterResource(R.drawable.ic_mic), stringResource(R.string.dictate), dictate, Modifier.size(44.dp), color = colors.surfaceContainerHigh)
        val stop = !filled && onStop != null
        val on = if (stop) !vm.busy else filled && enabled && !tooLong && !vm.busy
        Round(
            painterResource(if (stop) R.drawable.ic_stop else R.drawable.ic_send), stringResource(if (stop) R.string.interrupt else R.string.send),
            { if (stop) onStop() else { haptic.performHapticFeedback(HapticFeedbackType.Confirm); vm.send() } }, Modifier.size(44.dp), on,
            color = if (on) colors.primary else colors.surfaceContainerHighest, tint = if (on) colors.onPrimary else colors.onSurface,
        )
    }
    Column(Modifier.fillMaxWidth().padding(12.dp, 4.dp, 12.dp, 8.dp), Arrangement.spacedBy(8.dp), Alignment.CenterHorizontally) {
        Slash(vm)
        if (above != null) Box(Modifier.widthIn(max = 760.dp).fillMaxWidth()) { above() }
        Surface(Modifier.widthIn(max = 760.dp).fillMaxWidth(), RoundedCornerShape(28.dp), colors.surfaceContainerLow,
            border = BorderStroke(1.dp, colors.outlineVariant), shadowElevation = 3.dp) {
            Column(Modifier.animateContentSize().padding(6.dp)) {
                if (vm.files.isNotEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()).padding(8.dp, 8.dp, 8.dp, 0.dp), Arrangement.spacedBy(8.dp)) {
                    for (f in vm.files) Attachment(f) { vm.detach(f) }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                    if (!tall) plus()
                    BasicTextField(
                        vm.draft, vm::write, Modifier.weight(1f).onFocusChanged { focused = it.isFocused }.padding(if (tall) 14.dp else 6.dp, 12.dp),
                        textStyle = MaterialTheme.typography.bodyLarge.copy(color = colors.onSurface), maxLines = 8, cursorBrush = SolidColor(colors.onSurface),
                        keyboardOptions = KeyboardOptions(KeyboardCapitalization.Sentences),
                        decorationBox = { field ->
                            Box {
                                if (vm.draft.isEmpty()) Text(hint, color = colors.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
                                field()
                            }
                        },
                    )
                    if (!tall) right()
                }
                if (vm.draft.length > AppViewModel.MAX_MESSAGE - 1000) Text("${vm.draft.length} / ${AppViewModel.MAX_MESSAGE}", Modifier.padding(horizontal = 14.dp),
                    if (tooLong) colors.error else colors.onSurfaceVariant, style = MaterialTheme.typography.labelMedium)
                if (tall) Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                    plus()
                    Spacer(Modifier.weight(1f))
                    right()
                }
            }
        }
    }
    PlusSheet(vm, add, settings, onDelegate, onBack) { add = false }
}

/** Après « / » : ce que l'agent comprend, à toucher pour l'écrire. */
@Composable
private fun Slash(vm: AppViewModel) {
    val typed = slashQuery(vm.draft) ?: return
    // Relu à chaque « / » : un skill peut avoir été ajouté entre-temps
    val rows by produceState(emptyList<Command>(), vm.place, vm.agent, vm.project?.slug) { value = vm.commands() }
    val found = remember(rows, typed) { suggest(rows, typed) }
    if (found.isEmpty()) return
    Surface(Modifier.widthIn(max = 760.dp).fillMaxWidth(), RoundedCornerShape(24.dp), MaterialTheme.colorScheme.surfaceContainerLow,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant), shadowElevation = 3.dp) {
        LazyColumn(Modifier.heightIn(max = 260.dp), contentPadding = PaddingValues(6.dp)) {
            for ((own, group) in found.groupBy { it.own }) {
                item(own) { Text(if (own) stringResource(R.string.agent_commands, agentName((vm.place as? Place.Open)?.target?.agent ?: vm.currentAgent?.id.orEmpty())) else stringResource(R.string.skills),
                    Modifier.padding(12.dp, 8.dp, 12.dp, 2.dp).semantics { heading() }, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                items(group, { it.name }) { c ->
                    Column(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable { vm.write(c.text + " ") }.heightIn(min = 56.dp).padding(12.dp, 8.dp), Arrangement.Center) {
                        Text(listOf(c.text, c.hint).filter(String::isNotEmpty).joinToString(" "), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleSmall)
                        if (c.description.isNotEmpty()) Text(c.description, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
        }
    }
}

@Composable
internal fun Attachment(f: LocalFile, onRemove: () -> Unit) = Box {
    if (f.isImage) Thumb(f, Modifier.size(72.dp)) else FileChip(f.name)
    IconButton(onRemove, Modifier.align(Alignment.TopEnd).size(32.dp)) {
        Icon(Icons.Default.Close, stringResource(R.string.remove_file, f.name),
            Modifier.background(MaterialTheme.colorScheme.surface.copy(alpha = .85f), MaterialTheme.shapes.extraLarge).padding(3.dp).size(16.dp))
    }
}

@Composable
fun Thumb(f: LocalFile, modifier: Modifier) {
    val bmp by produceState<android.graphics.Bitmap?>(null, f) { value = withContext(Dispatchers.IO) { runCatching { LocalFiles.decode(f.file.readBytes(), 300) }.getOrNull() } }
    val shape = modifier.clip(MaterialTheme.shapes.medium).background(MaterialTheme.colorScheme.surfaceContainerHighest)
    bmp?.let { Image(it.asImageBitmap(), stringResource(R.string.image, f.name), shape, contentScale = ContentScale.Crop) } ?: Box(shape)
}

@Composable
fun FileChip(name: String) = Surface(Modifier.widthIn(max = 240.dp), MaterialTheme.shapes.medium, MaterialTheme.colorScheme.surfaceContainerHighest) {
    Row(Modifier.heightIn(min = 48.dp).padding(start = 10.dp, end = 32.dp), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
        Icon(painterResource(R.drawable.ic_file), null, Modifier.size(20.dp), MaterialTheme.colorScheme.primary)
        Text(name, maxLines = 1, overflow = TextOverflow.MiddleEllipsis, style = MaterialTheme.typography.bodyMedium)
    }
}

private fun Context.copiedImage(): Uri? = getSystemService(ClipboardManager::class.java)
    .takeIf { it.primaryClipDescription?.hasMimeType("image/*") == true }?.primaryClip?.getItemAt(0)?.uri

/** Messages enregistrés : toucher pour écrire, ou garder celui en cours. */
@Composable
private fun SnippetsSheet(vm: AppViewModel, onClose: () -> Unit) = Sheet(stringResource(R.string.snippets), onClose) {
    val draft = vm.draft.trim()
    if (draft.isNotEmpty() && draft !in vm.snippets) FilledTonalButton({ vm.keepSnippet(draft) }, Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text(stringResource(R.string.keep_snippet)) }
    if (vm.snippets.isEmpty() && draft.isEmpty()) Text(stringResource(R.string.no_snippet), color = MaterialTheme.colorScheme.onSurfaceVariant)
    Column {
        for (s in vm.snippets) Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable { vm.write(listOf(vm.draft.trimEnd(), s).filter(String::isNotEmpty).joinToString("\n")); onClose() }
            .heightIn(min = 56.dp).padding(start = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(s, Modifier.weight(1f).padding(vertical = 8.dp), maxLines = 3, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
            IconButton({ vm.dropSnippet(s) }) { Icon(painterResource(R.drawable.ic_trash), stringResource(R.string.delete), Modifier.size(20.dp), MaterialTheme.colorScheme.onSurfaceVariant) }
        }
    }
}

/** Le « + » : ce qu'on joint au message en haut, les réglages de la conversation dessous. */
@Composable
private fun PlusSheet(vm: AppViewModel, shown: Boolean, settings: List<Setting>, onDelegate: (() -> Unit)?, onBack: (() -> Unit)?, onClose: () -> Unit) {
    val context = LocalContext.current
    // Déclarés même panneau fermé : le résultat revient après sa fermeture
    var photo by rememberSaveable { mutableStateOf("") }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { if (it) vm.attach(listOf(Uri.parse(photo))) }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(MAX_FILES)) { vm.attach(it) }
    val documents = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { vm.attach(it) }
    var saved by rememberSaveable { mutableStateOf(false) }
    if (saved) SnippetsSheet(vm) { saved = false }
    if (!shown) return
    Sheet(stringResource(R.string.options), onClose) {
        @Composable
        fun RowScope.tile(icon: Int, label: Int, run: () -> Unit) = Surface({ onClose(); run() }, Modifier.weight(1f).fillMaxHeight(), shape = RoundedCornerShape(20.dp), color = MaterialTheme.colorScheme.surfaceContainerHigh) {
            Column(Modifier.heightIn(min = 88.dp).padding(6.dp, 14.dp), Arrangement.spacedBy(8.dp, Alignment.CenterVertically), Alignment.CenterHorizontally) {
                Icon(painterResource(icon), null, Modifier.size(24.dp))
                Text(stringResource(label), maxLines = 2, textAlign = TextAlign.Center, style = MaterialTheme.typography.labelLarge)
            }
        }
        @Composable
        fun entry(icon: Painter, label: Int, value: String, model: String = "", run: () -> Unit) = Row(
            Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable { onClose(); run() }.heightIn(min = 56.dp).padding(horizontal = 8.dp),
            Arrangement.spacedBy(16.dp), Alignment.CenterVertically,
        ) {
            if (isLocal(model)) ModelLogo(model, 24.dp) else Icon(icon, null, Modifier.size(24.dp))
            Column(Modifier.weight(1f)) {
                Text(stringResource(label), style = MaterialTheme.typography.bodyLarge)
                if (value.isNotEmpty()) Text(value, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, Modifier.size(22.dp), MaterialTheme.colorScheme.onSurfaceVariant)
        }
        val copied = remember { context.copiedImage() }
        SheetLabel(stringResource(R.string.attach_title))
        Row(Modifier.height(IntrinsicSize.Max), Arrangement.spacedBy(8.dp)) {
            tile(R.drawable.ic_camera, R.string.camera) {
                val f = File(context.cacheDir, "photos").apply { mkdirs() }.resolve("photo-${UUID.randomUUID().toString().take(8)}.jpg")
                val uri = FileProvider.getUriForFile(context, context.packageName + ".files", f)
                photo = uri.toString()
                runCatching { camera.launch(uri) }
            }
            tile(R.drawable.ic_image, R.string.gallery) { gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }
            tile(R.drawable.ic_file, R.string.file) { runCatching { documents.launch(arrayOf("*/*")) } }
            if (copied != null) tile(R.drawable.ic_copy, R.string.paste) { vm.attach(listOf(copied)) }
        }
        entry(painterResource(R.drawable.ic_archive), R.string.snippets, if (vm.snippets.isEmpty()) "" else "${vm.snippets.size}") { saved = true }
        if (settings.isNotEmpty() || onDelegate != null) {
            HorizontalDivider(Modifier.padding(vertical = 4.dp), color = MaterialTheme.colorScheme.outlineVariant)
            Column {
                SheetLabel(stringResource(R.string.conversation_settings))
                for (x in settings) entry(x.icon, x.label, x.value, x.model, x.onClick)
                if (onDelegate != null) entry(painterResource(R.drawable.ic_delegate), R.string.delegate, "", run = onDelegate)
                if (onBack != null) entry(painterResource(R.drawable.ic_restore), R.string.go_back, "", run = onBack)
            }
        }
    }
}
