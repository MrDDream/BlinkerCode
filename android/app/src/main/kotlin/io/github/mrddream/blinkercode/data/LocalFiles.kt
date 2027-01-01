package io.github.mrddream.blinkercode.data

import com.caverock.androidsvg.SVG
import android.graphics.Canvas
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import android.provider.OpenableColumns
import java.io.File
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

const val MAX_FILE = 50L * 1024 * 1024
const val MAX_FILES = 10
private const val MAX_SIDE = 2048

/** Fichier choisi, copié dans le cache de l'application en attendant l'envoi. */
data class LocalFile(val file: File, val name: String, val type: String) {
    val isImage get() = type.startsWith("image/") && type != "image/svg+xml"
}

class FileTooBig : Exception()

object LocalFiles {
    fun folder(c: Context) = File(c.cacheDir, "envois").apply { mkdirs() }

    /** Copie le fichier. Les photos sont réduites et réécrites, donc sans position ni autres métadonnées. */
    suspend fun import(c: Context, uri: Uri): LocalFile = withContext(Dispatchers.IO) {
        require(uri.scheme == "content") // jamais file:// : une autre application pourrait viser nos propres fichiers
        val cr = c.contentResolver
        var name = "fichier"
        cr.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) name = it.getString(0) ?: name }
        val type = cr.getType(uri).orEmpty()
        val out = File(folder(c), UUID.randomUUID().toString())
        var total = 0L
        cr.openInputStream(uri).use { input ->
            requireNotNull(input)
            out.outputStream().use { o ->
                val buf = ByteArray(65536)
                while (true) {
                    val n = input.read(buf).also { if (it > 0) total += it }
                    if (n < 0) break
                    if (total > MAX_FILE) { out.delete(); throw FileTooBig() }
                    o.write(buf, 0, n)
                }
            }
        }
        if (type in listOf("image/jpeg", "image/png", "image/webp", "image/heic", "image/heif")) shrink(out, name, type) else LocalFile(out, name, type)
    }

    /** Photo de profil : le carré du milieu, 512 pixels, sans position ni autres métadonnées. Null : image illisible. */
    suspend fun square(c: Context, uri: Uri): ByteArray? {
        val f = import(c, uri).file
        return withContext(Dispatchers.IO) {
            try {
                val raw = decode(f.readBytes(), 1024) ?: return@withContext null
                val side = minOf(raw.width, raw.height)
                val cut = Bitmap.createBitmap(raw, (raw.width - side) / 2, (raw.height - side) / 2, side, side)
                val small = if (side > 512) Bitmap.createScaledBitmap(cut, 512, 512, true) else cut
                java.io.ByteArrayOutputStream().also { small.compress(if (small.hasAlpha()) Bitmap.CompressFormat.PNG else Bitmap.CompressFormat.JPEG, 88, it) }.toByteArray()
            } finally {
                f.delete()
            }
        }
    }

    private fun shrink(f: File, name: String, type: String): LocalFile {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(f.path, o)
        val side = maxOf(o.outWidth, o.outHeight)
        if (side <= 0) return LocalFile(f, name, type)
        var sample = 1
        while (side / (sample * 2) >= MAX_SIDE) sample *= 2
        val raw = BitmapFactory.decodeFile(f.path, BitmapFactory.Options().apply { inSampleSize = sample }) ?: return LocalFile(f, name, type)
        val angle = when (runCatching { ExifInterface(f.path).getAttributeInt(ExifInterface.TAG_ORIENTATION, 1) }.getOrDefault(1)) {
            ExifInterface.ORIENTATION_ROTATE_90 -> 90f
            ExifInterface.ORIENTATION_ROTATE_180 -> 180f
            ExifInterface.ORIENTATION_ROTATE_270 -> 270f
            else -> 0f
        }
        val scale = minOf(1f, MAX_SIDE.toFloat() / maxOf(raw.width, raw.height))
        val m = Matrix().apply { postScale(scale, scale); postRotate(angle) }
        val bmp = Bitmap.createBitmap(raw, 0, 0, raw.width, raw.height, m, true)
        val png = type == "image/png" // captures d'écran : texte net
        f.outputStream().use { bmp.compress(if (png) Bitmap.CompressFormat.PNG else Bitmap.CompressFormat.JPEG, 88, it) }
        return LocalFile(f, name.substringBeforeLast('.', name) + if (png) ".png" else ".jpg", if (png) "image/png" else "image/jpeg")
    }

    /** Logo d'un projet : image courante ou SVG, dessiné à la taille voulue. */
    fun logo(bytes: ByteArray, side: Int): Bitmap? {
        if (!String(bytes, 0, minOf(bytes.size, 4096)).contains("<svg", true)) return decode(bytes, side)
        return try {
            val svg = SVG.getFromInputStream(bytes.inputStream())
            if (svg.documentViewBox == null && svg.documentWidth > 0 && svg.documentHeight > 0) svg.setDocumentViewBox(0f, 0f, svg.documentWidth, svg.documentHeight)
            svg.setDocumentWidth("100%"); svg.setDocumentHeight("100%")
            Bitmap.createBitmap(side, side, Bitmap.Config.ARGB_8888).also { svg.renderToCanvas(Canvas(it)) }
        } catch (_: Exception) {
            null
        } catch (_: StackOverflowError) { // SVG trop imbriqué
            null
        }
    }

    fun decode(bytes: ByteArray, side: Int): Bitmap? {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, o)
        var sample = 1
        while (maxOf(o.outWidth, o.outHeight) / (sample * 2) >= side) sample *= 2
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = sample })
    }
}
