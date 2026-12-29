package io.github.mrddream.blinkercode.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.R

sealed interface Block {
    data class Paragraph(val text: String) : Block
    data class Heading(val level: Int, val text: String) : Block
    data class Item(val indent: Int, val marker: String, val text: String) : Block
    data class Quote(val text: String) : Block
    data class Code(val text: String, val lang: String = "") : Block
    data class Table(val rows: List<List<String>>) : Block
    data object Rule : Block
}

private val HEADING = Regex("^(#{1,6})\\s+(.*)$")
private val ITEM = Regex("^(\\s*)([-*+]|\\d{1,3}[.)])\\s+(.*)$")
private val RULE = Regex("^\\s*([-*_])(\\s*\\1){2,}\\s*$")
private val FENCE = Regex("^\\s*(`{3,}|~{3,})\\s*([\\w+#.-]*).*$")

/** Markdown des réponses des agents, en blocs. Un bloc de code non fermé (réponse en cours) va jusqu'à la fin. */
fun parseMarkdown(src: String): List<Block> {
    val out = mutableListOf<Block>()
    val para = mutableListOf<String>()
    fun flush() {
        if (para.isNotEmpty()) out += Block.Paragraph(para.joinToString("\n"))
        para.clear()
    }
    val lines = src.replace("\r\n", "\n").split("\n")
    var i = 0
    while (i < lines.size) {
        val line = lines[i]
        val fence = FENCE.find(line)
        if (fence != null) {
            flush()
            val mark = fence.groupValues[1]
            val code = mutableListOf<String>()
            i++
            while (i < lines.size && !(lines[i].trim().startsWith(mark) && lines[i].trim().all { it == mark[0] })) code += lines[i++]
            out += Block.Code(code.joinToString("\n"), fence.groupValues[2])
            i++
            continue
        }
        if (line.trimStart().startsWith("|")) {
            flush()
            val rows = mutableListOf<String>()
            while (i < lines.size && lines[i].trimStart().startsWith("|")) rows += lines[i++].trim()
            out += Block.Table(tableCells(rows))
            continue
        }
        val heading = HEADING.find(line)
        val item = ITEM.find(line)
        when {
            line.isBlank() -> flush()
            RULE.matches(line) -> { flush(); out += Block.Rule }
            heading != null -> { flush(); out += Block.Heading(heading.groupValues[1].length, heading.groupValues[2].trim()) }
            item != null -> {
                flush()
                val (space, mark, text) = item.destructured
                out += Block.Item(space.replace("\t", "  ").length / 2, if (mark.first().isDigit()) mark else "•", text)
            }
            line.startsWith(">") -> { flush(); out += Block.Quote(line.removePrefix(">").trim()) }
            // Suite d'un élément de liste, en retrait
            para.isEmpty() && line.startsWith("  ") && out.lastOrNull() is Block.Item && lines[i - 1].isNotBlank() -> {
                val last = out.removeAt(out.lastIndex) as Block.Item
                out += last.copy(text = last.text + "\n" + line.trim())
            }
            else -> para += line
        }
        i++
    }
    flush()
    return out
}

private fun tableCells(rows: List<String>): List<List<String>> =
    rows.map { r -> r.removePrefix("|").removeSuffix("|").split(Regex("(?<!\\\\)\\|")).map { it.trim().replace("\\|", "|") } }
        .filterNot { r -> r.all { c -> c.isNotEmpty() && c.all { it == '-' || it == ':' } } }

private val INLINE = Regex("`([^`\\n]+)`|\\*\\*(.+?)\\*\\*|\\[([^\\]\\n]+)]\\(([^)\\s]+)\\)|(https?://[^\\s<>)\\]]+)|(?<![\\w*])\\*([^*\\s][^*\\n]*)\\*(?![\\w*])")

fun inline(text: String, code: Color, link: Color): AnnotatedString = buildAnnotatedString {
    var at = 0
    val linkStyle = TextLinkStyles(SpanStyle(color = link, textDecoration = TextDecoration.Underline))
    for (m in INLINE.findAll(text)) {
        append(text.substring(at, m.range.first))
        at = m.range.last + 1
        val g = m.groupValues
        when {
            g[1].isNotEmpty() -> withStyle(SpanStyle(fontFamily = FontFamily.Monospace, background = code)) { append(g[1]) }
            g[2].isNotEmpty() -> withStyle(SpanStyle(fontWeight = FontWeight.SemiBold)) { append(inline(g[2], code, link)) }
            // Seuls les liens web s'ouvrent : un agent peut citer file:// ou un schéma d'application
            g[3].isNotEmpty() -> if (g[4].startsWith("https://") || g[4].startsWith("http://")) {
                withLink(LinkAnnotation.Url(g[4], linkStyle)) { append(g[3]) }
            } else append(g[3])
            g[5].isNotEmpty() -> {
                val url = g[5].trimEnd('.', ',', ';', ':', '!', '?', '*')
                withLink(LinkAnnotation.Url(url, linkStyle)) { append(url) }
                append(g[5].removePrefix(url))
            }
            else -> withStyle(SpanStyle(fontStyle = FontStyle.Italic)) { append(g[6]) }
        }
    }
    append(text.substring(at))
}

@Composable
fun MarkdownText(src: String, modifier: Modifier = Modifier) {
    val blocks = remember(src) { parseMarkdown(src) }
    val colors = MaterialTheme.colorScheme
    val type = MaterialTheme.typography
    @Composable
    fun styled(text: String) = remember(text, colors) { inline(text, colors.surfaceContainerHigh, colors.secondary) }
    Column(modifier, verticalArrangement = Arrangement.spacedBy(10.dp)) {
        for (b in blocks) when (b) {
            is Block.Paragraph -> Text(styled(b.text), style = type.bodyLarge)
            is Block.Heading -> Text(styled(b.text), style = if (b.level <= 2) type.titleLarge else type.titleMedium)
            is Block.Item -> Row(Modifier.padding(start = (b.indent * 16).dp)) {
                Text(b.marker, Modifier.width(if (b.marker == "•") 18.dp else 28.dp), style = type.bodyLarge, color = colors.onSurfaceVariant)
                Text(styled(b.text), style = type.bodyLarge)
            }
            is Block.Quote -> Text(styled(b.text), Modifier.padding(start = 12.dp), style = type.bodyLarge, color = colors.onSurfaceVariant)
            is Block.Code -> CodeBlock(b.text, lang = b.lang, copy = true)
            is Block.Table -> Table(b.rows) { styled(it) }
            Block.Rule -> HorizontalDivider()
        }
    }
}

/** Tableau à colonnes alignées, qui défile sur le côté. */
@Composable
private fun Table(rows: List<List<String>>, styled: @Composable (String) -> AnnotatedString) {
    val line = MaterialTheme.colorScheme.outlineVariant
    val columns = rows.maxOfOrNull { it.size } ?: return
    Row(Modifier.horizontalScroll(rememberScrollState()).border(1.dp, line, MaterialTheme.shapes.small)) {
        Grid(rows, columns, styled)
    }
}

@Composable
private fun Grid(rows: List<List<String>>, columns: Int, styled: @Composable (String) -> AnnotatedString) = Layout({
    for (r in rows.indices) for (c in 0 until columns) Text(
        styled(rows[r].getOrElse(c) { "" }), Modifier.widthIn(max = 260.dp).padding(12.dp, 8.dp),
        style = MaterialTheme.typography.bodyMedium, fontWeight = if (r == 0) FontWeight.SemiBold else null,
    )
}) { items, constraints ->
    val cells = items.map { it.measure(constraints.copy(minWidth = 0, minHeight = 0, maxWidth = Constraints.Infinity)) }
    val widths = IntArray(columns) { c -> rows.indices.maxOf { cells[it * columns + c].width } }
    val heights = IntArray(rows.size) { r -> (0 until columns).maxOf { cells[r * columns + it].height } }
    layout(widths.sum(), heights.sum()) {
        var y = 0
        for (r in rows.indices) {
            var x = 0
            for (c in 0 until columns) { cells[r * columns + c].place(x, y); x += widths[c] }
            y += heights[r]
        }
    }
}

/** Lignes ajoutées et retirées en couleur. */
private fun diff(text: String, plus: Color, minus: Color) = buildAnnotatedString {
    text.split("\n").forEachIndexed { i, l ->
        if (i > 0) append("\n")
        val color = when {
            l.startsWith("+") && !l.startsWith("+++") -> plus
            l.startsWith("-") && !l.startsWith("---") -> minus
            else -> null
        }
        if (color == null) append(l) else withStyle(SpanStyle(color)) { append(l) }
    }
}

@Composable
fun CodeBlock(text: String, modifier: Modifier = Modifier, wrap: Boolean = false, lang: String = "", copy: Boolean = false) {
    val colors = MaterialTheme.colorScheme
    val plus = if (MaterialTheme.colorScheme.surface.red < .5f) Color(0xFF7EDB9A) else Color(0xFF1B6B36)
    val shown = remember(text, lang, colors) { if (lang == "diff" || lang == "patch") diff(text, plus, colors.error) else AnnotatedString(text) }
    Column(modifier.fillMaxWidth().background(colors.surfaceContainerHigh, MaterialTheme.shapes.medium)) {
        if (copy) {
            val context = LocalContext.current
            Row(Modifier.fillMaxWidth().padding(start = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(lang.ifEmpty { stringResource(R.string.code) }, Modifier.weight(1f), style = MaterialTheme.typography.labelMedium, color = colors.onSurfaceVariant)
                IconButton({ context.copy(text) }) {
                    Icon(painterResource(R.drawable.ic_copy), stringResource(R.string.copy), Modifier.size(18.dp), colors.onSurfaceVariant)
                }
            }
        }
        Text(
            shown, (if (wrap) Modifier else Modifier.horizontalScroll(rememberScrollState())).padding(start = 12.dp, end = 12.dp, top = if (copy) 0.dp else 12.dp, bottom = 12.dp),
            style = MaterialTheme.typography.bodyMedium, fontFamily = FontFamily.Monospace, softWrap = wrap,
        )
    }
}
