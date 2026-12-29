package io.github.mrddream.blinkercode.data

import java.net.URI
import java.net.URLDecoder
import okhttp3.HttpUrl

/** Contenu du QR code : adresse de la passerelle et secret à usage unique (jamais envoyé). */
class PairLink(val server: HttpUrl, val secret: ByteArray) {
    companion object {
        fun parse(text: String): PairLink? {
            val uri = runCatching { URI(text.trim()) }.getOrNull() ?: return null
            if (uri.scheme != "blinkercode" || uri.host != "pair") return null
            val q = uri.rawQuery.orEmpty().split('&').associate {
                it.substringBefore('=') to URLDecoder.decode(it.substringAfter('=', ""), "UTF-8")
            }
            val secret = base32(q["s"].orEmpty())?.takeIf { it.size == 20 } ?: return null
            return PairLink(parseServer(q["url"].orEmpty()) ?: return null, secret)
        }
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
