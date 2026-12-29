package io.github.mrddream.blinkercode.ui

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.*
import io.github.mrddream.blinkercode.AppViewModel
import io.github.mrddream.blinkercode.data.isPrivateHost
import java.net.InetAddress
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Vrai si le serveur est sur le réseau local et qu'Android 17 en refuse l'accès : les connexions attendraient sans fin. */
val LocalBlocked = compositionLocalOf { false }

fun localNetworkAllowed(context: Context) =
    Build.VERSION.SDK_INT < 37 || context.checkSelfPermission(Manifest.permission.ACCESS_LOCAL_NETWORK) == PackageManager.PERMISSION_GRANTED

/** Adresse du réseau local ou d'un VPN, écrite telle quelle ou derrière un nom de domaine. */
suspend fun isLocalServer(host: String) = isPrivateHost(host) || withContext(Dispatchers.IO) {
    runCatching { InetAddress.getAllByName(host).any { isPrivateHost(it.hostAddress.orEmpty()) } }.getOrDefault(false)
}

/** Demande l'accès au réseau local s'il le faut pour joindre `host`, puis continue dans tous les cas (un VPN peut s'en passer). */
@Composable
fun rememberLocalNetwork(vm: AppViewModel, then: () -> Unit): (String) -> Unit {
    val scope = rememberCoroutineScope()
    val next by rememberUpdatedState(then)
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { vm.checkLocal(); next() }
    return { host ->
        scope.launch {
            if (!localNetworkAllowed(vm.getApplication()) && isLocalServer(host)) {
                vm.prefs.localAsked = true
                permission.launch(Manifest.permission.ACCESS_LOCAL_NETWORK)
            } else next()
        }
    }
}
