package com.obsidianfit.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.obsidianfit.app.R

object ObsidianColors {
    val Canvas = Color(0xFF07090D)
    val Surface1 = Color(0xFF0F131B)
    val Surface2 = Color(0xFF161C27)
    val ElevatedGlass = Color(0xFF1C2434)
    val HairlineBorder = Color(0xFF232C3D)
    val HairlineHighlight = Color(0xFF33415C)

    val Cyan = Color(0xFF00E5FF)
    val CyanMuted = Color(0xFF00A8C6)
    val CyanGlow = Color(0x3300E5FF)
    val Cobalt = Color(0xFF3B82F6)
    val CobaltGlow = Color(0x2E3B82F6)

    val Amber = Color(0xFFFFB020)
    val AmberGlow = Color(0x26FFB020)
    val Rose = Color(0xFFFF4D6A)
    val RoseGlow = Color(0x26FF4D6A)
    val Emerald = Color(0xFF22C55E)
    val EmeraldGlow = Color(0x2622C55E)

    val TextPrimary = Color(0xFFF4F7FB)
    val TextSecondary = Color(0xFF8E9BB0)
    val TextTertiary = Color(0xFF5A677D)
}

val SpaceGroteskFontFamily = FontFamily(
    Font(R.font.space_grotesk_medium, FontWeight.Medium),
    Font(R.font.space_grotesk_semibold, FontWeight.SemiBold),
    Font(R.font.space_grotesk_bold, FontWeight.Bold),
)

val InterFontFamily = FontFamily(
    Font(R.font.inter_regular, FontWeight.Normal),
    Font(R.font.inter_medium, FontWeight.Medium),
    Font(R.font.inter_semibold, FontWeight.SemiBold),
    Font(R.font.inter_bold, FontWeight.Bold),
)

val JetBrainsMonoFontFamily = FontFamily(
    Font(R.font.jetbrains_mono_regular, FontWeight.Normal),
    Font(R.font.jetbrains_mono_medium, FontWeight.Medium),
    Font(R.font.jetbrains_mono_semibold, FontWeight.SemiBold),
    Font(R.font.jetbrains_mono_bold, FontWeight.Bold),
)

object ObsidianTextStyles {
    val monoStatLarge = TextStyle(
        fontFamily = JetBrainsMonoFontFamily,
        fontWeight = FontWeight.Bold,
        fontSize = 26.sp,
        lineHeight = 30.sp,
        fontFeatureSettings = "tnum",
        color = ObsidianColors.TextPrimary,
    )
    val monoStatMedium = TextStyle(
        fontFamily = JetBrainsMonoFontFamily,
        fontWeight = FontWeight.SemiBold,
        fontSize = 18.sp,
        lineHeight = 22.sp,
        fontFeatureSettings = "tnum",
        color = ObsidianColors.TextPrimary,
    )
    val monoLabel = TextStyle(
        fontFamily = JetBrainsMonoFontFamily,
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        lineHeight = 14.sp,
        letterSpacing = 0.8.sp,
        fontFeatureSettings = "tnum",
        color = ObsidianColors.TextSecondary,
    )
    val eyebrow = TextStyle(
        fontFamily = SpaceGroteskFontFamily,
        fontWeight = FontWeight.SemiBold,
        fontSize = 11.sp,
        lineHeight = 14.sp,
        letterSpacing = 1.6.sp,
        color = ObsidianColors.Cyan,
    )
}

private val ObsidianTypography = Typography(
    displayLarge = TextStyle(
        fontFamily = SpaceGroteskFontFamily,
        fontWeight = FontWeight.Bold,
        fontSize = 32.sp,
        lineHeight = 36.sp,
        letterSpacing = (-0.8).sp,
        color = ObsidianColors.TextPrimary,
    ),
    headlineLarge = TextStyle(
        fontFamily = SpaceGroteskFontFamily,
        fontWeight = FontWeight.Bold,
        fontSize = 26.sp,
        lineHeight = 31.sp,
        letterSpacing = (-0.5).sp,
        color = ObsidianColors.TextPrimary,
    ),
    headlineMedium = TextStyle(
        fontFamily = SpaceGroteskFontFamily,
        fontWeight = FontWeight.Bold,
        fontSize = 21.sp,
        lineHeight = 26.sp,
        letterSpacing = (-0.3).sp,
        color = ObsidianColors.TextPrimary,
    ),
    titleLarge = TextStyle(
        fontFamily = SpaceGroteskFontFamily,
        fontWeight = FontWeight.SemiBold,
        fontSize = 18.sp,
        lineHeight = 23.sp,
        letterSpacing = (-0.2).sp,
        color = ObsidianColors.TextPrimary,
    ),
    titleMedium = TextStyle(
        fontFamily = InterFontFamily,
        fontWeight = FontWeight.SemiBold,
        fontSize = 15.sp,
        lineHeight = 20.sp,
        color = ObsidianColors.TextPrimary,
    ),
    bodyLarge = TextStyle(
        fontFamily = InterFontFamily,
        fontWeight = FontWeight.Normal,
        fontSize = 15.sp,
        lineHeight = 22.sp,
        color = ObsidianColors.TextPrimary,
    ),
    bodyMedium = TextStyle(
        fontFamily = InterFontFamily,
        fontWeight = FontWeight.Normal,
        fontSize = 13.5.sp,
        lineHeight = 20.sp,
        color = ObsidianColors.TextSecondary,
    ),
    labelLarge = TextStyle(
        fontFamily = InterFontFamily,
        fontWeight = FontWeight.SemiBold,
        fontSize = 13.sp,
        lineHeight = 16.sp,
        letterSpacing = 0.2.sp,
        color = ObsidianColors.TextPrimary,
    ),
    labelMedium = TextStyle(
        fontFamily = InterFontFamily,
        fontWeight = FontWeight.Medium,
        fontSize = 11.5.sp,
        lineHeight = 15.sp,
        letterSpacing = 0.4.sp,
        color = ObsidianColors.TextSecondary,
    ),
    labelSmall = TextStyle(
        fontFamily = JetBrainsMonoFontFamily,
        fontWeight = FontWeight.Medium,
        fontSize = 10.sp,
        lineHeight = 13.sp,
        letterSpacing = 0.6.sp,
        color = ObsidianColors.TextSecondary,
    ),
)

private val ObsidianColorScheme = darkColorScheme(
    primary = ObsidianColors.Cyan,
    onPrimary = Color(0xFF041016),
    primaryContainer = Color(0xFF0B2933),
    onPrimaryContainer = ObsidianColors.Cyan,
    secondary = ObsidianColors.Cobalt,
    onSecondary = Color.White,
    secondaryContainer = Color(0xFF142442),
    onSecondaryContainer = Color(0xFF93C5FD),
    tertiary = ObsidianColors.Amber,
    background = ObsidianColors.Canvas,
    onBackground = ObsidianColors.TextPrimary,
    surface = ObsidianColors.Surface1,
    onSurface = ObsidianColors.TextPrimary,
    surfaceVariant = ObsidianColors.Surface2,
    onSurfaceVariant = ObsidianColors.TextSecondary,
    outline = ObsidianColors.HairlineBorder,
    outlineVariant = Color(0xFF1A2230),
    error = ObsidianColors.Rose,
    onError = Color.White,
)

@Composable
fun ObsidianFitTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = ObsidianColorScheme,
        typography = ObsidianTypography,
        content = content,
    )
}
