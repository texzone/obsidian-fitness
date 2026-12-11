package com.obsidianfit.app.ui.components

import android.view.TextureView
import androidx.lifecycle.Lifecycle
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer
import com.obsidianfit.app.data.media.ExerciseVideoSource
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

interface LoopVideoPlayerAdapter {
    val isPlaying: Boolean
    val playbackState: Int
    val hasVideoSize: Boolean
    val hasError: Boolean

    fun attachTextureView(view: TextureView)
    fun clearTextureView(view: TextureView)
    fun setMediaUri(uriString: String)
    fun prepare()
    fun play()
    fun pause()
    fun stop()
    fun seekToStart()
    fun release()
    fun setCallbacks(
        onRenderedFirstFrame: () -> Unit,
        onPlaybackStateChanged: (Int) -> Unit,
        onPlayerError: (Throwable) -> Unit,
    )
}

class Media3LoopVideoPlayerAdapter(
    private val exoPlayer: ExoPlayer,
) : LoopVideoPlayerAdapter {
    private var attachedView: TextureView? = null
    private var listener: Player.Listener? = null

    init {
        exoPlayer.repeatMode = Player.REPEAT_MODE_ALL
        exoPlayer.volume = 0f
        exoPlayer.videoScalingMode = C.VIDEO_SCALING_MODE_SCALE_TO_FIT
    }

    override val isPlaying: Boolean
        get() = exoPlayer.isPlaying

    override val playbackState: Int
        get() = exoPlayer.playbackState

    override val hasVideoSize: Boolean
        get() = exoPlayer.videoSize.width > 0 && exoPlayer.videoSize.height > 0

    override val hasError: Boolean
        get() = exoPlayer.playerError != null

    override fun attachTextureView(view: TextureView) {
        if (attachedView !== view) {
            attachedView = view
            exoPlayer.setVideoTextureView(view)
        }
    }

    override fun clearTextureView(view: TextureView) {
        if (attachedView === view) {
            attachedView = null
        }
        exoPlayer.clearVideoTextureView(view)
    }

    override fun setMediaUri(uriString: String) {
        exoPlayer.setMediaItem(MediaItem.fromUri(uriString))
    }

    override fun prepare() {
        exoPlayer.prepare()
    }

    override fun play() {
        exoPlayer.playWhenReady = true
        exoPlayer.play()
    }

    override fun pause() {
        exoPlayer.playWhenReady = false
        exoPlayer.pause()
    }

    override fun stop() {
        exoPlayer.stop()
    }

    override fun seekToStart() {
        exoPlayer.seekTo(0L)
    }

    override fun release() {
        listener?.let { exoPlayer.removeListener(it) }
        listener = null
        attachedView?.let { exoPlayer.clearVideoTextureView(it) }
        attachedView = null
        exoPlayer.clearVideoSurface()
        exoPlayer.release()
    }

    override fun setCallbacks(
        onRenderedFirstFrame: () -> Unit,
        onPlaybackStateChanged: (Int) -> Unit,
        onPlayerError: (Throwable) -> Unit,
    ) {
        listener?.let { exoPlayer.removeListener(it) }
        val newListener = object : Player.Listener {
            override fun onRenderedFirstFrame() {
                onRenderedFirstFrame()
            }

            override fun onPlaybackStateChanged(playbackState: Int) {
                onPlaybackStateChanged(playbackState)
            }

            override fun onPlayerError(error: PlaybackException) {
                onPlayerError(error)
            }
        }
        listener = newListener
        exoPlayer.addListener(newListener)
    }

    companion object {
        fun create(context: android.content.Context): Media3LoopVideoPlayerAdapter {
            val player = ExoPlayer.Builder(context)
                .setHandleAudioBecomingNoisy(false)
                .setAudioAttributes(AudioAttributes.DEFAULT, /* handleAudioFocus = */ false)
                .build()
            return Media3LoopVideoPlayerAdapter(player)
        }
    }
}

/**
 * Deterministic controller for a single reusable looping ExoPlayer instance.
 * Fixes:
 * - TextureView re-attachment on exercise switch (loadSource + attachSurface).
 * - Reliable first-frame poster dismissal (including surface-reuse / STATE_READY recovery).
 * - Lifecycle ON_PAUSE / ON_STOP / ON_RESUME pause & clean restart.
 * - Automatic bounded retry on transient MediaCodec / PlaybackException errors.
 */
class LoopVideoPlayerController(
    private val adapter: LoopVideoPlayerAdapter,
    private val maxRetries: Int = 2,
) {
    private val _firstFrameReady = MutableStateFlow(false)
    val firstFrameReady: StateFlow<Boolean> = _firstFrameReady.asStateFlow()

    private val _pendingRetryNonce = MutableStateFlow(0)
    val pendingRetryNonce: StateFlow<Int> = _pendingRetryNonce.asStateFlow()

    var currentSource: ExerciseVideoSource? = null
        private set

    var retryCount: Int = 0
        private set

    private var isResumed: Boolean = true
    private var isReleased: Boolean = false
    private var hasSurface: Boolean = false

    init {
        adapter.setCallbacks(
            onRenderedFirstFrame = {
                if (!isReleased) {
                    retryCount = 0
                    _firstFrameReady.value = true
                }
            },
            onPlaybackStateChanged = { state ->
                if (!isReleased) {
                    if (state == Player.STATE_ENDED && isResumed) {
                        adapter.seekToStart()
                        adapter.play()
                    } else if (state == Player.STATE_READY && isResumed && hasSurface) {
                        if (!adapter.isPlaying) {
                            adapter.play()
                        }
                    }
                }
            },
            onPlayerError = {
                if (!isReleased) {
                    _firstFrameReady.value = false
                    if (retryCount < maxRetries && currentSource != null) {
                        retryCount++
                        _pendingRetryNonce.value = _pendingRetryNonce.value + 1
                    }
                }
            },
        )
    }

    fun attachSurface(view: TextureView) {
        if (isReleased) return
        hasSurface = true
        adapter.attachTextureView(view)
        if (isResumed && currentSource != null) {
            if (adapter.playbackState == Player.STATE_IDLE || adapter.hasError) {
                adapter.prepare()
            }
            adapter.play()
        }
    }

    fun onSurfaceAvailable(view: TextureView) {
        if (isReleased) return
        hasSurface = true
        adapter.attachTextureView(view)
        if (isResumed && currentSource != null) {
            if (adapter.playbackState == Player.STATE_IDLE || adapter.hasError) {
                adapter.prepare()
            }
            adapter.play()
        }
    }

    fun detachSurface(view: TextureView) {
        hasSurface = false
        if (!isReleased) {
            adapter.clearTextureView(view)
        }
    }

    fun loadSource(source: ExerciseVideoSource) {
        if (isReleased) return
        val changed = currentSource != source
        currentSource = source
        if (changed) {
            retryCount = 0
            _firstFrameReady.value = false
        }
        adapter.setMediaUri(source.toMediaUri().toString())
        adapter.prepare()
        if (isResumed) {
            adapter.play()
        }
    }

    fun executeRetry() {
        if (isReleased) return
        val src = currentSource ?: return
        _firstFrameReady.value = false
        adapter.stop()
        adapter.setMediaUri(src.toMediaUri().toString())
        adapter.prepare()
        if (isResumed) {
            adapter.play()
        }
    }

    /**
     * Fallback called briefly after STATE_READY + playing if hardware decoder rendered to a
     * reused SurfaceTexture without re-firing onRenderedFirstFrame.
     */
    fun confirmReadyFrameFallback() {
        if (!isReleased && isResumed && hasSurface &&
            adapter.playbackState == Player.STATE_READY &&
            adapter.isPlaying &&
            adapter.hasVideoSize
        ) {
            _firstFrameReady.value = true
        }
    }

    fun onLifecycleEvent(event: Lifecycle.Event) {
        if (isReleased) return
        when (event) {
            Lifecycle.Event.ON_PAUSE -> {
                isResumed = false
                adapter.pause()
            }
            Lifecycle.Event.ON_STOP -> {
                isResumed = false
                _firstFrameReady.value = false
                adapter.pause()
            }
            Lifecycle.Event.ON_RESUME -> {
                isResumed = true
                val src = currentSource
                if (src != null) {
                    if (adapter.hasError || adapter.playbackState == Player.STATE_IDLE) {
                        adapter.setMediaUri(src.toMediaUri().toString())
                        adapter.prepare()
                    }
                    adapter.play()
                }
            }
            else -> Unit
        }
    }

    fun release() {
        if (isReleased) return
        isReleased = true
        hasSurface = false
        _firstFrameReady.value = false
        adapter.release()
    }
}
