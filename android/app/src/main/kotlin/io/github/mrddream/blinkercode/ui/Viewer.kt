package io.github.mrddream.blinkercode.ui

import io.github.mrddream.blinkercode.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateCentroid
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.isSpecified
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.ChatFile
import io.github.mrddream.blinkercode.data.openDownload

/** Les images de la conversation affichée, dans l'ordre : la visionneuse passe de l'une à l'autre. */
val LocalPictures = compositionLocalOf<List<ChatFile>> { emptyList() }

/** Image en plein écran : glisser pour passer à la suivante, pincer ou toucher deux fois pour zoomer. */
@Composable
fun ImageViewer(vm: AppViewModel, first: ChatFile, onClose: () -> Unit) = Dialog(onClose, DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
    val context = LocalContext.current
    val around = LocalPictures.current
    // Figée à l'ouverture : une image qui arrive pendant ce temps ne décale rien
    val all = remember { around.distinctBy { it.id }.let { l -> if (l.any { it.id == first.id }) l else listOf(first) } }
    val pager = rememberPagerState(all.indexOfFirst { it.id == first.id }) { all.size }
    var zoomed by remember { mutableStateOf(false) }
    val f = all[pager.currentPage]
    Box(Modifier.fillMaxSize().background(Color.Black), Alignment.Center) {
        HorizontalPager(pager, Modifier.fillMaxSize(), pageSpacing = 16.dp, userScrollEnabled = !zoomed, key = { all[it].id }) { i ->
            Picture(vm, all[i], i == pager.settledPage) { if (i == pager.settledPage) zoomed = it }
        }
        Row(Modifier.align(Alignment.TopCenter).fillMaxWidth().background(Color.Black.copy(alpha = .45f)).safeDrawingPadding().padding(12.dp, 6.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
            val dark = Color.White.copy(alpha = .16f)
            Round(rememberVectorPainter(Icons.Default.Close), stringResource(R.string.close), onClose, color = dark, tint = Color.White)
            val fetch = vm.fetchOf(f)
            val d = vm.downloads[f.id]
            Column(Modifier.weight(1f)) {
                Text(f.name, color = Color.White, maxLines = 1, overflow = TextOverflow.MiddleEllipsis, style = MaterialTheme.typography.titleSmall)
                val place = if (all.size > 1) stringResource(R.string.image_of, pager.currentPage + 1, all.size) else null
                (d?.error ?: if (d?.uri != null) stringResource(R.string.file_saved) else place)?.let { Text(it, color = Color.White.copy(alpha = .75f), style = MaterialTheme.typography.bodySmall) }
            }
            if (d?.running == true) CircularProgressIndicator(Modifier.padding(12.dp).size(24.dp), Color.White, 3.dp)
            else Round(painterResource(if (d?.uri != null) R.drawable.ic_open else R.drawable.ic_download), stringResource(if (d?.uri != null) R.string.open_file else R.string.download, f.name),
                { val uri = d?.uri; if (uri != null) context.openDownload(uri, f.type) else vm.download(fetch) }, color = dark, tint = Color.White)
        }
    }
}

/** Une page de la visionneuse. À taille normale, un doigt fait défiler les images ; agrandie, il déplace celle-ci. */
@Composable
private fun Picture(vm: AppViewModel, f: ChatFile, shown: Boolean, onZoom: (Boolean) -> Unit) {
    val bmp by produceState(vm.thumb(f.id), f.id) { vm.bigImage(f.id)?.let { value = it } }
    var scale by remember { mutableFloatStateOf(1f) }
    var shift by remember { mutableStateOf(Offset.Zero) }
    fun move(to: Float, by: Offset, around: Offset, area: IntSize) {
        val next = to.coerceIn(1f, 8f)
        // Le point visé reste sous le doigt
        val c = around - Offset(area.width / 2f, area.height / 2f)
        val s = c - (c - shift) * (next / scale) + by
        val x = area.width * (next - 1) / 2
        val y = area.height * (next - 1) / 2
        shift = Offset(s.x.coerceIn(-x, x), s.y.coerceIn(-y, y))
        scale = next
    }
    // Quittée : elle retrouve sa taille
    LaunchedEffect(shown) { if (!shown) { scale = 1f; shift = Offset.Zero } }
    LaunchedEffect(shown, scale > 1f) { if (shown) onZoom(scale > 1f) }
    Box(Modifier.fillMaxSize().clipToBounds()
        .pointerInput(Unit) {
            awaitEachGesture {
                awaitFirstDown(requireUnconsumed = false)
                var slid = Offset.Zero
                do {
                    val e = awaitPointerEvent()
                    val two = e.changes.count { it.pressed } > 1
                    if (two || scale > 1f) {
                        val pan = e.calculatePan()
                        slid += pan
                        // Un doigt qui tremble reste un toucher
                        if (two || slid.getDistance() > viewConfiguration.touchSlop) {
                            move(scale * e.calculateZoom(), pan, e.calculateCentroid(useCurrent = false).takeIf { it.isSpecified } ?: Offset.Zero, size)
                            e.changes.forEach { if (it.positionChanged()) it.consume() }
                        }
                    }
                } while (e.changes.any { it.pressed })
            }
        }
        .pointerInput(Unit) { detectTapGestures(onDoubleTap = { move(if (scale > 1f) 1f else 3f, Offset.Zero, it, size) }) }, Alignment.Center) {
        bmp?.let {
            Image(it.asImageBitmap(), stringResource(R.string.image, f.name), Modifier.fillMaxSize().graphicsLayer { scaleX = scale; scaleY = scale; translationX = shift.x; translationY = shift.y }, contentScale = ContentScale.Fit)
        } ?: CircularProgressIndicator(color = Color.White)
    }
}
