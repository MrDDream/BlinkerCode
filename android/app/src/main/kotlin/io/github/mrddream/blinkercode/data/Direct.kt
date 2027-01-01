package io.github.mrddream.blinkercode.data

import java.net.InetAddress
import java.net.UnknownHostException
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager
import okhttp3.Dns
import okhttp3.OkHttpClient

/** Nom mis dans les requêtes de l'entrée directe : [direct] le remplace par les adresses du serveur. */
const val DIRECT_HOST = "blinkercode"

/** Un seul certificat est accepté, celui dont l'empreinte était dans le QR code. Ni autorité, ni nom, ni date. */
class PinnedTrust(private val pin: String) : X509TrustManager {
    override fun checkServerTrusted(chain: Array<out X509Certificate>, authType: String) {
        val got = sha256((chain.firstOrNull() ?: throw CertificateException("empty")).encoded).hex()
        if (pin.length != 64 || got != pin) throw CertificateException("pin")
    }
    override fun checkClientTrusted(chain: Array<out X509Certificate>, authType: String) = throw CertificateException("client")
    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
}

/** Connexion directe au serveur, sans passerelle : ses adresses (réseau local, VPN) sont essayées, la première qui répond sert. */
fun OkHttpClient.direct(pin: String, hosts: List<String>): OkHttpClient {
    val trust = PinnedTrust(pin)
    val tls = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }
    return newBuilder().sslSocketFactory(tls.socketFactory, trust)
        .hostnameVerifier { name, _ -> name == DIRECT_HOST }  // le certificat, lui, est déjà vérifié
        .dns(object : Dns {
            override fun lookup(hostname: String): List<InetAddress> {
                if (hostname != DIRECT_HOST) throw UnknownHostException(hostname)
                return hosts.flatMap { h -> runCatching { InetAddress.getAllByName(h).toList() }.getOrDefault(emptyList()) }
                    .filter { isPrivateHost(it.hostAddress.orEmpty().substringBefore('%')) }
                    .ifEmpty { throw UnknownHostException(hostname) }
            }
        }).build()
}
