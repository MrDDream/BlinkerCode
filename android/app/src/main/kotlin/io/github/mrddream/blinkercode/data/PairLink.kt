package io.github.mrddream.blinkercode.data

import java.net.URI
import java.net.URLDecoder
import okhttp3.HttpUrl

/**
 * Contenu du QR code : adresse et secret à usage unique (jamais envoyé).
 * Sans passerelle, il donne aussi l'empreinte du certificat du serveur (`pin`) et toutes ses adresses privées (`hosts`).
 */
class PairLink(val server: HttpUrl, val secret: ByteArray, val pin: String = "", val hosts: List<String> = emptyList()) {
    companion object {
        fun parse(text: String): PairLink? {
            val uri = runCatching { URI(text.trim()) }.getOrNull() ?: return null
            if (uri.scheme != "blinkercode" || uri.host != "pair") return null
            val q = uri.rawQuery.orEmpty().split('&').groupBy({ it.substringBefore('=') }) { URLDecoder.decode(it.substringAfter('=', ""), "UTF-8") }
            val secret = base32(q["s"]?.first().orEmpty())?.takeIf { it.size == 20 } ?: return null
            val urls = q["url"].orEmpty().map { parseServer(it) ?: return null }
            val server = urls.firstOrNull() ?: return null
            val pin = q["fp"]?.first() ?: return PairLink(server, secret)
            if (!Regex("[0-9a-f]{64}").matches(pin)) return null
            return PairLink(server, secret, pin, directHosts(urls.map { it.toString() }, server.port) ?: return null)
        }

        /** Adresses de l'entrée directe : chiffrées, privées, et toutes sur le même port. Sinon, null. */
        fun directHosts(urls: List<String>, port: Int): List<String>? = urls.map { u ->
            parseServer(u)?.takeIf { it.isHttps && it.port == port && isPrivateHost(it.host) }?.host ?: return null
        }.distinct().take(8).ifEmpty { null }
    }
}

fun base32(text: String): ByteArray? {
    val out = ArrayList<Byte>()
    var buffer = 0
    var bits = 0
    for (c in text.uppercase().trimEnd('=')) {
        val v = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).also { if (it < 0) return null }
        buffer = (buffer shl 5) or v
        bits += 5
        if (bits >= 8) {
            bits -= 8
            out += (buffer shr bits).toByte()
            buffer = buffer and ((1 shl bits) - 1)
        }
    }
    return out.toByteArray()
}
