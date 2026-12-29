package io.github.mrddream.blinkercode.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import io.github.mrddream.blinkercode.R

// Gris neutres et boutons noirs (ou clairs, la nuit) ; la sarcelle de BlinkerCode sert d'accent.
// surfaceContainer : le cadre. surface : le panneau. surfaceContainerLow : ce qui flotte (boutons, saisie, panneaux bas).
private val Light = lightColorScheme(
    primary = Color(0xFF1A1A19), onPrimary = Color.White,
    primaryContainer = Color(0xFFE6E6E3), onPrimaryContainer = Color(0xFF1A1A19),
    secondary = Color(0xFF006A60), onSecondary = Color.White,
    secondaryContainer = Color(0xFFE1F0ED), onSecondaryContainer = Color(0xFF1A1A19),
    tertiaryContainer = Color(0xFFFBEBD0), onTertiaryContainer = Color(0xFF2B1700),
    background = Color(0xFFECECEA), onBackground = Color(0xFF1A1A19),
    surface = Color.White, onSurface = Color(0xFF1A1A19),
    surfaceContainerLowest = Color.White, surfaceContainerLow = Color.White,
    surfaceContainer = Color(0xFFECECEA), surfaceContainerHigh = Color(0xFFF1F1EF),
    surfaceContainerHighest = Color(0xFFE3E3E0), onSurfaceVariant = Color(0xFF63635F),
    outline = Color(0xFF8A8A85), outlineVariant = Color(0xFFDEDEDA),
    inverseSurface = Color(0xFF2B2B29), inverseOnSurface = Color(0xFFF4F4F1),
    error = Color(0xFFB3261E), errorContainer = Color(0xFFFFDAD6), onErrorContainer = Color(0xFF410002),
)
private val Dark = darkColorScheme(
    primary = Color(0xFFF1F0EC), onPrimary = Color(0xFF1A1A19),
    primaryContainer = Color(0xFF3B3B38), onPrimaryContainer = Color(0xFFF1F0EC),
    secondary = Color(0xFF82D5C8), onSecondary = Color(0xFF003731),
    secondaryContainer = Color(0xFF2A3F3B), onSecondaryContainer = Color(0xFFF1F0EC),
    tertiaryContainer = Color(0xFF4A3818), onTertiaryContainer = Color(0xFFFFE3BC),
    background = Color(0xFF141413), onBackground = Color(0xFFF1F0EC),
    surface = Color(0xFF1F1F1D), onSurface = Color(0xFFF1F0EC),
    surfaceContainerLowest = Color(0xFF0F0F0E), surfaceContainerLow = Color(0xFF2A2A28),
    surfaceContainer = Color(0xFF141413), surfaceContainerHigh = Color(0xFF353532),
    surfaceContainerHighest = Color(0xFF42423E), onSurfaceVariant = Color(0xFFB4B3AC),
    outline = Color(0xFF8A8A84), outlineVariant = Color(0xFF3D3D3A),
    inverseSurface = Color(0xFFF1F0EC), inverseOnSurface = Color(0xFF2B2B29),
    error = Color(0xFFFFB4AB), errorContainer = Color(0xFF93000A), onErrorContainer = Color(0xFFFFDAD6),
)

// Écrans OLED : fond noir, les pixels sont éteints. Les surfaces posées dessus restent à peine visibles, et cernées d'un trait.
private val Oled = Dark.copy(
    background = Color.Black, surface = Color.Black, surfaceContainer = Color.Black, surfaceContainerLowest = Color.Black,
    surfaceContainerLow = Color(0xFF131312), surfaceContainerHigh = Color(0xFF1E1E1C), surfaceContainerHighest = Color(0xFF292927),
    primaryContainer = Color(0xFF2A2A28), secondaryContainer = Color(0xFF17302C), tertiaryContainer = Color(0xFF35270E), outlineVariant = Color(0xFF2C2C2A),
)

/** Écriture du nom « BlinkerCode » ; le fichier ne contient que ces lettres. */
val Brand = FontFamily(Font(R.font.archivo, FontWeight.Bold))

@Composable
fun BlinkerCodeTheme(dark: Boolean, oled: Boolean = false, content: @Composable () -> Unit) =
    MaterialTheme(if (!dark) Light else if (oled) Oled else Dark, content = content)
