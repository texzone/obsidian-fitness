package com.obsidianfit.app.ui.components

import android.graphics.SurfaceTexture
import android.view.TextureView
import android.view.ViewGroup
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.ViewInAr
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import coil.compose.AsyncImage
import com.obsidianfit.app.data.media.ExerciseThumbSource
import com.obsidianfit.app.data.media.ExerciseVideoSource
import com.obsidianfit.app.data.media.MediaResolver
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.ui.theme.ObsidianColors
import com.obsidianfit.app.ui.theme.ObsidianTextStyles
import kotlinx.coroutines.delay

private val POSTERIOR_ZONES = setOf(
    "latissimus_dorsi", "rhomboids", "trapezius_middle", "trapezius_lower",
    "trapezius_upper", "erector_spinae", "teres_major", "posterior_deltoid",
    "rotator_cuff", "triceps_brachii_long", "triceps_brachii_lateral",
    "triceps_brachii_medial", "gluteus_maximus", "gluteus_medius",
    "hamstrings", "gastrocnemius", "soleus",
)

/**
 * Hero 3D Animation & Anatomical Visual Stage.
 * - Plays synced/bundled Blender MP4 silently via hardware-decoded Media3 ExoPlayer (TextureView)
 *   with Coil WebP poster fade-in underneath.
 * - When an exercise's MP4 isn't bundled/synced yet, renders an obsidian-lit athletic anatomical
 *   figure with electric-cyan primary & cobalt secondary glowing muscle zones.
 */
@Composable
fun AnatomicalVisualStage(
    exercise: Exercise,
    videoSource: ExerciseVideoSource?,
    thumbSource: ExerciseThumbSource?,
    onWatchVideo: () -> Unit,
    modifier: Modifier = Modifier,
    stageHeight: Dp = 224.dp,
    animatePulse: Boolean = true,
    enableVideoPlayback: Boolean = true,
) {
    val defaultPosterior = remember(exercise.id) {
        exercise.primaryAnatomyZones.any { it in POSTERIOR_ZONES } ||
            exercise.muscleGroupId in setOf("back", "triceps", "hamstrings-calves")
    }
    var showRearView by remember(exercise.id) { mutableStateOf(defaultPosterior) }

    Box(
        modifier = modifier
            .fillMaxWidth()
            .height(stageHeight)
            .clip(RoundedCornerShape(22.dp))
            .background(
                Brush.verticalGradient(
                    colors = listOf(
                        Color(0xFF0C1119),
                        Color(0xFF090D14),
                        Color(0xFF070A10),
                    )
                )
            )
            .border(
                width = 1.dp,
                brush = Brush.verticalGradient(
                    listOf(ObsidianColors.HairlineHighlight, ObsidianColors.HairlineBorder)
                ),
                shape = RoundedCornerShape(22.dp),
            )
    ) {
        if (videoSource != null) {
            BlenderVideoLoopLayer(
                videoSource = videoSource,
                thumbSource = thumbSource,
                enableVideoPlayback = enableVideoPlayback,
                modifier = Modifier.fillMaxSize(),
            )
        } else if (thumbSource != null) {
            ExercisePosterImage(
                thumbSource = thumbSource,
                contentDescription = exercise.name,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            ObsidianMannequinStageCanvas(
                primaryZones = exercise.primaryAnatomyZones.toSet(),
                secondaryZones = exercise.secondaryAnatomyZones.toSet(),
                muscleGroupId = exercise.muscleGroupId,
                isRearView = showRearView,
                animatePulse = animatePulse,
                modifier = Modifier.fillMaxSize(),
            )
        }

        // Top overlay bar: stage telemetry badge + Watch Form Video button
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .align(Alignment.TopCenter)
                .padding(horizontal = 12.dp, vertical = 12.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(999.dp))
                    .background(Color(0xCC0A0F17))
                    .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(999.dp))
                    .clickable(enabled = videoSource == null) { showRearView = !showRearView }
                    .padding(horizontal = 10.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    imageVector = Icons.Rounded.ViewInAr,
                    contentDescription = null,
                    tint = ObsidianColors.Cyan,
                    modifier = Modifier.size(13.dp),
                )
                Spacer(modifier = Modifier.width(6.dp))
                Text(
                    text = if (videoSource != null) {
                        "3D LOOP"
                    } else if (showRearView) {
                        "REAR · FLIP"
                    } else {
                        "FRONT · FLIP"
                    },
                    style = ObsidianTextStyles.monoLabel.copy(
                        fontSize = 10.sp,
                        color = ObsidianColors.TextPrimary,
                    ),
                    maxLines = 1,
                )
            }

            if (exercise.videoUrl.isNotBlank()) {
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(Color(0xD90E1724))
                        .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.5f), RoundedCornerShape(999.dp))
                        .clickable(onClick = onWatchVideo)
                        .padding(horizontal = 10.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        modifier = Modifier
                            .size(16.dp)
                            .clip(CircleShape)
                            .background(ObsidianColors.Cyan),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.PlayArrow,
                            contentDescription = "Watch form video",
                            tint = Color(0xFF041016),
                            modifier = Modifier.size(12.dp),
                        )
                    }
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = "Watch Demo",
                        style = MaterialTheme.typography.labelMedium.copy(
                            color = ObsidianColors.TextPrimary,
                            fontWeight = FontWeight.SemiBold,
                            fontSize = 11.5.sp,
                        ),
                        maxLines = 1,
                    )
                }
            }
        }

        // Bottom legend overlay with subtle dark glass pill for contrast over bright 3D studio floor
        Row(
            modifier = Modifier
                .align(Alignment.BottomStart)
                .padding(horizontal = 12.dp, vertical = 10.dp)
                .clip(RoundedCornerShape(8.dp))
                .background(Color(0xC8070A10))
                .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(8.dp))
                .padding(horizontal = 9.dp, vertical = 4.5.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            LegendDot(color = ObsidianColors.Cyan, label = "Primary")
            LegendDot(color = ObsidianColors.Cobalt, label = "Secondary")
        }

        // Equipment & rep tempo pill bottom-right
        Box(
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .padding(horizontal = 12.dp, vertical = 10.dp)
                .clip(RoundedCornerShape(8.dp))
                .background(Color(0xB8090D14))
                .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(8.dp))
                .padding(horizontal = 8.dp, vertical = 4.dp),
        ) {
            Text(
                text = exercise.equipment.replace('-', ' ').uppercase(),
                style = ObsidianTextStyles.monoLabel.copy(
                    fontSize = 9.5.sp,
                    color = ObsidianColors.Cyan,
                ),
            )
        }
    }
}

@Composable
private fun LegendDot(color: Color, label: String) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(
            modifier = Modifier
                .size(7.dp)
                .clip(CircleShape)
                .background(color),
        )
        Spacer(modifier = Modifier.width(5.dp))
        Text(
            text = label,
            style = ObsidianTextStyles.monoLabel.copy(fontSize = 10.sp),
        )
    }
}

@Composable
fun ExercisePosterImage(
    thumbSource: ExerciseThumbSource,
    contentDescription: String?,
    contentScale: ContentScale = ContentScale.Crop,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val decodedBitmap = remember(thumbSource) {
        MediaResolver.decodeThumbnailBitmap(context, thumbSource)
    }
    if (decodedBitmap != null) {
        Image(
            bitmap = decodedBitmap.asImageBitmap(),
            contentDescription = contentDescription,
            contentScale = contentScale,
            modifier = modifier,
        )
    } else {
        val model: Any = when (thumbSource) {
            is ExerciseThumbSource.LocalFile -> thumbSource.file
            is ExerciseThumbSource.BundledAsset -> "file:///android_asset/${thumbSource.assetPath}"
        }
        AsyncImage(
            model = model,
            contentDescription = contentDescription,
            contentScale = contentScale,
            modifier = modifier,
        )
    }
}

@Composable
private fun BlenderVideoLoopLayer(
    videoSource: ExerciseVideoSource,
    thumbSource: ExerciseThumbSource?,
    enableVideoPlayback: Boolean,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current

    val controller = remember(enableVideoPlayback) {
        if (!enableVideoPlayback) {
            null
        } else {
            runCatching {
                LoopVideoPlayerController(Media3LoopVideoPlayerAdapter.create(context))
            }.getOrNull()
        }
    }

    val firstFrameReady by (controller?.firstFrameReady?.collectAsState() ?: remember { mutableStateOf(false) })
    val retryNonce by (controller?.pendingRetryNonce?.collectAsState() ?: remember { mutableStateOf(0) })

    DisposableEffect(controller) {
        onDispose {
            controller?.release()
        }
    }

    DisposableEffect(lifecycleOwner, controller) {
        if (controller == null) {
            onDispose { }
        } else {
            val observer = LifecycleEventObserver { _, event ->
                controller.onLifecycleEvent(event)
            }
            lifecycleOwner.lifecycle.addObserver(observer)
            onDispose {
                lifecycleOwner.lifecycle.removeObserver(observer)
            }
        }
    }

    LaunchedEffect(controller, videoSource) {
        controller?.loadSource(videoSource)
    }

    LaunchedEffect(controller, retryNonce) {
        if (controller != null && retryNonce > 0) {
            val backoffMs = if (retryNonce == 1) 250L else 600L
            delay(backoffMs)
            controller.executeRetry()
        }
    }

    LaunchedEffect(controller, videoSource, firstFrameReady) {
        if (controller != null && !firstFrameReady) {
            delay(180L)
            controller.confirmReadyFrameFallback()
            if (!controller.firstFrameReady.value) {
                delay(450L)
                controller.confirmReadyFrameFallback()
            }
        }
    }

    Box(
        modifier = modifier.background(Color(0xFF090C11)),
        contentAlignment = Alignment.Center,
    ) {
        if (controller != null) {
            AndroidView(
                factory = { ctx ->
                    TextureView(ctx).apply {
                        layoutParams = ViewGroup.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT,
                            ViewGroup.LayoutParams.MATCH_PARENT,
                        )
                        isOpaque = false
                        surfaceTextureListener = object : TextureView.SurfaceTextureListener {
                            override fun onSurfaceTextureAvailable(surface: SurfaceTexture, width: Int, height: Int) {
                                controller.onSurfaceAvailable(this@apply)
                            }

                            override fun onSurfaceTextureSizeChanged(surface: SurfaceTexture, width: Int, height: Int) = Unit

                            override fun onSurfaceTextureDestroyed(surface: SurfaceTexture): Boolean {
                                controller.detachSurface(this@apply)
                                return true
                            }

                            override fun onSurfaceTextureUpdated(surface: SurfaceTexture) = Unit
                        }
                        controller.attachSurface(this)
                    }
                },
                update = { view ->
                    controller.attachSurface(view)
                },
                onRelease = { view ->
                    controller.detachSurface(view)
                },
                modifier = Modifier
                    .fillMaxHeight()
                    .aspectRatio(1f),
            )
        }

        if ((!firstFrameReady || controller == null) && thumbSource != null) {
            ExercisePosterImage(
                thumbSource = thumbSource,
                contentDescription = null,
                contentScale = ContentScale.Fit,
                modifier = Modifier
                    .fillMaxSize()
                    .background(Color(0xFF090C11)),
            )
        }
    }
}

@Composable
fun ObsidianMannequinStageCanvas(
    primaryZones: Set<String>,
    secondaryZones: Set<String>,
    muscleGroupId: String,
    isRearView: Boolean,
    animatePulse: Boolean = true,
    modifier: Modifier = Modifier,
) {
    val pulse = if (animatePulse) {
        val transition = rememberInfiniteTransition(label = "musclePulse")
        val value by transition.animateFloat(
            initialValue = 0.72f,
            targetValue = 1.0f,
            animationSpec = infiniteRepeatable(
                animation = tween(durationMillis = 1500, easing = FastOutSlowInEasing),
                repeatMode = RepeatMode.Reverse,
            ),
            label = "glow",
        )
        value
    } else {
        0.92f
    }

    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val cx = w * 0.5f

        // 1. Subtle obsidian studio architectural grid
        val gridColor = Color(0xFF172030).copy(alpha = 0.45f)
        val horizonY = h * 0.76f
        for (i in 1..6) {
            val y = horizonY + (h - horizonY) * (i / 6f) * (i / 6f)
            drawLine(gridColor, Offset(0f, y), Offset(w, y), strokeWidth = 1f)
        }
        for (i in -4..4) {
            val topX = cx + i * (w * 0.085f)
            val botX = cx + i * (w * 0.19f)
            drawLine(gridColor.copy(alpha = 0.35f), Offset(topX, horizonY), Offset(botX, h), strokeWidth = 1f)
        }

        // 2. Ambient radial cyan stage glow behind mannequin + studio floor reflection
        drawCircle(
            brush = Brush.radialGradient(
                colors = listOf(
                    ObsidianColors.Cyan.copy(alpha = 0.17f * pulse),
                    ObsidianColors.Cobalt.copy(alpha = 0.07f),
                    Color.Transparent,
                ),
                center = Offset(cx, h * 0.45f),
                radius = h * 0.52f,
            ),
            radius = h * 0.52f,
            center = Offset(cx, h * 0.45f),
        )
        drawOval(
            brush = Brush.radialGradient(
                colors = listOf(
                    ObsidianColors.Cyan.copy(alpha = 0.24f * pulse),
                    Color.Transparent,
                ),
                center = Offset(cx, h * 0.89f),
                radius = w * 0.30f,
            ),
            topLeft = Offset(cx - w * 0.28f, h * 0.83f),
            size = Size(w * 0.56f, h * 0.13f),
        )

        // 3. Draw sculpted obsidian athletic figure centered with clean headroom below top pills
        val figH = h * 0.72f
        val topY = h * 0.17f
        val unit = figH / 100f

        val bodyFill = Brush.linearGradient(
            colors = listOf(Color(0xFF344259), Color(0xFF1D2738), Color(0xFF111824)),
            start = Offset(cx - 22f * unit, topY),
            end = Offset(cx + 22f * unit, topY + figH),
        )
        val rimStroke = Color(0xFF556A8A).copy(alpha = 0.85f)

        // Helper to resolve highlight level for a zone group
        fun highlightFor(vararg zoneKeys: String, fallbackGroup: String? = null): Int {
            if (zoneKeys.any { it in primaryZones }) return 2
            if (zoneKeys.any { it in secondaryZones }) return 1
            if (primaryZones.isEmpty() && fallbackGroup == muscleGroupId) return 2
            return 0
        }

        // Head & Neck
        drawOval(
            brush = bodyFill,
            topLeft = Offset(cx - 5.8f * unit, topY),
            size = Size(11.6f * unit, 13.8f * unit),
        )
        drawOval(
            color = rimStroke,
            topLeft = Offset(cx - 5.8f * unit, topY),
            size = Size(11.6f * unit, 13.8f * unit),
            style = Stroke(width = 1.1f),
        )
        drawRoundRect(
            brush = bodyFill,
            topLeft = Offset(cx - 2.8f * unit, topY + 12.8f * unit),
            size = Size(5.6f * unit, 5.2f * unit),
            cornerRadius = CornerRadius(2.5f * unit),
        )

        // Sculpted athletic V-taper torso path
        val torsoPath = Path().apply {
            moveTo(cx - 14.5f * unit, topY + 17.5f * unit)
            lineTo(cx + 14.5f * unit, topY + 17.5f * unit)
            cubicTo(
                cx + 15.0f * unit, topY + 29f * unit,
                cx + 11.0f * unit, topY + 38f * unit,
                cx + 9.2f * unit, topY + 47f * unit,
            )
            lineTo(cx + 11.2f * unit, topY + 55.5f * unit)
            lineTo(cx - 11.2f * unit, topY + 55.5f * unit)
            lineTo(cx - 9.2f * unit, topY + 47f * unit)
            cubicTo(
                cx - 11.0f * unit, topY + 38f * unit,
                cx - 15.0f * unit, topY + 29f * unit,
                cx - 14.5f * unit, topY + 17.5f * unit,
            )
            close()
        }
        drawPath(torsoPath, brush = bodyFill)
        drawPath(torsoPath, color = rimStroke, style = Stroke(width = 1.2f))

        // Arms & Legs base silhouette (left & right mirrored)
        for (side in listOf(-1f, 1f)) {
            // Deltoid cap
            drawOval(
                brush = bodyFill,
                topLeft = Offset(cx + side * 16.5f * unit - 4.8f * unit, topY + 16.2f * unit),
                size = Size(9.6f * unit, 9.6f * unit),
            )
            // Upper arm
            drawRoundRect(
                brush = bodyFill,
                topLeft = Offset(cx + side * 18.2f * unit - 3.6f * unit, topY + 24f * unit),
                size = Size(7.2f * unit, 15.5f * unit),
                cornerRadius = CornerRadius(3.6f * unit),
            )
            // Forearm
            drawRoundRect(
                brush = bodyFill,
                topLeft = Offset(cx + side * 19.8f * unit - 2.9f * unit, topY + 38.5f * unit),
                size = Size(5.8f * unit, 15.5f * unit),
                cornerRadius = CornerRadius(2.9f * unit),
            )
            // Thigh
            drawRoundRect(
                brush = bodyFill,
                topLeft = Offset(cx + side * 6.4f * unit - 4.8f * unit, topY + 54f * unit),
                size = Size(9.6f * unit, 22.5f * unit),
                cornerRadius = CornerRadius(4.6f * unit),
            )
            // Calf
            drawRoundRect(
                brush = bodyFill,
                topLeft = Offset(cx + side * 6.6f * unit - 3.6f * unit, topY + 75.5f * unit),
                size = Size(7.2f * unit, 20.5f * unit),
                cornerRadius = CornerRadius(3.5f * unit),
            )
        }

        // 4. Muscle Zone Glowing Overlays
        fun drawGlowingMuscle(
            level: Int,
            topLeft: Offset,
            rectSize: Size,
            corner: Float = rectSize.minDimension * 0.45f,
        ) {
            if (level == 0) return
            val baseColor = if (level == 2) ObsidianColors.Cyan else ObsidianColors.Cobalt
            val alpha = if (level == 2) 0.90f * pulse else 0.62f * pulse
            // Outer bloom halo
            drawRoundRect(
                color = baseColor.copy(alpha = if (level == 2) 0.30f * pulse else 0.18f),
                topLeft = Offset(topLeft.x - 2.2f * unit, topLeft.y - 2.2f * unit),
                size = Size(rectSize.width + 4.4f * unit, rectSize.height + 4.4f * unit),
                cornerRadius = CornerRadius(corner + 2f * unit),
            )
            // Core emissive muscle fill
            drawRoundRect(
                brush = Brush.verticalGradient(
                    listOf(baseColor.copy(alpha = alpha), baseColor.copy(alpha = alpha * 0.68f))
                ),
                topLeft = topLeft,
                size = rectSize,
                cornerRadius = CornerRadius(corner),
            )
        }

        if (!isRearView) {
            // FRONT ANATOMY
            val chestLevel = highlightFor(
                "pectoralis_major_sternal", "pectoralis_major_clavicular", "pectoralis_major_lower",
                fallbackGroup = "chest",
            )
            val deltLevel = highlightFor("anterior_deltoid", "lateral_deltoid", fallbackGroup = "shoulders")
            val bicepLevel = highlightFor("biceps_brachii", "brachialis", fallbackGroup = "biceps")
            val forearmLevel = highlightFor("brachioradialis", "forearm_flexors")
            val absLevel = highlightFor("rectus_abdominis", "transverse_abdominis", fallbackGroup = "core")
            val obliquesLevel = highlightFor("obliques", "serratus_anterior")
            val quadsLevel = highlightFor("quadriceps", "hip_adductors", "hip_flexors", fallbackGroup = "quads-glutes")

            for (side in listOf(-1f, 1f)) {
                // Pecs
                drawGlowingMuscle(
                    level = chestLevel,
                    topLeft = Offset(cx + (if (side < 0) -11.8f else 0.8f) * unit, topY + 20.5f * unit),
                    rectSize = Size(11.0f * unit, 8.2f * unit),
                    corner = 3.2f * unit,
                )
                // Front / Lateral Delts
                drawGlowingMuscle(
                    level = deltLevel,
                    topLeft = Offset(cx + side * 16.3f * unit - 4.2f * unit, topY + 17.0f * unit),
                    rectSize = Size(8.4f * unit, 7.6f * unit),
                )
                // Biceps
                drawGlowingMuscle(
                    level = bicepLevel,
                    topLeft = Offset(cx + side * 18.2f * unit - 2.9f * unit, topY + 25.5f * unit),
                    rectSize = Size(5.8f * unit, 11.5f * unit),
                )
                // Forearms
                drawGlowingMuscle(
                    level = forearmLevel,
                    topLeft = Offset(cx + side * 19.8f * unit - 2.2f * unit, topY + 39.5f * unit),
                    rectSize = Size(4.4f * unit, 11.0f * unit),
                )
                // Obliques
                drawGlowingMuscle(
                    level = obliquesLevel,
                    topLeft = Offset(cx + (if (side < 0) -9.5f else 5.5f) * unit, topY + 32.5f * unit),
                    rectSize = Size(4.0f * unit, 13.0f * unit),
                )
                // Quads
                drawGlowingMuscle(
                    level = quadsLevel,
                    topLeft = Offset(cx + side * 6.4f * unit - 4.0f * unit, topY + 56.0f * unit),
                    rectSize = Size(8.0f * unit, 18.5f * unit),
                )
            }
            // Rectus Abdominis (6-pack segmented blocks)
            if (absLevel > 0) {
                for (row in 0..2) {
                    for (col in listOf(-1f, 1f)) {
                        drawGlowingMuscle(
                            level = absLevel,
                            topLeft = Offset(
                                cx + (if (col < 0) -4.6f else 0.6f) * unit,
                                topY + (31.5f + row * 5.2f) * unit,
                            ),
                            rectSize = Size(4.0f * unit, 4.1f * unit),
                            corner = 1.4f * unit,
                        )
                    }
                }
            }
        } else {
            // REAR ANATOMY
            val trapLevel = highlightFor("trapezius_upper", "trapezius_middle", "trapezius_lower", "rhomboids")
            val latLevel = highlightFor("latissimus_dorsi", "teres_major", fallbackGroup = "back")
            val erectorLevel = highlightFor("erector_spinae")
            val rearDeltLevel = highlightFor("posterior_deltoid", "rotator_cuff", "lateral_deltoid", fallbackGroup = "shoulders")
            val tricepLevel = highlightFor("triceps_brachii_long", "triceps_brachii_lateral", "triceps_brachii_medial", fallbackGroup = "triceps")
            val gluteLevel = highlightFor("gluteus_maximus", "gluteus_medius", fallbackGroup = "quads-glutes")
            val hamstringLevel = highlightFor("hamstrings", fallbackGroup = "hamstrings-calves")
            val calfLevel = highlightFor("gastrocnemius", "soleus")

            // Upper/Mid Traps & Rhomboids diamond
            drawGlowingMuscle(
                level = trapLevel,
                topLeft = Offset(cx - 7.8f * unit, topY + 17.5f * unit),
                rectSize = Size(15.6f * unit, 11.5f * unit),
                corner = 4.2f * unit,
            )
            // Erector spinae
            drawGlowingMuscle(
                level = erectorLevel,
                topLeft = Offset(cx - 4.5f * unit, topY + 34.0f * unit),
                rectSize = Size(9.0f * unit, 13.5f * unit),
                corner = 2.8f * unit,
            )
            for (side in listOf(-1f, 1f)) {
                // Lats
                drawGlowingMuscle(
                    level = latLevel,
                    topLeft = Offset(cx + (if (side < 0) -12.6f else 3.6f) * unit, topY + 23.0f * unit),
                    rectSize = Size(9.0f * unit, 16.5f * unit),
                    corner = 3.8f * unit,
                )
                // Rear delts
                drawGlowingMuscle(
                    level = rearDeltLevel,
                    topLeft = Offset(cx + side * 16.3f * unit - 4.2f * unit, topY + 17.0f * unit),
                    rectSize = Size(8.4f * unit, 7.6f * unit),
                )
                // Triceps
                drawGlowingMuscle(
                    level = tricepLevel,
                    topLeft = Offset(cx + side * 18.2f * unit - 3.0f * unit, topY + 25.0f * unit),
                    rectSize = Size(6.0f * unit, 12.2f * unit),
                )
                // Glutes
                drawGlowingMuscle(
                    level = gluteLevel,
                    topLeft = Offset(cx + (if (side < 0) -10.5f else 0.7f) * unit, topY + 48.0f * unit),
                    rectSize = Size(9.8f * unit, 9.4f * unit),
                    corner = 4.4f * unit,
                )
                // Hamstrings
                drawGlowingMuscle(
                    level = hamstringLevel,
                    topLeft = Offset(cx + side * 6.4f * unit - 3.8f * unit, topY + 59.0f * unit),
                    rectSize = Size(7.6f * unit, 15.5f * unit),
                )
                // Calves
                drawGlowingMuscle(
                    level = calfLevel,
                    topLeft = Offset(cx + side * 6.6f * unit - 3.0f * unit, topY + 77.0f * unit),
                    rectSize = Size(6.0f * unit, 13.5f * unit),
                )
            }
        }
    }
}

/**
 * Sleek 3D WebP thumbnail tile for Library cards, with graceful fallback to MiniMuscleBadge.
 */
@Composable
fun ExerciseThumbnailTile(
    muscleGroupId: String,
    thumbSource: ExerciseThumbSource?,
    hasRealVideo: Boolean,
    modifier: Modifier = Modifier,
) {
    if (thumbSource != null) {
        Box(
            modifier = modifier
                .size(52.dp)
                .clip(RoundedCornerShape(13.dp))
                .background(Color(0xFF0B0E14))
                .border(
                    1.dp,
                    if (hasRealVideo) ObsidianColors.Cyan.copy(alpha = 0.55f) else ObsidianColors.HairlineBorder,
                    RoundedCornerShape(13.dp),
                ),
        ) {
            ExercisePosterImage(
                thumbSource = thumbSource,
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
            if (hasRealVideo) {
                Box(
                    modifier = Modifier
                        .align(Alignment.BottomEnd)
                        .padding(3.dp)
                        .clip(RoundedCornerShape(4.dp))
                        .background(Color(0xD9070B11))
                        .padding(horizontal = 3.5.dp, vertical = 1.dp),
                ) {
                    Text(
                        text = "3D",
                        style = ObsidianTextStyles.monoLabel.copy(
                            color = ObsidianColors.Cyan,
                            fontSize = 7.5.sp,
                            fontWeight = FontWeight.Bold,
                        ),
                    )
                }
            }
        }
    } else {
        MiniMuscleBadge(
            muscleGroupId = muscleGroupId,
            hasRealVideo = hasRealVideo,
            modifier = modifier,
        )
    }
}

/**
 * Compact anatomical badge for Library cards when no 3D thumbnail is cached yet.
 */
@Composable
fun MiniMuscleBadge(
    muscleGroupId: String,
    hasRealVideo: Boolean,
    modifier: Modifier = Modifier,
) {
    val label = when (muscleGroupId) {
        "chest" -> "CH"
        "triceps" -> "TR"
        "back" -> "BK"
        "biceps" -> "BI"
        "shoulders" -> "SH"
        "quads-glutes" -> "QG"
        "hamstrings-calves" -> "HC"
        "core" -> "CR"
        else -> "EX"
    }
    Box(
        modifier = modifier
            .size(46.dp)
            .clip(RoundedCornerShape(13.dp))
            .background(
                Brush.linearGradient(
                    listOf(Color(0xFF142230), Color(0xFF0C1119))
                )
            )
            .border(
                1.dp,
                if (hasRealVideo) ObsidianColors.Cyan.copy(alpha = 0.65f) else ObsidianColors.HairlineBorder,
                RoundedCornerShape(13.dp),
            ),
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                text = label,
                style = ObsidianTextStyles.monoLabel.copy(
                    color = ObsidianColors.Cyan,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Bold,
                ),
            )
            Text(
                text = if (hasRealVideo) "3D" else "ANAT",
                style = ObsidianTextStyles.monoLabel.copy(
                    color = ObsidianColors.TextTertiary,
                    fontSize = 8.sp,
                ),
            )
        }
    }
}
