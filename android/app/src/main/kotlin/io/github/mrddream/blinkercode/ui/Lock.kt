package io.github.mrddream.blinkercode.ui

import android.app.Activity
import android.app.KeyguardManager
import android.content.Context
import android.hardware.biometrics.BiometricManager.Authenticators
import android.hardware.biometrics.BiometricPrompt
import android.os.Build
import android.os.CancellationSignal
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import io.github.mrddream.blinkercode.R

fun Context.canLock() = getSystemService(KeyguardManager::class.java).isDeviceSecure

/** Empreinte, visage ou code du téléphone. Avant Android 11 : l'écran de code du système. */
@Composable
fun LockScreen(onUnlock: () -> Unit) {
    val context = LocalContext.current
    val title = stringResource(R.string.unlock)
    val legacy = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { if (it.resultCode == Activity.RESULT_OK) onUnlock() }
    fun ask() {
        // Verrouillage retiré du téléphone : plus rien à demander
        if (!context.canLock()) return onUnlock()
        if (Build.VERSION.SDK_INT >= 30) {
            BiometricPrompt.Builder(context).setTitle(title).setAllowedAuthenticators(Authenticators.BIOMETRIC_WEAK or Authenticators.DEVICE_CREDENTIAL).build()
                .authenticate(CancellationSignal(), context.mainExecutor, object : BiometricPrompt.AuthenticationCallback() {
                    override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult?) = onUnlock()
                })
        } else {
            @Suppress("DEPRECATION")
            context.getSystemService(KeyguardManager::class.java).createConfirmDeviceCredentialIntent(title, null)?.let(legacy::launch)
        }
    }
    LaunchedEffect(Unit) { ask() }
    Column(Modifier.fillMaxSize(), Arrangement.spacedBy(16.dp, Alignment.CenterVertically), Alignment.CenterHorizontally) {
        Text(stringResource(R.string.locked), style = MaterialTheme.typography.titleLarge)
        Button(::ask) { Text(title) }
    }
}
