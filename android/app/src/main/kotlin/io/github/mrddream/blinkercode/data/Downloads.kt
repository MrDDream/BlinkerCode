package io.github.mrddream.blinkercode.data

import android.app.DownloadManager
import android.content.ActivityNotFoundException
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.webkit.MimeTypeMap
import androidx.core.content.FileProvider
import java.io.File
import java.io.IOException
import java.io.OutputStream

/** Fichier du serveur à télécharger. */
data class Fetch(val key: String, val name: String, val type: String, val path: String, val query: Map<String, String?> = emptyMap())

/** Où en est un téléchargement : `uri` une fois sur le téléphone, `error` s'il a échoué ; `progress` null : taille inconnue. */
data class Download(val progress: Float? = null, val uri: Uri? = null, val error: String? = null) {
    val running get() = uri == null && error == null
}

const val APK = "application/vnd.android.package-archive"

fun typeOf(name: String) = MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substringAfterLast('.', "").lowercase()) ?: "application/octet-stream"

/** Enregistre dans le dossier Téléchargements du téléphone ; avant Android 10, dans l'application (aucune permission à demander). */
suspend fun Context.saveDownload(f: Fetch, write: suspend (OutputStream) -> Unit): Uri {
    val name = f.name.substringAfterLast('/').ifBlank { "fichier" }
    if (Build.VERSION.SDK_INT < 29) {
        val file = File(cacheDir, "downloads").apply { mkdirs() }.resolve(name)
        try { file.outputStream().use { write(it) } } catch (e: Exception) { file.delete(); throw e }
        return FileProvider.getUriForFile(this, "$packageName.files", file)
    }
    val values = ContentValues().apply {
        put(MediaStore.Downloads.DISPLAY_NAME, name)
        put(MediaStore.Downloads.MIME_TYPE, f.type)
        put(MediaStore.Downloads.IS_PENDING, 1)
    }
    val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: throw IOException("storage")
    try {
        (contentResolver.openOutputStream(uri) ?: throw IOException("storage")).use { write(it) }
        contentResolver.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
    } catch (e: Exception) {
        contentResolver.delete(uri, null, null)
        throw e
    }
    return uri
}

/** Ouvre le fichier. Un APK s'installe depuis les Téléchargements : l'application ne demande pas le droit d'en installer. */
fun Context.openDownload(uri: Uri, type: String) {
    val downloads = Intent(DownloadManager.ACTION_VIEW_DOWNLOADS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    if (type == APK) return startActivity(downloads)
    try {
        startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, type).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
    } catch (_: ActivityNotFoundException) {
        startActivity(downloads)
    }
}
