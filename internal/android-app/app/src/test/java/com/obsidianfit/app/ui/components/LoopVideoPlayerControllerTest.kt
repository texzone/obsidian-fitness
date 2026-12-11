package com.obsidianfit.app.ui.components

import android.content.Context
import android.view.TextureView
import androidx.lifecycle.Lifecycle
import androidx.media3.common.Player
import androidx.test.core.app.ApplicationProvider
import com.obsidianfit.app.data.media.ExerciseVideoSource
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class LoopVideoPlayerControllerTest {

    private class FakeLoopVideoAdapter : LoopVideoPlayerAdapter {
        override var isPlaying: Boolean = false
        override var playbackState: Int = Player.STATE_IDLE
        override var hasVideoSize: Boolean = false
        override var hasError: Boolean = false

        val attachedViews = mutableListOf<TextureView>()
        val clearedViews = mutableListOf<TextureView>()
        val loadedUris = mutableListOf<String>()
        var prepareCalls = 0
        var playCalls = 0
        var pauseCalls = 0
        var stopCalls = 0
        var seekToStartCalls = 0
        var releaseCalls = 0

        private var onFirstFrame: (() -> Unit)? = null
        private var onStateChanged: ((Int) -> Unit)? = null
        private var onError: ((Throwable) -> Unit)? = null

        override fun attachTextureView(view: TextureView) {
            attachedViews.add(view)
        }

        override fun clearTextureView(view: TextureView) {
            clearedViews.add(view)
        }

        override fun setMediaUri(uriString: String) {
            loadedUris.add(uriString)
            hasError = false
        }

        override fun prepare() {
            prepareCalls++
            playbackState = Player.STATE_BUFFERING
        }

        override fun play() {
            playCalls++
            isPlaying = true
        }

        override fun pause() {
            pauseCalls++
            isPlaying = false
        }

        override fun stop() {
            stopCalls++
            isPlaying = false
            playbackState = Player.STATE_IDLE
        }

        override fun seekToStart() {
            seekToStartCalls++
        }

        override fun release() {
            releaseCalls++
            isPlaying = false
        }

        override fun setCallbacks(
            onRenderedFirstFrame: () -> Unit,
            onPlaybackStateChanged: (Int) -> Unit,
            onPlayerError: (Throwable) -> Unit,
        ) {
            onFirstFrame = onRenderedFirstFrame
            onStateChanged = onPlaybackStateChanged
            onError = onPlayerError
        }

        fun emitReady(withVideoSize: Boolean = true) {
            playbackState = Player.STATE_READY
            hasVideoSize = withVideoSize
            onStateChanged?.invoke(Player.STATE_READY)
        }

        fun emitFirstFrame() {
            hasVideoSize = true
            playbackState = Player.STATE_READY
            onFirstFrame?.invoke()
        }

        fun emitEnded() {
            playbackState = Player.STATE_ENDED
            onStateChanged?.invoke(Player.STATE_ENDED)
        }

        fun emitError(message: String = "MediaCodec error") {
            hasError = true
            isPlaying = false
            playbackState = Player.STATE_IDLE
            onError?.invoke(RuntimeException(message))
        }
    }

    @Test
    fun switchingVideoSourceReusesSinglePlayerReattachesSurfaceAndResetsFirstFrame() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val view = TextureView(context)
        val adapter = FakeLoopVideoAdapter()
        val controller = LoopVideoPlayerController(adapter)

        val ex1 = ExerciseVideoSource.BundledAsset("seed_media/machine-chest-press.mp4")
        val ex2 = ExerciseVideoSource.BundledAsset("seed_media/incline-machine-chest-press.mp4")

        controller.attachSurface(view)
        controller.loadSource(ex1)
        assertFalse(controller.firstFrameReady.value)
        assertEquals(listOf("asset:///seed_media/machine-chest-press.mp4"), adapter.loadedUris)
        assertEquals(1, adapter.prepareCalls)
        assertTrue(adapter.isPlaying)

        adapter.emitFirstFrame()
        assertTrue(controller.firstFrameReady.value)

        // Switching to Exercise 2 reuses the same player, resets firstFrameReady, calls prepare+play,
        // and accepts re-attached TextureView cleanly without freezing on Exercise 1's poster
        controller.loadSource(ex2)
        controller.attachSurface(view)
        assertFalse(controller.firstFrameReady.value)
        assertEquals(2, adapter.loadedUris.size)
        assertEquals("asset:///seed_media/incline-machine-chest-press.mp4", adapter.loadedUris.last())
        assertEquals(2, adapter.prepareCalls)
        assertTrue(adapter.isPlaying)
        assertEquals(0, adapter.releaseCalls)

        adapter.emitFirstFrame()
        assertTrue(controller.firstFrameReady.value)
    }

    @Test
    fun lifecyclePauseStopResumePausesAndRestartsPlayback() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val view = TextureView(context)
        val adapter = FakeLoopVideoAdapter()
        val controller = LoopVideoPlayerController(adapter)
        val ex = ExerciseVideoSource.BundledAsset("seed_media/wide-grip-lat-pulldown.mp4")

        controller.attachSurface(view)
        controller.loadSource(ex)
        adapter.emitFirstFrame()
        assertTrue(controller.firstFrameReady.value)
        assertTrue(adapter.isPlaying)

        // App goes to background (e.g. Watch Demo on YouTube or screen lock)
        controller.onLifecycleEvent(Lifecycle.Event.ON_PAUSE)
        assertFalse(adapter.isPlaying)
        controller.onLifecycleEvent(Lifecycle.Event.ON_STOP)
        assertFalse(controller.firstFrameReady.value)

        // Simulate MediaCodec becoming IDLE while backgrounded
        adapter.playbackState = Player.STATE_IDLE

        // App resumes -> controller automatically re-prepares and restarts playback
        controller.onLifecycleEvent(Lifecycle.Event.ON_RESUME)
        assertEquals(2, adapter.prepareCalls)
        assertTrue(adapter.isPlaying)

        adapter.emitFirstFrame()
        assertTrue(controller.firstFrameReady.value)
    }

    @Test
    fun transientPlayerErrorTriggersBoundedAutomaticRetryAndRecovers() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val view = TextureView(context)
        val adapter = FakeLoopVideoAdapter()
        val controller = LoopVideoPlayerController(adapter, maxRetries = 2)
        val ex = ExerciseVideoSource.BundledAsset("seed_media/pec-deck-chest-fly.mp4")

        controller.attachSurface(view)
        controller.loadSource(ex)
        adapter.emitFirstFrame()
        assertTrue(controller.firstFrameReady.value)

        // First transient error -> schedules retry #1
        adapter.emitError("Surface disconnected")
        assertFalse(controller.firstFrameReady.value)
        assertEquals(1, controller.retryCount)
        assertEquals(1, controller.pendingRetryNonce.value)

        controller.executeRetry()
        assertEquals(1, adapter.stopCalls)
        assertEquals(2, adapter.prepareCalls)
        assertTrue(adapter.isPlaying)

        // Recovery succeeds and resets retryCount
        adapter.emitFirstFrame()
        assertTrue(controller.firstFrameReady.value)
        assertEquals(0, controller.retryCount)

        // Exceeding maxRetries stops scheduling further retries (poster stays visible gracefully)
        adapter.emitError("Permanent error 1")
        adapter.emitError("Permanent error 2")
        adapter.emitError("Permanent error 3")
        assertEquals(2, controller.retryCount)
        assertEquals(3, controller.pendingRetryNonce.value)
    }

    @Test
    fun readyStateFallbackClearsStuckPosterWhenSurfaceReused() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val view = TextureView(context)
        val adapter = FakeLoopVideoAdapter()
        val controller = LoopVideoPlayerController(adapter)
        val ex = ExerciseVideoSource.BundledAsset("seed_media/barbell-back-squat.mp4")

        controller.attachSurface(view)
        controller.loadSource(ex)
        adapter.emitReady(withVideoSize = true)
        assertFalse(controller.firstFrameReady.value)

        // Even if onRenderedFirstFrame was skipped on a reused SurfaceTexture,
        // fallback unblocks the poster once STATE_READY + playing + videoSize > 0
        controller.confirmReadyFrameFallback()
        assertTrue(controller.firstFrameReady.value)
    }

    @Test
    fun stateEndedLoopsAndReleasePreventsFurtherActions() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val view = TextureView(context)
        val adapter = FakeLoopVideoAdapter()
        val controller = LoopVideoPlayerController(adapter)
        val ex = ExerciseVideoSource.BundledAsset("seed_media/cable-rope-triceps-pushdown.mp4")

        controller.attachSurface(view)
        controller.loadSource(ex)
        adapter.emitEnded()
        assertEquals(1, adapter.seekToStartCalls)
        assertTrue(adapter.isPlaying)

        controller.detachSurface(view)
        assertEquals(1, adapter.clearedViews.size)

        controller.release()
        assertEquals(1, adapter.releaseCalls)
        assertFalse(controller.firstFrameReady.value)

        // Late callbacks after release are safely ignored
        adapter.emitFirstFrame()
        assertFalse(controller.firstFrameReady.value)
    }
}
