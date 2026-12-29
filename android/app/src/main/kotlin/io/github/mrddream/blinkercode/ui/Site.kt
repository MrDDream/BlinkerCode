package io.github.mrddream.blinkercode.ui

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*
import kotlinx.coroutines.delay

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.webkit.*
import androidx.activity.compose.BackHandler
import androidx.compose.ui.viewinterop.AndroidView
import java.util.concurrent.Semaphore
import kotlinx.coroutines.runBlocking

// Aperçu du site d'un projet. Le téléphone n'atteint jamais le site : chaque fichier est demandé à BlinkerCode par une
// requête signée, comme le reste, puis donné à la page. Le nom « .invalid » n'existe nulle part.

private const val HOST = "site.invalid"

@Composable
fun SiteScreen(vm: AppViewModel) {
    val slug = vm.gitSlug
    var site by remember(slug) { mutableStateOf<Site?>(null) }
    var why by remember(slug) { mutableStateOf("") }
    var token by remember(slug) { mutableStateOf("") }
    var turn by remember { mutableIntStateOf(0) }
    var started by remember(slug) { mutableStateOf(false) }
    var asked by remember(slug) { mutableStateOf(false) }
    val page = remember { mutableStateOf<WebView?>(null) }
    WhileVisible("$slug$turn$started${token.isEmpty()}") {
        do {
            val (s, w) = vm.site(slug)
            if (s != null) site = s
            why = w
            // Un seul site lancé : inutile de demander lequel
            if (!asked && token.isEmpty() && s?.here?.size == 1 && (started || s.folders.isEmpty())) { asked = true; vm.showSite(slug, s.here[0].port, null) { token = it } }
            delay(1_500)
        } while (token.isEmpty() && s?.server?.running == true)
    }
    BackHandler(token.isNotEmpty()) { page.value?.takeIf { it.canGoBack() }?.goBack() ?: run { token = "" } }
    Screen(vm, vm.projects?.firstOrNull { it.slug == slug }?.name ?: slug, null, { Text(stringResource(R.string.site), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) },
        lead = { BackButton { if (token.isNotEmpty()) token = "" else vm.back() } },
        actions = { Round(rememberVectorPainter(Icons.Default.Refresh), stringResource(R.string.refresh), { if (token.isNotEmpty()) page.value?.reload() else turn++ }) }) {
        if (token.isNotEmpty()) { SitePage(vm, slug, token, page); return@Screen }
        val s = site
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), Arrangement.spacedBy(12.dp)) {
            if (why.isNotEmpty()) Text(why, Modifier.padding(12.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (s == null) { if (why.isEmpty()) Skeleton(4); return@Column }
            if (s.here.isNotEmpty() || s.folders.isNotEmpty()) Column {
                for (x in s.here) Entry(stringResource(R.string.site_port, x.port), x.cmd, { vm.showSite(slug, x.port, null) { token = it } }) { Icon(painterResource(R.drawable.ic_globe), null, Modifier.size(22.dp)) }
                for (f in s.folders) Entry(if (f == ".") "index.html" else "$f/index.html", stringResource(R.string.site_static), { vm.showSite(slug, null, f) { token = it } }) { Icon(painterResource(R.drawable.ic_file), null, Modifier.size(22.dp)) }
            }
            val running = s.server?.running == true
            if (s.command.isNotEmpty() || running) Panel {
                Text(s.command, style = MaterialTheme.typography.bodyMedium, fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace)
                if (running) {
                    if (s.here.isEmpty()) Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) { CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp); Text(stringResource(R.string.site_starting)) }
                    OutlinedButton({ vm.stopSite(slug) { started = false; asked = false; turn++ } }, Modifier.fillMaxWidth().heightIn(min = 48.dp), !vm.busy) { Text(stringResource(R.string.site_stop)) }
                } else Button({ vm.startSite(slug) { started = true; asked = false; turn++ } }, Modifier.fillMaxWidth().heightIn(min = 48.dp), !vm.busy) { Text(stringResource(R.string.site_start)) }
                if (s.server != null && s.server.output.isNotBlank() && s.here.isEmpty()) CodeBlock(s.server.output.trim().takeLast(4_000), wrap = true)
            } else if (s.here.isEmpty() && s.folders.isEmpty()) Text(s.error.ifEmpty { stringResource(R.string.site_none) }, Modifier.padding(12.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@SuppressLint("SetJavaScriptEnabled") // le site de la personne ; aucune passerelle vers l'application n'est donnée à la page
@Composable
private fun ColumnScope.SitePage(vm: AppViewModel, slug: String, token: String, page: MutableState<WebView?>) {
    var loading by remember { mutableStateOf(true) }
    if (loading) LinearProgressIndicator(Modifier.fillMaxWidth())
    AndroidView({ c ->
        WebView(c).apply {
            forget() // l’application a pu être arrêtée pendant l’aperçu d’un autre site
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.setGeolocationEnabled(false)
            settings.cacheMode = WebSettings.LOAD_NO_CACHE
            settings.useWideViewPort = true
            settings.loadWithOverviewMode = true
            settings.builtInZoomControls = true
            settings.displayZoomControls = false
            // Un site peut installer un relais (service worker) : il échapperait à la lecture signée
            ServiceWorkerController.getInstance().apply {
                serviceWorkerWebSettings.blockNetworkLoads = true
                setServiceWorkerClient(object : ServiceWorkerClient() { override fun shouldInterceptRequest(request: WebResourceRequest) = refused(404) })
            }
            webViewClient = Reader(c, vm, slug, token) { loading = it }
            loadUrl("https://$HOST/")
            page.value = this
        }
    }, Modifier.weight(1f).fillMaxWidth(), onRelease = {
        page.value = null
        it.stopLoading()
        it.clearCache(true)
        it.destroy()
        forget()
    })
}

private fun forget() { WebStorage.getInstance().deleteAllData(); CookieManager.getInstance().removeAllCookies(null) }

private fun refused(status: Int) = WebResourceResponse("text/plain", "utf-8", status, "Refused", mapOf("Cache-Control" to "no-store"), "".byteInputStream())

private class Reader(private val c: Context, private val vm: AppViewModel, private val slug: String, private val token: String, private val onLoading: (Boolean) -> Unit) : WebViewClient() {
    private val few = Semaphore(8)

    override fun onPageStarted(view: WebView, url: String, favicon: android.graphics.Bitmap?) = onLoading(true)
    override fun onPageFinished(view: WebView, url: String) = onLoading(false)

    /** Un lien qui sort du site s'ouvre dans le navigateur, si la personne l'a touché. */
    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
        if (request.url.host == HOST && request.url.scheme == "https") return false
        if (request.hasGesture() && request.isForMainFrame && request.url.scheme in listOf("http", "https")) runCatching { c.startActivity(Intent(Intent.ACTION_VIEW, request.url)) }
        return true
    }

    /** Appelé hors du fil de l'écran : on peut attendre la réponse. */
    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
        val u = request.url
        if (u.host != HOST) return null
        if (request.method != "GET" && request.method != "HEAD") return refused(501) // lecture seule
        val path = (u.encodedPath?.ifEmpty { null } ?: "/") + (u.encodedQuery?.let { "?$it" } ?: "")
        val accept = request.requestHeaders.entries.firstOrNull { it.key.equals("accept", true) }?.value.orEmpty()
        few.acquire()
        return try {
            val (head, data) = runBlocking { vm.sitePage(slug, token, path, accept) }
            val charset = Regex("charset=\"?([\\w-]+)", RegexOption.IGNORE_CASE).find(head.type)?.groupValues?.get(1)
            val status = head.status.takeIf { it in 200..299 || it in 400..599 } ?: 502
            WebResourceResponse(head.type.substringBefore(';').trim().ifEmpty { "application/octet-stream" }, charset ?: "utf-8", status, "Site", mapOf("Cache-Control" to "no-store"), data.inputStream())
        } catch (e: Exception) {
            WebResourceResponse("text/plain", "utf-8", 502, "Site", emptyMap(), vm.explain(e).byteInputStream())
        } finally {
            few.release()
        }
    }
}
