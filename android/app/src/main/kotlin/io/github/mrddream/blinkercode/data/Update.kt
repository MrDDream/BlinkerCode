package io.github.mrddream.blinkercode.data

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import java.io.File
import java.io.OutputStream
import java.security.MessageDigest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** Nouvelle version téléchargée et vérifiée : même contenu que celui annoncé, même application. Null si ce n'est pas le cas. */
suspend fun Context.fetchUpdate(info: AppInfo, write: suspend (OutputStream) -> Unit): File? = withContext(Dispatchers.IO) {
    val dir = File(cacheDir, "updates").apply { deleteRecursively(); mkdirs() }
    val file = File(dir, "blinkercode.apk")
    file.outputStream().use { write(it) }
    val sum = MessageDigest.getInstance("SHA-256")
    file.inputStream().use { input ->
        val buffer = ByteArray(64 * 1024)
        while (true) { val n = input.read(buffer); if (n < 0) break; sum.update(buffer, 0, n) }
    }
    file.takeIf { sum.digest().hex() == info.sha256 && packageManager.getPackageArchiveInfo(it.path, 0)?.packageName == packageName } ?: run { file.delete(); null }
}

/** Android demande l'accord de la personne et refuse un fichier signé par une autre clé. */
fun Context.install(file: File) = startActivity(
    Intent(Intent.ACTION_VIEW).setDataAndType(FileProvider.getUriForFile(this, "$packageName.files", file), APK)
        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK),
)
