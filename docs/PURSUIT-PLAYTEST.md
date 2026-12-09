# Pursuit playtest

## Reusing the pursuit command-packet index

The command stream now records a sequence tag and length in each of its 16 reusable packet slots. Each stream uses a single 4 KiB header, compared with 12 KiB for the previous 2,400-frame index. The writer still waits for the current stream's readers to retire a packet before reusing its slot. A compiled test published and read 50,000 packets, preserved the bootstrap and completion records, and verified that a previous stream's exit could neither release a live slot nor make a stale tag readable.

The 2,400-frame pursuit replay submitted every original, matched the first 1,644 original image hashes and resumed extra poses at original 1,646. It averaged 161.96 offscreen submissions/s after the cut. Both room changes and the live-input handoff reached their established guest ticks. The runner shut down normally with zero interpreter fallback.

## Eighty-second pursuit playtest

The next private build extends the pursuit from 2,400 to 4,800 original frames. Both command-stream headers stayed at 4 KiB, and the two streams committed the same amounts of command memory as the shorter run. Original timing, room readiness and refresh decisions continued to use the 128-slot histories.

At 165 Hz offscreen on six available i5-11400 cores, the build submitted all 4,800 originals in order and 5,889 extra poses. It matched all 1,644 original image hashes before the handoff and resumed extra rendering at original 1,645. Beyond the old cutoff it submitted another 4,302 poses and averaged 158.54 total submissions/s. The game applied a new live stick input about 53 seconds into the session. The native runner exited normally with zero interpreter fallback. This verifies one extended pursuit run through its established transition.

A separate hidden-window test on the primary monitor submitted the first 2,631 originals in order, kept rendering extra poses beyond the old cutoff and closed cleanly.

## Continuous pursuit playtest

The continuous preview does away with the scheduled frame and wall-clock stops. Closing the game window tells the native runner to stop, then releases the compositor and pose workers. The fixed command, framebuffer and frame-metadata buffers are reused throughout the session. The live path keeps a bounded set of speed samples and skips the accumulated per-frame presentation trace.

A hidden-window run on the 165 Hz primary monitor went past the old 4,800-frame cutoff. It submitted 5,418 originals in order and 5,678 extra poses. An extra pose was still submitted for original sequence 5,418. Closing the window stopped the game cleanly with zero interpreter fallback. This verifies the continuous path through the pursuit checkpoint. Full display pacing and more room transitions still need validation.

A variant that suppressed more producer and GPU retirement diagnostics submitted 5,420 originals and 1,470 extra poses in the same hidden-window scenario. The title counter read 75 FPS in all 11 samples past the old cutoff. The native runner acknowledged the stop request and reported zero interpreter fallback. This variant missed the high-refresh verification threshold.

Restoring those diagnostics brought the title counter back to an average of 162.8 FPS across ten samples past the cutoff. The run submitted 5,413 originals in order and 6,516 extra poses before a clean native shutdown. The continuous-window check now requires at least seven late title samples averaging 120 FPS or more.

Suppressing only the compositor's per-frame GPU retirement trace held 164.6 FPS across ten samples past the cutoff. It submitted 5,414 originals in order and 6,832 extra poses and shut down cleanly. The compositor log dropped from 150,909 to 465 bytes.

Suppressing the producer's per-frame framebuffer checksum calculation and trace as well held 164.4 FPS past the cutoff. The run submitted 5,414 originals and 6,809 extra poses and stopped cleanly. The producer log dropped from approximately 1.11 MB to 423 kB, with palette diagnostics still enabled.

Suppressing the palette trace with the same binaries also held 164.4 FPS across ten samples past the cutoff. The run submitted 5,410 originals and 6,802 extra poses. The producer log was 3,492 bytes, and the compositor log was 465 bytes. The native runner acknowledged the stop and reported zero interpreter fallback. The earlier 75 FPS result did not recur. The private continuous build uses this configuration and keeps the diagnostics available when explicitly requested.
