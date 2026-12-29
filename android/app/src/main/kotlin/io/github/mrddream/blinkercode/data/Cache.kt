package io.github.mrddream.blinkercode.data

import java.io.File

/** Dernières réponses du serveur, relues à l'ouverture : l'écran se remplit avant le premier échange réseau. */
class Cache(private val dir: File) {
    fun get(name: String): String? = runCatching { File(dir, "$name.json").readText() }.getOrNull()

    fun put(name: String, text: String) {
        runCatching {
            dir.mkdirs()
            val tmp = File(dir, "$name.tmp")
            tmp.writeText(text)
            tmp.renameTo(File(dir, "$name.json"))
        }
    }

    /** Au plus `max` réponses par famille (« chat- », « past- ») : les plus anciennes partent. */
    fun trim(prefix: String, max: Int) {
        dir.listFiles { f -> f.name.startsWith(prefix) }?.sortedByDescending { it.lastModified() }?.drop(max)?.forEach { it.delete() }
    }

    fun clear() { dir.deleteRecursively() }
}
