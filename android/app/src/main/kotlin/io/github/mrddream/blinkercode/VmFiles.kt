package io.github.mrddream.blinkercode

// Fichiers joints, téléchargements, images et logos.

import android.app.Application
import android.graphics.Bitmap
import android.net.Uri
import androidx.lifecycle.viewModelScope
import io.github.mrddream.blinkercode.data.ApiException
import io.github.mrddream.blinkercode.data.ChatFile
import io.github.mrddream.blinkercode.data.ChatTarget
import io.github.mrddream.blinkercode.data.Download
import io.github.mrddream.blinkercode.data.Fetch
import io.github.mrddream.blinkercode.data.FileTooBig
import io.github.mrddream.blinkercode.data.LocalFile
import io.github.mrddream.blinkercode.data.LocalFiles
import io.github.mrddream.blinkercode.data.MAX_FILES
import io.github.mrddream.blinkercode.data.Project
import io.github.mrddream.blinkercode.data.saveDownload
import io.github.mrddream.blinkercode.data.typeOf
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

// --- Fichiers

fun AppViewModel.attach(uris: List<Uri>) {
    viewModelScope.launch {
        for (u in uris) {
            if (files.size >= MAX_FILES) { message = text(R.string.error_count); break }
            try {
                files += LocalFiles.import(getApplication(), u)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                message = text(if (e is FileTooBig) R.string.error_size else R.string.error_read)
            }
        }
    }
}

fun AppViewModel.detach(f: LocalFile) { files.remove(f); f.file.delete() }

/** Contenu partagé depuis une autre application : ajouté à la saisie en cours. */
fun AppViewModel.share(text: String?, uris: List<Uri>) {
    if (access != Access.Ready) return
    if (place is Place.Past) newChat() else tab = Tab.Chat
    if (!text.isNullOrBlank()) write(listOf(draft, text.take(AppViewModel.MAX_MESSAGE)).filter { it.isNotBlank() }.joinToString("\n"))
    attach(uris)
}
// --- Téléchargements

fun AppViewModel.fetchOf(f: ChatFile) = Fetch(f.id, f.name, f.type, "m/api/attachments/${f.id}", mapOf("download" to "1"))
fun AppViewModel.fetchOf(t: ChatTarget, sid: String, path: String) =
    Fetch("${t.key}:$sid:$path", path.substringAfterLast('/'), typeOf(path), "m/api/projects/${t.slug}/chat/file", t.query + mapOf("sid" to sid, "path" to path, "raw" to "1"))

fun AppViewModel.download(f: Fetch) {
    if (downloads[f.key]?.running == true) return
    downloads[f.key] = Download()
    viewModelScope.launch {
        downloads[f.key] = try {
            var shown = 0L
            Download(uri = getApplication<Application>().saveDownload(f) { out ->
                api.download(f, out) { got, total ->
                    if (total > 0 && got - shown > total / 100) { shown = got; downloads[f.key] = Download(got.toFloat() / total) }
                }
            })
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (revoked(e)) { downloads.remove(f.key); return@launch }
            Download(error = explain(e))
        }
    }
}

fun AppViewModel.thumb(id: String): Bitmap? = images.get(id)

/** La même image, assez fine pour zoomer ; pas gardée en mémoire. */
suspend fun AppViewModel.bigImage(id: String): Bitmap? = try {
    val raw = api.file(id)
    withContext(Dispatchers.Default) { LocalFiles.decode(raw, 2400) }
} catch (e: CancellationException) {
    throw e
} catch (_: Exception) {
    null
}

suspend fun AppViewModel.image(id: String): Bitmap? = images.get(id) ?: try {
    val raw = api.file(id)
    withContext(Dispatchers.Default) { LocalFiles.decode(raw, 900) }?.also { images.put(id, it) }
} catch (e: CancellationException) {
    throw e
} catch (_: Exception) {
    null
}

fun AppViewModel.cachedLogo(p: Project): Bitmap? = logos.get("${p.slug}:${p.icon}")

suspend fun AppViewModel.logo(p: Project): Bitmap? {
    val key = "${p.slug}:${p.icon}"
    if (p.icon == 0L || key in noLogo) return null
    return logos.get(key) ?: try {
        val raw = api.icon(p.slug)
        withContext(Dispatchers.Default) { LocalFiles.logo(raw, 144) }.also { if (it != null) logos.put(key, it) else noLogo += key }
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        if (e is ApiException && e.status != 401) noLogo += key // absent, ou serveur plus ancien : inutile d'insister
        null
    }
}
