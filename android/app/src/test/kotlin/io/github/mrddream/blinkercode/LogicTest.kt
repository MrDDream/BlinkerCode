package io.github.mrddream.blinkercode

import androidx.compose.ui.graphics.Color
import io.github.mrddream.blinkercode.data.Project
import io.github.mrddream.blinkercode.data.Git
import io.github.mrddream.blinkercode.data.Command
import io.github.mrddream.blinkercode.data.Conversation
import io.github.mrddream.blinkercode.data.ChatFile
import io.github.mrddream.blinkercode.data.ChatState
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Delegation
import io.github.mrddream.blinkercode.data.Agent
import io.github.mrddream.blinkercode.data.Menu
import io.github.mrddream.blinkercode.data.Message
import io.github.mrddream.blinkercode.data.Model
import io.github.mrddream.blinkercode.data.Plan
import io.github.mrddream.blinkercode.data.isPrivateHost
import io.github.mrddream.blinkercode.data.parseServer
import io.github.mrddream.blinkercode.data.Limit
import io.github.mrddream.blinkercode.data.TokenRow
import io.github.mrddream.blinkercode.data.Tokens
import io.github.mrddream.blinkercode.data.fresh
import io.github.mrddream.blinkercode.data.grouped
import io.github.mrddream.blinkercode.data.roundTop
import io.github.mrddream.blinkercode.data.Usage
import io.github.mrddream.blinkercode.ui.Block
import io.github.mrddream.blinkercode.ui.inline
import io.github.mrddream.blinkercode.ui.parseMarkdown
import java.time.LocalDate
import java.time.ZoneOffset
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LogicTest {
    @Test fun slash() {
        assertEquals("", slashQuery("/")); assertEquals("outils:tr", slashQuery("/outils:tr"))
        assertNull(slashQuery("/relire tout")); assertNull(slashQuery("voir /tmp")); assertNull(slashQuery("/a\nb"))
        val rows = listOf(Command("compact", "Résume la conversation", own = true), Command("outils:relire"), Command("prerelire"), Command("relire"))
        assertEquals(listOf("outils:relire", "relire", "prerelire"), suggest(rows, "reli").map { it.name })
        assertEquals(listOf("compact"), suggest(rows, "resume").map { it.name })
        assertEquals("compact", suggest(rows.reversed(), "").first().name)
        assertEquals(4, suggest(rows, "").size); assertTrue(suggest(rows, "zzz").isEmpty())
    }

    @Test fun pictures() {
        fun pic(id: String, type: String = "image/png", exists: Boolean = true) = ChatFile(id, "$id.png", type, exists = exists)
        val rows = listOf(ChatRow.User(Message("user", files = listOf(pic("a"), pic("b", "text/plain")))), ChatRow.Reply("x"),
            ChatRow.Tools(listOf(Message("tool", images = listOf(pic("c"))), Message("tool", images = listOf(pic("d"))))),
            ChatRow.Given(Message("given", given = listOf(pic("e", exists = false), pic("f"), pic("g", "image/svg+xml")))))
        assertEquals(listOf("a", "c", "d", "f"), rows.flatMap { it.pictures() }.map { it.id })
    }

    @Test fun addresses() {
        assertEquals("http://192.168.1.10:8787/", parseServer(" 192.168.1.10:8787 ").toString())
        assertEquals("http://mon-serveur:8787/", parseServer("mon-serveur:8787").toString())
        assertEquals("https://helm.example.com/", parseServer("helm.example.com").toString())
        assertEquals("https://helm.example.com/", parseServer("https://moi:secret@helm.example.com/#/projets?x=1").toString())
        assertNull(parseServer(""))
        assertNull(parseServer("ftp://x"))
        for (h in listOf("10.0.0.1", "172.20.0.1", "100.80.1.1", "box.local", "srv.netbird.cloud", "::1", "fd00::1")) assertTrue(h, isPrivateHost(h))
        for (h in listOf("8.8.8.8", "172.32.0.1", "100.128.0.1", "192.169.0.1", "example.com", "2001:db8::1")) assertFalse(h, isPrivateHost(h))
    }

    @Test fun codeColours() {
        fun inks(text: String, file: String) = highlight(text, file).map { text.substring(it.start, it.end) to it.ink }
        assertEquals(listOf("val" to Ink.Word, "\"a // b\"" to Ink.Text, "12" to Ink.Number, "// fin" to Ink.Comment), inks("val x1 = \"a // b\" + 12 // fin", "A.kt"))
        assertEquals(listOf("\"nom\"" to Ink.Name, "\"x: y\"" to Ink.Text, "true" to Ink.Word), inks("{\"nom\": [\"x: y\", true]}", "a.json"))
        assertEquals(listOf("def" to Ink.Word, "'''doc\n# non'''" to Ink.Text, "# oui" to Ink.Comment), inks("def f():\n  '''doc\n# non'''\n  # oui", "f.py"))
        assertEquals(listOf("SELECT" to Ink.Word, "from" to Ink.Word), inks("SELECT nom from t", "a.sql"))
        assertEquals(Ink.Word, inks("FROM python", "docker/Dockerfile").first().second)
        assertEquals(emptyList<Any>(), highlight("if x", "notes.txt"))
        val long = "x = \"" + "a\\n".repeat(60_000) + "\"" // une seule chaîne immense
        assertEquals(1, highlight(long, "a.js").size)
        assertEquals(listOf(CodeLine(1, 0, 1), CodeLine(2, 2, 2), CodeLine(3, 3, 7), CodeLine(0, 7, 8)), codeLines("a\n\nbcdef\n", 4))
        assertEquals(1, codeLines("").size)
    }

    @Test fun markdown() {
        val b = parseMarkdown("# Titre\nUn\ndeux\n\n- a\n  suite\n  1. b\n\n```kt\nval x = \"**\"\n\n# pas un titre\n```\n| A | B |\n|---|:-:|\n| long | 1 |\n---\n> cité")
        assertEquals(
            listOf(
                Block.Heading(1, "Titre"), Block.Paragraph("Un\ndeux"), Block.Item(0, "•", "a\nsuite"), Block.Item(1, "1.", "b"),
                Block.Code("val x = \"**\"\n\n# pas un titre", "kt"), Block.Table(listOf(listOf("A", "B"), listOf("long", "1"))), Block.Rule, Block.Quote("cité"),
            ), b,
        )
        assertEquals(listOf(Block.Code("coupé")), parseMarkdown("```\ncoupé"))
    }

    @Test fun inlineStyles() {
        fun t(s: String) = inline(s, Color.Gray, Color.Blue)
        assertEquals("un gras et code, 2 * 3 * 4", t("un **gras** et `code`, 2 * 3 * 4").text)
        val s = t("[doc](https://a.fr/x) [mal](file:///etc/passwd) https://b.fr.")
        assertEquals("doc mal https://b.fr.", s.text)
        assertEquals(2, s.getLinkAnnotations(0, s.length).size)
    }

    @Test fun versions() {
        assertTrue(newer("0.10.0", "0.9.2-debug"))
        assertTrue(newer("0.7.1", "0.7"))
        for ((o, m) in listOf("0.7.0" to "0.7.0", "0.6.9" to "0.7.0", "" to "0.7.0", "0.7" to "0.7.0")) assertFalse(o, newer(o, m))
    }

    @Test fun notificationAnswers() {
        assertEquals(listOf(0, 2), quickAnswers(listOf("Yes", "Yes, and don't ask again", "No, and tell Claude what to do")))
        assertEquals(listOf(1, 0), quickAnswers(listOf("Cancel", "Continue")))
        assertEquals(listOf(0), quickAnswers(listOf("Rouge", "Bleu")))
        assertEquals("No", shortAnswer("No, and tell Claude what to do differently"))
        assertEquals("Oui", shortAnswer("Oui"))
    }

    @Test fun dates() {
        val t = 1_766_941_200.0
        for (s in listOf("2025-12-28T17:00:00Z", "2025-12-28 17:00:00", "2025-12-28T18:00:00+01:00", "2025-12-28T17:00:00.000000Z")) assertEquals(s, t, isoSeconds(s)!!, 0.0)
        assertNull(isoSeconds(""))
    }

    /** Relue sur le téléphone, une conversation ne laisse rien partir tant que le serveur n'a pas répondu. */
    @Test fun staleChat() {
        val t = ChatTarget("p", "claude")
        val p = Pending(1, "bonjour")
        val old = ChatUi(t, ChatState(alive = true, status = "idle"), listOf(Message("user", "avant")), listOf(p), offline = true, stale = true)
        val now = old.receive(ChatState(alive = true, status = "idle", messages = listOf(Message("user", "avant"))), 0)
        assertFalse(now.stale || now.offline)
        assertEquals(listOf(p), now.pending)
        assertEquals(emptyList<Pending>(), now.copy(pending = listOf(p.copy(stage = Stage.Sent))).receive(ChatState(messages = listOf(Message("user", "bonjour"))), 0).pending)
    }

    @Test fun summaries() {
        val edit = Message("tool", "Edit", "a/x.kt", kind = "edit", add = 3, del = 1, paths = listOf("a/x.kt"))
        val s = summary(listOf(edit, edit, edit.copy(detail = "b/y.kt", paths = listOf("b/y.kt")), Message("tool", "Bash", "ls", kind = "run", error = true), Message("tool", "Write", "a/x.kt", kind = "create", add = 5)))
        assertEquals(listOf(Part("edit", 1, listOf("y.kt")), Part("create", 1, listOf("x.kt")), Part("run", 1)), s.parts)
        assertEquals(listOf(14, 3, 1), listOf(s.add, s.del, s.failed))
        assertEquals("Lance les tests", summary(listOf(Message("tool", "Bash", "npm t", desc = "Lance les tests"))).title)
        assertEquals("…/p/app/a.kt", Message("tool", "Edit", "/srv/x/p/app/a.kt").shownDetail)
        assertEquals("cat /a/b/c/d", Message("tool", "Bash", "cat /a/b/c/d").shownDetail)
        assertEquals("edit", Message("tool", "Edit", "z").action) // serveur plus ancien
        assertEquals(listOf("45s", "9min 49s", "1h 05min"), listOf(45L, 589L, 3900L).map(::clock))
    }

    @Test fun currentActionIsNotSummedUp() {
        val done = Message("tool", "Bash", "ls", done = true)
        val now = Message("tool", "Bash", "make")
        assertEquals(listOf(ChatRow.Tools(listOf(done))), chatRows(listOf(done, now), busy = true))
        assertEquals(listOf(ChatRow.Tools(listOf(done, now))), chatRows(listOf(done, now)))
    }

    @Test fun givenFilesStandAlone() {
        val apk = Message("tool", "SendUserFile", desc = "Voici", given = listOf(ChatFile("1", "a.apk")))
        val rows = chatRows(listOf(Message("tool", "Bash"), apk, Message("tool", "Bash"), Message("assistant", "Fini")))
        assertEquals(listOf(1, 1), rows.filterIsInstance<ChatRow.Tools>().map { it.calls.size })
        assertEquals(ChatRow.Given(apk), rows[1])
    }

    @Test fun repoNames() {
        assertEquals("mon-app", repoName("https://exemple.org/groupe/mon-app.git"))
        assertEquals("mon-app", repoName("git@exemple.org:groupe/mon-app/"))
        assertEquals("", repoName("mon-app"))
    }

    @Test fun modelChoices() {
        val a = Agent("claude", models = listOf(Model("opus", efforts = listOf("low", "max")), Model("haiku")), efforts = listOf("high"))
        assertEquals("opus" to "max", "opus@max".let { modelId(it) to modelEffort(it) })
        assertEquals("opus", modelChoice("opus", ""))
        assertEquals(listOf(true, true, true, true, false, false, false), listOf("", "@high", "opus", "opus@max", "opus@high", "haiku@low", "gpt").map(a::offers))
    }

    @Test fun rows() {
        val tool = Message("tool", "Bash", "ls")
        val wait = Pending(1, "suite")
        val d = Delegation("d1")
        val r = chatRows(listOf(Message("user", " salut "), tool, tool, Message("assistant", "ok"), tool), listOf(wait), listOf(d))
        assertEquals(listOf(ChatRow.User(Message("user", "salut")), ChatRow.Tools(listOf(tool, tool)), ChatRow.Reply("ok"), ChatRow.Tools(listOf(tool)), ChatRow.Local(wait), ChatRow.Delegated(d)), r)
        assertEquals(listOf(ChatRow.Interrupted), chatRows(listOf(Message("user", "[Request interrupted by user for tool use]"))))
    }

    @Test fun pendingMessages() {
        val old = listOf(Message("user", "ok"))
        val ui = ChatUi(ChatTarget("p", "claude"), messages = old, pending = listOf(Pending(1, "ok", stage = Stage.Sent, seenBefore = 1)))
        // Rien de neuf : messages gardés, envoi toujours en attente
        val same = ui.receive(ChatState(messages = null, status = "busy"), 60_000)
        assertEquals(old, same.messages)
        assertEquals(1, same.pending.size)
        // Le même texte envoyé une deuxième fois n'est retiré que lorsqu'il apparaît vraiment
        assertEquals(1, ui.receive(ChatState(messages = old, status = "idle"), 1_000).pending.size)
        assertEquals(0, ui.receive(ChatState(messages = old + old, status = "busy"), 1_000).pending.size)
        assertEquals(0, ui.receive(ChatState(messages = emptyList(), status = "idle"), 9_000).pending.size)
        // Pas encore envoyé : jamais oublié
        assertEquals(1, ui.copy(pending = listOf(Pending(2, "ok"))).receive(ChatState(messages = old + old, status = "idle"), 90_000).pending.size)
    }

    @Test fun delegationsOfAChat() {
        val t = ChatTarget("p", "claude")
        fun d(id: String, slug: String = "p", source: String = "claude", status: String = "done", created: Double = 1_000.0) = Delegation(id, slug, source = source, status = status, created = created)
        val all = listOf(d("a", created = 2_000.0), d("b"), d("c", slug = "q"), d("d", source = "codex"), d("e", status = "refused"), d("f"))
        assertEquals(listOf("b", "a"), all.of(t, setOf("f"), 5_000.0).map { it.id })
        assertEquals(emptyList<String>(), all.of(t, emptySet(), 100_000.0).map { it.id })
    }

    @Test fun agesAndRefusals() {
        val day = LocalDate.of(2026, 12, 28)
        fun at(d: LocalDate) = d.atTime(12, 0).toEpochSecond(ZoneOffset.UTC).toDouble()
        assertEquals(listOf(Age.Today, Age.Yesterday, Age.Week, Age.Older), listOf(0L, 1L, 6L, 7L).map { age(at(day.minusDays(it)), day, ZoneOffset.UTC) })
        for (x in listOf("No", "No, and tell Claude what to do", "Deny", "Cancel")) assertTrue(x, isRefusal(x))
        for (x in listOf("Yes", "Yes, and don't ask again", "Now", "Notes")) assertFalse(x, isRefusal(x))
    }

    @Test
    fun actionsOnlyUnderTheLastReplyOfATurn() {
        fun m(role: String) = Message(role, role)
        val rows = chatRows(listOf(m("user"), m("assistant"), m("tool"), m("assistant"), m("user"), m("assistant")))
        assertEquals(listOf(3, 5), rows.indices.filter { rows.endsTurn(it, false) })
        assertEquals(listOf(3), rows.indices.filter { rows.endsTurn(it, true) })
    }

    @Test fun projectSearch() {
        val all = listOf(Project("atlas", "Atlas", "Cartes"), Project("tidy", "Tidy"), Project("garden", "Garden"))
        assertEquals(all, all.matching(" "))
        assertEquals(listOf("atlas"), all.matching(" CARTES ").map { it.slug })
    }

    @Test fun archives() {
        val a = Conversation("1", agent = "claude"); val b = Conversation("1", agent = "codex")
        assertEquals(listOf(b), listOf(a, b).shelf(setOf(a.key), false))
        assertEquals(listOf(a), listOf(a, b).shelf(setOf(a.key), true))
    }

    @Test fun sharedWithTheWeb() {
        val server = io.github.mrddream.blinkercode.data.Personal(listOf(io.github.mrddream.blinkercode.data.Pin("web", "claude", "1", "Web")), listOf("a"))
        val mine = listOf(Conversation("1", "Ancien titre", agent = "claude", slug = "web"), Conversation("2", "Ici", agent = "codex", slug = "tel"))
        val all = merged(server, mine, listOf("a", " b ", "", "x".repeat(8_001)))
        assertEquals(listOf("Web", "Ici"), all.pins.map { it.title }) // le serveur garde le sien
        assertEquals(listOf("a", "b"), all.snippets)
        assertEquals("tel", all.pins.shown(emptyList(), emptyList())[1].project)
    }

    @Test fun shortcutTarget() {
        assertEquals(ChatTarget("atlas", "codex", "ma/branche"), chatTarget("atlas|codex|ma/branche"))
        assertEquals(ChatTarget("atlas", "claude", null), chatTarget(ChatTarget("atlas", "claude").key))
        for (bad in listOf("", "atlas", "../x|claude|", "a|Cl aude|", "a/b|claude|")) assertEquals(bad, null, chatTarget(bad))
    }

    @Test
    fun codeSearch() {
        val text = "Un\nun deux\n\tUN 日\n" + "x".repeat(25) + "un"
        val lines = codeLines(text, 10)
        val at = occurrences(text, "un")
        assertEquals(listOf(0, 3, 12, text.length - 2), at)
        assertEquals(listOf(1, 2, 3, 0), at.map { lines[lineAt(lines, it)].number })
        assertEquals(emptyList<Int>(), occurrences(text, ""))
        assertEquals(2, occurrences(text, "un", 2).size)
        assertEquals(0, lineAt(codeLines(""), 0))
        assertEquals(8 + 3 + 2, columns(text, lines[2].start, lines[2].end))
    }

    @Test fun planToApprove() {
        val json = kotlinx.serialization.json.Json { ignoreUnknownKeys = true }
        val m = json.decodeFromString<Menu>("""{"id":"a","question":"?","options":["Oui","Continuer la planification"],"plan":{"text":"# Titre","change":1}}""")
        assertEquals(Plan("# Titre", 1), m.plan)
        // Serveur plus ancien, ou question ordinaire : pas de plan, la carte habituelle
        assertNull(json.decodeFromString<Menu>("""{"id":"a","options":["Yes"]}""").plan)
    }

    @Test fun quotaAfterReset() {
        val u = Usage(listOf(Limit("session", "5 h", 94.0, 1000.0, 18000.0)))
        assertEquals(0.0, u.main()!!.used, 0.0)
        assertEquals(94.0, u.limits[0].now(999.0).used, 0.0)
        assertNull(u.limits[0].now(1001.0).resets_at)
        assertEquals(7.0, Limit(used = 7.0).now().used, 0.0)
    }

    @Test fun tokenHistory() {
        assertEquals(6L, fresh(listOf(1, 2, 1_000, 3))) // relire le cache ne compte pas
        assertEquals(0L, fresh(null)); assertEquals(0L, fresh(listOf(1, 2)))
        val rows = listOf(TokenRow("a", "A", "claude", "", listOf(1, 0, 9, 0)), TokenRow("b", "B", "codex", "", listOf(5, 0, 0, 0)), TokenRow("a", "A", "codex", "", listOf(0, 0, 0, 7)), TokenRow("c", "C", "claude", "", listOf(0, 0, 50, 0)))
        assertEquals(listOf("a" to 8L, "b" to 5L), rows.grouped { it.slug }.map { it.first.slug to it.second })
        assertEquals(listOf(1L, 1L, 2L, 10L, 10L, 20L, 25L, 5_000L), listOf(0L, 1L, 2L, 7L, 10L, 11L, 21L, 3_001L).map(::roundTop))
        assertEquals(listOf("claude", "codex"), Tokens(total = mapOf("codex" to listOf(1L), "claude" to listOf(1L))).agents)
    }
}
