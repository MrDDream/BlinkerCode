package io.github.mrddream.blinkercode.data

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** Adresse saisie → adresse de base. Sans schéma : http pour une adresse privée, https sinon. */
fun parseServer(input: String): HttpUrl? {
    val text = input.trim()
    if (text.isEmpty()) return null
    val full = if ("://" in text) text else {
        val host = "http://$text".toHttpUrlOrNull()?.host ?: return null
        (if (isPrivateHost(host)) "http://" else "https://") + text
    }
    return full.toHttpUrlOrNull()?.newBuilder()?.encodedPath("/")?.query(null)?.fragment(null)
        ?.username("")?.password("")?.build()
}

/** Réseau local ou VPN (NetBird, Tailscale) : HTTP y est acceptable. */
fun isPrivateHost(host: String): Boolean {
    val h = host.lowercase()
    if (':' in h) return h == "::1" || h.startsWith("fe80:") || h.startsWith("fc") || h.startsWith("fd")
    val p = h.split('.').map { it.toIntOrNull() }
    if (p.size == 4 && p.all { it != null && it in 0..255 }) {
        val (a, b) = p.map { it!! }
        return a == 10 || a == 127 || (a == 172 && b in 16..31) || (a == 192 && b == 168) || (a == 100 && b in 64..127)
    }
    return '.' !in h || listOf(".local", ".lan", ".home.arpa", ".ts.net", ".netbird.cloud").any(h::endsWith)
}
