# Pursuit playtest

## Reusing the pursuit command-packet index

The command stream now records a sequence tag and length in each of its 16 reusable packet slots. Each stream uses a single 4 KiB header, compared with 12 KiB for the previous 2,400-frame index. The writer still waits for the current stream's readers to retire a packet before reusing its slot. A compiled test published and read 50,000 packets, preserved the bootstrap and completion records, and verified that a previous stream's exit could neither release a live slot nor make a stale tag readable.

The 2,400-frame pursuit replay submitted every original, matched the first 1,644 original image hashes and resumed extra poses at original 1,646. It averaged 161.96 offscreen submissions/s after the cut. Both room changes and the live-input handoff reached their established guest ticks. The runner shut down normally with zero interpreter fallback.

## Eighty-second pursuit playtest

The next private build extends the pursuit from 2,400 to 4,800 original frames. Both command-stream headers stayed at 4 KiB, and the two streams committed the same amounts of command memory as the shorter run. Original timing, room readiness and refresh decisions continued to use the 128-slot histories.

At 165 Hz offscreen on six available i5-11400 cores, the build submitted all 4,800 originals in order and 5,889 extra poses. It matched all 1,644 original image hashes before the handoff and resumed extra rendering at original 1,645. Beyond the old cutoff it submitted another 4,302 poses and averaged 158.54 total submissions/s. The game applied a new live stick input about 53 seconds into the session. The native runner exited normally with zero interpreter fallback. This verifies one extended pursuit run through its established transition.

A separate hidden-window test on the primary monitor submitted the first 2,631 originals in order, kept rendering extra poses beyond the old cutoff and closed cleanly. The existing Pursuit shortcut now uses the longer build.
