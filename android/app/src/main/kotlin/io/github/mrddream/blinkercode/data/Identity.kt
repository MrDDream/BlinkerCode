package io.github.mrddream.blinkercode.data

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.security.keystore.KeyProtection
import java.math.BigInteger
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.Signature
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec
import javax.crypto.Mac
import javax.crypto.SecretKey
import javax.crypto.spec.SecretKeySpec

fun ByteArray.hex() = joinToString("") { "%02x".format(it) }
fun sha256(b: ByteArray): ByteArray = MessageDigest.getInstance("SHA-256").digest(b)
fun hmac(key: ByteArray, vararg parts: String): ByteArray =
    Mac.getInstance("HmacSHA256").run { init(SecretKeySpec(key, "HmacSHA256")); doFinal(parts.joinToString("\n").toByteArray()) }

/** Identité de l'appareil : une clé de signature et une clé partagée avec BlinkerCode, toutes deux gardées par Android. */
interface Identity {
    /** Crée une clé neuve et renvoie la clé publique (« 04 » + x + y en hexadécimal). */
    fun create(): String
    fun remember(shared: ByteArray)
    fun sign(message: String): ByteArray
    fun sessionKey(nonce: String): ByteArray
    /** Ce que seul le BlinkerCode associé peut répondre quand il a retiré cet appareil. */
    fun goneProof(): ByteArray
    fun forget()
}

/** Clés rangées dans le Keystore d'Android : utilisables par l'application, jamais lisibles ni exportables. */
class KeystoreIdentity : Identity {
    private val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    override fun create(): String {
        forget()
        val gen = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore")
        gen.initialize(
            KeyGenParameterSpec.Builder(SIGN, KeyProperties.PURPOSE_SIGN)
                .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1")).setDigests(KeyProperties.DIGEST_SHA256).build(),
        )
        val w = (gen.generateKeyPair().public as ECPublicKey).w
        return "04" + w.affineX.hex64() + w.affineY.hex64()
    }

    override fun remember(shared: ByteArray) = store.setEntry(
        SHARED, KeyStore.SecretKeyEntry(SecretKeySpec(shared, "HmacSHA256")), KeyProtection.Builder(KeyProperties.PURPOSE_SIGN).build(),
    )

    override fun sign(message: String): ByteArray = Signature.getInstance("SHA256withECDSA").run {
        initSign(store.getKey(SIGN, null) as PrivateKey)
        update(message.toByteArray())
        sign()
    }

    override fun sessionKey(nonce: String): ByteArray = mac("session\n$nonce")
    override fun goneProof(): ByteArray = mac("gone")
    private fun mac(text: String) = Mac.getInstance("HmacSHA256").run {
        init(store.getKey(SHARED, null) as SecretKey)
        doFinal(text.toByteArray())
    }

    override fun forget() = listOf(SIGN, SHARED).forEach { if (store.containsAlias(it)) store.deleteEntry(it) }

    private companion object { const val SIGN = "blinkercode-sign"; const val SHARED = "blinkercode-shared" }
}

fun BigInteger.hex64() = toString(16).padStart(64, '0')
