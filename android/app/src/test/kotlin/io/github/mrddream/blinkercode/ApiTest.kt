package io.github.mrddream.blinkercode

import io.github.mrddream.blinkercode.data.*
import java.io.File
import java.math.BigInteger
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.Signature
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec
import java.util.Base64
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test

/** Même protocole que le Keystore, avec des clés ordinaires. */
private class PlainIdentity : Identity {
    lateinit var pair: KeyPair
    var shared = ByteArray(0)
    override fun create(): String {
        pair = KeyPairGenerator.getInstance("EC").apply { initialize(ECGenParameterSpec("secp256r1")) }.generateKeyPair()
        val w = (pair.public as ECPublicKey).w
        return "04" + w.affineX.hex64() + w.affineY.hex64()
    }
    override fun remember(shared: ByteArray) { this.shared = shared }
    override fun sign(message: String): ByteArray = Signature.getInstance("SHA256withECDSA").run { initSign(pair.private); update(message.toByteArray()); sign() }
    override fun sessionKey(nonce: String) = hmac(shared, "session", nonce)
    override fun goneProof() = hmac(shared, "gone")
    override fun forget() { shared = ByteArray(0) }
}

class ApiTest {
    private val server = MockWebServer()
    private val store = object : DeviceStore { override var server = ""; override var deviceId = "" }
    private val identity = PlainIdentity()
    private val api = Api(store, identity)
    private val secret = ByteArray(20) { it.toByte() }
    private val calls = mutableListOf<RecordedRequest>()
    private var answer: (RecordedRequest) -> MockResponse = { MockResponse().setBody("[]") }
    private var sessions = 0
    private var refusal: MockResponse? = null

    @Before fun start() {
        // Horloge du serveur en avance d'une heure : les requêtes doivent suivre la sienne
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse = when (request.path) {
                "/m/pair" -> { calls += request; MockResponse().setBody("""{"id":"0123456789abcdef"}""") }
                "/m/challenge" -> MockResponse().setBody("""{"nonce":"defi","time":${System.currentTimeMillis() + 3_600_000}}""")
                "/m/session" -> refusal ?: run { calls += request; sessions++; MockResponse().setBody("""{"status":"active","session":"s$sessions","expires":3600}""") }
                else -> { calls += request; answer(request) }
            }
        }
        server.start()
    }
    @After fun stop() = server.shutdown()

    private fun pair() = runBlocking { api.pair(PairLink(server.url("/"), secret), "Téléphone", "Pixel") }
    private fun assertSigned(r: RecordedRequest, body: ByteArray) {
        val time = r.getHeader("X-Helm-Time")!!
        assertTrue(kotlin.math.abs(time.toLong() - System.currentTimeMillis() - 3_600_000) < 60_000)
        assertEquals(hmac(identity.sessionKey("defi"), r.method!!, r.path!!, time, r.getHeader("X-Helm-Nonce")!!, sha256(body).hex()).hex(), r.getHeader("X-Helm-Sig"))
    }

    @Test fun pairing() {
        val code = pair()
        assertTrue(code, Regex("\\d{6}").matches(code))
        val body = calls.single().body.readUtf8()
        val pub = Regex("\"pub\":\"(04[0-9a-f]{128})\"").find(body)!!.groupValues[1]
        assertTrue(hmac(secret, "helmshell-pair", pub, "Téléphone", "Pixel").hex() in body)
        assertFalse(secret.hex() in body)
        assertEquals("0123456789abcdef", store.deviceId)
        assertArrayEquals(hmac(secret, "helmshell-key", pub), identity.shared)
    }

    @Test fun signedRequests() = runBlocking {
        pair()
        answer = { MockResponse().setBody("""{"alive":true,"status":"busy","messages":null,"sig":"a:1","context":null,"nouveau":1}""") }
        assertNull(api.chat(ChatTarget("Atlas", "codex", "ma/branche"), "a:1").messages)
        val sent = Regex("\"sig\":\"([^\"]+)\"").find(calls[1].body.readUtf8())!!.groupValues[1]
        assertTrue(Signature.getInstance("SHA256withECDSA").run {
            initVerify(identity.pair.public); update("helmshell-session\n0123456789abcdef\ndefi".toByteArray()); verify(Base64.getDecoder().decode(sent))
        })
        assertEquals("/m/api/projects/Atlas/chat?agent=codex&branch=ma%2Fbranche&known=a%3A1", calls[2].path)
        assertSigned(calls[2], ByteArray(0))
        api.send(ChatTarget("Atlas", "codex"), "é", listOf("f1"), "k1")
        val body = calls[3].body.readByteArray()
        assertEquals("""{"text":"é","files":["f1"],"key":"k1"}""", String(body))
        assertSigned(calls[3], body)
        assertNotEquals(calls[2].getHeader("X-Helm-Nonce"), calls[3].getHeader("X-Helm-Nonce"))
        assertEquals(1, sessions)
    }

    @Test fun expiredSessionAndErrors() = runBlocking {
        pair()
        answer = { if (it.getHeader("X-Helm-Session") == "s1") MockResponse().setResponseCode(401) else MockResponse().setBody("[]") }
        assertEquals(emptyList<Project>(), api.projects())
        assertEquals(2, sessions)
        answer = { MockResponse().setResponseCode(302).addHeader("Location", server.url("/ailleurs")) }
        val before = calls.size
        try { api.projects(); fail() } catch (e: ApiException) { assertEquals(302, e.status) }
        assertEquals(before + 1, calls.size) // la redirection n'est pas suivie
        answer = { MockResponse().setResponseCode(400).setBody("""{"error":"non"}""") }
        try { api.projects(); fail() } catch (e: ApiException) { assertEquals("non", e.message) }
    }

    /** Seul un refus prouvé par le BlinkerCode associé efface la liaison : pas un proxy, ni un portail Wi-Fi. */
    @Test fun revocationNeedsProof() = runBlocking {
        pair()
        suspend fun gone() = try { api.projects(); fail(); false } catch (e: ApiException) { assertEquals(401, e.status); e.gone }
        fun refuse(body: String) { refusal = MockResponse().setResponseCode(401).setBody(body) }
        answer = { MockResponse().setResponseCode(401) }
        assertFalse(gone())
        refuse("<html>Portail</html>"); assertFalse(gone())
        refuse("""{"error":"Appareil non reconnu"}"""); assertFalse(gone())
        refuse("""{"error":"x","gone":"${hmac(ByteArray(32), "gone").hex()}"}"""); assertFalse(gone())
        val proof = hmac(identity.shared, "gone").hex()
        refuse("""{"error":"x","gone":"$proof"}"""); assertTrue(gone())
        refusal = MockResponse().setResponseCode(502).setBody("""{"gone":"$proof"}""")
        try { api.projects(); fail() } catch (e: ApiException) { assertFalse(e.gone) }
    }

    @Test fun uploadResumes() = runBlocking {
        pair()
        val data = ByteArray(CHUNK * 2 + 5) { (it % 251).toByte() }
        val f = File.createTempFile("envoi", null).apply { writeBytes(data); deleteOnExit() }
        val got = java.io.ByteArrayOutputStream()
        var failed = false
        answer = { r ->
            when {
                r.method == "POST" -> MockResponse().setBody("""{"id":"abc","name":"a.bin"}""")
                r.path!!.endsWith("status=1") -> MockResponse().setBody("""{"id":"abc","received":${got.size()}}""")
                else -> {
                    assertEquals("/m/api/attachments/abc?offset=${got.size()}", r.path)
                    val b = r.body.readByteArray()
                    assertSigned(r, b)
                    got.write(b)
                    // Reçu, mais la réponse se perd : l'app doit reprendre après, sans renvoyer
                    if (!failed) { failed = true; MockResponse().setResponseCode(502) } else MockResponse().setBody("""{"id":"abc","received":${got.size()}}""")
                }
            }
        }
        assertEquals("abc", api.upload(ChatTarget("Atlas", "claude"), f, "a.bin") {}.id)
        assertArrayEquals(data, got.toByteArray())
    }

    @Test fun liveEvents() = runBlocking {
        pair()
        answer = { MockResponse().setBody(": ping\n\ndata: {\"v\":1,\"repos\":[{\"slug\":\"Atlas\",\"branch\":null,\"status\":\"waiting\"}]}\n\n") }
        assertEquals("waiting", api.live().first().repos.single().status)
    }

    @Test fun links() {
        assertArrayEquals("foobar".toByteArray(), base32("MZXW6YTBOI"))
        assertNull(base32("a!"))
        val s = "A".repeat(32)
        assertEquals("https://helm.example.com/", PairLink.parse(" blinkercode://pair?url=https%3A%2F%2Fhelm.example.com&s=$s ")!!.server.toString())
        for (bad in listOf("", "https://pair?url=https://a.fr&s=$s", "blinkercode://pair?url=https://a.fr&s=AAAA", "blinkercode://pair?s=$s", "blinkercode://pair?url=ftp://a&s=$s")) assertNull(bad, PairLink.parse(bad))
        assertEquals(64, BigInteger.ONE.hex64().length)
    }

    @Test fun sitePage() = runBlocking {
        pair()
        var tries = 0
        answer = { if (tries++ == 0) MockResponse().setResponseCode(429) else MockResponse().setBody("{\"status\":404,\"type\":\"text/css\"}\na\nb") }
        val (head, data) = api.sitePage("Atlas", "jeton", "/a b?x=1&y=é", "text/css,*/*")
        assertEquals(404, head.status); assertEquals("text/css", head.type); assertEquals("a\nb", String(data))
        assertEquals(2, tries) // la passerelle demandait d'attendre
        assertSigned(calls.last(), ByteArray(0))
        assertEquals("/a b?x=1&y=é", calls.last().requestUrl!!.queryParameter("path"))
    }

    @Test fun nullsFromTheServer() = runBlocking {
        pair()
        answer = { MockResponse().setBody("""{"id":"0123456789","slug":"a","kept":null,"closed":null,"runs":[{"agent":"codex","model":"","branch":"b","status":"running","files":[],"text":"","started":null,"finished":null,"last":"","copy":true}]}""") }
        val v = api.comparison("0123456789")
        assertFalse(v.closed); assertEquals("", v.kept); assertEquals(0.0, v.runs[0].finished, 0.0)
        answer = { MockResponse().setBody("""{"git":true,"points":[{"id":"1","text":"x","agent":"claude","back":null,"at":1.5}]}""") }
        assertFalse(api.points(ChatTarget("a", "claude")).points[0].back)
    }

    @Test fun accountAndTokens() = runBlocking {
        pair()
        answer = { MockResponse().setBody("""{"user":"Alex","avatar":12}""") }
        assertEquals(12L, api.saveName("Alex").avatar)
        assertEquals("PUT", calls.last().method); assertEquals("""{"display_name":"Alex"}""", calls.last().body.readUtf8())
        val image = byteArrayOf(1, 2, 3)
        api.saveAvatar(image)
        val sent = calls.last().body.readByteArray()
        assertArrayEquals(image, sent); assertSigned(calls.last(), sent)
        answer = { MockResponse().setBody("""{"scanning":false,"days":90,"per":"week","total":{"claude":[1,2,3,4]},"series":[{"day":"2026-12-28","agents":{"claude":[1,2,3,4]}}],"projects":[{"slug":"","name":"","agent":"claude","tokens":[1,2,3,4]}],"models":[]}""") }
        assertEquals(listOf("claude"), api.tokens(90).agents)
        assertEquals("week", calls.last().requestUrl!!.queryParameter("per"))
        api.tokens(30)
        assertEquals("day", calls.last().requestUrl!!.queryParameter("per"))
    }
}
