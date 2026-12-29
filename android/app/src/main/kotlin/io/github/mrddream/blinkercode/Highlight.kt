package io.github.mrddream.blinkercode

// Couleurs du code. Un découpage simple, suffisant pour lire : commentaires, textes, nombres, mots du langage.

enum class Ink { Comment, Name, Text, Number, Word }
data class Tint(val start: Int, val end: Int, val ink: Ink)

private fun words(s: String) = s.split(' ').toSet()
private val C_WORDS = words("abstract as async await base bool boolean break byte case catch char class const constructor continue data default defer delete do double else enum export extends extern false final finally float fn for from fun " +
    "func function get go goto if impl implements import in inline instanceof int interface internal is let long loop match mod module mut namespace native new nil null object open operator out override package " +
    "private protected pub public readonly record ref return sealed self set short signed sizeof static string struct super suspend switch template this throw throws trait true try type typeof undefined unsafe unsigned use using val var virtual " +
    "void volatile when where while yield")
private val PY_WORDS = words("and as assert async await break case class continue def del elif else except False finally for from global if import in is lambda match None nonlocal not or pass raise return self True try while with yield " +
    "begin do end elsif module nil require rescue then unless until true false")
private val SH_WORDS = words("case do done elif else esac exit export fi for function if in local return set source then until while FROM RUN COPY ADD CMD ENTRYPOINT ENV ARG WORKDIR EXPOSE USER VOLUME LABEL")
private val SQL_WORDS = words("add all alter and as asc begin between by case check column commit constraint create cross database default delete desc distinct drop else end exists foreign from full group having if in index inner insert into is join key " +
    "left like limit not null offset on or order outer primary references returning right rollback select set table then trigger union unique update using values view when where with")
private val DATA_WORDS = words("true false null yes no on off")

// Quantificateurs « ++ » et « *+ » : une très longue chaîne ne fait pas revenir en arrière
private const val QUOTED = """"[^"\\\n]*+(?:\\.[^"\\\n]*+)*+"?|'[^'\\\n]*+(?:\\.[^'\\\n]*+)*+'?"""
private const val BACKTICKS = """`[^`\\]*+(?:\\[\s\S][^`\\]*+)*+`?"""
private const val TRIPLE = "\"\"\"[\\s\\S]*?(?:\"\"\"|\\z)"
private const val NUMBER = """(?<![\p{L}\d_$])\d[\w.]*"""
private const val WORD = """[\p{L}_$][\p{L}\d_$]*+"""
private const val BLOCK = """/\*[\s\S]*?(?:\*/|\z)"""
private const val NONE = "(?!)"

private class Lang(comment: String, name: String, text: String, val words: Set<String>, val anyCase: Boolean = false) {
    val rx = Regex("($comment)|($name)|($text)|($NUMBER)|($WORD)")
}

private val C = Lang("""//[^\n]*|$BLOCK""", """@[A-Za-z_][\w.]*""", "$TRIPLE|$BACKTICKS|$QUOTED", C_WORDS)
private val PY = Lang("#[^\\n]*", """@[A-Za-z_][\w.]*""", "$TRIPLE|'''[\\s\\S]*?(?:'''|\\z)|$QUOTED", PY_WORDS)
private val SH = Lang("""(?<!\S)#[^\n]*""", """\$\{?\w+\}?""", QUOTED, SH_WORDS)
private val DATA = Lang("""(?<!\S)[#;][^\n]*""", """(?<![^\n])[ \t-]*[\w./-]+(?=[ \t]*[:=])|(?<![^\n])\[[^\]\n]+\]""", QUOTED, DATA_WORDS)
private val JSON = Lang("""//[^\n]*|$BLOCK""", """"[^"\\\n]*+(?:\\.[^"\\\n]*+)*+"(?=\s*:)""", QUOTED, DATA_WORDS)
private val SQL = Lang("""--[^\n]*|$BLOCK""", NONE, QUOTED, SQL_WORDS, anyCase = true)
private val CSS = Lang(BLOCK, """[@.#][A-Za-z_][\w-]*|--[\w-]+|[a-z-]+(?=\s*:\s)""", QUOTED, emptySet())
private val XML = Lang("""<!--[\s\S]*?(?:-->|\z)""", """</?[A-Za-z][\w:.-]*|/?>""", QUOTED, emptySet())

private fun langOf(file: String): Lang? {
    val name = file.substringAfterLast('/').lowercase()
    return when (name.substringAfterLast('.')) {
        "kt", "kts", "java", "js", "mjs", "cjs", "jsx", "ts", "tsx", "c", "h", "cc", "cpp", "hpp", "cs", "go", "rs", "swift", "php", "dart", "scala", "gradle", "vue", "svelte" -> C
        "py", "pyi", "rb" -> PY
        "sh", "bash", "zsh", "fish", "dockerfile", "makefile", "mk" -> SH
        "yml", "yaml", "toml", "ini", "cfg", "conf", "properties", "editorconfig" -> DATA
        "json", "jsonc", "webmanifest" -> JSON
        "sql" -> SQL
        "css", "scss", "less" -> CSS
        "html", "htm", "xml", "svg", "csproj", "plist" -> XML
        else -> null
    }
}

/** Morceaux à colorer, dans l'ordre et sans recouvrement. Vide si le langage est inconnu. */
fun highlight(text: String, file: String): List<Tint> {
    val lang = langOf(file) ?: return emptyList()
    // Un fichier inhabituel ne doit jamais empêcher de lire : au pire, il s'affiche sans couleurs
    return runCatching {
        lang.rx.findAll(text).mapNotNull { m ->
            val ink = Ink.entries.first { m.groups[it.ordinal + 1] != null }
            val known = ink != Ink.Word || (if (lang.anyCase) m.value.lowercase() else m.value) in lang.words
            if (known) Tint(m.range.first, m.range.last + 1, ink) else null
        }.toList()
    }.getOrDefault(emptyList())
}

/** Où se trouve `what` dans le texte, sans tenir compte des majuscules. */
fun occurrences(text: String, what: String, max: Int = 2000): List<Int> = buildList {
    if (what.isEmpty()) return@buildList
    var at = text.indexOf(what, 0, true)
    while (at >= 0 && size < max) { add(at); at = text.indexOf(what, at + what.length, true) }
}

/** Rang de la ligne affichée qui contient cette place du texte. */
fun lineAt(lines: List<CodeLine>, at: Int): Int = lines.binarySearch { if (it.start <= at) -1 else 1 }.let { (-it - 2).coerceAtLeast(0) }

/** Largeur d'une ligne, en caractères de même chasse : les idéogrammes et les tabulations en prennent plusieurs. */
fun columns(text: String, start: Int, end: Int): Int { var n = 0; for (i in start until end) n += if (text[i] == '\t') 8 else if (text[i] >= '\u1100') 2 else 1; return n }

/** Une ligne à l'écran : son numéro (0 : suite d'une ligne trop longue) et sa place dans le texte. */
data class CodeLine(val number: Int, val start: Int, val end: Int)

/** Lignes du texte ; les très longues (fichiers compactés) sont coupées, pour rester fluides à l'écran. */
fun codeLines(text: String, max: Int = 1000): List<CodeLine> = buildList {
    var at = 0
    var n = 1
    while (true) {
        val end = text.indexOf('\n', at).let { if (it < 0) text.length else it }
        var from = at
        do {
            var to = minOf(from + max, end)
            if (to < end && text[to - 1].isHighSurrogate()) to--
            add(CodeLine(if (from == at) n else 0, from, to))
            from = to
        } while (from < end)
        if (end >= text.length) break
        at = end + 1
        n++
        if (at == text.length) break // saut de ligne final
    }
}
