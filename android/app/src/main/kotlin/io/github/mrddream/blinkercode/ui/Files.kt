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
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.graphics.asImageBitmap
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

/** Fichiers de la conversation : ceux que l'agent a écrits, puis ceux qu'on lui a envoyés. */
@Composable
fun FilesSheet(vm: AppViewModel, target: ChatTarget, sid: String, onClose: () -> Unit) {
    var files by remember { mutableStateOf<ChatFiles?>(null) }
    var failed by remember { mutableStateOf(false) }
    var open by rememberSaveable { mutableStateOf<String?>(null) }
    var shelf by rememberSaveable { mutableStateOf("") }
    LaunchedEffect(target, sid) { files = vm.chatFiles(target, sid); failed = files == null }
    val path = open
    if (path != null) {
        var text by remember(path) { mutableStateOf<FileText?>(null) }
        LaunchedEffect(path) { text = vm.chatFile(target, sid, path); if (text == null) open = null }
        return Sheet(path.substringAfterLast('/'), { open = null }) {
            Text(path, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            val t = text ?: return@Sheet Skeleton(8)
            if (path.endsWith(".md", true)) MarkdownText(t.text) else CodeBlock(t.text, lang = path.substringAfterLast('.', ""), copy = true)
            if (t.truncated) Text(stringResource(R.string.truncated), color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
    Sheet(stringResource(R.string.files), onClose) {
        val f = files ?: return@Sheet if (failed) Text(stringResource(R.string.no_files)) else Skeleton(4)
        val shelves = buildList {
            if (f.given.isNotEmpty()) add("given" to stringResource(R.string.files_given))
            if (f.sent.isNotEmpty()) add("sent" to stringResource(R.string.files_sent))
            if (f.edited.isNotEmpty()) add("edited" to stringResource(R.string.files_edited))
        }
        if (shelves.isEmpty()) return@Sheet Text(stringResource(R.string.no_files), Modifier.padding(vertical = 12.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        val on = shelves.firstOrNull { it.first == shelf }?.first ?: shelves.first().first
        if (shelves.size > 1) Segments(shelves, on) { shelf = it } else SheetLabel(shelves.first().second)
        CompositionLocalProvider(LocalPictures provides (if (on == "sent") f.sent else f.given).filter { it.isImage && it.exists }) { Column {
            when (on) {
                "given" -> for (x in f.given) FileRow(vm, x)
                "sent" -> for (x in f.sent) FileRow(vm, x)
                else -> for (x in f.edited) FileLine(vm, vm.fetchOf(target, sid, x.path), x.path.substringBeforeLast('/', "").ifEmpty { null }, x.exists,
                    { Badge(x.path) }, { open = x.path }) {
                    if (x.add > 0) Text("+${x.add}", color = plusColor(), style = MaterialTheme.typography.bodyMedium)
                    if (x.del > 0) Text("−${x.del}", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
                }
            }
        } }
    }
}

/** Fichiers remis par l'agent, dans le fil. */
@Composable
fun GivenFiles(vm: AppViewModel, m: Message) = Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
    if (m.desc.isNotEmpty()) Text(m.desc, style = MaterialTheme.typography.bodyLarge)
    Surface(Modifier.fillMaxWidth(), RoundedCornerShape(24.dp), MaterialTheme.colorScheme.surfaceContainerLow, border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
        Column(Modifier.padding(4.dp)) { for (f in m.given) FileRow(vm, f) }
    }
}

/** Extension du fichier, dans un carré. */
@Composable
internal fun Badge(name: String) = Box(Modifier.size(44.dp).background(MaterialTheme.colorScheme.surfaceContainerHighest, RoundedCornerShape(12.dp)), Alignment.Center) {
    val ext = name.substringAfterLast('/').substringAfterLast('.', "")
    if (ext.length in 1..4) Text(ext.uppercase(), style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.SemiBold, maxLines = 1)
    else Icon(painterResource(R.drawable.ic_file), null, Modifier.size(20.dp), MaterialTheme.colorScheme.onSurfaceVariant)
}

/** Fichier de la conversation : une image s'affiche au toucher, le reste se télécharge puis s'ouvre. */
@Composable
fun FileRow(vm: AppViewModel, f: ChatFile) {
    val bmp by produceState<android.graphics.Bitmap?>(null, f.id) { if (f.isImage && f.exists) value = vm.image(f.id) }
    var big by remember { mutableStateOf(false) }
    val b = bmp
    val size = if (f.size > 0) android.text.format.Formatter.formatShortFileSize(LocalContext.current, f.size) else null
    FileLine(vm, vm.fetchOf(f), size, f.exists, {
        if (b == null) Badge(f.name) else Image(b.asImageBitmap(), null, Modifier.size(44.dp).clip(RoundedCornerShape(12.dp)), contentScale = ContentScale.Crop)
    }, if (b == null) null else { { big = true } })
    if (big) ImageViewer(vm, f) { big = false }
}

/** Ligne d'un fichier : aperçu, nom, état, puis télécharger ou ouvrir. `onView` : le lire ici plutôt que le télécharger. */
@Composable
private fun FileLine(vm: AppViewModel, f: Fetch, sub: String?, exists: Boolean, lead: @Composable () -> Unit, onView: (() -> Unit)?, extra: @Composable RowScope.() -> Unit = {}) {
    val context = LocalContext.current
    val d = vm.downloads[f.key]
    val get = { val uri = d?.uri; if (uri != null) context.openDownload(uri, f.type) else vm.download(f) }
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).clickable(exists, onClick = onView ?: get).alpha(if (exists) 1f else .5f).heightIn(min = 60.dp).padding(start = 8.dp, top = 6.dp, bottom = 6.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
        lead()
        Column(Modifier.weight(1f)) {
            Text(f.name, maxLines = 1, overflow = TextOverflow.MiddleEllipsis)
            val state = when {
                !exists -> stringResource(R.string.file_gone)
                d?.error != null -> d.error
                d?.uri != null -> stringResource(R.string.file_saved)
                else -> sub
            }
            if (state != null) Text(state, maxLines = 2, overflow = if (state == sub) TextOverflow.StartEllipsis else TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall,
                color = if (exists && d?.error != null) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
        }
        extra()
        if (exists) Box(Modifier.size(48.dp), Alignment.Center) {
            when {
                d?.running != true -> IconButton(get) { Icon(painterResource(if (d?.uri != null) R.drawable.ic_open else R.drawable.ic_download),
                    stringResource(if (d?.uri != null) R.string.open_file else R.string.download, f.name), Modifier.size(22.dp)) }
                d.progress == null -> CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 3.dp)
                else -> CircularProgressIndicator({ d.progress }, Modifier.size(24.dp), strokeWidth = 3.dp)
            }
        }
    }
}
