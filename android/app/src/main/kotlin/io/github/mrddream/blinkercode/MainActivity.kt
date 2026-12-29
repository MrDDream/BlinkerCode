package io.github.mrddream.blinkercode

import io.github.mrddream.blinkercode.data.Prefs
import kotlinx.coroutines.flow.drop
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.activity.SystemBarStyle
import android.graphics.Color
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.snapshotFlow
import androidx.core.content.IntentCompat
import androidx.lifecycle.lifecycleScope
import io.github.mrddream.blinkercode.ui.App
import io.github.mrddream.blinkercode.ui.BlinkerCodeTheme
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()
    private var left = 0L

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (Build.VERSION.SDK_INT >= 29) window.isNavigationBarContrastEnforced = false // barre du bas de la couleur de l'écran
        if (savedInstanceState == null) handle(intent)
        // Verrou actif : pas de contenu dans la liste des applications récentes
        lifecycleScope.launch {
            snapshotFlow { vm.lockOn }.collect {
                if (it) window.addFlags(WindowManager.LayoutParams.FLAG_SECURE) else window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
            }
        }
        lifecycleScope.launch { snapshotFlow { vm.language }.drop(1).collect { recreate() } }
        setContent {
            val dark = when (vm.theme) { "dark" -> true; "light" -> false; else -> isSystemInDarkTheme() }
            // Icônes de la barre d'état lisibles, même si le thème choisi n'est pas celui du téléphone
            LaunchedEffect(dark) {
                SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT) { dark }.let { enableEdgeToEdge(it, it) }
                if (Build.VERSION.SDK_INT >= 29) window.isNavigationBarContrastEnforced = false // l'appel précédent remet un voile
            }
            BlinkerCodeTheme(dark, vm.oled) { App(vm) }
        }
    }

    override fun attachBaseContext(base: Context) = super.attachBaseContext(base.inLanguage(Prefs(base).language))

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handle(intent)
    }

    override fun onStop() {
        super.onStop()
        if (!isChangingConfigurations) left = SystemClock.elapsedRealtime()
    }

    override fun onStart() {
        super.onStart()
        Alerts.sync(this)
        // Une minute de grâce : choisir une photo ou répondre à un appel ne reverrouille pas
        if (vm.prefs.lock && left > 0 && SystemClock.elapsedRealtime() - left > 60_000) vm.locked = true
    }

    private fun handle(intent: Intent) {
        when (intent.action) {
            Alerts.OPEN -> vm.openAlert(intent.getStringExtra("open").orEmpty(), intent.getStringExtra("slug").orEmpty(),
                intent.getStringExtra("agent").orEmpty(), intent.getStringExtra("branch"))
            Shortcuts.OPEN -> vm.openShortcut(intent.getStringExtra("what").orEmpty(), intent.getStringExtra("slug").orEmpty())
            Intent.ACTION_VIEW -> intent.dataString?.let(vm::openLink)
            Intent.ACTION_SEND -> vm.share(intent.getStringExtra(Intent.EXTRA_TEXT),
                listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)))
            Intent.ACTION_SEND_MULTIPLE -> vm.share(intent.getStringExtra(Intent.EXTRA_TEXT),
                IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty())
        }
    }
}
