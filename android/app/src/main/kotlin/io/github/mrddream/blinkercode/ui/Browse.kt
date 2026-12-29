package io.github.mrddream.blinkercode.ui

import android.text.format.Formatter
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.DisableSelection
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlin.math.roundToInt

/** Fichiers d'un projet : parcourir les dossiers et lire. Rien ne se modifie d'ici. */
@Composable
fun BrowseScreen(vm: AppViewModel) {
    val slug = vm.gitSlug
    var dir by rememberSaveable(slug) { mutableStateOf("") }
    var file by rememberSaveable(slug) { mutableStateOf<String?>(null) }
    val open = file
    fun up() { if (file != null) file = null else if (dir.isNotEmpty()) dir = dir.substringBeforeLast('/', "") else vm.back() }
    BackHandler(open != null || dir.isNotEmpty(), ::up)
    val name = vm.projects?.firstOrNull { it.slug == slug }?.name ?: slug
    Screen(vm, open?.substringAfterLast('/') ?: name, null, {
        Text(open?.substringBeforeLast('/', "")?.ifEmpty { name } ?: stringResource(R.string.files), maxLines = 1, overflow = TextOverflow.StartEllipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }, lead = { BackButton(::up) }, actions = { if (open != null) Save(vm, vm.fetchOf(slug, open)) }) {
        if (open != null) FileView(vm, slug, open) else Folder(vm, slug, dir, { dir = it }, { file = it })
    }
}

@Composable
private fun Save(vm: AppViewModel, f: Fetch) {
    val context = LocalContext.current
    val d = vm.downloads[f.key]
    val uri = d?.uri
    if (d?.running == true) Box(Modifier.size(48.dp), Alignment.Center) { CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 3.dp) }
    else Round(painterResource(if (uri != null) R.drawable.ic_open else R.drawable.ic_download), stringResource(if (uri != null) R.string.open_file else R.string.download, f.name),
        { if (uri != null) context.openDownload(uri, f.type) else vm.download(f) })
}

@Composable
private fun Note(text: String) = Text(text, Modifier.padding(28.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)

@Composable
private fun Folder(vm: AppViewModel, slug: String, dir: String, onDir: (String) -> Unit, onFile: (String) -> Unit) = Column(Modifier.fillMaxSize()) {
    if (dir.isNotEmpty()) Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        val parts = dir.split('/')
        TextButton({ onDir("") }) { Text(stringResource(R.string.files_root)) }
        parts.forEachIndexed { i, p ->
            Text("/", color = MaterialTheme.colorScheme.onSurfaceVariant)
            TextButton({ onDir(parts.take(i + 1).joinToString("/")) }, enabled = i < parts.lastIndex) { Text(p) }
        }
    }
    val got by produceState<Pair<Tree?, String>?>(null, slug, dir) { value = null; value = vm.tree(slug, dir) }
    val (tree, why) = got ?: return@Column Skeleton(8, Modifier.padding(24.dp))
    if (tree == null) return@Column Note(why)
    if (tree.entries.isEmpty()) return@Column Note(stringResource(R.string.files_empty))
    val context = LocalContext.current
    LazyColumn(contentPadding = PaddingValues(12.dp, 8.dp, 12.dp, 16.dp)) {
        items(tree.entries, { it.name }) { e ->
            Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.large).clickable(!e.locked) { if (e.dir) onDir(e.path) else onFile(e.path) }.alpha(if (e.locked) .5f else 1f).heightIn(min = 56.dp).padding(8.dp, 6.dp),
                Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
                if (e.dir) Box(Modifier.size(44.dp), Alignment.Center) { Icon(painterResource(R.drawable.ic_folder), null, Modifier.size(22.dp)) } else Badge(e.name)
                Column(Modifier.weight(1f)) {
                    Text(e.name, maxLines = 1, overflow = TextOverflow.MiddleEllipsis)
                    val sub = listOfNotNull(if (e.locked) stringResource(R.string.files_locked) else if (e.dir) null else Formatter.formatShortFileSize(context, e.size), if (e.modified) stringResource(R.string.files_changed) else null)
                    if (sub.isNotEmpty()) Text(sub.joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        if (tree.more > 0) item { Note(pluralStringResource(R.plurals.files_more, tree.more, tree.more)) }
    }
}

@Composable
private fun FileView(vm: AppViewModel, slug: String, path: String) {
    val problem = vm.downloads[vm.fetchOf(slug, path).key]?.error
    if (problem != null) Text(problem, Modifier.padding(20.dp, 4.dp), color = MaterialTheme.colorScheme.error)
    val type = typeOf(path)
    if (type.startsWith("image/") && type != "image/svg+xml") {
        val got by produceState<Pair<android.graphics.Bitmap?, String>?>(null, path) { value = vm.projectImage(slug, path) }
        val (bmp, why) = got ?: return Skeleton(6, Modifier.padding(24.dp))
        if (bmp == null) return Note(why.ifEmpty { stringResource(R.string.files_binary) })
        return Image(bmp.asImageBitmap(), stringResource(R.string.image, path.substringAfterLast('/')), Modifier.fillMaxSize().padding(16.dp), contentScale = ContentScale.Inside)
    }
    val got by produceState<Pair<FileText?, String>?>(null, path) { value = vm.projectFile(slug, path) }
    val (f, why) = got ?: return Skeleton(8, Modifier.padding(24.dp))
    if (f == null) return Note(why)
    if (f.binary) return Note(stringResource(R.string.files_binary))
    if (path.endsWith(".md", true)) return Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp, 12.dp)) {
        SelectionContainer { MarkdownText(f.text) }
        if (f.truncated) Note(stringResource(R.string.truncated))
    }
    Code(vm, f, path)
}

/** Le texte, ligne par ligne : seules celles à l'écran sont dessinées, même dans un gros fichier. */
@Composable
private fun Code(vm: AppViewModel, f: FileText, path: String) {
    val lines = remember(f) { codeLines(f.text) }
    val list = rememberLazyListState()
    val side = rememberScrollState()
    val scope = rememberCoroutineScope()
    var query by rememberSaveable(path) { mutableStateOf("") }
    var at by rememberSaveable(path) { mutableIntStateOf(0) }
    var aimed by rememberSaveable(path) { mutableIntStateOf(0) } // ligne demandée, signalée dans la marge
    var options by remember { mutableStateOf(false) }
    val found by produceState(emptyList<Int>(), f, query) {
        delay(150) // la frappe continue
        value = withContext(Dispatchers.Default) { occurrences(f.text, query) }
        at = at.coerceIn(0, maxOf(0, value.size - 1))
    }
    val density = LocalDensity.current
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.padding(12.dp, 10.dp, 4.dp, 4.dp), Arrangement.spacedBy(2.dp), Alignment.CenterVertically) {
            SearchField(query, { query = it; at = 0 }, stringResource(R.string.code_find), Modifier.weight(1f))
            if (query.isNotEmpty()) {
                Text(if (found.isEmpty()) "0" else "${at + 1}/${found.size}", Modifier.padding(horizontal = 6.dp).semantics { liveRegion = LiveRegionMode.Polite }, MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                IconButton({ at = (at - 1 + found.size) % found.size }, enabled = found.size > 1) { Icon(Icons.Default.KeyboardArrowUp, stringResource(R.string.code_previous)) }
                IconButton({ at = (at + 1) % found.size }, enabled = found.size > 1) { Icon(Icons.Default.KeyboardArrowDown, stringResource(R.string.code_next)) }
            }
            IconButton({ options = true }) { Icon(painterResource(R.drawable.ic_text_size), stringResource(R.string.code_options), Modifier.size(22.dp)) }
        }
        CompositionLocalProvider(LocalDensity provides Density(density.density, density.fontScale * vm.codeSize)) {
            val style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace)
            val measure = rememberTextMeasurer()
            val cell = with(LocalDensity.current) { (measure.measure("0".repeat(20), style).size.width / 20f).toDp() }
            val margin = cell * lines.last { it.number > 0 }.number.toString().length + 2.dp
            val longest = remember(lines) { lines.maxOf { columns(f.text, it.start, it.end) } }
            BoxWithConstraints(Modifier.weight(1f).fillMaxWidth()) {
                val page = maxWidth
                LaunchedEffect(found, at) {
                    val x = found.getOrNull(at) ?: return@LaunchedEffect
                    val n = lineAt(lines, x)
                    // Déjà visible : la page ne bouge pas
                    if (list.layoutInfo.visibleItemsInfo.none { it.index == n && it.offset >= 0 && it.offset + it.size <= list.layoutInfo.viewportEndOffset }) list.scrollToItem(n, -list.layoutInfo.viewportSize.height / 3)
                    if (!vm.codeWrap) side.animateScrollTo(with(density) { (margin + cell * columns(f.text, lines[n].start, x) - page / 3).coerceAtLeast(0.dp).roundToPx() })
                }
                CodeText(vm, f, path, lines, list, found, query.length, at, aimed, margin, if (vm.codeWrap) Modifier.fillMaxSize() else Modifier.fillMaxHeight().horizontalScroll(side).width(maxOf(page, margin + cell * (longest + 2) + 36.dp)))
            }
        }
    }
    if (options) CodeOptions(vm, lines.last { it.number > 0 }.number, { options = false }) { n ->
        options = false
        aimed = n
        scope.launch { list.scrollToItem(lines.indexOfFirst { it.number == n }.coerceAtLeast(0), -list.layoutInfo.viewportSize.height / 3) }
    }
}

@Composable
private fun CodeOptions(vm: AppViewModel, last: Int, onClose: () -> Unit, onLine: (Int) -> Unit) = Sheet(stringResource(R.string.code_options), onClose) {
    var line by rememberSaveable { mutableStateOf("") }
    val n = line.toIntOrNull()?.takeIf { it in 1..last }
    val size = stringResource(R.string.text_size)
    SheetLabel("$size · ${(vm.codeSize * 100).roundToInt()} %")
    Slider(vm.codeSize, { vm.chooseCodeSize((it * 10).roundToInt() / 10f) }, Modifier.semantics { contentDescription = size }, valueRange = .7f..1.8f, steps = 10)
    Toggle(stringResource(R.string.code_wrap), stringResource(R.string.code_wrap_help), vm.codeWrap) { vm.chooseCodeWrap(it) }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
        Field(line, { x -> line = x.filter(Char::isDigit).take(7) }, Modifier.weight(1f), placeholder = stringResource(R.string.code_line, last), singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Go), keyboardActions = KeyboardActions { n?.let(onLine) })
        Button({ n?.let(onLine) }, Modifier.heightIn(min = 48.dp), n != null) { Text(stringResource(R.string.code_go)) }
    }
}

@Composable
private fun CodeText(vm: AppViewModel, f: FileText, path: String, lines: List<CodeLine>, list: LazyListState, found: List<Int>, length: Int, at: Int, aimed: Int, margin: Dp, modifier: Modifier) {
    val dark = MaterialTheme.colorScheme.surface.red < .5f
    val grey = MaterialTheme.colorScheme.onSurfaceVariant
    val strong = MaterialTheme.colorScheme.onSurface
    val tints by produceState(emptyList<Tint>(), f) { value = withContext(Dispatchers.Default) { highlight(f.text, path) } }
    fun color(i: Ink) = when (i) {
        Ink.Comment -> grey
        Ink.Name -> if (dark) Color(0xFF8AB8FF) else Color(0xFF1F5FA8)
        Ink.Text -> if (dark) Color(0xFF9BD6A5) else Color(0xFF2A6B36)
        Ink.Number -> if (dark) Color(0xFFF0B27A) else Color(0xFF9A4A00)
        Ink.Word -> if (dark) Color(0xFFD7A9F0) else Color(0xFF7B2FA0)
    }
    val mark = if (dark) Color(0xFF5C4A12) else Color(0xFFFFE9A8)
    val here = if (dark) Color(0xFF9A6A00) else Color(0xFFFFC83D)
    SelectionContainer(modifier) {
        LazyColumn(Modifier.fillMaxSize(), list, PaddingValues(12.dp, 4.dp, 12.dp, 24.dp)) {
            items(lines.size) { i ->
                val l = lines[i]
                val on = aimed > 0 && l.number == aimed
                Row(Modifier.fillMaxWidth().background(if (on) MaterialTheme.colorScheme.surfaceContainerHigh else Color.Transparent), Arrangement.spacedBy(12.dp)) {
                    DisableSelection { Text(if (l.number > 0) "${l.number}" else "", Modifier.width(margin), if (on) strong else grey, style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace, textAlign = TextAlign.End, maxLines = 1, softWrap = false) }
                    Text(remember(l, tints, dark, found, at) {
                        buildAnnotatedString {
                            append(f.text, l.start, l.end)
                            // Premier morceau qui touche la ligne, puis les suivants
                            var k = tints.binarySearch { if (it.end <= l.start) -1 else 1 }.let { if (it < 0) -it - 1 else it }
                            while (k < tints.size && tints[k].start < l.end) {
                                val t = tints[k++]
                                addStyle(SpanStyle(color(t.ink)), maxOf(t.start, l.start) - l.start, minOf(t.end, l.end) - l.start)
                            }
                            var q = found.binarySearch { if (it + length <= l.start) -1 else 1 }.let { if (it < 0) -it - 1 else it }
                            while (q < found.size && found[q] < l.end) {
                                val x = found[q]
                                val from = maxOf(x, l.start) - l.start
                                val to = minOf(x + length, l.end) - l.start
                                if (from < to) addStyle(SpanStyle(background = if (q == at) here else mark, color = if (q == at && dark) Color.White else Color.Unspecified), from, to)
                                q++
                            }
                        }
                    }, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace, softWrap = vm.codeWrap)
                }
            }
            if (f.truncated) item { Note(stringResource(R.string.truncated)) }
        }
    }
}
