# Pursuit playtest

## Shared GPU frame notifications

The original renderer and supplemental workers publish shared GPU
images through a keyed mutex and a pending slot. The compositor
wakes on the separate notification sent with frame metadata. Recent
builds also signaled an unused event for every shared GPU image.
The writers now omit that signal. The compositor retains the named
event for older private writers that expect it during texture import.

A rebuilt 2× Direct3D 11 preview retired 3,666 shared textures,
including all 3,589 shared draws, with no supplemental CPU uploads.
The two paced offscreen runs with worker pixel audits disabled
matched 1,150 original intervals, 3,496 polls and 42.697 overlapping
seconds of DSP audio. Both exited with zero ordinary interpreter
fallback. The earlier build submitted 81.00 frames/s at 96.58%
game speed and recorded 41 empty reads on each mixer queue. The
rebuilt run submitted 93.48 frames/s at 99.16%, with 17 empty reads
on each queue. The audio and frame pacing still varied, so this
pair establishes handoff compatibility and leaves an overall speed
benefit unproven.

The earlier run with worker pixel audits disabled had no timed
compositor sends longer than 2 ms. In its slowest window the game
advanced 167 ms over 595 ms of wall time. FIFO decoding accounted
for 110 ms in that window. Disabling pixel audits removes their
readback work from the timing run and leaves other stall sources
under investigation.

## Mixer startup with an empty queue

Six private mixer traces began at depth zero on both the DMA and
streaming queues. In every trace the next read saw a depth of 255
because the consumer had advanced the cursor before publication. The
regular and preview producers now return silence at depth zero and
leave the cursor in place. A single retained granule still follows
the gap-fill policy. The synthetic fixture covers startup, ring wrap,
recovery after publication and paused gap fills. It also verifies that
the silent mixing trial still matches 6,141,544 stereo frames and
28,789 granule reloads from the pinned loop.

The fixture fails against the unpatched queue. A private 2×
Direct3D 11 replay with the patch reached 105.38 offscreen
submissions/s at 100.05% original speed. It matched 1,150 original
intervals, 3,496 input polls and 43.726 seconds of overlapping DSP
audio against the respective cadence and unpatched preview
controls. Native shutdown reported zero ordinary interpreter
fallback. Both audio queues began with a retained granule in this
replay. The fixture supplied the regression coverage at depth zero.
The replay still logged one empty and one over-limit read on each
queue and a loopback timing gap before stop.

## Retaining extra audio after a queue correction

An offline replay of seven Direct3D 11 traces tracked the order of
audio granules through the existing over-limit and empty-queue
corrections. Trimming only the overflow reduced simulated skipped
granules, but changed 31 over-limit reads to 157 and increased the
95th-percentile queue age by up to 24.8 ms. The model used the
recorded queue depths and checked them against publications. It does
not establish how a new policy would sound.

A private test retained up to three more DMA granules and four more
streaming granules per overflow correction. On the same executable,
the test and control matched 43.755 overlapping seconds of DSP
audio. Both matched 1,150 original intervals and 3,496 polls. The
test delivered 102.89 submissions/s at 99.93% original speed. The
control delivered 104.54 submissions/s at 99.96%. The test repeated
or skipped 42 DMA granules and 77 streaming granules, compared with
67 and 53 on the control. Estimated median DMA queue age rose from
35.02 to 40.67 ms, and median streaming age fell from 51.69 to
46.47 ms. The runs had six empty reads each. Keep the existing
overflow policy.

## Caching vertex index groups

The preview recorder computes adjacent index groups and byte-triple
eligibility when it caches a vertex layout. Each primitive still
checks that its stride matches the layout and that grouped scanning
is eligible. The existing scalar audit checked 10,917 of 2,794,803
narrow merges in one Direct3D 11 replay with no mismatches.

A synthetic test verified 1,024 generated layouts against the prior
group selection. It alternated test order over ten pairs of 1.8
million layout visits and matched all checksums. The median time for
group selection fell 55.7%. This test excludes vertex data scanning
and the rest of the recorder.

The paced offscreen 2× Direct3D 11 replay used a 165 Hz schedule.
Before the transition, both builds ran 311,827 primitive callbacks
and timed 1,217 of them. Mean elapsed timestamp-counter ticks went
from 512.31 to 509.22. Capture was active for different portions
of the later window. Both matched all 1,150 original guest intervals
and 3,496 input polls with zero ordinary interpreter fallback.
The runs measured 99.46 and 101.90 submissions/s at 100.03% and
99.97% game speed. The DMA/stream mixer logged 4/4 and 3/4 empty
reads. Windows loopback had continuous packet timestamps from first
to last detected signal in both runs. Startup and shutdown timing
errors remain. The replay shows similar overall performance.

## Direct3D 11 audio at original and supplemental cadence

A follow-up disabled supplemental capture on the cached-layout
build. Both runs used the same paced offscreen 2× Direct3D 11
configuration, 165 Hz schedule and 80 ms mixer. They matched 1,150
original intervals and 3,496 controller polls with zero ordinary
interpreter fallback. The originals-only run submitted 39.44
distinct pictures per second at 100.03% game speed. The preview
submitted 101.90 pictures per second at 99.97% game speed.

| Capture | DMA empty / over limit | Stream empty / over limit |
| --- | ---: | ---: |
| Originals only | 1 / 1 | 2 / 1 |
| Supplemental | 3 / 2 | 4 / 3 |

Mixer repairs occurred during active content in both runs. The
originals-only empty reads fell near originals 792–796. The
preview empty reads appeared at 1108–1262. Each recording had
continuous packet timestamps between its first and last detected
signal. Eight of nine audio envelope windows met the correlation
requirements, with offsets from −2.21 to +15.75 ms. The remaining
window reached a correlation of 0.669. This check assesses audio
levels and timing. Audible changes and dialogue sync remain open.

## Direct3D 11 source audio comparison

The paced offscreen 2× elevator pair dumped native DSP and disc-stream
samples before host mixing. It used the same Direct3D 11 executable,
165 Hz schedule and 80 ms mixer for both runs. Supplemental capture
was off in the first run. We aligned the DSP recordings using 359
unique, matching 1,024-frame sample blocks. All 43.720 seconds of
overlapping stereo DSP samples then matched byte for byte. Both
disc-stream dumps contained silence, so the test covers DSP content
only. No audio data was published.

The comparison matched 1,150 original intervals and 3,496 controller
polls. Both runs exited with zero ordinary interpreter fallback.
The originals-only run measured 39.43 submissions/s at 100.03% game
speed, with one empty and one over-limit read on each mixer queue.
The preview measured 103.87 submissions/s at 99.96%. It recorded
five empty and four over-limit DMA reads, and three empty and two
over-limit stream reads. Seven of nine Windows loopback envelope
windows met the correlation requirements, with offsets from −4.23
to +36.08 ms. The source waveforms agree. Host playback remains
sensitive to production gaps and mixer repairs. Dialogue sync
remains open.

The preceding originals-only replay took 114.20 ms from original
792 through 796 while the guest advanced 66.73 ms. It lost queue
reserve over those frames. The publication gaps at the three empty
reads were 2.35–7.92 ms. In the supplemental run, six of seven
empty reads fell in publication gaps of 12.79–21.56 ms. FIFO decode
was the largest timed scope in five of those gaps. A repeat that
sampled Windows thread state every 4.16 ms did not reproduce the
early shortage. It slowed later, beyond that sampler's window,
and ended before the final checked original. It cannot attribute
the original slowdown to Windows scheduling or driver waits.

## Reusing producer command buffers in Direct3D 11

Four paced offscreen Direct3D 11 2× elevator runs used the same
binary and a 165 Hz schedule. The optional path returns command
storage to the recorder after publication. A live writer retains
at most one spare buffer, capped at 4 MiB.

| Command storage | Mean handoff ticks, early window | Mean handoff ticks, late window | Submissions/s | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: |
| Fresh | 37,063 | 147,328 | 102.732 | 3 / 4 |
| Reuse | 28,508 | 77,037 | 100.702 | 4 / 2 |
| Fresh repeat | 41,372 | 129,898 | 100.453 | 8 / 6 |
| Reuse repeat | 27,601 | 71,775 | 97.739 | 6 / 7 |

The early window held 41 handoffs in every run. The later window
held 50–95 as recording stopped and resumed at different points.
Both reuse runs reclaimed about 1,290 buffers. All four matched
1,150 guest intervals and 3,496 polls with zero ordinary interpreter
fallback. Reuse lowered the measured handoff cost. Submission rate
and mixer results give no repeatable overall improvement. The
producer continues to use fresh command storage by default.

## Direct3D 11 preview window capture

A Windows 2560×1440 Direct3D 11 2× preview used the primary
165.003 Hz schedule. Windows Graphics Capture sampled only the
preview window. It identified 836 of 839 submitted markers over
5.988 seconds, with 834 distinct picture changes (139.28 per
second) and 99.95% original game speed over the observed originals.
Of 515 supplemental crops with both adjacent originals available,
514 differed from both. No producer timing was advanced for these draws.

The 65 desktop probes recorded zero preview hits at the window
center. The driver reported VRR inactive. The capture verifies the
window content, with physical fullscreen delivery and VRR pacing
still open on the Direct3D producer. The longer
matched interval preserved 1,150 original intervals and 3,496 polls,
with 99.838 submissions/s and 3 / 3 DMA / stream shortages. Loopback
reported a shutdown timing gap.

## Direct3D 11 FIFO stalls

In the fresh Direct3D 11 profile, 11 of 13 empty mixer queue reads
followed a 12–22 ms gap between audio publications. Those gaps
overlapped 9.6–19.7 ms of graphics FIFO decoding. Framebuffer copies
took 0.13–1.13 ms in most of those intervals, with one at 2.62 ms.
Shared original transfer took 0.1–0.3 ms. This points to decoder
work during the stall, even though audio playback usually kept up.

A follow-up traced Direct3D calls lasting at least 100 µs. The
matched interval included 9.57 seconds of FIFO decode, 726 ms in
backend flushes, 678 ms in staging maps and 32 ms in shared-texture
flushes. These elapsed scopes can overlap. During the five empty
mixer reads, the gaps between audio publications measured
9.88–12.17 ms. FIFO decode overlapped 8.28–10.35 ms, and the named
Direct3D calls accounted for at most 1.99 ms in any of those gaps.
The trace leaves shorter calls and thread scheduling in the
unattributed time. The replay kept the same guest intervals and
polls at 103.406 submissions/s with 2 / 3 DMA / stream shortages.

Two later Direct3D 11 runs counted changed BP mask writes. Each
counted one. The trial bypassed the pipeline flush for that register
alone. Both runs matched the reference guest intervals and polls.
The change affects too few commands on this route to explain the
stall pattern. Keep the existing flush.

A sampled Direct3D 11 replay split two windows of decoder work by
recorder callback. In the later window it saw 1,009,683 primitive
callbacks and 213,056 texture-memory callbacks. Sampled elapsed clock
ticks averaged 538 per primitive and 1,239 per texture callback.
The texture sampler included two events over 100,000 ticks. Of 63
frame handoffs, 47 exceeded that threshold. The numbers include
interruptions and nested calls, so they identify where to sample next
without adding up to CPU time. The instrumented run still matched
the guest timeline and polls at 102.732 submissions/s. It recorded
3 / 4 DMA / stream shortages.

A recording that starts on time but stops before the selected
interval ends now returns the playback failure alongside game
timing, input and mixer results. Re-running the truncated Direct3D
recording preserved all 1,150 matched intervals and 3,496 polls.
The analyzer still returned a failing exit status.

## Private Direct3D 11 producer

The private package accepts the existing Direct3D 11 backend selection
for high refresh. Automatic uses the Vulkan producer. The compositor
and supplemental workers use Direct3D 11 in both cases. The private
package stages generic shader caches from the trusted runtime seed
beside the preview producer. The feature-level 10 worker seed is separate.

At Vulkan 2× and Direct3D 11 2× on the same Windows 165 Hz schedule,
paced offscreen, the measured submissions and mixer events were:

| Producer | Submissions/s | Game speed | DMA / stream empty |
| --- | ---: | ---: | ---: |
| Vulkan | 69.255 | 99.704% | 12 / 14 |
| Direct3D 11 | 91.127 | 100.036% | 7 / 6 |
| Direct3D 11 repeat | 102.511 | 99.931% | 5 / 4 |
| Direct3D 11 fresh producer profile | 86.702 | 100.029% | 5 / 8 |

All four matched 1,150 original intervals and 3,496 controller
polls with zero ordinary interpreter fallback. The Direct3D 11
producer used the shared GPU image handoff. The first Direct3D 11
recording reached the loopback recorder's limit before the selected
interval ended. The repeat had valid mixer diagnostics but no loopback
packets because the attempted capture duration was rejected. In the
fresh producer profile, the launcher selected Direct3D 11 directly from
the saved setting. Loopback covered 3,250 packets continuously from the
selected interval through the last detected signal. It still reported
a startup fault and a 3.667 ms gap before the stop request. The mixer
shortages also fail the audio check. Visible delivery remains open.

## Worker memory reset trials

In a Windows fixture, two threads each cleared 32 MiB of pagefile-backed
memory. Twelve paired comparisons verified every output byte and
checked unaligned writes against surrounding sentinels. SSE2 streaming
stores reduced the median elapsed time from 2.309 to 1.992 ms with
refilled buffers and from 2.046 to 1.786 ms after flushing their cache
lines. This isolated comparison does not measure time to the next draw.

A separate private Vulkan 2× replay built the same Direct3D workers with
or without a 32 MiB GameCube compatibility mapping used by the general
runtime. The game producer still used the original memory layout.
With the mapping present, the 12 traced clear calls took 4.59–8.92 ms.
Without it, the two recorded calls took 3.41 and 3.98 ms. Pacing and the
number of restarts also differed. Both matched 1,150 original intervals
and 3,496 controller polls. The 18 original crops at common sampled
guest ticks matched byte for byte. The supplemental samples did not
overlap at matching guest ticks. Keep this trial private pending a
matched image check on the workers.

A second pair recorded full-image digests at matching guest ticks.
All 168 sampled originals matched. For images with the same lane,
guest interval and reported midpoint, 84 of 85 from lane one and
50 of 95 from lane two matched. The workers restarted at different
points, so the same interval and midpoint do not prove that both
workers had the same graphics history. Keep the current memory layout.

## Replay worker restart cleanup

A private Windows Vulkan 2× elevator replay timed cleanup in both
Direct3D 11 workers across two confirmed stream replacements. The
replacement was visible 65–286 µs after the old mapping was released.
Flushing vertices took 0–1 µs, invalidating textures 137–246 µs and
clearing the worker's emulated memory 5.11–9.82 ms. Most of the cleanup
therefore remained after the new stream became available.

A private trial moved cleanup before the wait. Its four memory clears
took 5.22–7.60 ms and were still on the path to loading the replacement.
The control and trial matched 1,150 original intervals and 3,496 polls
with zero ordinary interpreter fallback. They measured 98.857 and
89.737 submissions/s, with 4 / 6 and 7 / 8 DMA / stream shortages.
The driver changed modes at different points. Keep the existing restart
order and target the memory clear itself.

## Expired replay transfers

A private Direct3D 11 worker checked the compositor's lane release
cursor before copying a supplemental texture. It skipped offers for
slots the compositor had already released. It still decoded the
packet and updated graphics state. The trial kept raw capture and
the sampled GPU digest checks.

| Trial | Expired offers skipped | Submissions/s | Game speed | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: |
| Skip released offers | 73 | 75.095 | 99.326% | 19 / 17 |
| Existing transfer | 0 | 95.311 | 100.025% | 6 / 7 |
| Skip released offers repeat | 28 | 83.492 | 99.597% | 13 / 12 |

All three Windows Vulkan 2× producer runs used hidden 165 Hz output.
They matched 1,150 original intervals and 3,496 controller polls,
with zero ordinary interpreter fallback. The control and trials had
different numbers of busy presents. The smaller number of redundant
GPU copies did not produce a repeatable pacing improvement. Keep the
existing transfer path.

## Quiet replay workers

The private launcher already requests quiet transform diagnostics.
The worker now honors that flag for per-copy normal mismatch summaries.
Explicit normal mismatch tracing and full transform diagnostics remain
available. Normal selection, geometry, and replay state use the same code.

Four hidden Windows Vulkan 2× elevator runs used the same producer
and two Direct3D 11 workers at 165 Hz. They matched 1,150 original
intervals and 3,496 polls with zero ordinary interpreter fallback.

| Worker logging | Normal summaries, both workers | Submissions/s | DMA / stream empty |
| --- | ---: | ---: | ---: |
| Previous | 2,262 | 77.160 | 13 / 13 |
| Quiet | 0 | 87.885 | 6 / 9 |
| Quiet repeat | 0 | 82.993 | 22 / 22 |
| Previous repeat | 2,385 | 91.532 | 14 / 14 |

The two previous runs wrote roughly 234 and 247 KiB of normal
summaries. Driver mode and stall locations varied. This establishes
lower logging volume. All four still reported mixer shortages.

## Mixer reserve replay

An offline replay paired queue publications and dequeues for ten
saved elevator runs. It reproduced the reported shortage counts,
with at most four depth mismatches per queue from timestamp ties.
The model adds one granule per publication and consumes one per
dequeue. DMA granules cover 4 ms and disc streaming granules
cover approximately 2.67 ms at their traced rates.

Across three runs near original game speed, a hypothetical FIFO
without corrections needed 116–128 ms of initial DMA reserve to avoid
running short in the selected interval. Longest individual publication
gaps in two of those runs were 31.6 and 35.4 ms. Clusters of shorter
delays can therefore exhaust a 40–60 ms reserve even when the average
game speed recovers. Runs with extended slowdowns needed more than
450 ms. These are trace estimates, not measured device latency.
Keep the current audio timing and address clustered producer stalls.

## Combining original-frame Vulkan submissions

A private build included the original image copy in the existing
offscreen submission that advances descriptor pools. The previous
path submitted the shared copy first and advanced the pools in a
second submission. The private trial kept the CPU readback fallback
and ran the same binary with the change on, off and on.

| Trial | Submissions/s | Game speed | Slowest half second | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: |
| Combined | 90.329 | 99.897% | 85.467% | 7 / 6 |
| Existing | 86.654 | 99.269% | 61.153% | 15 / 14 |
| Combined repeat | 79.420 | 98.249% | 66.292% | 28 / 29 |

All three hidden Vulkan 2× replays at 165 Hz matched 1,150 original
intervals and 3,496 input polls with zero ordinary interpreter fallback.
The driver reported an active variable-refresh surface on 80, 2 and
0 of 80 probes respectively. Vulkan fence scopes totaled 743, 747 and
686 ms in the selected interval. The lowest total coincided with the
most mixer shortages. The repeat leaves a benefit unproven, and the
trial stays out of the runtime.

## Elevator display policy and audio dropouts

Three Windows Vulkan 2× elevator replays used the same build, an
80 ms mixer, two workers and hidden 2560×1440 output at 165 Hz.
All returned normally, matched 1,150 original intervals and 3,496
input polls, and reported zero ordinary interpreter fallback.

| Display policy | Submissions/s | Game speed | Slowest half second | DMA / stream empty | Busy extra presents, whole run |
| --- | ---: | ---: | ---: | ---: | ---: |
| Automatic | 74.131 | 98.640% | 57.061% | 21 / 23 | 6 |
| Forced fixed | 69.246 | 100.020% | 88.195% | 6 / 6 | 994 |
| Automatic repeat | 94.675 | 100.004% | 80.603% | 6 / 6 | 0 |

The automatic runs changed presentation mode twice and three times.
The driver reported an active variable-refresh surface on 67 of 80
and 73 of 80 probes respectively. The window stayed hidden. These
probes do not measure physical scanout. The forced policy lost many
extra presents and did not prevent shortages. Keep automatic selection.

The first run had a 10 ms loopback gap about 11.35 seconds after
the first selected publication. Earlier faults also affected the full
recording. The pacing checker now returns the selected timing error
alongside the independent gameplay, mixer and shutdown results.
An invalid audio envelope comparison also preserves the report.
Either error still fails the command. Tests cover dropouts in the
preview and control, and invalid level data with intact packet timing.

## Audio validation at shutdown

The pacing report retains the selected interval and playback results
when process loopback ends before stream shutdown or contains an
invalid tail packet. These cases produce a shutdown error and a
failing exit status. A malformed tail also retains any playback error
already found. Regression tests cover valid playback with a damaged
tail and a playback gap followed by a malformed packet.

## Windows video thread state around 2x stalls

A private Windows Vulkan 2x replay sampled only the game and video
threads in the producer process, at a median interval of 4.21 ms.
The replay used both supplemental workers and hidden 165 Hz output.
During its longest FIFO decode, which lasted 226.53 ms, the video
thread was Ready in all 16 observations. Its charged CPU cycles
amounted to 3.4% of elapsed timestamp ticks. Some snapshots were
delayed during the stall, so the count does not measure exact
descheduling duration. A separate 30.94 ms decode had six Waiting
observations and one Running observation. Both kinds of delay occurred
on the same route.

Three runs used the same binary with standard polling, the existing
80 us reduced-polling option, then standard polling again. All
matched 1,150 original intervals and 3,496 input polls with zero
ordinary interpreter fallback. The first loopback trace reported a
30 ms timing error or clock reversal.

| Polling | Submissions/s | Guest speed | Slowest half second | DMA / stream shortages |
| --- | ---: | ---: | ---: | ---: |
| Standard | 63.216 | 98.575% | 29.996% | 25 / 26 |
| Reduced | 66.633 | 98.986% | 77.353% | 19 / 15 |
| Standard repeat | 65.725 | 98.344% | 62.860% | 29 / 30 |

No recorded Vulkan wait overlapped the 226.53 ms stall in the first
run. The longest decode in the reduced-polling run took 27.77 ms
with 24.30 ms in traced Vulkan waits. The standard repeat had a
43.67 ms decode with 41.35 ms in traced Vulkan waits. The repeat
did not reproduce the large Ready-state stall. Reduced polling led
these runs, but the changing stall source and continuing shortages
leave its effect on release pacing open.

## Vulkan host work during elevator stalls

A private Windows Vulkan 2x trace timed the graphics decoder, Vulkan
pipeline and shader creation, and allocation of textures, staging
textures and framebuffers. It recorded calls lasting at least 100 us
and measured both elapsed ticks and Windows thread cycles. Two
elevator replays used hidden 165 Hz output and an 80 ms mixer. One
disabled supplemental recording. Both matched 1,150 original intervals
and 3,496 controller polls with zero ordinary interpreter fallback.

Within the matched interval, the originals-only run recorded 1.62 ms
in shader and pipeline creation above the threshold. The supplemental
run recorded 1.13 ms in shader and pipeline creation and 0.22 ms in
texture creation. The originals-only trace did not reproduce the
earlier 73 ms decode outlier. Its longest matched decode took 9.15 ms,
with 6.08 ms in observed Vulkan waits. It had zero mixer shortages
in this run. The supplemental replay had two shortages on each
queue. Its longest matched decode took 39.45 ms, with 6.54 ms in
observed Vulkan waits and no timed creation call on that thread.
Windows charged thread cycles equal to 17% of the elapsed timestamp
ticks in that interval. The counters use different clocks. The
difference leaves time spent blocked elsewhere or off CPU unresolved.

A private trial raised only the video thread to Windows Above Normal.
The first launch had overlapping build activity and averaged 95.77%
game speed with 91 mixer shortages over the matched interval. A second
build isolated the priority override to the FIFO thread and verified
the requested priority. It published zero supplemental images and
reached only 828 of 1,151 reference timestamps before the time limit.
Both exited normally. The first trial had contention and the second
had incomplete coverage, so neither scored a pacing comparison.
Keep the current priority.

## Contiguous framebuffer clears

A private Vulkan 2x trial cleared tightly packed EFB placeholder rows
in one call. Both paths wrote the same 2,198,290,432 zero bytes over
8,629 calls in the selected elevator interval. The alternative
reduced elapsed fill time from 114.459 to 72.853 ms. An opposite-order
offscreen comparison reduced it from 121.920 to 64.584 ms and matched
all 97 sampled original pictures at the same guest ticks.

Across both comparisons, all 1,150 original frame intervals and
3,496 input polls matched, with zero ordinary interpreter fallback.
The candidate increased DMA / stream shortages from 0 / 1 to 7 / 7
in the standard comparison and from 3 / 3 to 5 / 5 offscreen. Mean
submission rates changed from 105.990 to 92.465 and from 102.617 to
100.449, respectively. The candidate without the framebuffer-stage
probe averaged 92.430 submissions/s and had four shortages on
each queue. Host load and capture retirement varied. Keep the existing
row clear.

## Vulkan 2x with and without supplemental rendering

A four-run comparison alternated supplemental rendering and originals
only on the same Windows Vulkan 2x runtime with hidden 165 Hz output and
an 80 ms mixer. The originals-only control disabled room recording for
the producer. All runs matched 1,150 original intervals and 3,496
controller polls, with zero ordinary interpreter fallback.

| Mode, in run order | Submissions/s | Overall guest speed | Slowest half second | DMA / stream shortages |
| --- | ---: | ---: | ---: | ---: |
| Supplemental rendering | 104.880 | 100.027% | 94.585% | 2 / 2 |
| Originals only | 39.401 | 99.933% | 74.810% | 4 / 4 |
| Supplemental rendering | 103.521 | 100.012% | 79.550% | 4 / 4 |
| Originals only | 39.441 | 100.027% | 87.566% | 1 / 3 |

The originals-only runs spent 5.14 and 5.08 seconds in timed FIFO
decode across the selected interval. The supplemental runs spent
9.93 and 9.37 seconds. The first originals-only run also had a 73.17 ms
decode near the late transition, with 1.39 ms covered by the traced
Vulkan fence wait. Both originals-only launches still ran short.
Supplemental rendering adds sustained load, and the original
renderer can independently stall long enough to interrupt audio.

## Audio production around elevator shortages

The optional `TSOB_AUDIO_SOURCE_TRACE` CSV records DMA and stream queue
publications, queue-full events and mixer callback sizes and timings.
Set it to a writable absolute path in the preview producer's environment.
The trace writes at normal exit, keeps up to 131,072 events and contains
no audio samples. Sort rows by the monotonic microsecond timestamp to
compare it with `TSOB_MIXER_TRACE` and `TSOB_PRODUCER_SPANS`.

Hidden Windows Vulkan 1x and 2x elevator runs on the 165 Hz primary
display used an 80 ms mixer and the same native runtime. Both matched
1,150 original intervals and 3,496 input polls at 100.03% game speed
with zero ordinary interpreter fallback. The 1x run recorded two mixer
shortages and averaged 105.704 image submissions/s. The 2x run recorded
seven shortages and averaged 103.268 submissions/s.

Every shortage occurred in a 480-frame mix callback, 9.88 to 10.42 ms
after the preceding callback. At 2x near original 1158, both queues
ran short in the same callback. The surrounding DMA publications were
21.01 ms apart and the stream publications were 19.49 ms apart. The
DMA gap included 17.44 ms in one game-thread FIFO wait. Other
shortages followed a gradual drop in queue depth. The observations
support recovering time on the graphics path. They leave open whether
shortening a specific wait will prevent the shortages.

## Direct indexed transform snapshots

The game thread writes indexed transform snapshots into the auxiliary
graphics FIFO directly when the full record fits. Each record retains
its validity byte and its original payload size. A missing source still
produces an invalid record with zeroed payload. When the FIFO is short
on space, the existing stack snapshot captures guest bytes before the
push can synchronize the video thread.

A private diagnostic counted 6,096,701 requests. It alternated sampled
requests between direct writes and the stack path. After excluding
samples above 10,000 elapsed timestamp-counter ticks, the mean for
nine-word commands went from 97.9 to 66.0 ticks and the mean for
twelve-word commands went from 96.5 to 68.8. The replay exercised no
missing sources or direct-write capacity failures.
A separate boundary check passed 16,770 combinations of write position,
payload length and source validity, including exact fits and unchanged
FIFO contents on a failed fit.

Two hidden Windows Vulkan 1× elevator replays without per-call
instrumentation used the 165 Hz primary display and an 80 ms mixer.
The control and direct
runs averaged 105.498 and 105.566 image submissions/s at 100.03% game
speed. Both matched 1,150 original intervals and 3,496 gameplay polls
with zero ordinary interpreter fallback. The direct run had one DMA
shortage where the control had zero. These runs establish a lower
snapshot cost and leave a sustained pacing or audio gain unproven.
A separate offscreen comparison matched all 97 sampled originals byte
for byte at the same guest ticks.

## Vulkan guest framebuffer copy stages

A private video-thread trace split framebuffer copy commands into
encoding, guest RAM transfer, presentation, texture hashing and
recorder shadow updates. The first trace reached capacity before the
late elevator transition and was excluded. The focused trace confirmed
coverage past the matched interval. Nested Vulkan waits were counted
once within each guest RAM readback.

With hidden Windows Vulkan 1×, the 165 Hz primary display and the 80 ms
mixer, the 1,150 matched original intervals included 1,259 guest RAM
readbacks. They took 922.96 ms, including 877.14 ms in Vulkan waits.
For late reference originals 1145–1240, the video thread spent 218.44
ms in framebuffer copy commands. Guest RAM readback occupied 117.73 ms
of that time, including 110.50 ms in Vulkan waits. Recording the
copies occupied 27.49 ms and filling placeholder RAM for VRAM-only
copies occupied 23.30 ms. These are elapsed scopes and can nest.

Three more runs compared the existing 100-draw interval, a 64-draw cap
and a variant that only applies 64-draw spacing to gaps above 100.
The last variant kept the midpoint split for shorter gaps. All kept
the same guest RAM readback points. The table reports Vulkan wait time
inside readbacks, with overlaps removed.

| Schedule | Originals 350–1500 | Early transition 747–759 | Lead-in 985–1026 | Late transition 1145–1240 |
| --- | ---: | ---: | ---: | ---: |
| Existing 100 draws | 998.68 ms | 22.12 ms | 33.15 ms | 98.25 ms |
| 64-draw cap | 856.39 ms | 11.23 ms | 59.44 ms | 105.48 ms |
| 64 draws in long gaps | 951.10 ms | 19.81 ms | 16.51 ms | 109.54 ms |

All three matched 1,150 original intervals and 3,496 input polls with
zero ordinary interpreter fallback. They averaged 105.40 to 105.53 image
submissions/s at 100.03% original game speed. The two candidates improved
the slowest half second from 93.32% to 95.37% and 94.75% respectively.
Each run still had at least one DMA shortage and a loopback timing fault
near stop. Both candidates lowered the aggregate wait and increased the
wait in the late transition. Keep the scheduler experiments private.

## Masked graphics register writes

The runtime now calculates the changed bits in a BP write once. It uses
that delta both to detect an unchanged write and to form the updated
value for the slow handler. The Windows x64 unchanged-write path has no
stack frame. The consumed mask, eleven side-effect exceptions, draw
flushes and register values follow the existing rules. Preprocessing
looks up the pixel engine only for finish and token events.

A separate sampled elevator run recorded 199,799 BP calls. About 80%
were unchanged and had no side effect. Draw flushes accounted for 55%
of the timed BP work. The framebuffer copy trigger took another 30%
across its full scope and spent less than 0.02% of its own time in the
draw flush. The write fast path reduces overhead on frequent calls.
The copy itself remains a larger target.

In one matched hidden Vulkan 1× comparison at 165 Hz with an 80 ms
mixer, submissions/s moved from 105.613 to 105.807. The slowest half
second moved from 93.256% to 94.457% of original speed. Mixer shortages
went from two to zero. Both runs stayed near 100.03% overall and
matched 1,150 original intervals and 3,496 controller polls with zero
ordinary interpreter fallback. The candidate recorded an 8.350 ms
loopback gap before playback stop while retaining continuity through
the last original and the last detected signal.
A repeat with both producer and replay worker rebuilt reached 105.944
submissions/s and a 94.419% half-second low. It matched the same timing
and polls with zero ordinary fallback. One DMA shortage and a 2.817 ms
loopback gap near stop remained. Separate offscreen runs matched all
97 sampled original images byte for byte at the same guest ticks.

## CPU time in the elevator FIFO

Two hidden Windows Vulkan 1× elevator runs used the 165 Hz primary
display and an 80 ms mixer. In each run all four sampled texture calls
above 100,000 invariant timestamp ticks handled 896 KiB. Three
compared a texture range through the large fallback and one updated
the recorder shadow after a framebuffer copy. Windows charged each
call between 97% and 102% as many thread cycles as invariant ticks.
The counters use different clocks. Their close agreement and the
unchanged processor numbers give no evidence that descheduling
accounts for these samples. The two builds used the default and
optional AVX2 texture paths respectively.

On the second run, video-thread FIFO decode spans over reference
originals 1145–1240 summed to 1,742.74 ms. Nested instrumented Vulkan
waits covered 89.17 ms of that time after overlapping waits were
merged per span. Charged thread cycles were 93% of invariant ticks in
aggregate. The longest decode took 13.124 ms, with 0.226 ms covered by
those Vulkan waits. This points to CPU work within FIFO decoding and
its callbacks. The outlier texture calls alone ran for less than
0.4 ms each.

Both runs matched 1,150 original intervals and 3,496 polls against
the original-cadence control with zero ordinary interpreter fallback.
They averaged 103.646 and 105.463 submissions/s, with six and four
mixer empty events respectively. The slowest half second in each
run measured 90.454% and 86.047% of original guest speed. The samples
help locate the stalls, while both runs still fail the preview audio
check.

A third replay sampled roughly one in 128 executed GX callbacks inside
the deterministic video decoder. Over originals 1145–1240, estimates
were 38% of elapsed decode ticks in BP register handling, 18% in
indexed transform handling, 17% in recording primitives and 8% in
loading vertices. BP time includes work it triggers, such as a
pipeline flush or framebuffer copy. The sampler adds overhead and
an individual interrupt can skew the estimates. It separates the
larger paths well enough to prioritize BP handling, then indexed
transforms, for further profiling. The replay matched the same
originals and polls with zero ordinary fallback. It averaged 104.915
submissions/s and recorded three mixer shortages. No runtime defaults
changed for these tests.

## Texture range comparisons after the elevator restore

Two hidden Windows Vulkan 1× replays used the 165 Hz primary display,
an 80 ms mixer buffer and the same private instrumented runtime. The
second enabled the existing optional AVX2 texture comparisons. Both
matched 1,150 original intervals and 3,496 gameplay polls.

A timestamp sample of the range-plan path attributed 57% of the measured
ticks in the later window to comparing texture spans and 5% to rebuilding
plans in the first run (1,041 completed samples). The shares were 64%
and 5% with AVX2 (1,167 samples). The remainder covered plan lookup and
the final checks. These are elapsed ticks, including instrumentation,
interruptions and any preemption. Four samples per run accounted for
nearly half or more of the inclusive texture-callback totals.
Capture retirement also changed how many callbacks ran in the later
window, so the samples give no direct SIMD speedup measurement.

| Texture comparisons | Submissions/s | Guest speed | Slowest half second | DMA / stream empty events | Audio gap before stop |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current preview defaults | 102.890 | 100.029% | 86.985% | 2 / 2 | 6.719 ms |
| Optional AVX2 enabled | 105.086 | 100.027% | 95.413% | 1 / 2 | 4.698 ms |

Both runs failed the audio check despite an intact timeline through the
last original image. The defaults stay as they were. Break down the
long callback samples by host CPU time and preemption before changing
the comparison algorithm.

## Recorder sampling with optimized capture

Callback sampling now keeps the optimized indexed transform and
grouped vertex paths eligible. The outer indexed and primitive
callbacks already include this work. Explicit comparison and detailed
profiling switches keep their existing behavior.

Two private Vulkan 1× elevator runs sampled roughly one in 256 calls
in each of two guest-tick windows. Over the earlier window both made
311,827 primitive calls. The estimated inclusive primitive cost dropped
from 312 million to 168 million timestamp-counter ticks when sampling
kept the optimized paths eligible. Calls to the generic vertex-memory
routine fell from 1,321,741 to 3,738. These counts show which path
the sampler exercised. The normal preview already used the optimized
paths when sampling was off.

In the later window, retirement changed how many frames were recorded.
Within the run that kept the optimized paths eligible, texture-memory
cost grew from about 724 ticks per call in the earlier window to
1,164 in the later one. This is inclusive elapsed sampling, so it
can also include time off CPU. The run matched 1,150 original
intervals and 3,496 polls, reported zero interpreter fallback and
submitted 105.98 images/s. One stream shortage remained.

## What the game thread waits for during graphics synchronization

The optional producer trace now times deterministic FIFO command
decoding and asynchronous video requests separately. A full preview
rebuild is required when changing the trace event table. A mixed
incremental build produced an invalid trace and was excluded.

At the Disc 1 elevator with hidden 165 Hz output and Vulkan 1×, the
game thread spent 3,712 ms in FIFO waits classified as other and
3,519 ms in swap waits across 1,150 matched intervals. Of those waits,
3,700 ms and 3,483 ms overlapped decoding respectively. Queued video
requests overlapped about 1 ms and 19 ms. Nested fence waits are part
of elapsed decode time. These spans identify where the game thread
waits without establishing CPU utilization or the cost of any one
decoder callback. The trace had 12,565 events within its capacity.

The traced run reached 94.48 submissions/s and recorded 22 mixer
shortages. A separate run with the same binary and the producer
span trace off reached 105.19 submissions/s and recorded two
shortages. Both matched all 1,150 guest intervals. The traced run
also matched 3,496 input polls and had zero interpreter fallback.
Startup timing and background load varied. Use the timed run for
attribution and the trace-off run for pacing.

A private one-worker trial used a 120 Hz schedule on the unchanged
165 Hz monitor. It matched all 1,150 original intervals and reached
75.21 submissions/s with one DMA shortage. This was a schedule
diagnostic. Real 120 Hz display and variable-refresh validation
remain open.

## Preview mixer buffer comparison

The current producer used Vulkan 1×, both workers, hidden fixed 165 Hz,
neutral input and the Disc 1 elevator. Only the private test profile's
mixer buffer setting varied. All runs matched 1,150 original intervals
and 3,496 input polls with zero interpreter fallback.

| Mixer setting | Submissions/s | DMA / stream shortages |
| --- | ---: | ---: |
| 80 ms earlier control | 105.361 | 2 / 0 |
| 100 ms | 105.668 | 0 / 0 |
| 80 ms repeat | 106.196 | 0 / 0 |
| 88 ms | 105.943 | 0 / 0 |
| 88 ms repeat | 106.114 | 0 / 0 |

The 100 ms result had about 44 ms later audio envelopes than both 80 ms
runs in most matched windows. The 88 ms trials had source-relative
envelopes roughly 7–10 ms and 1–3 ms earlier than the 80 ms repeat.
This reflects the observed playback state of each trial, not a
guarantee about device latency. The clean 80 ms repeat shows that
the longer buffers are not required for this route in all runs.

At the Disc 2 Hind checkpoint with 88 ms and Vulkan 2×, the initial
restore still produced three shortages on each queue. Subsequent
gameplay reached 164.950 submissions/s at 99.999% guest speed with zero
shortages and continuous loopback through the last detected signal.
The full recording still reported startup and shutdown faults. Retain
80 ms pending evidence of a broader benefit from additional buffering.

## Elevator audio timing at native internal resolution

Two opposite-order originals-only and two-worker comparisons used
the current preview producer with Vulkan 1×, an 80 ms mixer, neutral
input and the fixed 165 Hz primary. Across reference originals
350–1500, both previews matched 1,150 original intervals and 3,496
controller polls with zero interpreter fallback. Game speed averaged
100.029% and 100.027%. The previews submitted 105.670 and 105.361
images/s and recorded two mixer shortages each. Neither control
recorded a shortage. The four loopback recordings were continuous
from the selected window through the last detected signal, with
faults before playback and around shutdown.

Audio envelope comparison now reports offsets against matched source
publication timestamps as well as against compositor submissions.
The first preview led the matched control by 10–27 ms at submission
and 13–25 ms at the source. The reverse-order pair showed a 1–12 ms
lead at submission and a 1–13 ms lead at the source. One window in
the first pair was ambiguous at the source. This variation is larger
than the difference between the clocks. It leaves a fixed display
delay correction unsupported. The measurements compare signal levels
and do not validate individual dialogue cues.

## Disc 2 checkpoint load timing

Both the original-only and two-worker Hind D runs had mixer corrections
around the checkpoint load. The final Cubeb stream was already running.
A private trial dropped the brief initial audio start and stop before
the game ran. It still recorded a loopback fault before playback and
a fault overlapping shutdown. Its 1,191 original intervals matched
the control. The stream startup behavior stays unchanged.

The host restore trace splits undo capture, checkpoint file reading
and application of the restored state. Windows Vulkan 2×, late Hind D
checkpoint on Disc 2, 165 Hz primary, two workers and live audio.

| Run | Undo capture | Read checkpoint | Apply restored state | Total |
| --- | ---: | ---: | ---: | ---: |
| Control | 222.4 ms | 24.5 ms | 120.9 ms | 367.8 ms |
| Private estimate | 119.5 ms | 24.2 ms | 120.5 ms | 264.1 ms |
| Private estimate repeat | 119.5 ms | 24.4 ms | 120.3 ms | 264.2 ms |
| Control repeat | 222.2 ms | 24.5 ms | 120.7 ms | 367.3 ms |

The trial reads the validated checkpoint first and reserves the cold
undo storage using its decoded size plus 20% headroom, capped at
128 MiB. A smaller trial cap of 64 MiB did not cover the 87.8 MiB
decoded checkpoint and gave no gain. The larger trial reserved
105.4 MiB for a 100.9 MiB snapshot. This avoided a second pass through
state capture. The longer trial matched 1,191 guest intervals, 2,382
polls and zero interpreter fallbacks. It still recorded three DMA
and three stream shortages around restore, and the first interval
after the load still took 123.3 ms at the source.

The preview now uses the bounded estimate on its first load.
If the optional allocation fails or the estimate is too small,
the existing serializer sizes the buffer. The standard runtime
keeps its existing load path.

A private regression build applied the undo buffer, injected a
checkpoint rejected by deserialization, tried a missing file and
then loaded the valid checkpoint again. Both the estimate and
no-reservation probes successfully deserialized undo and returned
830 guest ticks before the comparison point sampled after saving.
The failed-load rollback restored the comparison tick exactly.
The rebuilt preview matched 1,191 original intervals and 2,382
input polls with zero interpreter fallbacks. It still recorded
four DMA and four stream shortages across the matched window.
The restore trace measures a checkpoint operation separately from
an uninterrupted gameplay transition.

## Disc 2 pacing with live audio

The pacing report now includes the enclosing interval's guest duration,
refresh slots and submitted extra frames for the largest submission gap.
On the earlier Disc 1 elevator run, the 54.720 ms gap fell in a 50.050 ms
guest interval with a 55.240 ms source gap and no extra renders. The
compositor held both poses after a repeated original. Shortening that
gap by generating a pose across the hold would change the tested camera
behavior.

Hidden Windows Vulkan 2× on the 165 Hz primary, Disc 2 Hind D checkpoint,
neutral input and 80 ms mixer. Both runs used the earlier copy submission
build. The control disabled recording. They matched all 1,191 original
intervals and 2,382 polls with zero interpreter fallback. Including the
first interval after load, each run recorded three DMA and three stream
shortages. The largest gaps were 121.220 and 114.847 ms.

| Originals 310–1440 | Game speed | Submissions/s | p99 gap | Maximum gap |
| --- | ---: | ---: | ---: | ---: |
| Originals only | 100.001% | 59.953 | 18.529 ms | 18.729 ms |
| Two replay workers | 100.000% | 165.002 | 6.432 ms | 8.302 ms |

The settled interval had no mixer shortages or overflow corrections in
either run, and the preview submitted 1,981 additional renders. Loopback
was continuous from the selected window through the last detected signal
on each run. Both full recordings recorded faults before playback and
near shutdown. The preview's loopback ended 6.351 ms before the playback
stop timestamp. This verifies the measured gameplay interval only.
Restore audio, full recording, controls through fight completion,
visible presentation and physical VRR remain separate checks.

## Earlier Vulkan copy submission

The private Vulkan producer now submits pending framebuffer copies
after four draws where it previously waited for ten. This also submits
copies separated by at least four draws immediately after encoding.
Other graphics backends keep the common threshold. Deferred writes still
reach guest RAM at the same synchronization points. The original
gameplay runtime does not use this overlay.

Hidden Windows 2× Vulkan, fixed 165 Hz primary, late elevator restore,
two replay workers, neutral input and 80 ms mixer. An alternating trial
used one executable and ran in order of early, control, control, early.
Fence time covers reference originals 350–1500 and counts each wait once.

| Submission | Early transition speed | Fence time | Submissions/s | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: |
| Four draws | 86.719% | 1,945.84 ms | 106.093 | 0 / 0 |
| Ten draws | 89.126% | 2,136.41 ms | 105.943 | 1 / 1 |
| Ten draws | 88.296% | 2,137.15 ms | 106.162 | 2 / 0 |
| Four draws | 93.675% | 1,962.24 ms | 106.047 | 0 / 0 |

The transition speed covers originals 747–759. The early runs had
zero over-limit events too. Total fence waits fell 8–9% in the two
pairs. Transition speed varied, and the longest gap stayed near 55 ms.
All four matched 1,150 original intervals and 3,496 input polls with
zero interpreter fallback.

The rebuilt preview also had zero shortages and over-limit events.
It matched the same timing intervals and polls, with zero interpreter
fallback. It averaged 100.026% game speed and 105.943 submissions/s.
The longest gap was 54.720 ms. Total fence time rose to 2,326.65 ms,
above both control runs. Keep the preview change for the observed
audio queue improvement and treat fence time as variable. These runs
do not establish physical display pacing or full audio continuity.

## Guest framebuffer readback timing

The optional producer span trace now distinguishes framebuffer copies
into guest RAM (efb-copy), shared original transfers (xfb-copy) and CPU
readback for original presentation (xfb-readback). Fence and counter
waits can nest within these spans. Count elapsed time only once when
attributing a wait.

Hidden Windows 2× Vulkan, fixed 165 Hz primary, late elevator restore,
neutral input and 80 ms mixer. A private supervisor override used one
midpoint worker while retaining the 165 Hz schedule. The two trials
each delivered 1,045 extras over the matched window and averaged 75.28
submissions/s. Neither recorded a mixer shortage or correction.
The prior two-worker run averaged 104.07 submissions/s with three
shortages. In the early transition (intervals 747–759), Vulkan fence
waits totaled 48.16 and 49.96 ms for the one-worker runs and 85.04 ms
for the two-worker run. A separate traced two-worker run also had
zero shortages, so those observations do not establish that reducing
the worker count is required. Keep the existing production selection.

The new two-worker trace climbed to 105.67 submissions/s at 100.025%
game speed, with two stream shortages. All 65.52 ms of fence waits
over 747–759 fell inside guest framebuffer readback. Over 350–1500,
1,966 of 1,973 ms fell inside those calls, with none inside shared
display transfer or CPU fallback. The trace included 10,366 entries
within its 32,768-entry capacity. Automated checks overlapped the
instrumented run. The two one-worker trials and the new trace matched
1,150 original intervals and 3,496 polls with zero interpreter fallback.
Loopback covered the selected one-worker windows, but full-recording
verification still failed. No physical VRR or dialogue validation
was performed.

## Late checkpoint restore

A late Disc 1 elevator restore reproduced the missing high-refresh
capture. The preview observed two queued originals labeled with an
unsupported cutscene before it saw the restored elevator scene.
The room transition now keeps restore eligibility until it receives a
supported cutscene or valid gameplay stage. It still requires fresh
camera and geometry observations before starting supplemental capture.

Hidden Windows Vulkan 2× on the 165 Hz primary, fixed presentation,
neutral input, two workers and the 80 ms mixer. The traced control
did not start capture. The patched trace and a repeat with the extra
stage diagnostics disabled both entered the elevator scene at original
1000 and armed at 1028. Both matched 1,150 guest intervals and 3,496
polls with no interpreter fallback. The trace overlapped automated
tests. The timing window is aligned by guest tick.

| Patched run | Game speed | Submissions/s | Extra images | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: |
| Stage trace | 100.027% | 106.184 | 1,946 | 0 / 0 |
| Normal | 100.026% | 104.070 | 1,885 | 1 / 2 |

The normal run reached an 89.726% low over half a second and a
54.703 ms maximum gap. The restore regression is fixed in this
checkpoint. Transition pacing and audio still fail the release check.

## Command storage and scale controls

The opt-in private command recycling path now keeps one published
buffer of at most 4 MiB per writer. The writer hands it back under
the same lock as packed update storage after successful publication.
A failed stream detaches its spare before releasing the lock. New
reservations use the existing next-frame headroom. This replaces a
vector of spares that could accumulate during a backlog. Recycling
remains off by default.

Windows, hidden 165 Hz primary, Vulkan, Disc 1 elevator, neutral input
and 80 ms mixer. The first four runs used fixed presentation. All
windows were aligned by game ticks to reference originals 350–1500.
Originals-only runs disabled room recording and submitted zero extras.
Each matched all 1,150 original intervals and 3,496 polls.

| Scale and mode | Speed 747–759 | Slowest half second | DMA / stream empty |
| --- | ---: | ---: | ---: |
| 2× preview | 87.84% | 84.692% | 6 / 5 |
| 2× originals only | 84.57% | 94.104% | 1 / 0 |
| 1× preview | 83.32% | 82.676% | 6 / 7 |
| 1× originals only | 93.17% | 94.495% | 0 / 0 |

The 2× control had 19 ms of fence waits between originals 748 and
749 and ran short on DMA after 757. Neither control ran short over
1125–1235. Lowering resolution alone did not fix the preview.

A late restore produced no capture and 43 empty events in the
matched source window. Exclude that run from reuse comparisons.
In the revised 2× audit all 602 accepted packets were published,
587 buffers were reused and 13 sampled contiguous packet checks
passed. The driver reported tearing permitted for the audit and
both following runs. No physical VRR measurement was made.

With reuse, the same executable published 564 packets, retrieved
551 buffers and grew reservations 20 times. Without it, 565 packets
were published. Both ran through six writers. The runs submitted
803 and 671 supplemental images respectively. Speed was 98.094%
and 99.420%, with 24 / 23 and 11 / 15 DMA / stream empty events.
The audit and both timing runs matched 1,150 original intervals and
3,496 polls with zero reported interpreter fallback. Host load varied.
Neither passed the mixer check. Investigate late restore eligibility
and game thread time during slowdowns separately.

## Recorder trace windows

The private producer previously bypassed the optimized indexed transform
and grouped vertex reads at recorder sequences 47–55, 277–281 and
440–444, including sessions with timing traces disabled. Keep the same
capture path through those windows. The texture-record timer covers
calls that still reach UseMemory. Explicit callback profiling and
comparison modes remain separate.

Windows Vulkan 2×, hidden primary 165 Hz, Disc 1 elevator restore,
neutral input and 80 ms audio. The alternating audit checked 1,029,931
ordinary and 1,029,924 optimized transforms with zero mismatches.
Mean timestamp ticks per transform including instrumentation were
196 and 149 respectively. The immediate vertex audit reported no
mismatches. Automated checks ran during the audit only.

Across originals 328–336, 558–562 and 721–725, the earlier control
averaged 8.22, 8.28 and 10.61 ms per original in FIFO waits classified
as other. The updated run averaged 5.50, 5.85 and 6.99 ms. Fence waits
also varied. The final window still lost 19.2 ms against guest time.
Over 350–1500 the updated run reached 100.027% game speed and 98.947
submissions/s with a slowest half second of 84.692% and 6 DMA / 5
stream shortages. It does not establish a sustained speedup.

Two separate experiments stopped supplemental recording earlier when
both mixer queues were at or below 40% and the source was losing time.
They recorded 1,422 and 1,182 extra images and 9 / 9 and 6 / 6 DMA /
stream shortages. The prior control submitted 1,835 extras with 4 / 4
shortages. The second trial confirmed three early stops. A restart
with 15 DMA and 16 stream granules in an earlier run still lost 54 ms
in four intervals. Keep the current timing policy. All four new runs
matched 1,150 original intervals and 3,496 polls with zero reported
interpreter fallback.

## Protected texture checksums

The private producer can reuse a base texture checksum for reads of
at least 64 KiB when the recorder has verified read-only protection
across every alias. Each lookup consumes a fresh proof. The texture
pointer, length, sample count and tracker epoch must all match.
Writes and mapping changes expire the epoch before writable access
resumes. A 256-entry table on the video thread holds checksums only.
The palette and unproven reads still use the original calculation.

An initial experiment excluded sampled checksums and found no reuse
at the active 512-sample setting. With the sample count in the key,
an instrumented run recomputed every hit and returned the reference
value. The last report showed 176,128 hits and zero differences.
The textures represented 17,445,426,880 bytes of logical spans.
Only sampled bytes are read by the original function. The audit
ran alongside automated checks and is excluded from timing results.

Hidden Windows Vulkan 2×, 165 Hz primary, Disc 1 elevator restore,
neutral input, both workers and 80 ms audio. Both normal runs and the
audit matched 1,150 guest intervals and 3,496 polls. Neither normal
run reported interpreter fallback. The updated build ran first.

| Build | Game speed | Slowest half second | Submissions/s | Longest gap | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: | ---: |
| Updated | 100.028% | 88.312% | 102.376 | 60.633 ms | 4 / 4 |
| Control | 100.026% | 86.504% | 93.940 | 60.607 ms | 5 / 6 |

Across originals 1125–1160, mean non-swap FIFO waits classified
as other were 13.73 ms and 15.04 ms per interval. The runs retired
recording at different points. This pair supports removing duplicate
checksums, with no claim of a repeatable frame rate gain. Both fail
the mixer check. The updated build still lost 94.8 ms from 1097 to
1177 before recording stopped.

## Cold recorder ranges

When a 64 KiB or larger read first encounters an unknown, mismatching
interior page, compare the live bytes and leave the plan uncached.
The next read can protect matching pages as soon as the recorder has
filled the shadow. Edge pages retain their usual retry schedule. Dirty
pages, failed protection attempts, post-protection verification and
epoch checks retain the existing safeguards.

Two instrumented Windows Vulkan 2× elevator runs saw the same ordered
56 unchanged large reads over seven address/size pairs during original
280. Summing their writable spans gave 6,994,432 bytes before and
252,416 after (96.4% less). This measures repeated comparisons only.
The initial scans, alias protection and verification also cost time.
The later heavy restarts occurred at different points, so their timings
are not directly comparable. The final code passed 64,526 page checks
and 478,195 texture range comparisons against ordinary byte comparisons.
The audit ran alongside the test suite and is excluded from speed results.

Hidden primary 165 Hz, 2× Vulkan, Disc 1 elevator, neutral input,
both workers and the 80 ms mixer. The normal run and audit matched
1,150 guest intervals and 3,496 polls each with no interpreter fallback.
The previous and updated normal runs averaged 95.841 and 102.218
submissions/s at 100.022% and 99.994% game speed. The slowest half
second rose from 84.077% to 90.087%, but the longest gap grew from
54.689 to 60.595 ms. DMA / stream empty events were 6 / 8 and 4 / 4.
These single runs do not establish a sustained pacing improvement.

The updated run retired capture at 1161 and resumed at 1188 without
another retirement. The slowest interval (1147–1161) and stream / DMA
shortages at 1152 / 1158 preceded the restart. Further shortages
followed 1188. Profile the lead-in separately. Audio and pacing still fail.

## Recorder page scans

The preview now checks each candidate page once per range plan miss.
If group protection fails, it tries individual pages without scanning
successively shorter suffixes. A simulated 64-page failure needs 64
preliminary checks instead of up to 2,143. Every protection attempt
still verifies the bytes after all aliases become read-only. Unprotected
pages retain exact range comparisons. Tests include both ends of the
64-bit mask, a change during protection and mixed successful and failed
groups.

Hidden Windows 2× Vulkan, 165 Hz primary, elevator restore, neutral
input, both replay workers. In a separate instrumented control, protection
consumed about 4 ms over the first two frames after restart 1160
(estimated from timestamp counters). Four frames lost 38 ms. The
updated audit recorded zero differences in 105,366 page checks and
491,043 texture classifications. Audit and normal runs each matched
1,150 original intervals and 3,496 polls with zero interpreter fallback.

With audits off the updated run averaged 100.022% speed and 95.841
submissions/s including 1,645 extra images. The slowest half second
was 84.077%. DMA and stream ran empty 6 and 8 times respectively,
unchanged from the earlier control. Restart 1177 lost 54 ms over
four frames and stopped after nine. The control restarted at 1160
and lost 70 ms. Different restart positions preclude a speedup claim.
Investigate the first recording frame's vertex and texture costs next.

## Compact Vulkan readback

The preview producer requests a 256×448 staging buffer on a Vulkan
pool miss for that exact encoded copy size. The requested storage drops
from 10 MiB to 448 KiB per buffer (95.625%). This is the logical buffer
size, without driver allocation overhead. The encoding target stays
full size. The same readback and synchronization order is retained.
A failed compact allocation uses the original allocator. Larger copies
discard undersized free buffers, including any returned while draining
pending work. Native tests cover both dimensions, reuse and allocation
failures. The interactive mods menu test now uses a temporary player
lock so it can run alongside a real game session.

Hidden Windows Vulkan 2×, 165 Hz primary, Disc 1 elevator, neutral input.
The control recorded 1,803 copies and the updated run recorded 1,787.
Every recorded request used 256×448 BGRA words at 1,024 bytes per row.
The control used 2,560×1,024 storage. Every updated copy used compact
storage, permitting a single contiguous transfer to guest memory.
Both runs reused one staging object. A separate source image audit
matched all 463 and 484 overlapping RGBA digests against two earlier
controls with supplemental rendering off, including the previously
divergent ranges. It matched 1,050 guest intervals and 3,174 polls.

With both replay workers enabled the two measured builds each matched
1,150 guest intervals and 3,496 polls with zero reported interpreter
fallback. Both averaged 100.028% speed over that window. The control
and compact runs submitted 97.095 and 97.300 images/s respectively.
The slowest half second fell from 89.936% to 82.022% and DMA / stream
shortages were 3 / 2 and 5 / 3. This pair establishes memory savings
only. Both fail the audio check. A separate experiment starting RAM
copies ahead of VRAM copies gave inconsistent fence times in opposite
run orders and was discarded.

## Vulkan command buffer reuse

The preview producer records `vk-reuse-wait` with TSOB_PRODUCER_SPANS
when rotating to a command buffer whose completion has not yet been
observed. This covers submission, the fence wait and cleanup. Count
nested `vk-fence-wait` time only once. The existing 100 µs minimum
applies to each event. The timer changes no submission or wait policy.

Hidden Windows Vulkan 2× on the 165 Hz primary, Disc 1 elevator restore
with neutral input, both workers and the 80 ms mixer. A separate private
stack trace of waits at least 500 µs long across originals 350–1500
accounted for 1,940 ms in fence waits. Of that, 1,417 ms came from
waiting on existing counters for deferred framebuffer copies, 427 ms
from rotating command buffers and 52 ms from submitting and waiting
on the active buffer for framebuffer copies.

The first stream shortage in the earlier retirement trial followed
original 748 by 23 ms. DMA ran short 13 ms after 749. Even the earlier
stop at 750 came too late. The table uses game speed over 747–759,
then submitted extra images and mixer empty events over 350–1500.

| Trial | Transition speed | Extras | DMA / stream empty |
| --- | ---: | ---: | ---: |
| Existing | 80.67% | 880 | 10 / 11 |
| Earlier retirement | 74.53% | 728 | 13 / 15 |
| Existing repeat | 63.83% | 792 | 37 / 37 |
| Optional submission interval 160 draws | 73.51% | 850 | 15 / 15 |
| Space optional submissions when ring fills | 82.67% | 837 | 13 / 14 |

All matched the 1,150 original intervals and 3,496 controller polls,
with zero reported interpreter fallback. The fixed interval reduced
fence time outside counter waits from 589 to 334 ms against the first
control, while nested fence time rose from 1,430 to 1,618 ms. With
variable host load and shortages across all runs, retain the existing
schedule and retirement criteria.

The new timer recorded five reuse waits (3.07 ms total, including
2.21 ms in fence waits) in a subsequent run with the existing schedule.
Counter waits contained 1,706 ms of the 1,760 ms of total fence time.
All 5,614 recorded spans fit. This run also matched cadence and polls,
reported zero interpreter fallback and reached 94.42% speed through
747–759. Across 350–1500 it reached 100.029% overall, 80.853% for the
slowest half second, 96.15 submissions/s and 1,654 extras. Six DMA and
five stream shortages still failed the mixer check. The large difference
in reuse stalls between runs makes the repeated deferred copy waits a
better target for further profiling.

## Texture binding ownership

The preview producer moves the loaded shared pointer into the bound
texture slot. For address and content cache hits, it skips the identity
assignment when the pinned partial-update function would return its
argument immediately. Entries marked for possible overlap still go
through that function. The same texture bytes are checked, and all
graphics synchronization points remain in place.

Hidden Windows Vulkan 2× on the 165 Hz primary, Disc 1 elevator,
neutral input. Of 761 graphics thread instruction samples taken
during other FIFO waits in the slow window, 120 landed in the texture
checksum. Timed checks in a separate run spent about 142 ms on textures
from 64 through just under 256 KiB. Grouped reads had mixed results in
isolation, so the checksum implementation stays unchanged.

The instrumented binding run counted 1,638,400 transfers and 1,244,942
cache hits with no pending partial updates at its last counter report.
Neither cache hit site encountered a marked entry in those counts.
Each transfer and clean hit avoids one shared pointer increment and
decrement pair. A separate MSVC ownership fixture alternated order
across 30 measured pairs of 500,000 bindings with 256 objects and 1%
marked. Median time per iteration including identity and update checks
went from 43.87 to 17.99 ns. This isolates ownership costs only.

Vulkan source RGBA digests matched both prior controls at all 451 and
430 shared ticks respectively, including both previously divergent
ranges. All three runs matched 1,050 original intervals and 3,174
controller polls. These runs used readback with supplemental work off.

With supplemental rendering back on, the updated build and then the
control each matched all 1,150 original intervals and 3,496 polls with
zero reported interpreter fallback. The same guest interval covered
29.16 seconds. The pacing checker rejected both runs for mixer events.

| Build | Game speed | Slowest half second | Submissions/s | Extras | p99 gap | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Updated | 99.736% | 76.362% | 69.407 | 880 | 42.477 ms | 10 / 11 |
| Control | 94.694% | 34.324% | 61.474 | 743 | 54.567 ms | 64 / 62 |

The reduction in ownership operations is deterministic. One pair under
variable load cannot establish an end-to-end speedup. Submission counts
include original and supplemental images. They do not measure monitor
scanout. Slow transitions and audio shortages still need work.

## Elevator graphics waits

With TSOB_PRODUCER_SPANS set, the preview producer now times the
deterministic graphics thread wait separately for swaps, performance
and bounding box queries, buffer space, and other requests (including
register accesses). Each interval excludes FIFO compaction. The
existing 100 µs threshold still applies. Vulkan wait events can overlap
these intervals, so adding their durations double counts time.

Hidden 165 Hz primary, Vulkan 2×, Disc 1 elevator restore, original
frames only. A separate private trace measured 1,558 ms waiting for
graphics in 4,254 ms of host time across 3,620 ms of game time. No
throttle sleeps reached 100 µs in that window. A texture probe also
found that the same source address, length and sampling parameters
can produce different results within 16 calls. Retain texture validation.

A private experiment let the CPU continue past register accesses while
the video thread was busy. The table reports waits in the same guest
interval (control originals 1,125–1,235), speed over 1,150 intervals
and mixer shortage events for each run. All matched those intervals
and 3,496 input polls with zero reported interpreter fallback.

| Run order | Other wait ms | Swap wait ms | Speed | DMA / stream lows |
| --- | ---: | ---: | ---: | ---: |
| Control | 1,425 | 233 | 94.707% | 60 / 58 |
| Trial | 0 | 619 | 100.034% | 3 / 5 |
| Trial | 0 | 617 | 100.010% | 7 / 3 |
| Control | 1,214 | 189 | 100.039% | 2 / 2 |

Both controls recorded 173 other waits in the window. The trial shifted
some waiting to swaps. The reduction in total waiting repeated, but
the speed and mixer gains did not. The trial is rejected.

In a separate control / trial / control pass with Vulkan source readback,
all three matched 1,050 guest intervals and 3,174 polls. Comparing RGBA
digests at identical ticks, the controls agreed on 500 of 500 shared
originals. The trial differed on 44 of 454 and 44 of 470 respectively,
at the same reference originals 1,053–1,090 and 1,347–1,352. All 111
originals in the slow window itself matched. Checking that window alone
would have missed the regression. Readback affects timing and these
passes are for image comparison only. Keep the register barrier and
check both ranges again for any future synchronization change.

## Elevator thread costs

Hidden 2× Vulkan on the 2560×1440 165 Hz primary, Disc 1 elevator
restore, neutral input, 80 ms mixer, original frames only. The private
trial skipped graphics thread wakeups when a 32-byte gather left the
preprocessor pointer unchanged. All four matched the same 1,150 original
intervals and 3,496 polls with zero reported interpreter fallback.

| Run order | Speed | DMA lows | Stream lows | Game / video million cycles per original |
| --- | ---: | ---: | ---: | ---: |
| Control | 99.984% | 5 | 4 | 45.80 / 27.99 |
| Trial | 100.027% | 3 | 1 | 45.74 / 30.58 |
| Trial | 97.535% | 30 | 27 | 50.40 / 32.28 |
| Control | 98.981% | 12 | 12 | 49.46 / 31.70 |

Cycles use the same **guest ticks** as control originals 1,125–1,235.
Using the same row numbers instead moved the first trial 46 originals
away from the intended scene and falsely suggested 36.74 million game
thread cycles. Speeds cover the full matched window. Shortage counts
are mixer events, not confirmed audible glitches. Host load varied and
the last control overlapped a build. No repeatable win. Discarded the
change, retaining the existing wake and synchronization behavior.

A separate instrumented run timed the body of RunGpuOnCpu through the
command processor status update. It occupied 2.02% of 48.40 seconds
including startup. Only 166,373 of 3,239,640 gathers left the pointer
unchanged. In a separate instruction pointer sample of the slow guest
window, 49 of 673 video thread samples landed in the SSE4.2 texture
hash and 418 in ntdll. These are wall samples including waits. Sampling
perturbed playback. Check repeated texture reads and synchronization
before changing hash code or accuracy. Audio shortages with supplemental
work disabled still need investigation.

## Deferred copy scheduling

The private preview producer now records draw counts for deferred copies
that already trigger a flush. The renderer's existing next-frame scheduler
uses these counts to submit earlier. All readbacks, flushes, the 80 ms
buffer and original game timing remain unchanged. The stable runtime and
replay workers do not use this overlay.

Hidden 2x Vulkan, 165 Hz primary, Disc 1 elevator. In run order below,
each pair used neutral controller input. All matched 1,150 original
intervals and 3,496 polls against the originals-only run. Wait is mean
time per original inside Vulkan fence waits of at least 100 microseconds
over originals 1125–1235. Delay is peak host time gained over game time
in that window. Extra images and empty queue counts cover 350–1500.

| Submission | Speed 747–759 | Wait | Delay | Extra images | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier | 81.93% | 1.07 ms | 21.41 ms | 1,934 | 2 / 2 |
| Existing | 96.30% | 3.90 ms | 109.89 ms | 1,849 | 3 / 3 |
| Existing | 87.82% | 4.77 ms | 97.36 ms | 1,785 | 6 / 5 |
| Earlier | 87.95% | 1.33 ms | 24.01 ms | 1,927 | 0 / 2 |

The early transition regressed in one pair. GPU clocks were uncontrolled.
The originals-only reference also had one DMA and four streaming shortages.
Use `--nonblocking-poses` to account for one busy supplemental Present in
the first existing run. All four runs failed the strict mixer check.
Keep testing the early transition, visible pacing and dialogue.

A clean pinned-source build reproduced the later improvement with 1.13 ms
mean fence wait and 16.79 ms peak delay. It scheduled 1,928 extra images
and matched all selected ticks and polls with zero interpreter fallback.
Speed was 100.028% across 350–1500 but 89.71% across 747–759. DMA had no
corrections. Streaming ran short twice and exceeded the limit twice.
Loopback had no playback packet faults, with faults before playback and
during shutdown and a 4.268 ms uncovered tail.

## Restart clock

After a cutscene slowdown stops supplemental capture, the private preview
now checks recent original frames before requesting another full snapshot.
Three consecutive sliding windows of eight original intervals must each
be within 4 ms of elapsed guest time. This also excludes rapid catch-up.
A pause, repeated tick, backward clock, interval above three guest fields
or host gap over 100 ms resets the samples. The old backoff, geometry
checks and speed guard still apply. Entering a different scene clears the
hold. The simulation, player settings and normal rendering are unchanged.

A one-window prototype passed at original 1174 after the signed eight-frame
drift moved from -21.49 to -18.47 to -3.35 ms. The next eight originals
lost 91 ms. The regression test covers that crossing, tolerance boundaries,
repeated ticks, scene changes and mixed frame lengths.

Windows Vulkan 2x Disc 1 elevator, hidden on the 165 Hz primary at normal
priority, default mixer and neutral input. Both pairs matched 1,150 guest
intervals and 3,496 polls over originals 350–1500 with zero reported
interpreter fallback. Deficit is the largest loss of guest time over any
contiguous span. The rate counts compositor submissions, including originals.

| Run order | Game speed | Slowest half second | Deficit | Submissions/s | p99 gap | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing | 99.799% | 79.003% | 170.01 ms | 95.30 | 36.60 ms | 13 / 13 |
| Recovery check | 100.030% | 82.885% | 97.25 ms | 99.63 | 36.51 ms | 4 / 3 |
| Recovery check | 100.020% | 85.995% | 114.73 ms | 96.99 | 36.58 ms | 7 / 8 |
| Existing | 98.939% | 64.724% | 415.93 ms | 70.39 | 48.37 ms | 20 / 19 |

The last control restarted at 890 despite losing 63 ms over eight frames.
Load varied substantially, so the differences cannot be attributed to the
check alone. The first pair's maximum submission gap increased from 54.7
to 60.6 ms. The revised runs still lost 68.9 and 65.7 ms over eight frames
following snapshots above 11 MB. Both later snapshots near 6 MB lost less
than 1 ms. All four failed strict mixer checks. No visible pacing or
dialogue conclusion follows from these runs.

A final rebuilt run matched the same ticks and inputs, but performance
fell to 97.949% overall with 73.35 submissions/s and 665.77 ms maximum
deficit. DMA and streaming ran short 32 and 29 times respectively. The
original-only span was 8.02 seconds. Recording stopped at 955 with every
accepted packet published. Relative to 350, delay rose from 157 ms at 955
to 553 ms at 1262 before the next restart. Mean recorded Vulkan fence
wait over 1125–1235 was 0.54 ms per original. Investigate the original
rendering and simulation path under load independently of snapshot cost.

## Sustained cutscene delay

The preview recorder retains its eight-interval check and adds a sliding
16-interval check for delays spread over more frames. It requires either
16 single fields or at least three two-field intervals. At least ten
intervals must be over 2 ms late. After subtracting the worst hitch and
crediting catch-up time, more than 40 ms must still be outstanding.
A gap over 100 ms, a clock discontinuity, a scene reset or interrupted
recording clears the history. Only supplemental recording is suspended.
The original game clock, mixer, output schedule and retry rules are unchanged.

Windows, hidden 165 Hz primary, Vulkan 2x, Disc 1 elevator, normal priority.
Order is chronological. Delay measures maximum host time gained over guest
time since original 350 through 1500. Extra counts scheduled supplemental
images. Each run matched all 1,150 guest intervals and 3,496 input polls
with zero reported interpreter fallback.

| Check | Speed | Delay | Extra | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: |
| Existing | 99.792% | 142.95 ms | 1,209 | 14 / 13 |
| Extended | 99.987% | 99.53 ms | 1,241 | 13 / 12 |
| Extended | 99.819% | 149.95 ms | 1,482 | 11 / 10 |
| Existing | 97.248% | 869.28 ms | 809 | 33 / 34 |

In the first extended run the new check fired at original 763. In the
second it fired at 1156. A mixed-only prototype previously reached
205.09 ms of delay. Both pairs improved overall but load varied and the
final control lost time even with recording suspended. Its delay increased
from 204 ms at 1100 to 520 ms at 1150 before recording resumed at 1186.
The first extended run was slower over 747–759 and accumulated more delay
over 1125–1235 than its control. All four failed strict mixer checks.
These results do not establish a fixed performance gain or visible VRR pacing.

A separate extended-check pair launched only the game process at above
normal and then normal priority. Delay was 91.20 and 110.02 ms with
1,635 and 1,609 supplemental images. DMA ran short five and ten times
respectively. Both matched guest ticks and polls. One pair is insufficient
to change process priority. All six runs recorded zero Windows loopback
packet faults during playback, which does not rule out mixer corrections.

## Silent mixing

Only private builds made with `build_preview_producer.py --silent-mixer-trial`
enable this experiment. It skips interpolation for the silent beginning of a
mixer call. Both overlapping buffers must be zero with no residual
quantization error. It still advances the sample clock, reloads the queue
and applies fades. A nonzero reload resumes normal mixing on that sample.

From a Visual Studio developer shell, run
`python scripts/check_preview_mixer.py <RecompCore-checkout>`.
The test extracts the pinned and patched Mix loops into temporary files
and supplies synthetic buffers, including silence, transitions, saturation,
variable block lengths, fractional resampling and residual quantization
error. It compares output, both buffers, reload counts, phase, fade,
queue limit and quantization error. MSVC Release matched 6,141,544 stereo
frames across 12,000 calls and 28,789 reloads. Queue production and audio
device behavior are outside this fixture.

A separate instrumented Disc 1 elevator restore checked every stereo input
block passed into the disc streaming mixer. None contained nonzero samples.
A correction on that queue alone therefore cannot prove an audible glitch.
Other queues and scenes may carry signal. Keep the strict mixer check.

On the Windows 165 Hz primary, hidden 2x Vulkan restores, in run order.
Mixer times are elapsed microseconds for each 480-frame stereo Mix call,
including all channels. Each run matched 1,150 original intervals and
3,496 poll rows with no reported interpreter fallback over 350–1500.

| Build | Calls | Median | p95 | Extra images | DMA / stream empty |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current | 2,916 | 312.1 | 370.9 | 1,821 | 7 / 7 |
| Trial | 2,930 | 183.9 | 212.8 | 1,112 | 15 / 14 |
| Trial | 2,918 | 173.8 | 203.4 | 1,466 | 9 / 10 |
| Current | 2,919 | 310.4 | 370.2 | 1,507 | 8 / 8 |

The trial consistently shortened mixing. Both pairs also showed fewer
supplemental images and more corrections with the trial. The worst trial
accumulated 225 ms of delay. The uninstrumented trial also had four DMA
and four streaming shortages. All failed strict mixer checks. System load
varied. Keep the normal mixer until gameplay and audio results support a
change.

## Neutral input

For unattended timing tests add `--neutral-preview-input` to the local
`--high-refresh-preview --headless --automation-dir <directory>` launch.
The first controller reads a separate, centered input mapping while the
automation directory remains available for save restores and stopping.
Omit this flag for controller tests and scripted pad sequences. The option
requires the preview and refuses a fallback to standard rendering.

On Windows, live button events reached three hidden Disc 1 elevator runs
with an automation directory. Both producer variants diverged from reference
polls. Exclude all three runs from timing comparisons, including the 417 ms
and 1,450 ms source gaps. A neutral mapping restored exact guest ticks and
3,496 poll rows over originals 350–1500 in both variants.

## Mixer timing

The pacing report's `--mixer` option lists each queue correction with the
most recent source index, microseconds since that source, depth and limit.
This identifies when a correction occurred, without assuming the picture
was on screen or that the correction produced an audible glitch.

Windows Vulkan elevator restore, 165 Hz primary, hidden, 80 ms buffer.
Across originals 350–1500 all four runs matched guest ticks and 3,496 poll
rows with zero reported interpreter fallbacks.

| Variant | Scheduled extra images | DMA empty | Stream empty | Guest speed |
| --- | ---: | ---: | ---: | ---: |
| 2x existing | 1,794 | 6 | 4 | 99.988% |
| 2x retire after two low DMA observations | 745 | 2 | 5 | 100.026% |
| 2x four-interval timing guard | 1,804 | 3 | 7 | 99.929% |
| 1x existing | 1,788 | 6 | 6 | 100.027% |

Discarded both prototypes. The queue trigger sacrificed too many images,
and the timing trigger still had stream shortages. In the existing 2x run
the first stream shortage followed source 749, the first DMA shortage
followed 752 by 18,917 us and recording stopped at 753. The 1x run already
had a stream shortage after 747. Investigate the transition around 747
before changing recovery timing. A 4x launch selected standard rendering
and was stopped before restore, outside preview coverage.

For private preview diagnostics set `TSOB_MIXER_TRACE` to an absolute writable
CSV path for the game process only. Allow a normal exit to flush the trace.
Run `python scripts/check_preview_pacing.py CASE 350 1500 --mixer` with
`mixer.csv` in CASE. A correction on either queue fails this check. The trace
holds 65,536 observations. Keep traces private.

Hidden Windows Vulkan 2x elevator runs on the 165 Hz primary matched guest
ticks and 3,496 input polls across originals 350 through 1500. The reverse
buffer comparison measured the following queue corrections.

| Buffer | Guest speed | DMA empty / over limit | Stream empty / over limit |
| --- | --- | --- | --- |
| 120 ms | 99.967% | 2 / 2 | 1 / 1 |
| 80 ms | 99.988% | 6 / 5 | 4 / 3 |

Both sizes ran short in both test orders. Across eight accepted audio
windows in the reverse comparison, offsets ranged from -9.008 to +40.806 ms.
Keep the 80 ms default. More buffering still leaves corrections and may
increase latency.

For preview versus originals, check submission gaps alongside audio offsets.
At original 440 a -226.012 ms offset coincided with a 268.854 ms control
gap and a 48.585 ms preview gap. Reversing order gave -2.643 ms there.
Loopback had faults at the capture boundaries and no 100 ms silence during
playback. Packet delivery alone cannot establish mixer continuity or
dialogue sync. Visible VRR pacing remains unverified.

## Mixed cutscene timing

In four silent hidden Windows 2× Vulkan restores, all 217 recorded fence waits per run between originals 1125 and 1235 occurred inside framebuffer readbacks to guest RAM. The pinned renderer already submits after a copy when enough draws have accumulated. An additional submission immediately after queuing a deferred display copy increased measured fence time from 3.84 to 4.06 ms per original and from 3.45 to 3.88 ms in reverse order. Keep the original submission path and all guest writes.

The earlier cutscene checks reset on each switch between one, two and three video fields. The new check compares eight consecutive recorded intervals against their actual guest ticks. It requires at least three two-field intervals and six intervals more than 2 ms late. The signed total must exceed the 40 ms reserve after removing the largest delay. Faster intervals count toward recovery. This only pauses supplemental recording. Existing recovery checks still apply.

In two additional pairs, peak delay is the maximum increase in host time over guest time from original 1125 through 1235. Extra images count scheduled supplemental submissions before 1235. Both workers were ready before each save restore.

| Run order | Peak delay | Longest source interval | Extra images | Speed at 350–1500 |
| --- | ---: | ---: | ---: | ---: |
| Mixed check | 64.0 ms | 61.1 ms | 145 | 99.964% |
| Control | 69.2 ms | 56.0 ms | 166 | 99.955% |
| Control | 80.7 ms | 58.0 ms | 86 | 99.941% |
| Mixed check | 75.2 ms | 56.8 ms | 104 | 99.951% |

The mixed check fired at 1224 in the first trial. Delay then fell from 64.0 to 9.0 ms by 1233. The second trial used the ordinary speed hold at 1194. The lower peak in that pair cannot be credited to the new check. All four runs matched the reference guest ticks and 3,496 polls at 350–1500 with no interpreter fallback. This does not validate audio or visible frame pacing. Peak delay still exceeded the presentation reserve in every run.

## Elevator timing

The private producer can now suspend optional cutscene recording sooner after a three-field interval gives way to single fields. During the first 6–11 intervals, at least three quarters must be late, the accumulated deficit must exceed the 40 ms reserve and guest speed must remain below 85% after dropping the worst interval. The usual sliding check follows. A pause over 100 ms, a break in recording, a two-field interval or a new scene clears the early decision. The game clock and recovery policy are unchanged.

Two silent hidden Windows 2× Vulkan pairs used the 165 Hz primary. Both replay workers signaled readiness before the Disc 1 elevator restore. All four started capture at original 280 and matched the reference guest ticks and 3,496 input polls over originals 350–1500 with zero interpreter fallback. The early decision retired capture at 753 in both trials, six originals sooner. Peak delay is the largest increase in host time over guest time from original 747 through 781. Extra images count scheduled supplemental submissions over 747–849.

| Run order | Speed at 747–759 | Peak delay | Extra images | Speed at 350–1500 |
| --- | ---: | ---: | ---: | ---: |
| Early | 85.02% | 49.72 ms | 82 | 99.849% |
| Control | 74.09% | 76.55 ms | 107 | 99.889% |
| Control | 69.58% | 92.70 ms | 66 | 99.924% |
| Early | 87.22% | 48.92 ms | 101 | 99.801% |

The benefit was local. Measured from 350, peak delay later in the scene reached 105.2 and 127.6 ms with the early decision versus 86.4 and 95.4 ms in controls. One trial retired capture again at 1049, 1153 and 1210. The other continued recording. Investigate mixed guest intervals at 1125–1235 before release. These runs do not validate visible pacing or audio.

## Vulkan waits

For private producer diagnostics, set TSOB_PRODUCER_SPANS to a private CSV path in the producer environment. Correlate monotonic microseconds with the source clock. The recorder retains intervals of at least 100 µs. Check count against capacity before drawing conclusions. The vk-submit-wait interval covers waiting for submission of the requested command buffer. The vk-fence-wait interval covers vkWaitForFences. The enclosing vk-counter-wait interval identifies requests for completion of a specific counter and includes cleanup. Do not add nested intervals.

On the 165 Hz primary, silent Disc 1 elevator restores at 2× Vulkan slowed to 74.7% hidden and 74.3% foreground over originals 747–759. A separate 1× run reached 70.6%. During the eleven intervals from 748 to 759, a private full trace measured 8.84 ms hidden and 9.44 ms foreground inside fence waits per original. Submission waits averaged about 0.07 ms. The visible run used 2560×1440 fixed refresh. All 80 driver samples reported the window visible and foreground with VRR unavailable. GPU clocks sampled during that section were 570 MHz graphics and 810 MHz memory. Lower clocks coincided with the slowdown, but this experiment cannot establish causation. The same section with a four-millisecond minimum replay packet age measured 10.03 ms of fence waits per original. Keep the normal replay start.

Two later restores under CPU load produced no supplemental images. Both the earlier and instrumented producer also showed late starts with detailed tracing, at originals 844 and 1092. After waiting for both workers before restoring, recording began 30 originals into the cutscene. The instrumented run recorded 3,965 spans within the 32,768 limit. At the equivalent of 748–759, recorded fence waits averaged 7.15 ms inside 7.17 ms of counter waits per original. Guest ticks and 3,496 poll rows matched after aligning the restore. Exclude the delayed starts from paired performance results.

## Display confirmation

Rebuild both private workers. With TSOB_QA_IDENTICAL_REPLAY_PACKETS, subtract start_us from aligned_us to measure display-copy confirmation and dispatch_us from finish_us for replay including any plan wait. TSOB_CONTINUOUS_TRACE logs the latter wait separately. These diagnostics add work and stay off in ordinary play.

In the silent hidden 2× Vulkan elevator trace, worker one took a median 21.63 ms per packet for originals 750–758, including 16.59 ms in alignment. Worker two took 21.83 ms with 16.34 ms waiting for the next plan. These waits overlap source production. Charging the full interval to command decoding or texture work would overstate that cost.

At the later buffer exchange near 1026, one confirmation took 30.338 ms because a retry could start a full 16 ms poll within a 24 ms window. Each wait now uses the smaller of 16 ms and the time remaining rounded up to milliseconds. The worker still requires both buffer addresses to alternate. The longest measured confirmation in the repeat took 24.572 ms. OS scheduling and rounding can exceed the requested timeout. Within each launch both workers matched packet lengths and digests for all 1,284 and 1,187 packets respectively. The repeats retired capture at different points. This comparison does not establish image equivalence or an overall speedup.

With tracing off, originals 350–1600 matched the previous worker’s guest ticks and all 3,696 input polls with zero interpreter fallback. Game speed averaged 99.964%, but the 12 intervals ending at original 759 reached only 77.2% and the speed guard retired capture there. The median confirmation delay at 750–758 was already below the retry limit before the change. Continue investigating source-side pressure there separately.

## Four vertex records

A private prototype for four vertices with six adjacent 16-bit indices after a four-byte prefix reduced four complete 16-byte records with the existing SSE2 scan. It discarded the two prefix lanes before storing the six bounds. The guard-page test checks aligned and unaligned inputs, every position of a single active vertex, all skips, bias boundaries and untouched output beyond lane six.

The callback profiler disables immediate vertex comparisons and direct transform capture. Its first elevator window reported 8,049,036 vertex-memory callbacks. A private instrumented build retaining both paths counted 328,764 callbacks over 243 recorded frames in the same 250-original window. The former count overstates ordinary fallback traffic. With both paths enabled, the four-vertex layout accounted for 5,068 of 14,512 sampled groups across two windows.

An isolated Windows fixture replayed six batches of 2,048 sampled layouts with synthetic vertex bytes. Each timed pass repeated the batch 50 times. After two warmups per batch, 60 paired measurements alternated the old and new scan first. Checksums matched. Median CPU thread cycles per group including the checksum fell from 31.28 to 29.22, a 6.5% median paired reduction. This measures only the scan. A separate live 2× Vulkan elevator run completed 18,152 sampled scalar checks across 4,647,033 merged groups without a mismatch.

Two pairs of hidden, silent 2× Vulkan elevator runs reversed the build order. All four selected the 2560×1440 primary at 165 Hz. Original frames 350–1600 matched guest ticks and 3,696 input polls with zero interpreter fallbacks. The control reached 99.962% and 99.864% game speed with maximum source gaps of 53.60 and 63.01 ms. The candidate reached 99.891% and 99.965% with gaps of 57.80 and 58.84 ms. Both controls retired capture once under speed pressure. Candidate runs retired twice and three times. The sample is too small to attribute those interruptions to the scan. Retain the guard-page coverage and defer the optimization. These runs cannot establish visible refresh pacing.

The transition switches from a three-field interval to single fields at original 748. Over originals 730–759, host time exceeded guest time by 63.2–79.6 ms in those four runs. With the candidate and capture disabled from original 603, the excess was 8.5 ms. With one midpoint worker it was 29.9 ms, with later capture stops at 1178 and 1226. A separate two-worker experiment reduced the earlier pose at 749–758. Excess was still 59.7 ms and capture stopped at 759. The worker can omit the image while still processing state for subsequent draws. Keep the existing cutscene transform safeguards. All three diagnostics matched the same guest ticks and 3,696 polls with zero fallback. Profile command replay and texture work separately before changing the scheduler.

## Held cutscene transforms

Rebuild the private replay worker. A skipped output can still affect future cutscene pictures. Keep joint calculations active for cutscenes, incomplete room IDs, pressure, repeats, late intervals and non-budget holds. Only the first worker may omit those calculations on an ordinary excluded gameplay slot. The presentation schedule and original game clock are unchanged.

The diagnostic replay fed both workers the same elevator packets with the transform fraction fixed at one half. The workers retained their own slot exclusions and overlay handling. The private build hashed every offered pose and kept recording through cutscene pressure. Each run used a single stream starting at original 281. Guest ticks and 3,696 input polls matched over originals 350–1599.

Compare each worker to the same worker with all joint solves enabled, since the two workers can apply different fades. With unrestricted suppression, the first worker differed on 704 of 925 comparable images, starting at 466 immediately after a repeated original. The second differed on zero of 1,220. With the restriction, all 871 first-worker and 1,218 second-worker images matched the control. Comparing workers within the revised run, all 150 common samples following a first-worker budget skip matched. Five cross-worker differences remained at originals 601–605, inside the 601–606 difference range also present in the control.

Normal 165 Hz scheduling with the revised worker matched all 3,696 polls and original timestamps at each scale. All comparable original crops matched the prior builds (1,177 at 1× and 1,213 at 2×). In the 1× elevator phase Windows reported active VRR on all 61 surface probes. The 2× run lost foreground and all 61 phase probes were inactive. Their longest capture gaps were 73.73 and 78.79 ms respectively. At 2×, restart 1189 had no worker readbacks and a 54.54 ms capture gap. The longest gap instead ended at 1205, where 50.05 ms of guest time took 72.40 ms at the source. This change addresses visual consistency. Sustained transition pacing remains open.

Foreground 2× Hind with the rebuilt worker reported active variable refresh on all 43 probes over originals 350–1649. The game matched 2,600 polls and guest timestamps, and all 2,616 comparable image samples matched the fixed-refresh control. Submissions reached 164.95/s with zero busy responses. Windows Graphics Capture identified 3,575 of 3,577 markers and 123.35 changes/s at independent timestamps. Of 899 timestamp ties, DXGI counters distinguished 852 changes across different refreshes, two shared one refresh and 45 were unresolved. All 851 comparable extra crops differed from both neighboring originals. Some DXGI sync timestamps preceded submission, so do not infer per-frame latency or a precise visible rate from these counters. Active VRR is verified on this configuration, with further pacing checks needed.

## First replay output

During the 78.78 ms elevator gap at original 1189, the recorder reported 0.52 ms for shadow and tracking setup and 0.74 ms for staging, writer creation and enqueue. The producer delivered originals 53.82 ms apart for 33.37 ms of guest time. Submission starts were 54.55 ms apart and DXGI reported a 13-refresh gap. Both workers failed to queue the first shared texture and read it back to the CPU. Neither first copy was submitted. The timing does not establish readback as the sole cause.

Rebuild the private Direct3D worker. Its direct bootstrap now uses the existing geometry check when held-image suppression and the motion requirement are both enabled. It still replays packet zero, retires the command slot and checks completion. The worker can omit a copy without shifted geometry and skips publishing the omitted image.

In two elevator runs at 1× and 2× and one Hind run at 2× on the 165 Hz primary, both workers replayed all six starts. None of the twelve first outputs were published and neither worker logged a CPU readback. The game shut down with zero interpreter fallback in all three runs. Hind matched 2,600 input polls and 2,590 comparable image samples. The two elevator comparisons each matched 3,696 polls and all original samples. The 1× and 2× maximum capture gaps were 60.62 and 66.67 ms respectively. Different retirement points and variable extra images through the cutscene prevent attributing a timing improvement to this change.

At a diagnostic 120 Hz schedule on the same 165 Hz monitor, the old and new 1× workers matched all 1,299 comparable originals and 1,137 of 1,140 extra images over originals 281–1599. The old worker restarted at 1257 and differed at 1265–1267. A second old-worker control kept cutscene recording active during pressure. It reproduced the same three differences against the restarted run and matched the new worker at those indices. Against the new worker its 16 mismatches out of 1,057 comparable extra images clustered at 1246–1256 and 1566–1573, immediately after its speed holds cleared. All 1,304 comparable original images matched. The control override was diagnostic only. Investigate pose history on recovery separately. These comparisons identify sampled regions, not whole-frame equality.

## Visible picture changes

At 2560 × 1440 and 165.003 Hz, Windows Graphics Capture sampled a centered 224 × 128 region of the borderless game window. The private sampler excluded the 16 × 8 marker and hashed sampled RGB pixels. Each marker identified a submission. The monitor ran at fixed refresh. The benchmark used scripted input and silent audio. Rates count changes between independently timed captures, including gaps. The adjacent column counts changed / repeated samples only when both DXGI records directly identify consecutive refreshes with increasing sync timestamps. The last column counts remaining pairs, including legitimate multi-refresh holds. These counts exclude comparisons across phase boundaries.

| Scene and originals | Scale | Changes/s | Different from both originals / compared | Adjacent changed / repeated | Other pairs |
| --- | --- | ---: | ---: | ---: | ---: |
| Hind 350–1649 | 2× | 164.36 | 2247 / 2247 | 3548 / 0 | 16 |
| Mantis 350–1009 | 2× | 162.28 | 1117 / 1119 | 1759 / 2 | 27 |
| Mantis wider sample | 2× | 164.46 | 1141 / 1142 | 1801 / 1 | 7 |
| Elevator 350–1599 | 2× | 93.12 | 1613 / 1619 | 1432 / 1 | 1463 |
| Elevator 350–1599 | 1× | 97.92 | 1750 / 1752 | 1731 / 1 | 1293 |

Hind matched all 2,600 controller polls and guest ticks from the unmarked run. Capture identified 3,565 of 3,578 markers with at least 162 changes in each measured second. The Mantis runs matched 1,320 polls and guest ticks. Both repeats in the first run occurred at original 770, whose sampled pixels hashed to the all-white reference. At the same sequence the 1536 × 960 sample repeated once with a single extra pose. Retain those repeats in the results. The tests cannot prove full-frame equivalence or animation accuracy.

The elevator runs matched 3,696 polls and all guest timestamps. Both retired optional capture twice under speed pressure. At 2× the longest capture gap of 60.61 ms included a 50.05 ms source interval. At 1× the 78.78 ms gap coincided with restarting capture on original 1189 during a 33.37 ms source interval. That stream drained after only 12 frames. Keep these results separate from sustained gameplay.

A private retry experiment delayed the replacement snapshot after a three-field interval followed by a one-field catch-up. Both trials matched all 3,696 polls and guest timestamps, and their longest observed gaps were 54.55 ms. The 1× run first retired at 1211 instead of 1161, so it never encountered the same restart decision. The 2× run retired at 779 and 1194, resuming after the latter at 1232. Applying the trial rule to the earlier 1× source cadence would delay the first eligible poll from 1188 to 1232, costing 1.45 seconds of optional rendering. Retain the existing rule. Measure snapshot startup cost separately from variation in the onset of pressure before revisiting this delay.

## Visible Hind pacing

The private fullscreen preview now requests three swap-chain buffers when using both pose workers. If allocation fails or DXGI rejects that configuration, retry with two buffers before falling back from tearing support. Keep nonblocking pose submission, blocking originals, single-worker and windowed defaults unchanged. A third RGBA8 buffer at 2560 × 1440 adds about 14 MiB before driver overhead.

Disc 2 Hind, Vulkan producer at 2×, Direct3D compositor at 2560 × 1440 on the 165.003 Hz primary. The scripted test raised only its own borderless window above other windows without taking keyboard focus. All 67 center-point samples per run hit the game. Earlier occluded runs had sparse DXGI feedback despite nearly full submission throughput and are excluded. The driver reported a fixed presentation path and no active VRR surface.

The following runs used the same executable with buffer counts selected in reverse order for the second pair. Originals 350–1649 spanned 21.69 seconds per run. All four matched guest timestamps and 2,600 input polls. Count only queued presentation IDs with directly sampled DXGI media statistics where the present and sync refresh counters agree. Each observed ID had a separate refresh counter. Timing below measures submission start to reported sync, excluding earlier input and rendering work.

| Buffers | Game speed | Submitted | Busy poses | Observed IDs | Median / P95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 99.993% | 3,518 | 58 | 3,517 | 16.94 / 22.89 |
| 3 | 99.994% | 3,578 | 0 | 3,577 | 13.58 / 13.75 |
| 3 | 99.995% | 3,578 | 0 | 3,577 | 14.94 / 15.13 |
| 2 | 99.997% | 3,532 | 46 | 3,532 | 16.29 / 16.47 |

The rebuilt default selected three buffers without an override. Originals 350–2949 took 43.377 seconds at 99.999% speed. DXGI reported 7,154 distinct refreshes for 7,156 submissions (164.93 observed IDs/s), zero busy poses and 13.93 / 14.21 ms median / P95 submission-to-sync time. All 93 window samples hit the game. Guest timestamps and 5,200 controller polls matched the longer 2× occluded control. All five visible game runs shut down with zero interpreter fallback.

DXGI feedback does not establish unique picture content. The benchmark used silent scripted gameplay. Audio sync, active VRR, transitions and sustained delivery in other scenes require separate evidence.

## Held midpoints

The first private preview worker now skips the extra joint solve for a withheld pose in both scheduling modes. The worker still replays the commands and records ordinary joint history. This leaves the game process, audio clock and normal renderer alone.

At 74.889 Hz, two Mantis runs at 2× each had 502 held samples over originals 321–989. Median worker thread cycles for those samples fell from 11.53 to 11.08 million, mean from 11.98 to 11.50 million. Treat the roughly 4% difference as indicative only. Input and guest ticks matched but packet digests differed between processes. This measures held work only.

For correctness, a private diagnostic build hashed every submitted pose at a 90 Hz scheduling target on the 165 Hz primary. Compared the same sequence in both runs, excluding images missing on either side. Each pair matched guest ticks at originals 310–1010 and all 1,400 controller polls in that interval. All six game processes shut down with zero interpreter fallback.

| Checkpoint | Matching / comparable poses | Immediately after a shared skip |
| --- | ---: | ---: |
| Disc 1 Mantis 1× | 287 / 287 | 284 |
| Disc 2 Hind 1× | 383 / 383 | 380 |
| Disc 1 Mantis 2× | 166 / 166 | 163 |

At the native 165.003 Hz target, the first worker skips when only a midpoint fits. The second then changes from two-thirds to a midpoint. Compare worker 2 only where the worker 1 budget decision matched. All raw worker 2 mismatches fell on differing decisions. Each pair again matched guest ticks and 1,400 polls over the same interval with zero interpreter fallback in the game.

| Checkpoint | Worker 1 matches / compared | Worker 2 matches / same budget | Worker 2 differences / excluded |
| --- | ---: | ---: | ---: |
| Mantis 1× | 485 / 485 | 621 / 621 | 76 / 76 |
| Hind 1× | 594 / 594 | 620 / 620 | 508 / 508 |
| Mantis 2× | 428 / 428 | 538 / 538 | 155 / 155 |

The first pair tried suppression on both workers. Only the first had refresh budget skips, so the next two pairs restricted suppression to that worker. The second stays on the full path. Dense readbacks affect timing and cannot establish visible throughput. The shipped game mode remains unchanged.

## Primary display retest

The desktop briefly exposed only the 1600 × 900 secondary at 74.889 Hz while Windows still detected both monitors. Both private Mantis retests then logged a 2560 × 1440 primary, client and swap target at the origin with a 165 Hz mode. The compositor queried 165.003 Hz. Check the session display list and the actual swap target before attributing a low refresh reading to the game.

The two workers received identical command packets on 671 and 582 matched frames in the respective runs. Only one worker skipped refresh slots in each run. Switching the experimental transform optimization between workers therefore gave no paired skipped frames. The second run also retired capture under game speed pressure at original 754. The subsequent image comparisons above address correctness separately. These measurements establish display selection only. Sustained frame delivery and variable refresh remain unverified.

## Two times internal resolution

The private preview now passes the 1× or 2× scale to the producer, compositor and disposable Direct3D worker profiles. At 2× the rebuilt worker defers multi-copy output until it can select the intended copy, as at 1×. Previously the first offer could consume the sequence before the chosen image arrived. In a preliminary run the older worker logged 38 unqueued copies followed by 38 readbacks. Rebuild the worker with the updated output patch.

Windows hidden Vulkan, one replay worker, 74.889 Hz, silent. Using the launcher's 1280x720 preset in the local Python app produced a 1280 × 1056 internal framebuffer and 1024 × 896 shared image extent. The skip, gameplay return and next scene passed stream checks with 2,770 matched original intervals and 7,170 directly matched poll rows versus the originals-only control. The producer reported native execution and zero ordinary fallback. Mean guest speed was 98.743%, with a 71.61% half-second low. Two originals used CPU upload at restore. The worker selected copy one of two at 749.

An uninterrupted run using explicit 1280x1056 matched all 1,350 original intervals and 4,094 polls against originals-only playback. Mean guest speed was 100.132%, with an 87.967% half-second low and 58.798 submissions/s. The worker reported 54 multi-copy packets, four confirmed first-copy selections and one readback. No extra was submitted for four mismatched three-copy packets or for the unqueued copy at 1,189. Two pressure interruptions recovered. This validates the tested paths only. Visible 2× quality, other scenes and higher refresh displays remain unverified.

## Heliport cutscene audio

Two Windows 1× preview and originals-only pairs used game-process loopback levels at 1% game volume. Each pair matched all 1,650 original intervals and 4,948 polls over originals 250–1,900. The first recordings ended before shutdown. Longer recordings in the second pair had zero packet faults during active playback and continuous coverage from the selected start through the last signal. The strict check still failed. Each had a fault before start and one at stop with uncovered tails of 3.922 ms preview and 5.813 ms control. Twelve of thirteen three-second windows in each pair met the correlation requirements. Matched offsets ranged from −1.821 to +24.850 ms in the first pair and −29.703 to +3.843 ms in the repeat. Neither measurement isolates speech or establishes lip sync.

## Original frame submission

The preview compositor now lets Present submit the original draw before returning the shared texture. It retains the explicit D3D11 flush for optional shared images and offscreen validation, and flushes a shared original on an unsuccessful or occluded Present. Keyed mutex acquisition and release are unchanged.

The pacing checker now joins compositor stalls to the largest source interval by host timestamp. In the earlier one-worker trace, the 182.77 ms source gap at 406 overlapped 170.21 ms of a send at 403 whose explicit flush took 193.86 ms. The earlier 226.97 ms gap at 4,814 overlapped a 97.75 ms flush at 4,812. Neither overlap establishes the cause of the stall.

Hidden Windows Vulkan 1× Heliport, silent, 74.889 Hz fixed output, one worker. The first pair measured 194 versus 87 µs median through the send call, excluding retirement. A repeat in reverse order included the time to retire the original and reclaim shared textures. The initial reverse control lacked retirement timestamps and was repeated with instrumentation. Over (250, 1500] the instrumented runs matched all original ticks and all 3,894 recorded poll rows. All 2,231 control and 2,248 revised draws across the full traces had matching texture retirements.

| Compositor | Median through retirement | p99 | Maximum | Guest speed | Extra submissions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier | 355 µs | 553 µs | 702 µs | 100.280% | 630 |
| Revised | 311 µs | 445 µs | 552 µs | 100.104% | 652 |

This measures host work. It does not measure GPU completion, verify scanout or establish that the rare stalls are fixed.

The two-worker diagnostic used a 165.003 Hz schedule on the fixed 74.889 Hz display and matched 2,770 original intervals and 7,170 recorded rows against the originals-only skip route. Game speed averaged 100.037% with a 72.511% half-second low. All 3,987 draws retired, including two busy optional presents. The strict worker-resumption test failed. Both workers consumed the last 157 packets, but lane one had 155 fixed-budget exclusions, one state hold and one camera cut. Only lane two submitted extra images in that stream. This is not a two-worker recovery pass.

The normal 74.889 Hz single-worker route passed the strict stream and cadence checks. It matched all 2,770 original intervals and 7,170 recorded rows directly. All 3,730 draws retired and all five recordings drained with zero ordinary fallback. Game speed averaged 100.109% with an 82.002% half-second low. The mixed route does not verify full input polling coverage, audio or visible delivery.

## Two-field Heliport entry

The direct demo02a player preview formerly waited for single-field images even during sustained 30 Hz output. The new path recognizes three consecutive two-field intervals with a repeated scan exactly halfway through each, known camera history, no cut and no active pressure. Consecutive indexed geometry, a ready worker, startup speed and replacement backoff remain required. A trial that rejected all repeated scans still started at original 796. The midpoint check moved that to 280.

Windows private producer with packaged launcher, hidden silent 1× Vulkan, 74.889 Hz desktop. Both one-worker runs matched all 1,500 original intervals and 4,514 polls against the originals-only control over originals 250–1,750. The first extra moved from original 804 to 287 (17.53 to 1.22 guest seconds after original 250). The revised run added 422 extras through original 795. All 1,722 packets drained.

| One worker | Mean game speed | Slowest half second | Submissions/s | p99 spacing |
| --- | ---: | ---: | ---: | ---: |
| Earlier | 100.181% | 87.891% | 48.676 | 53.22 ms |
| Revised | 99.670% | 57.432% | 59.614 | 40.36 ms |

The revised run had a 182.77 ms source interval at 406. A diagnostic with two workers and a 165.003 Hz schedule on the same slower desktop took 33.34 ms there. It matched the same 1,500 intervals and 4,514 polls at 100.221% mean speed, with an 84.328% half-second low. It armed again at 1,213 after pressure at 1,178. This diagnostic does not verify physical 165 Hz output.

The one-worker skip, gameplay return and next scene matched 2,770 original intervals and all 7,170 recorded poll rows directly against the originals-only route. This mixed route does not certify two polls per field. Source interval 406 was 33.69 ms. All five recordings drained with zero ordinary fallback. Mean game speed was 100.111% with 660 extras and an 82.215% half-second low. The isolated 183 ms stall remains unexplained. Visible image quality and audio were not assessed.

## Slower fixed displays

The compositor now shares the current synchronized output rate with the private preview producer. On a slower display the producer flags extra images that cannot fit before the next original. Workers can skip publishing those images while still replaying commands. The compositor checks the current budget again at presentation. A zero rate, including variable presentation, leaves the schedule alone. The hint never changes original deadlines or the guest clock.

Hidden Windows Vulkan 1×, silent elevator checkpoint, both workers traced. A diagnostic 165.003 Hz schedule on a fixed 74.889 Hz desktop reproduces the rate mismatch without moving a window. All four runs used the same output. Counts cover originals (796, 1940]. Discarded counts are worker publications that matched a compositor display-budget rejection by lane and original sequence. They exclude late and otherwise unusable images.

| Producer in run order | Published | Discarded for budget | Extra submissions | Guest speed |
| --- | ---: | ---: | ---: | ---: |
| Earlier | 1,719 | 1,162 | 533 | 99.921% |
| Revised | 471 | 0 | 455 | 99.961% |
| Revised | 481 | 0 | 465 | 99.903% |
| Earlier | 1,591 | 1,131 | 445 | 99.803% |

Across originals 250–1,940 all four runs matched original ticks and 5,202 recorded input and state samples. The first control ran uninterrupted. The revised runs paused recording at 1,161 and 1,178, and the final control paused at 1,153. All three rearmed at 1,232. In (1232, 1940] the earlier builds submitted 346 and 343 extras versus 344 and 345 revised. The reduction in wasted publications is reproducible. Total submissions still vary with pressure. These results do not measure overall CPU savings, panel delivery or live monitor switching. The 227 ms hitch below remains unexplained.

## Idle Heliport replay

In the private player preview, a direct demo02a recording now stops after 60 consecutive originals without indexed pose data. A new indexed copy cancels the count. The scene stays eligible for a replacement stream with the usual fresh geometry, camera, speed and worker checks. Other entries and the stable runtime are unchanged.

Windows packaged launcher with private producers before and after this change, silent hidden Vulkan 1× with a 165.003 Hz target, same elevator checkpoint. The control moved to a 74.889 Hz output near original 64. In the modified run the driver stopped reporting VRR capability near original 4,817, just after the hitch. Neither log establishes its cause. The previous producer continued recording through original 6,354 despite both workers last publishing at 3,617. The new one retired at 3,677, with its last packet at 3,676. That avoided 2,644 packet recordings through the common endpoint 6,320. Both runs submitted all 2,702 originals and zero extras over (3618, 6320]. All 16,445 recorded input and state rows and original ticks matched from 250 to 6,320. Both reported native dispatch and zero ordinary fallback.

Combined Windows process CPU time for the two replay workers fell from 3.078 s over present counts 3,730–6,111 to 1.734 s over 3,726–6,106, about 44% less in this section. The differing display conditions confound this worker CPU comparison. It excludes the producer and compositor and does not establish a causal reduction or an overall FPS gain. Earlier active rendering varied between runs. Mean guest speed over (3618, 6320] was 100.002% before and 99.566% after. A 227 ms source interval at 4,814 in the modified run took 17 ms in the control.

A separate hidden 1600 × 900 primary display run at 75 Hz with one worker also retired at 3,677. Original ticks and 13,965 recorded rows matched the first pass of the control through 5,080. The gap at 4,814 was 16.63 ms. This does not rule out a 165 Hz regression. Reloading at 5,104 yielded 207 extras over the next 1,300 intervals despite two pressure interruptions. All 3,994 input and state samples and original ticks matched the first load. The first two poll timestamps differed by 217 and 104 guest ticks, respectively. Subsequent timestamps matched. This checks recovery on restore. Same-scene recovery after geometry returns has a native regression test but has not been observed in live play.

## Direct Heliport entry

The private full-scene player preview can now start from demo02a without prior gameplay or a diagnostic override. It still waits for a stable camera, consecutive indexed poses, startup timing and a ready worker. Other direct entries retain their previous rules.

Windows packaged launcher with a replacement private producer, hidden Vulkan 1× at 165.003 Hz, silent. From the elevator checkpoint the earlier build submitted no extras in 1,793 originals. The new build submitted 4,411 in 4,793 originals. Over originals 250–1,750 the two matched 4,514 polls and original timing, with 100.152% mean guest speed on the new build. The slowest half second reached only 74.621%. A late 1.63 s gap preceded an originals-only tail.

With a scripted skip, gameplay return and next scene, both builds matched the originals-only control over 2,770 intervals from original 250 to 3,020. All 7,170 recorded input and state rows matched directly. The strict two-polls-per-field gameplay check rejects this mixed route, so this comparison does not certify complete poll coverage. Counting both extra submission types over (250, 3020], extras increased from 368 to 1,017. The first gameplay extra moved from 2,303 to 2,257. Mean guest speed was 100.113% versus 100.090% previously, with 42.34 ms p99 submission spacing and an 81.879% half-second low. All four recordings drained. This verifies transition recovery, not sustained display cadence or visible quality.

## Repeated Heliport restore

Loading the elevator checkpoint again during active recording previously retired the recorder permanently for that scene. The restored scene can now request a replacement stream while retaining the existing worker lifetime and camera, pose and pressure guards.

Two silent Windows runs under the same private launch conditions above each loaded the save twice. In the first 1,300 intervals after the second load the old build submitted only originals. The fix submitted all originals plus 1,152 extras at 99.949% mean guest speed versus 99.945% before. All 3,994 recorded poll rows and the original tick sequence matched the first load and the prior build. Pressure retired the first replacement after eight packets. The next recovered, and all three recordings drained without errors. Cold pacing still needs work. No visible or audio assessment in this run.

## Combat and transition audio

The dev.846 stage ran with its freshly prepared USA rev 0 pair, 1× Vulkan and a hidden 165.003 Hz schedule. A private Python wrapper invoked the staged app, enabled the preview's Windows audio path at 1% game volume and recorded only the producer's process loopback. Each originals-only control used the same producer with capture suppressed. This checks audio timing independently of the graphical launcher and physical speaker output. The first control wrapper timed out waiting for its recorder after the producer drained. The recorder finished separately and the completed log passed the same packet checks as the other sessions.

The pacing checker's `--audio-offsets` report now includes `quiet_intervals` for both recordings. It locates continuous runs of silent packets or peaks no higher than 1 lasting at least 100 ms. Durations are clipped to the selected submission interval. Each start is relative to the previous or coincident original submission and its guest tick. This preserves long gaps between pictures without assuming the display kept updating. The report does not classify quiet content as an audio failure.

| Route and originals | Matched intervals | Speed | Continuous selected packets per run | Matched RMS windows | Preview delay |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mantis 310–1500 | 1,190 | 100.009% | 2,040 | 6/6 | 10.79–16.87 ms |
| Escape 310–2300 | 1,990 | 100.001% | 4,082 | 4/12 | 9.46–21.83 ms |

Mantis matched 1,584 control polls including seven health changes through original 1040. Both runs had 230 and 310 ms quiet intervals, starting one NTSC field later in the preview. In the escape, the game entered demo27b at 463 and returned at 1480. Both recordings had one 3,290 ms quiet interval after tick 148366971324, starting 305.87 ms after that submission in the preview and 296.23 ms in the control. All three preview streams drained. Originals 1570–2290 matched 1,440 polls including two health changes at 99.997% speed, 164.669 submissions/s and 6.428 ms p99 submission gap.

The strict audio check returned failure for both pairs. Each recording had one timing fault before the final stream started and one overlapping stop. None was wholly inside playback. Uncovered shutdown tails were 8.235 and 5.610 ms for Mantis preview and control, and 9.792 and 4.463 ms for the escape. Packet timestamps remained continuous from the selected start through the last detected signal in each recording. Weak or ambiguous windows remain unscored. These measurements do not establish lip sync or audible quality.

## Packaged preview on both discs

Private Windows stage dev.846 used the v0.1.3 runtime and launcher, the preview producer with measured cutscene recovery, the existing D3D workers and compositor, and the local shader reuse helpers from f5ee1b1. The packaged entry points passed their launch checks. The manifest's prepare command ran with a fresh non-ASCII data path, isolated profile folders, desktop launcher environment and only Windows directories on PATH. Both USA rev 0 discs extracted in the same setup. After 46.86 s the two entries referenced one native module built with the packaged compiler. Its hash matched the link receipt. Repeating setup after both encounters took 2.77 s and preserved the module and both local shader files. This was a staged folder with launcher environment variables. A public archive and a live RecompLauncher install remain untested for this preview.

The packaged executable ran with the private preview switch, 1× Vulkan, silent hidden output and two workers at 165.003 Hz. Each row measures only the indicated gameplay interval. Restore time uses the separate 249–250 source interval.

| Encounter and originals | Restore | Game speed | Lowest half-second | Submissions/s | p99 gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Disc 2 Hind D 310–1440 | 1859.11 ms | 100.150% | 98.184% | 162.188 | 12.040 ms |
| Hind D repeat | 128.21 ms | 100.007% | 98.022% | 165.003 | 6.387 ms |
| Disc 1 Mantis 410–990 | 561.02 ms | 99.490% | 72.333% | 162.020 | 6.416 ms |
| Mantis repeat | 150.58 ms | 99.835% | 94.315% | 164.071 | 6.437 ms |

Both Hind D runs matched the prior originals-only control across 1,191 intervals and 2,382 polls including two health changes. Including restore, speed was 90.444% and 99.917%. Both Mantis runs matched a new originals-only control across 1,251 intervals through original 1500. Polls were checked separately through 1040 because gameplay polling ends before the original-only tail. Each matched 1,584 polls and seven health changes. A 153.81 ms gap at 531 took 17.41 ms on repeat. All four runs reported native dispatch, zero ordinary fallback steps and some JIT routing. Neither test verifies fight completion, steering, audible sync or visible frame delivery.

Mantis retired recording under speed pressure at 317, rearmed at 382, and retired inactive gameplay at 1042 after health reached zero. The repeat recorded continuously until the same inactive frame. The inactive-drain check now accepts a matched gameplay retry and speed retirement as an alternative to a queue exit. Each replacement still needs exactly one reason, a complete drain, matching frame boundaries and both worker receipts. The original-only tail and health checks remain mandatory.

Separate fresh Heliport trials shared exact shader compilations between workers. Both still stopped after 12 packets at 809, even when the longer wait allowed 35 shader reuses after startup. The prototype was removed. The packaged runs used only the existing local on-disk cache.

## Local replay shader reuse

Each private Direct3D renderer previously started with generic shaders only. After all renderers exit successfully, the launcher now keeps the first worker's specialized pixel and vertex shaders in the player's local `user/Cache/PreviewShaders` folder. Each stage is limited to 16 MiB of payload plus a 32-byte checksum. The Heliport test wrote 157,712 bytes including both checksums. Each worker gets a separate disposable copy on its next launch. No specialized shaders are packaged.

Cache misses, incompatible worker revisions or key sizes, incomplete records, failed checksums and file access errors leave generic startup available. The checksum detects accidental damage. The launcher does not authenticate externally supplied shader bytecode. Replacing a file uses a temporary sibling, so a failed write does not destroy an existing cache.

In the silent hidden 165 Hz direct Heliport test, both workers originally took about 68 ms from graphics state initialization to their first display record. Earlier texture import, extra GPU waits and a 65 ms stagger still triggered cutscene pressure. A separate trial reusing only previously compiled specialized shaders avoided the opening interruption. The integrated launcher then ran three times with separate profiles, carrying forward only the two local cache files between runs.

| Profile | First worker / second worker (ms) | Max source gap 790–840 (ms) | Extra submissions (796, 857] | Slowest half-second | Mean speed | Submissions/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fresh | 68.54 / 67.57 | 59.79 | 7 | 75.60% | 100.122% | 73.79 |
| Reuse | 58.80 / 57.54 | 29.95 | 73 | 87.26% | 100.186% | 75.74 |
| Reuse again | 56.62 / 57.72 | 27.53 | 76 | 88.44% | 100.173% | 79.24 |

All three matched 1,500 original intervals and 4,514 input and state samples over 250–1750. The fresh run retired after 12 packets. Both repeats kept the opening recording. The first repeat paused later at 1161. The second drained 1,022 packets continuously. The aggregate covers mixed picture lengths. The initial cold run, later stalls, audible play and visible fullscreen timing still need work.

A separate silent comparison gave only the second worker specialized shaders. Both used a fixed midpoint with the normal lane scheduling and display copy alignment disabled. All 912 logged packet digests after bootstrap matched between workers. The five sampled GPU images submitted by both lanes had equal digests. This is a small visual sample. Different launches using the normal variable pose schedules did not consistently produce equal digests at the same original index.

## First cutscene retry

The first recording of a scene can compete with two replay workers loading the same graphics state. On a six-core i5-11400 the first pose took another 71 and 74 ms after each worker initialized. Both workers were within 10 ms of source publication by original 806, but the recorder had already fallen behind. At 120 Hz a single worker stayed active for 1,016 packets and matched all 4,514 polls. Its slowest half-second still ran at 88.51%. Changing worker count also changes cadence, so this does not isolate a single cause.

At 165 Hz the following separate trials still retired the opening recording. Disabling diagnostic image readback reached a half-second low of 81.37%, using only generic shaders 39.61% later in the scene, assigning one core per renderer 79.94%, and lowering GPU scheduling priority 72.62%. None of these overrides shipped. Host load varied between runs.

The private preview now considers an earlier retry only after the first recording segment stops under cutscene pressure. The original wait is 800 ms. An early retry requires at least 400 ms of guest time and 16 consecutive NTSC fields with wall time within 2 ms of the guest clock at every sample relative to one fixed anchor. A stale timestamp or broken field sequence disables early retry. Missing geometry, an unavailable replacement, slow guest speed and a repeated overload still block it. The next rapid failure waits 1.6 seconds. The gameplay check keeps its 1 ms tolerance.

The initial 1 ms cutscene trial waited the full 48 fields. The original traces show normal pairs such as 18.525 and 14.754 ms, close to two 16.683 ms fields in total. Allowing 2 ms accommodates that variation while bounding drift over 267 ms to less than 0.75%.

Two silent hidden Windows runs at 165 Hz on the direct Heliport checkpoint retired at original 805 and resumed at 845 instead of 853. Over originals (845, 870] the new runs submitted 24 and 27 extra images, compared with 14 and 13 in the two full-wait trials that retired at 805. Largest original gaps over those 25 intervals were 25.36 and 23.64 ms versus 22.43 and 22.44 ms. Speed across 845–875 was 99.39% and 97.38%, recovering to 99.95% and 99.97% over 845–905. Neither run triggered another cutscene pressure retirement. Both still hit the general speed guard later and resumed at 1232.

Each run matched 1,500 original intervals and 4,514 input and state samples against originals alone. Mean speed was 100.196% and 100.153% with 74.03 and 74.24 submissions/s across the mixed scene. The opening half-second lows of 81.32% and 77.61% preceded recovery. This improves local coverage after a stall. It does not fix the initial slowdown or establish visible or audible correctness.

## Heliport recorder startup

Starting directly in demo02a under the QA switch can qualify on camera and indexed geometry before a playable actor exists. Prepare the recorder's 32 MiB memory shadow in existing 1 MiB steps during the speed check. The same readiness condition now controls both warmup and speed qualification. No new scenes are enabled.

Silent hidden Windows runs with two workers and a 165 Hz schedule matched all 1,500 original intervals and 4,514 controller polls against originals alone over originals 250–1750. The polls covered 1,223 actor states and 1,609 camera states without steering.

| Run | Shadow setup (µs) | First interval (ms) | Mean speed | Lowest half-second | Submissions/s | p99 gap (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Before | 4,409 | 26.525 | 100.192% | 83.963% | 74.094 | 48.187 |
| Warm | 38 | 22.199 | 100.182% | 83.304% | 75.330 | 42.637 |
| Repeat | 48 | 24.349 | 100.177% | 82.387% | 76.568 | 42.595 |

All three started at 796, retired after 12 packets and resumed at 857. The warmed runs drained without packet failures. Both had their lowest speed around the first recording. An experimental earlier pressure check still retired at 809 and was removed. The setup savings are repeatable. Sustained recording cost, visible pacing and audio remain unresolved for this start.

## Disc 2 boss timing

The validation-only controller logger previously ignored ticks through 46 billion (94.65 seconds at 486 MHz). Both checkpoints start earlier. The producer now logs valid player polls whenever the existing QA checksum option is active. Ordinary play does not enable it.

Use the same originals-only directory for `--cadence-control` and `--poll-control` to compare mixed NTSC picture lengths. The checker first verifies all original timestamps in order and requires whole fields, then compares two polls per 8,108,100 ticks. The explicit `--original-step` check still rejects variable picture lengths. A missing poll inside a held picture fails validation.

Both pairs used silent, hidden Windows Vulkan 1× runs at 165.003 Hz with the same build in preview and original-only mode. Originals 249–1510 include the checkpoint load. Originals 310–1510 cover 1,200 intervals after the recorder started.

| Encounter | Matched polls including load | Mean speed including load | Speed after startup | Submissions/s after startup | p99 gap after startup |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raven | 2,530 | 99.487% | 100.122% | 162.111 | 6.635 ms |
| Hind D | 2,522 | 99.825% | 99.998% | 164.955 | 6.351 ms |

Raven used two scripted movement and firing sequences with 250 off-center polls. The same four pictures spanned two fields in each run. The Hind D checkpoint used neutral input and included two health changes. Both previews matched every original interval and every poll, including actor and camera checksums. The first original following the restored image took 230.914 ms versus 229.719 ms for Raven and 143.446 ms versus 145.835 ms for Hind D. Both producers drained all accepted packets without failure and logged native dispatch with zero ordinary fallback. Each used one recording, so these runs do not verify replacement streams, visible delivery, audio, or completion of either fight.

Across the earlier seven game-only audio recordings for Heliport and the Disc 2 escape, the last packet above the signal threshold ended 90.56–142.40 ms before the stop request. No signal above that threshold followed the shutdown discontinuity. This supports treating the loopback boundary as separate from sustained gameplay dropout. The strict recording errors remain reported.

## Disc 2 schedule comparison

The Windows escape replay used the same producer as the vertex page optimization, Vulkan 1× and a fresh originals-only control. The three hidden schedules used a 59.978 Hz desktop with the DXGI diagnostic. The separate silent foreground run used normal monitor selection and driver policy on the 2560×1440 165.003 Hz primary display. Each preview matched 1,950 original intervals across the transition (250–2200), drained the recordings and matched all 1,440 gameplay polls (1520–2240), including two health changes. These runs recorded native dispatch with zero ordinary fallback. This does not exclude JIT routing or validate the full game.

| Schedule | Gameplay submissions/s | Game speed | p99 gap | Whole route submissions/s |
| --- | ---: | ---: | ---: | ---: |
| 120 Hz, one worker | 119.747 | 99.994% | 8.763 ms | 91.518 |
| 144 Hz, two workers | 143.665 | 99.997% | 7.306 ms | 108.544 |
| 165.003 Hz, two workers | 164.670 | 99.992% | 6.429 ms | 123.127 |
| 165.003 Hz, foreground | 164.503 | 99.991% | 6.430 ms | 122.928 |

The gameplay windows had zero busy pose drops. In all three hidden tests the only original-only intervals ended at camera cuts 1603 and 2100. The foreground run reported 68 active G-SYNC surface samples in the route window, including 24/24 active during gameplay. One startup probe was inactive. Across gameplay submission IDs 3305–5280, DXGI media statistics sampled 1,947 of 1,976 IDs and 1,932 distinct refresh counts. Fifteen adjacent samples shared a refresh count. The other 29 IDs lack direct evidence. These statistics cannot establish distinct pictures for every submission. Original 1771 took 29.311 ms to arrive and spanned five scheduled slots.

The hidden runs used 1% Cubeb volume and game-only process loopback. The pacing checker now applies the same packet coverage checks to both recordings with `--audio-offsets` and reports both stream lifetimes with `--audio-shutdown`. A failure on either side makes the strict check fail. The selected windows through the final original were continuous, with 4,262, 4,252 and 4,253 packets respectively versus 4,260 in the control. Each had one fault before stream start, none during playback and one overlapping stop. The final gaps began 2.802, 3.267 and 0.560 ms before stop versus 6.614 ms in the control. Of 13 envelope comparisons per run, 12, 12 and 10 yielded offsets, ranging overall from −10.524 to +13.205 ms. These checks do not establish dialogue sync or certify shutdown.

## Repeated unprotected vertex pages

The recorder can visit the same writable page many times per frame. When a protection check fails, remember one page on the recording thread. If another vertex range overlaps it, bypass the tracking lock and use the ordinary live byte comparison. The hint cannot authorize reuse or skip that comparison. Recording startup and the next frame clear it before protection retries. The existing positive page checks still require their generation proofs.

The Windows 1× Vulkan replay used a private 165.003 Hz worker schedule, DXGI-only submission and no audio on a 59.978 Hz desktop. The table gives median per-frame timestamp-counter ticks with recorder profiling enabled. Each row matched memory-call count, requested bytes and changed bytes on every frame across the three runs. Command batching varied between runs, including the two baselines. The two baseline runs bracket the final build.

| Original frames | Measured operation | Before | Revised | Baseline repeat |
| --- | --- | ---: | ---: | ---: |
| 310–630 | Vertex page checks | 1,105,784 | 891,168 | 1,099,706 |
| 310–630 | Recorder memory checks | 4,548,260 | 4,295,674 | 4,518,792 |
| 650–1122 | Vertex page checks | 1,242,466 | 1,004,526 | 1,232,484 |
| 650–1122 | Recorder memory checks | 4,868,936 | 4,591,414 | 4,784,270 |

The page checks are part of the memory total. Their cost fell 18.5–19.4% and the memory total fell 4.0–5.7%. These figures do not measure whole-game performance. Across originals 252–1652 the three runs each matched 1,400 guest intervals and 4,082 gameplay polls against original-only playback. Mean game speeds were 100.051%, 100.072% and 99.932%. These short runs ended after leaving the scene with recording inactive, so they did not verify active worker shutdown.

Without profiling, the longer run matched all 2,748 original intervals and 6,871 polls from 252 to 3000. All four capture segments drained with no failed packets. Both workers resumed and the stream checker passed. Guest speed averaged 100.127% and the lowest half-second window reached 84.04%. The route averaged 71.36 submissions/s including original-only stretches. The second scene submitted 154.86/s across 171 intervals, with an 18.31 ms p99 gap. The first scene stayed armed through original 1652 and delivered 110 extra submissions over 1582–1652. The test did not measure audio or visible delivery.

## DXGI recovery and cutscene restart

With only a 59.978 Hz display available, private hidden Windows tests supplied a 165.003 Hz worker schedule. The fixed display budget suppressed extras after original 1122 and the worker-resumption check failed. For a separate submission comparison the diagnostic requested DXGI tearing where supported. These tests cannot measure panel delivery or G-SYNC.

In one run the DXGI-only diagnostic used the requested flags for 638 originals and then synchronized for the remaining 2,483. The stale-sample fallback could change modes, but the diagnostic ignored every subsequent fresh driver query. The compositor now reapplies its startup policy after a fresh matching query. Normal play still requires driver permission. Compile-time tests cover stale fallback, recovery and rejected chains. A subsequent run retained the requested flags for all 3,123 originals without exercising live recovery.

The Heliport recorder observed no indexed matrices over originals 1123–1578. Stopping at 1182 and restarting at 1584 saved recording work but slowed the returning scene. With DXGI flags verified in both runs, the longest original interval over 1582–1652 rose from 41.76 to 92.92 ms and extra submissions fell from 24 to 5. Both runs triggered the speed guard. The two preview builds matched all 6,871 polls and guest ticks across 252–3000. Neither was an originals-only control. The cutscene change was discarded. The separate gameplay optimization remains in place.

## Foreground surface probes

The silent 1× Vulkan checkpoint test opened a 2560×1440 borderless compositor on the 165 Hz primary display. Windows reported the window visible, but all 35 independent foreground checks after restore were false. At first show the center marker was covered. All 25 successful display queries reported a capable output in VRR mode with neither requested nor enabled set. The 25 surface probes all returned inactive. Two other display queries failed. Across originals 252–711, 14 probes fell inside the pacing window and the preview submitted 131.86 pictures/s. This cannot establish visible delivery.

The next launch saw only a 1600×900 primary at 59.978 Hz. The preview declined that rate. The isolated test directory lacked the standard player executable, so fallback did not run. This was a preview-only test directory, not a release installation.

The compositor now records shown (visible and not minimized) and foreground state alongside the driver query. The pacing report groups successful Present samples under `vrr_surface_by_window`, separating active, inactive and unknown surface results. Focus expires at each Present. The previous run's 14 samples remain unclassified. The rebuilt compositor's hidden monitor probe reported shown and foreground both zero. A shown window may still be occluded. Repeat with the game focused on a high-refresh display and independent delivery measurements.

## Heliport idle capture

The Windows Vulkan 1× preview on a 165 Hz schedule kept recording graphics commands during a long hold with a healthy actor but no usable world geometry. After 60 consecutive originals without indexed geometry for the same valid actor, the recorder now drains and waits for normal restart readiness. An indexed frame, actor change, missing original or recording interruption cancels the count. This applies to guarded gameplay only. Original frames, input and guest timing keep running.

In three earlier runs the last extra submission before the hold was at original 2347. The worker still recorded 587 packets from 2237 through 2823. The revised silent run ended at 2410 with 174 packets, saving 413 (70.4% of that segment). Its last extra was also at 2347. Recording resumed at 2829. Across originals 252–3450, all 3,198 intervals and 7,771 polls matched the original-only control. Guest speed averaged 99.40%, with a low of 54.09% near original 1578 while other work overlapped. The second scene reached 150.08 submissions/s with an 18.19 ms p99 gap. These are hidden runs and packet savings do not establish a whole-game speedup.

Before the change, the game-only audio comparison over originals 252–3000 matched 6,871 polls. Preview and control covered the selected interval continuously with 6,692 and 6,712 packets respectively. Of 19 envelope windows, 15 yielded offsets from −11.41 to −1.04 ms. The other four were ambiguous. Both strict checks failed before stream start and across shutdown, with no interior playback faults. This does not verify dialogue sync or visible VRR.

With audio enabled after the change, the same 174 packets drained, extras ended at 2347 and recording resumed at 2829. All 2,748 intervals and 6,871 polls matched. Mean speed was 100.137%, the low was 84.552%, and the route averaged 71.44 submissions/s including original-only stretches. The 417.1 ms guest interval ending at 1579 took 434.1 ms versus 429.2 ms in the control and 707.7 ms in the overlapping silent test. The selected 6,692 packets were continuous. Sixteen windows yielded offsets from −19.35 to +7.15 ms. The strict check still failed before start and across stop (7.05 ms before stop).

## Consecutive video presentations

A second video presentation can arrive before another graphics command hands the previous packet to the recorder. Overwriting the display selection at that point left a hole in the recording. The Heliport control also produced closely spaced presentations, so shortening recovery alone could not prevent the gaps. An early retry trial failed the recording boundary check and was discarded.

The preview now hands off a pending packet before changing the selected display copy. The packet must belong to the latest original, have a frame delimiter and contain commands. Restores, retiring captures and partial packets stay excluded. Ordinary command handoff clears the pending marker. The existing restart fallback remains available.

Hidden Windows Vulkan 1× runs used the 165 Hz schedule and field-timed input. Rates are submissions per second. The gaps are 99th-percentile submission intervals.

| Cutscene window | Before | After | Gap before | Gap after |
| --- | ---: | ---: | ---: | ---: |
| Heliport 2,829–3,520 | 103.636 | 152.069 | 24.356 ms | 18.194 ms |
| Ocelot 750–940 | 53.421 | 69.857 | 97.194 ms | 54.547 ms |

The Dock replay crossed the elevator, entered the Heliport, and reached a second cutscene. From originals 252–3,520 (75.64 guest seconds), the preview matched all 3,268 original intervals and 7,911 recorded polls against the originals-only control, averaging 100.12% game speed. In the second cutscene, 37 pending packets were handed off and no packet gaps remained. The longest stretch without supplemental submissions in the measured window fell from 212 originals to seven. The earlier pressure hold at 1,593 still occurred. Both workers passed the recording and shutdown checks.

Ocelot recovered all three pending packets at originals 787, 871 and 873. The first victory scene ran as one recording, with 252 supplemental submissions versus 148 before. The broader replay matched 1,620 intervals and 3,624 recorded polls. The loading window at 876–881 still ran at 84.23% speed. Both routes used native dispatch with zero ordinary fallback. These comparisons do not establish visible pacing, image accuracy or audio sync.

## First capture memory cost

The integrated preview now initializes up to 1 MiB of its 32 MiB recorder shadow per eligible original during the existing speed check. It transfers the allocation once, finishing any remaining bytes at capture. A different size or retained allocation follows the previous reset path. Later starts still clear only tracked pages. This moves work earlier and does not add a wait.

In the hidden Windows Vulkan 1× Ocelot replay at 165 Hz, the revised build and a subsequent run of the previous build matched the original-speed control through original 560 (310 intervals and 628 recorded polls). The previous build used the same opening input sequence truncated after the measurement window.

| Measurement | Previous | Warmup |
| --- | ---: | ---: |
| Shadow setup at original 300 | 4.389 ms | 0.029 ms |
| Original source interval ending at 301 | 24.497 ms | 19.466 ms |
| Longest interval from 252 through 301 | 24.497 ms | 19.948 ms |
| First extra submission | 314 | 312 |

The revised run and a separate byte audit matched all 1,620 intervals and 3,624 sampled polls through 1,870. The audit confirmed all 33,554,432 bytes were zero at each of five starts. Both workers resumed and drained. The unaudited run held 98.81% or better over half-second windows within 252–330. A later loading window still reached 84.73%. The earlier 80.04% startup low was intermittent even before this change. One comparison isolates the memory cost but cannot establish that the slowdown is fixed.

## Ocelot victory replay

The integrated preview now handles the Disc 1 Ocelot victory scene (`demo06b`) and its return from `demo24c`. The intervening scene stays at original cadence. The first trial passed the gameplay comparison but failed recording boundaries. After original 786, the next packet belonged to 788. Two more skips occurred after 870 and 872. The workers derive original numbers from packet indices and a fixed offset, so carrying on could display a pose at the wrong time.

The preview now rejects a discontinuous packet, drains the contiguous prefix and waits for a fresh snapshot. The corrected run recorded 750–786, 838–870 and 893–940, then resumed at 1,011 after the intervening scene. The restart covers the second skip before it can reach a worker. No change to simulation speed or guest input.

A hidden Windows Vulkan 1× run used the 165 Hz schedule and a 1,630-field scripted input sequence. The speed guard stopped the first recording after eight packets at 309 and resumed at 392. Across originals 250–1,870 all 1,620 original intervals and 3,624 sampled polls matched the originals-only control. Both workers resumed and drained successfully. Native dispatch reported zero ordinary fallback.

| Window | Submissions/s | Game speed | Half-second low |
| --- | ---: | ---: | ---: |
| Full comparison including loads | 102.989 | 100.032% | 80.044% |
| Returning scene 1,011–1,870 | 163.886 | 100.027% | 96.582% |

An independent offscreen run matched the same intervals and polls. In four readback windows after the return, all 22 complete pairs at 512×448 differed from each other and their corresponding original. Between 19,880 and 69,257 RGB pixels differed per pair. These checks establish distinct output in the samples. Startup pacing, visible motion quality, audio, and scenes beyond the measured window remain open.

## Scripted preview input

Previously the hidden compositor replaced runtime pad commands with centered input even when the command files reached the processed directory. With `--high-refresh-preview --headless --automation-dir` the producer now uses the runtime controller. The poll trace reads the selected pad state in both modes. Visible play and hidden sessions without an external automation directory retain their shared input mapping.

On Windows Vulkan 1×, pause and restore the USA story-door checkpoint, resume, then submit this single command through the external automation directory.

```ini
command=pad_sequence
port=0
step.1.fields=17
step.1.main_x=-0.88
step.2.fields=175
step.2.main_y=1
```

Both the preview and originals-only control mounted Disc 2. The first two sampled polls were neutral, then 34 showed left movement and 171 showed forward movement before the player disappeared for loading. Every recorded poll through original 1,060 matched across both runs (631 including actor and camera hashes). The preview matched all 810 original intervals from 250 to 1,060 at 100.642% speed. Both workers drained 51 packets and restarted at 853, then drained 210 more at shutdown. Both processes reported native dispatch with zero ordinary fallback.

Separate `pad_frames` commands also reached the door and passed both worker checks. Their timing differed from the previous private input fixture at poll index 34. Use the field sequence for matched comparisons. These silent runs do not test a physical controller or visible presentation.

## Automatic disc swap

During the USA story handoff from area15a to area17a the game writes a terminated `disk2` stage name. The preview now drains the active gameplay stream at that marker. It keeps the previous room identity so the next gameplay room still requires fresh actor and geometry observations. Original rendering and automatic disc mounting continue throughout.

Three hidden Windows Vulkan 1× runs used the same private checkpoint and guest-timed stick input. Disc 2 mounted automatically in all three. From originals 250–1,060 the revised preview matched both the prior preview and originals-only control across 810 intervals and all 631 recorded input, actor and camera polls. The trace omits polls without a valid actor. All three exited with native dispatch and zero ordinary fallback. The revised run averaged 100.475% game speed, including the same 2.486 s gap between originals during loading as the control.

The first stream fell from 547 to 52 packets, saving 495 packets per reader. The old stream had one fewer packet than its original span and failed the boundary check. The new run passed both worker and recording checks. Neither version submitted extras during the swap. Both observed area17a at 849 and recorded again at 854. The new run submitted 358 extra pictures from 854 through 1,060. This measures avoided recording work. It does not establish a faster disc load, visible output quality or audio continuity. The ordinary preview also linked without the scripted input.

## Ocelot queue recovery

A private Windows Vulkan 1× run delayed only the recorder thread by 300 ms after it released the queue lock at packet 400. The delay was confined to the test binary. The queue filled with eight pending packets and rejected original 710. Both workers finished all 409 accepted packets. Originals 710–759 ran without supplemental submissions. Both workers resumed at 760 and finished another 474 packets before inactive gameplay at 1,234. The session ended cleanly after 1,881 originals.

Across originals 301–1,203 the hidden 165 Hz schedule matched all 902 guest intervals against the originals-only control. Game speed averaged 100.032% with a 98.567% half-second low and 155.83 submissions/s including recovery. The longest source interval across 700–765 was 21.67 ms. This did not reproduce the earlier 316 ms stall. It tests recorder pressure in isolation, without measuring visible delivery or audio.

A second run with queue timing enabled matched the same 902 intervals at 100.045% speed and 151.91 submissions/s. The recorder took 150.82 ms from rejection to drain, including the remaining artificial delay, then 1.065 ms to publish completion and wake readers. Original intervals across 700–765 stayed at or below 21.12 ms. The half-second low was 91.875% at 304–332, before the injection. A local build overlapped part of this run, so the throughput difference cannot be attributed to the timing probe. The ordinary preview also compiled and linked without the delay.

The pacing check with `--streams --inactive-drain` now verifies each queue rejection against its accepted prefix and checks the original-only gap, worker reuse, and final retirement. Packet counts reset per recording while each worker’s presenter counter accumulates.

## Lethal hits on Disc 1

The original game briefly reported signed health of −7 during Ocelot and −1 during Mantis before clamping it to zero. The old preview submitted two extra pictures at Ocelot original 1,204 and one at Mantis original 1,013. Gameplay now requires positive health at both ends of each supplemental interval. Only the preview reads this value. The game continues to handle damage and defeat.

The inactive drain checker now rejects submissions touching either endpoint with nonpositive health when state traces are present. It rejected both archived cases and passed both new recordings, including final worker drains. The last supplemental submissions were at 1,203 and 1,012. Both silent hidden Windows Vulkan 1× runs used native dispatch and JIT routing with zero ordinary fallback.

| Fight | Active original intervals | Submissions/s | Game speed | Half-second low | Wider matched intervals | Matching poll records |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ocelot | 903 | 163.410 | 100.004% | 98.350% | 1,550 | 2,515 |
| Mantis | 712 | 159.536 | 99.922% | 90.076% | 1,200 | 2,133 |

The wider comparisons include the defeat sequence at original cadence. In the first Ocelot run the recording queue filled at 1,036. A 316 ms source gap at 1,096 contributed to a 33.001% half-second low. The recorder resumed at 1,181 while health was still positive. The gap did not recur in the rebuilt run and preceded the health change. Its cause remains unresolved.

## Repeated cutscene capture

The preview previously kept the first supported cutscene's closed flag until a checkpoint restore. A second supported cutscene could therefore stay at original cadence even after a return to gameplay. Full-scene mode now starts a fresh recording window on each eligible entry. A direct switch between two demo stages closes the previous window. The bounded diagnostic still runs only once. Native tests cover a repeated entry, an unsupported scene, a restore and the bounded case.

The silent Windows Disc 2 escape replay matched all 1,950 original intervals and 1,440 gameplay polls, with 162.086 submissions/s over 720 gameplay intervals at 100.185% speed. A separate private test supplied the recorder with the Heliport stage label for originals 265–274 without changing game memory. That simulated window closed at 275. The real escape cutscene began at 463 and started recording at 469. Its 1,017 original intervals matched the control with 1,461 additional submissions at 99.921% game speed. Gameplay recording resumed at 1,482 and all 1,440 polls matched. Both runs used native dispatch and JIT routing with zero ordinary fallback. This checks repeated eligibility without a continuous two-disc run.

### Tower A alarm checkpoint

The restored Disc 2 alarm sequence stayed in area17a. It used gameplay capture throughout the measured portion. The silent hidden 165 Hz Vulkan preview matched the originals-only control across 1,860 original intervals from tick 118285920324 to 133391310624. Three intervals spanned two NTSC fields. An independent field comparison matched 3,726 polls, including 18 health changes, 2,629 actor states and three camera states. The preview added 3,131 submissions at 160.847 submissions/s, 100.180% game speed and a 94.031% half-second low. Both runs drained 2,333 originals and used native dispatch with JIT routing and zero ordinary fallback. This provides another gameplay checkpoint. Demo-stage high refresh remains limited to the Heliport and escape sequences.

## Startup fallback and fixed schedules

The local preview checks all three shader caches before starting its display or producer. It reuses the package record parser and checks for a common nonempty revision. The stage still compares every record against the trusted seed. Launch checks detect structural damage and mixed revisions, without repeating the full packaging comparison. Ten checks on the installed files averaged about 3 ms. Missing helper imports during setup now use the same original-rendering fallback as unavailable components. Errors after Play starts still propagate to avoid launching a second game.

Tests exercised missing, truncated and mixed-revision caches and simulated 59.94 Hz, 60 Hz and invalid monitor responses. None started a preview display or allocated Windows events. A separate launcher test verified a missing module leads to one standard launch with settings preserved. The standard release excludes the preview.

The Windows runs used forced fixed presentation and diagnostic schedule overrides on the unchanged 2560 × 1440, 165.003 Hz desktop. The requested schedule does not identify the physical monitor mode. The seven-second 120 Hz sample used one worker. It submitted 119.860 images/s at 99.999% game speed. Windows capture identified 833 of 837 markers and timed 90.786 changes/s independently. DXGI distinguished 196 of 199 ties. All 160 comparable supplemental crops differed from the adjacent originals.

Both 144 Hz trials used two workers and the revised startup checks. Neither obtained foreground coverage, so no visible rate is claimed. Their 720 gameplay intervals averaged 142.001 and 142.669 submissions/s at 100.120% and 100.115% game speed. The 120 Hz trial reached 118.169 submissions/s at 100.123% across the same longer gameplay window. All three matched 1,950 original intervals and 1,440 gameplay polls against the originals-only control. The silent runs do not establish fixed-panel compatibility or audio quality.

## Sustained primary monitor delivery

On Windows the borderless 2560 × 1440 primary monitor test held focus for all 6,810 monitor samples over 39.986 seconds during the Disc 2 escape. All 79 VRR probes reported active. The silent Vulkan 1× preview submitted 164.404 images/s at 100.010% game speed. Windows Graphics Capture identified 6,482 markers out of 6,576. Independent timestamps showed 113.890 picture changes/s with a 12.232 ms p95 gap and a 23.051 ms maximum. DXGI distinguished 1,831 changes among 1,927 tied observations. Twelve shared a refresh and 84 remained unresolved. All 1,324 comparable supplemental crops differed from both neighboring originals.

The checker now measures the lowest count of independently timed picture changes in any complete second starting at an observed timestamp. The minimum was 98 between originals 2,963 and 3,022. Two markers were missing and 63 shared timestamps. DXGI confirmed 61 distinct refresh changes among those ties. Timestamp resolution limits this count. The capture does not establish the physical panel rate.

Originals 1,648–4,043 matched 2,395 control intervals with a 97.305% half-second low. The previous dip at 2,072–2,098 did not recur there. The wider 3,300-interval gameplay comparison matched all 6,600 polls including nine health changes at 100.039% speed. A dip to 89.078% spanned originals 4,034–4,061 at the end of capture. The producer drained 4,825 originals with native dispatch, JIT routing and zero ordinary fallback.

A follow-up run kept the window visible for three seconds after a ten-second capture. The 30 producer intervals starting with the one crossing sampler exit ranged from 14.0 to 19.2 ms. The first two intervals crossing and following the return of focus and window hide lasted 35.7 and 29.3 ms. The 92.391% half-second low included that window transition. All 1,200 gameplay intervals and 2,400 polls matched. The evidence points to the foreground change or hide operation. This test does not distinguish those two events or prove the same result on a normal Alt+Tab.

## Primary monitor after gameplay pressure changes

A silent Windows Vulkan 1× Disc 2 replay used the revised producer and rebuilt compositor on the primary 2560 × 1440 display at 165.003 Hz. The first activation returned no eligible crops. The repeat held focus across all 1,205 samples. All 14 surface probes inside the measured interval reported VRR active.

Windows Graphics Capture identified 1,151 of 1,153 markers. Across 6.986 seconds the compositor submitted 164.859 images/s and the monitor capture independently timed 130.411 picture changes/s at 99.850% game speed. The p95 and maximum capture gaps were 12.204 and 12.337 ms. Of 239 tied observations, DXGI refresh records distinguished 217 picture changes, placed one on the same refresh and left 21 unresolved. These records do not measure physical scanout. All 399 comparable supplemental crops differed from both adjacent originals and were unique within their gaps.

Across the broader 720-interval gameplay window, 1,440 polls matched and the preview averaged 160.255 submissions/s at 100.125% speed. The half-second low of 84.793% spanned originals 2,072–2,098 around the end of foreground capture. The short visible sample cannot establish sustained pacing.

## Audio through the final signal

Two hidden Windows runs used the same revised producer, Vulkan 1x, 165 Hz and an isolated 1% Cubeb profile. The Disc 2 escape preview matched all 1,950 original intervals and 1,440 gameplay polls against the new originals-only run. Gameplay averaged 161.332 submissions/s at 100.255% speed. The preview drained 2,343 originals. Both processes recorded native dispatch with JIT routing and zero ordinary fallback.

The strict checks failed in both recordings. One discontinuity preceded the final stream and another overlapped shutdown in each. The last gaps began 6.057 ms before stop in the preview and 8.337 ms before stop in the control. The last signal packets ended 86.057 and 118.337 ms before stop respectively.

The checker now also follows packets from the first selected publication when an earlier gap invalidates full coverage. From there through the final original, the preview had 4,250 packets and the control had 4,251, both with zero timestamp error. Both continued without interruption through the last signal, which ended 110.324 ms and 95.226 ms after the final original respectively. An early gap still fails the command. A regression test covers later gaps on both sides of the final original.

Twelve of thirteen matched audio windows produced estimates. The median preview offset was about +10.5 ms. The first window measured +53.042 ms and the remaining accepted windows ranged from −1.629 to +16.520 ms. These 10 ms mixed audio packets cannot establish lip sync. No timing correction was applied.

## Recording during a gameplay speed hold

The stress run with a 64.587% gameplay low held extra draws at original 1,544. Recording continued until 1,552. The preceding eight fields were each below 80% game speed and averaged below 75% even after discarding the worst delay. The gameplay recorder now accepts that evidence when the normal guard enters a hold on the eighth field. A timely field breaks the run. Only the existing 55% emergency threshold can trigger a hold independently.

A comparison of the old and new guards over 33,015 archived observations preserved every presentation hold. Only original 1,544 changed the immediate retirement decision. The eight following fields took 208.756 ms in the archived run. This measures the probe duration. The effect on game speed remains unmeasured.

A silent hidden Windows run with the revised producer at 165 Hz matched all 1,950 original intervals and 1,440 gameplay polls. Across 720 gameplay intervals it averaged 161.170 submissions/s at 100.103% speed with a 97.083% half-second low. It drained 2,364 originals and used native dispatch with JIT routing and zero ordinary fallback. This run did not enter a speed hold.

A private test build added 9 ms per recording callback starting at 1,512 and 16 ms starting at 1,528, ending on retirement. Both guards held extra draws at 1,536 when replaying the timestamps. Only the new guard flagged immediate retirement. The live producer retired at 1,536, cleared the hold at 1,584 and restarted recording at 1,600. All 1,950 intervals and 1,440 gameplay polls matched. The gameplay low during injection was 68.500% with a 99.443% average. The delay was confined to the test build.

## Single-field cutscene slowdowns

The recorder checks 12 consecutive 59.94 Hz intervals during a real-time cutscene. At least nine must fall below 93% game speed. After removing the longest interval, the remaining eleven must lose more than the compositor's 40 ms reserve. When both conditions hold, the producer retires optional recording and uses the existing retry delay. A cadence change, clock discontinuity or recording stop discards the window. The gameplay speed guard and guest clocks are unchanged.

Replaying 21 archived Disc 2 escape traces through the native pressure check covered 21,357 originals. Only the trace with a 76.534% half-second low crossed the new threshold. Its first crossing was original 1,146, eighteen fields before the recorded stop. This measures detection time. The saved trace cannot tell us how much speed would have recovered.

A silent hidden Windows replay matched all 1,950 original intervals and 1,440 gameplay polls. It reached 100.127% average speed with a 93.292% half-second low. Gameplay reached 163.253 submissions/s over 720 intervals at 100.167% speed. The existing three-field guard fired at 1,202 and recording restarted at 1,232. The single-field slowdown did not recur in this run.

Two private builds added a delay only while recording originals 990–1,019. With 12 ms added per recorded original, the new guard retired capture at 999 and the stream rearmed at 1,047. The half-second low was 88.818%. Subsequent gameplay reached 161.087 submissions/s at 100.066% speed. With 24 ms added, the existing emergency guard took priority at 998 and recording resumed at 1,046. That run also saw a later gameplay dip to 64.587% outside the injection window. Both matched all 1,950 original intervals and 1,440 gameplay polls. Neither delay is included in the repository. These tests verify detection and recovery, leaving audio, visible pacing under load and the later gameplay dip unresolved.

## Cutscene pressure across scene boundaries

A pressure stop during three-field originals can hold recording until two consecutive shorter intervals arrive. That wait belonged to the scene that triggered it. The producer now clears it on a stage event or checkpoint restore. The native regression checks that an ordinary retirement retains the wait, a new scene clears it and a partial pressure window cannot carry over.

The silent hidden Windows Disc 2 escape replay retired recording at original 1,164, restarted at 1,232 and returned to gameplay at 1,480. All 1,950 original intervals matched the control at 99.924% average speed. The half-second low was 76.534% versus 96.615% in the originals-only control. Across the first 720 gameplay intervals, all 1,440 polls matched, including the health change, 776 actor states and 272 camera states. The preview added 1,237 submissions, averaged 163.088 submissions/s at 100.180% speed and reached a half-second low of 96.719%. Native dispatch and JIT routing ran with zero ordinary fallback. The replay checks the normal transition. Only the native test deliberately carries a pending hold to the boundary.

## Worker startup in the integrated preview

The integrated supervisor starts workers after five frames. Its producer now skips the legacy file request while waiting for capture eligibility. Legacy supervisors retain the file request. The first capture still checks worker readiness.

On Windows the rebuilt producer drained all 2,700 originals on Disc 1. All 2,449 restored intervals matched at 99.658% speed with 97 extras and a half-second low of 77.831%. On Disc 2 the escape cutscene ended at original 1,480. All 1,950 intervals through the next 720 gameplay intervals matched the originals-only control. The gameplay portion averaged 160.248 submissions/s at 100.201% speed with 1,202 extras and a half-second low of 94.687%. Both hidden, silent runs used native dispatch with JIT routing and zero ordinary fallback. These checks establish continued operation without the request file. They do not quantify its cost.

## Primary display retry

A silent visible Disc 1 elevator restore at Vulkan 1x filled the 2560 × 1440 primary display at 165 Hz. The driver reported VRR enabled. All 3,187 restored original intervals matched the originals-only control. The preview submitted 674 additional images and averaged 99.693% game speed. The worst half-second reached 70.889% just as recording stopped at original 1,149. Six pressure stops occurred. All 1,197 accepted packets drained. Native dispatch and JIT routing were active with zero ordinary fallback.

Across originals 250–2,364 the visible repeat averaged 99.559% with 368 extra submissions. The hidden retry without GPU audit matched 2,294 restored intervals overall at 95.729% with 400 extras. Neither trial isolates the timer's effect. The last recorded rearm was still in a cutscene. There was no confirmed return to gameplay in the visible sample. The 4,028 DXGI statistics reports contained only 3,874 distinct sync timestamps, so they cannot establish individual scanout times.

## Cutscene retry timing

The recorder now measures the time between a successful rearm and the next speed-related stop. Previously, time waiting for suitable geometry or a replacement stream could count as sustained recording. That reset the delay to 800 ms even after repeated short failures.

On the Disc 1 elevator trace the third rearm waited 305 NTSC fields and lasted only 64 fields. The previous schedule retried at original 1,379 and retired again 417 ms later. The native test replays those field offsets through the real scheduling logic. It rejects the early retry and allows another attempt after 192 fields, about 3.2 seconds. A run lasting longer than two seconds restores the short delay. A stage change or checkpoint restore clears this history.

The revised Windows producer built and exited normally in a 65-second hidden Vulkan run. Across the same originals 250 through 2,364 the baseline reached 100.056% speed, the earlier two-worker preview reached 97.224% with 141 extras and this run reached 89.820% with zero extras. Its half-second low was 35.690%. The guard withheld recording before any retry could occur. Host CPU utilization sampled after exit was 88%. This run cannot establish a performance change. A live comparison under comparable load is still needed.

## Recovery before the first packet

A Disc 1 direct cutscene restore armed a replacement at original 1,084 and stopped for game speed at 1,085. No writer yet existed to signal the next ring. The workers waited for an initial snapshot until shutdown. That run submitted no extras. The producer now reuses the empty generation on a supervised retry. The first generation goes through the initial reader checks again. Later generations use the already reserved directory. Streams with a writer still drain and advance normally.

A private Disc 2 fault-injection build forced retirement before the first packet in generations one and three. The retry at 517 published its first packet at 569. The retry at 1,483 published at 1,485. Both workers replayed all three published streams. The verifier checks the display switch against the canceled start tick, requires a subsequent start and drain, and rejects extra submissions outside the actual recording. The producer drained all 2,356 originals and exited with zero ordinary interpreter steps and some JIT routing.

All 1,951 original intervals matched the control. The full interval averaged 99.721% game speed with a half-second low of 65.597% before the first recording. The 720 post-cut intervals matched 1,440 polls and averaged 100.160% game speed with 161.167 submissions/s, a 94.308% half-second low and a 30.250 ms maximum submission gap. These silent hidden tests do not establish visible or audio quality.

### Heliport load comparison

The 120 Hz single-worker trial still fell to 68.330% speed for half a second. The stale-copy trial fell to 56.317% before recording even began and submitted no extras. Neither establishes a benefit. The direct cutscene diagnostic now applies the existing startup guard to short intervals too. It ignores isolated stalls, retires an overloaded recording and keeps the existing cutscene retry delay. A two-worker test matched 2,373 original intervals with 554 extras at 99.194% speed and a 70.987% half-second low. The final build without injected interruptions drained 2,606 originals, matched all 2,355 restored intervals and added 304 submissions at 97.219% speed with a 68.855% half-second low. It used native execution and JIT routing with no ordinary interpreter fallback. Host conditions varied across trials. The direct restore remains diagnostic.

## Starting inside the Heliport cutscene

The Disc 1 elevator checkpoint first reported demo02a at original 250. It bypassed the gameplay entry that normally starts cutscene tracking. The private producer now accepts that initial event when `TSOB_QA_START_CAPTURE_IN_CUTSCENE=1` and full cutscene capture are enabled. Matching the configured scene, observing a stable camera and consecutive indexed geometry, and waiting for worker readiness remain necessary. This diagnostic preceded the private Heliport entry change above.

Two hidden Windows Vulkan 1x runs used the 165 Hz schedule, two workers and silent audio. Both drained and exited. All 4,505 original intervals from guest tick 114288627024 through 168304789224 matched, covering 111.14 guest seconds.

| Direct start | Speed | Lowest half second | Extra submissions | Submissions/s |
| --- | ---: | ---: | ---: | ---: |
| Off | 100.049% | 85.514% | 0 | 40.551 |
| On | 99.546% | 58.550% | 885 | 48.275 |

The first snapshot started at original 797. Speed fell to 58.550% across originals 803 to 821. The guard retired recording under load and the workers resumed with fresh snapshots. In the 500 intervals from 2,238 to 2,738, 551 extra submissions raised the rate from 44.403 to 91.562/s while speed fell from 100.006% to 98.109%. Inspect startup cost and repeated recovery before enabling this path. This sample remained in the cutscene and provides no gameplay handoff, audio or visible picture verification.

## Earlier gameplay restart

In the private preview the recorder now checks stream readiness on the first four eligible gameplay originals after a stage change or restore. It retains the previous checks on every fourth original. The supervisor checks for attached readers after four successive 4 ms waits before returning to 30 ms waits. It still requires every active reader to attach. The existing geometry, actor, producer speed and queue checks remain in place.

Two hidden Windows Vulkan 1x comparisons on the 165 Hz output returned to gameplay at original 1,480. Checking immediately and then waiting four frames from that first attempt delayed both restarts to 1,486. The first extras arrived after 230.260 and 242.504 ms. Discard that scheduling change. The original fixed schedule armed at 1,484 with first extras ranging from 91.041 to 206.091 ms across seven prior trials with different tracing and focus conditions.

The revised checks armed at 1,482 in both runs. The pooled diagnostic run matched three published packets and 240 gameplay polls. Its first extra arrived 169.932 ms after the first original. The standard memory path submitted its first extra after 60.718 ms. Across 720 gameplay intervals it averaged 162.337 submissions/s at 100.124% speed, with a 95.190% half-second low and an 18.375 ms maximum submission interval. All 1,440 polls and the longer sequence of 1,951 original intervals matched the originals-only control. Both workers submitted in each of three streams.

These measurements establish earlier recorder readiness on this checkpoint. Worker catch-up still varies. These silent runs did not measure physical presentation, validate other routes or compare audio.

## Foreground transition with pooled storage

The first 12-second primary monitor trial lost foreground coverage and missed the first 29 gameplay originals. Exclude it from transition timing. With an explicit original range, the analyzer now reports leading and trailing originals lacking independent timestamps separately from missing markers inside the sample.

The repeat held focus across all 1,245 Windows Graphics Capture samples at 2560 by 1440, Vulkan 1x and 165.003 Hz with sound off. The gap from the last cutscene picture to the first gameplay original was 3.574 seconds against 3.570 seconds on the guest clock. Both ends of the first 60 gameplay originals had independent timestamps. Their largest capture interval was 24.552 ms. The first 11 intervals had only originals. Extra rendering resumed at original 1,492.

Across 320 post-cut intervals the producer matched the originals-only control through 640 polls, one health change and 350 actor states. Producer speed was 100.169% and the lowest half second was 97.984%. There were 161.06 submissions/s with an 18.434 ms maximum gap. All 11 sampled variable-refresh surface probes were active. The monitor sampler counted 114.166 independently timed picture changes/s and 173 of 173 comparable extras differed from both bounding originals. DXGI assigned distinct refreshes to 213 of 220 tied pairs. Three trailing originals lacked independent capture times. The largest capture interval was 28.633 ms and included intermediate DXGI present records. This does not prove a panel stall of that duration. Check startup of the supplemental workers separately from the source gap.

## Cutscene restart storage

The private `TSOB_QA_POOL_RESTART` experiment now also covers cutscene
restarts. On allocation failure the writer drops optional storage after
publication. The normal preview leaves pooling off. The shared command
ring owns its packet independently of the reused buffers.

On Windows at 165 Hz, hidden Vulkan 2x, two instrumented elevator restores
requested recorder retirement at originals 380, 505 and 685. Both resumed
at 404, 537 and 712. Forced interruptions were confined to a local test
binary. The first recorded frame after each restart had the same number
of copies and bytes in both runs. With `TSOB_QA_RECORDER_RESTART_SAMPLES`,
the measured payload copy region begins after the pool lookup.

| Restart | Payload bytes | Reused bytes | Copy ticks without reuse | Copy ticks with reuse |
| --- | ---: | ---: | ---: | ---: |
| 404 | 5,228,419 | 3,618,649 | 2,999,154 | 1,647,804 |
| 537 | 4,128,737 | 2,253,321 | 3,177,460 | 1,051,260 |
| 712 | 4,500,467 | 2,315,632 | 3,982,098 | 1,111,690 |

All eight audited first packets matched the recorded commands and updates.
Both runs matched 1,150 original intervals and 3,496 input polls with no
reported interpreter fallback. Across originals 350–1500 supplemental
images fell from 1,564 to 991 with reuse and auditing. Peak delay rose
from 88.4 to 177.1 ms. A separate pair without forced interruptions had
1,662 versus 1,688 images and 77.7 versus 115.3 ms of delay. All three
audited packets in that run matched. Both pairs failed the strict mixer
check. Packet auditing adds work and load varied. The copy savings alone
do not justify enabling reuse by default.

## Gameplay restart storage

The private producer accepts `TSOB_QA_POOL_RESTART=1` in its child environment. After the writer copies a separate initial frame into the shared command ring it may retain one set of vectors with 1 to 12 MiB total capacity and at most 16,384 entries. Gameplay and cutscene restarts can take this storage. The recorder overwrites each reused buffer before publication. Unused vectors travel to the writer for cleanup. The pool retains allocation capacity only for reuse and has no authority over guest memory or replay state.

Use `TSOB_QA_AUDIT_RESTART_POOL=1` with the pool to decode each first packet and compare commands, offsets, addresses, sizes, types and bytes against the corresponding recorded frame. This checks serialization within the run. Compare guest timing and input separately against an originals-only control.

The first prototype grouped capacities by powers of two and reused 1,273,533 bytes. Cleanup on the video thread raised enqueue time to 874 microseconds and the sample included a 78.536 ms submission gap. Discard that design. Exact sizes reused 5,152 of 5,194 buffers covering 7,892,599 of 7,894,703 requested bytes. The profiled payload copies took 968,034 timestamp-counter ticks versus 5,924,904 in the earlier baseline. Lookup time falls outside that counter. Enqueue took 66 microseconds. A rebuild with the unit-tested pool repeated the same reuse counts and recorded 936,654 copy ticks and 71 microseconds for enqueue. Both audited runs matched all three published startup packets to the producer and matched 240 gameplay polls to the control.

A separate pair using the same executable without callback profiling or packet audits compared the first 120 fields after the cutscene on Windows with hidden 165 Hz presentation and Vulkan at 1x.

| Pool | Source interval to 1,485 | Maximum submission gap | Submissions/s | Game speed |
| --- | ---: | ---: | ---: | ---: |
| On | 20.319 ms | 18.271 ms | 152.427 | 100.887% |
| Off | 24.301 ms | 18.374 ms | 150.412 | 100.978% |

Both matched 120 intervals and 240 gameplay polls against the originals-only control. A later source interval at 1,488 took 29.000 ms with reuse and 14.040 ms without. Keep the pool opt-in pending repeated measurements across transitions. The first-frame saving did not eliminate the wider pacing issue.

## Recorder restart costs

The private producer accepts `TSOB_QA_RECORDER_RESTART_SAMPLES=1` in its child environment. Windows 3 through 5 count and time every recorder callback in the first three intervals after rearming. Compare within the same instrumentation mode. Nested callbacks overlap, and elapsed timestamp-counter ticks include interruptions and measurement costs. The first frame handoff falls in the following window because the original is published before handoff.

Two hidden Windows Vulkan 1x runs rearmed gameplay at original 1,484. Both recorded 5,194 payload copies totaling 7,894,703 bytes in the first interval. The first frame payload including commands was 8,458,935 bytes. Both matched 120 original intervals and 240 gameplay polls against the extended control.

| Payload path | Payload copy ticks | Source gap to 1,485 | Maximum submission gap over 120 intervals |
| --- | ---: | ---: | ---: |
| Resize and copy | 5,924,904 | 23.879 ms | 24.395 ms |
| Direct assignment | 6,102,932 | 27.916 ms | 24.072 ms |

One pair gives no reliable improvement from direct assignment. Keep the existing default. The resize run recorded 20,320 vertex memory calls using 11,270,116 ticks and 722 texture memory calls using 4,198,268 ticks. Evaluate pooling first-frame storage to reduce allocation overhead while retaining byte comparisons and ownership until both readers finish.

## Extended pursuit comparison

Two silent, hidden Windows runs restored the same Disc 2 checkpoint on the 165 Hz primary output with Vulkan at 1x. One used two extra render workers and one submitted originals only. Both exited cleanly. The preview drained all three streams. The first 4,531 restored intervals matched across gameplay, the cutscene and the return to gameplay. The preview averaged 99.955% guest speed across that sequence, including a 3.570 second submission gap at a source gap of 1,735,133,400 guest ticks.

The next table splits the 3,300 gameplay intervals starting with original 1,480. Each advanced 8,108,100 ticks. All 6,600 input and state polls matched the control, covering nine health changes, 3,667 actor states and 650 camera states. No off-center stick input was recorded.

| Post-cut intervals | Speed | Submissions/s | Extras | p99 gap | Maximum gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| First 60 | 100.859% | 144.880 | 84 | 24.113 ms | 24.389 ms |
| Following 3,240 | 99.996% | 163.245 | 5,584 | 6.697 ms | 18.404 ms |
| All 3,300 | 100.011% | 162.914 | 5,668 | 7.692 ms | 24.389 ms |

The slowest gameplay half second ran at 98.023%. The compositor skipped 63 busy optional presents. At original 1,485, where recording resumed, source delivery took 23.5 ms versus 15.6 ms in the control. The three foreground trials also took 24.6 to 28.4 ms at that frame. The largest gameplay submission gap in this pair occurred two originals later, with a 38.022 ms source interval versus 16.958 ms in the control. Profile producer restart separately from display pacing. This test measures submissions and deterministic state. It provides no additional evidence for visible pictures, audio or interactive aiming.

## Primary monitor foreground delivery

The silent Windows Disc 2 pursuit benchmark used a 2560 by 1440 borderless game window on the primary 165.003 Hz monitor, Vulkan 1x and two D3D11 workers. Windows Graphics Capture sampled the monitor for seven seconds during post-cut gameplay. The sampler checked foreground ownership and the window under the center marker before reading the crop. It hashed a 224 by 128 region excluding the marker. The first activation attempt yielded zero eligible samples and was discarded. The following tests used normal window activation with a click inside the game when needed.

The analyzer counts one observation per timestamp. A marker sharing another marker's timestamp has no independent timing evidence. Count those separately from absent markers between the first and last independently timed observations. Neither count directly measures physical panel drops.

| Schedule | Submissions/s | Independently timed picture changes/s | Game speed | p95 gap | Maximum gap | Median submission to capture | Active surface probes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Native 165.003 Hz | 165.003 | 135.179 | 99.947% | 12.181 ms | 12.323 ms | 10.004 ms | 14/14 |
| 162 Hz override | 161.860 | 115.487 | 99.936% | 18.149 ms | 19.141 ms | 7.548 ms | 14/14 |
| Synchronized 165.003 Hz | 164.855 | 163.025 | 99.901% | 6.138 ms | 12.251 ms | 24.915 ms | Unavailable |

The two variable-refresh runs started synchronized, changed to tearing-permitted presentation on driver activation and returned to synchronized presentation after focus ended. The fixed comparison used a process-local override and collected no surface probes. No driver or player preferences changed.

| Schedule | Foreground capture frames | Submissions between independent endpoints | Absent markers | Markers sharing timestamps without separate timing | Independent timestamps | Distinct extras with both originals observed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native | 1,207 | 1,153 | 13 | 195 | 945 | 420/420 |
| 162 Hz | 1,005 | 1,132 | 232 | 92 | 808 | 168/168 |
| Synchronized | 1,158 | 1,151 | 12 | 0 | 1,139 | 715/715 |

All three matched the originals-only control over 1,951 source intervals and 1,440 polls in 720 post-cut fields. The longer gameplay samples ran at 100.124%, 100.141% and 100.089% speed respectively, with half-second lows of 95.718%, 95.213% and 96.341%. The native variable-refresh run had a 34.297 ms maximum submission gap over this wider sample. DXGI media refresh counters advanced at about 164.8, 161.9 and 164.9 Hz during capture. The Windows capture rate alone understates the evidence for distinct pictures on separate refreshes. The lower target did not improve measured delivery. Retain the current default pending longer tests. These samples do not establish end-to-end input latency, physical scanout or sustained performance across rooms.

### Cross-checking tied capture times

Use `scripts/check_display_capture.py --correlate-refreshes` with the usual display, capture and source files. Match queue IDs to submission order and lane, then compare each adjacent pair sharing a capture timestamp. Require different crop hashes, advancing DXGI present refresh counts and advancing sync times with matching sync and present refresh counts. This covers the entire capture including the initial native pair preceding the independent sample span.

| Schedule | Tied pairs | Distinct refreshes | Same refresh | Missing evidence | Largest gap between successful Present returns during capture |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 196 | 170 | 4 | 22 | 7.079 ms |
| 162 Hz | 92 | 67 | 17 | 8 | 12.233 ms |
| Synchronized | 0 | 0 | 0 | 0 | 12.242 ms |

The native 30.111 ms Present call ended 552 ms before capture started. Another gap over 34 ms ended 87 ms after capture stopped. The other schedules also showed long gaps around activation and hiding. Retain these in the broader pacing results. Test focus changes separately from continuous gameplay. DXGI and capture disagree in both directions, so do not add the tied counts to the capture rate or infer panel output.

## Background presentation

The Windows capture analyzer now reports submission rate and missing original and supplemental markers over the same independent capture endpoints. It reports signed delays from submission to capture, including p95, and counts missing markers across the longest gap. A marker absent from independent captures cannot establish a dropped presentation.

A silent Disc 2 pursuit replay kept the 2560 by 1440 borderless window behind the active application. Windows Graphics Capture sampled the game window only. It checked the center marker and hashed a 224 by 128 crop excluding that marker. This differs from the earlier [desktop measurement](#visible-scripted-aim). The primary mode was 165.003 Hz. A separate four-second DXGI vertical blank probe averaged 78.73 waits/s on the primary and 74.83 on the secondary while the desktop was in use. Neither that probe nor a background capture establishes foreground scanout.

The first 6.970 seconds of window capture contained 515 independent timestamps spanning 1,029 submissions. The sampled picture changed 73.741 times/s while the compositor submitted 147.498 frames/s. The longest gap measured 50.676 ms between two adjacent submitted markers 18.276 ms apart. Thirteen of fourteen surface probes reported active G-SYNC. A slowdown included a 721 ms gap between observed extra poses. Over the 720-field gameplay sample, speed averaged 99.002% with a half-second low of 71.127%.

A diagnostic build set the DXGI device queue limit to one and verified it by readback. During a second background sample the foreground window changed. Capture reached 89.841 picture changes/s, with intervals clustered around 13.4, 6.1 and 12.1 ms. The submission-to-capture median changed from 17.126 to 16.545 ms and p95 from 25.828 to 25.591 ms. Across the full runs, optional Present calls returning busy increased from 7 to 164. Over the same 720 fields, submissions fell from 150.011 to 144.014/s. Both trials matched all 1,951 original intervals and 1,440 gameplay polls. The different foreground conditions preclude a causal comparison. The trial limit was removed.

For originals 1650 through 1899 in the first run, the compositor submitted 164.753 frames/s at 99.951% guest speed while the sampled picture changed 74.888 times/s. All eight surface probes reported active. The current driver's active flag therefore cannot verify frame delivery by itself. A focused, unobstructed run remains necessary.

## Audio timing comparison

The private pacing checker accepts `--audio-offsets` with `--cadence-control`. It compares process-loopback RMS levels in 10 ms packets at 48 kHz. Each comparison starts at matched original submissions at least three guest seconds apart. The middle 2.5 seconds are compared over shifts of up to 250 ms either way. Positive offsets mean later sound in the preview relative to submission. A search-edge peak, correlation below 0.8 or a competing match at least 50 ms away within 0.1 of the best correlation yields no estimate. These are diagnostic thresholds. Packet continuity checks still apply. This measures relative changes in the mixed audio, without isolating speech or measuring physical display latency.

A hidden Windows Disc 2 pursuit run used the latest repeated-copy workers, the original game clock, Vulkan 1x, a 165 Hz target and an isolated 1% Cubeb profile. It matched 1,951 source intervals and 1,440 post-cut gameplay polls against an originals-only run. It drained three streams, including the gameplay opening and both sides of the cutscene. Overall speed was 99.832% with a half-second low of 86.573%. The 720-field gameplay section reached 163.002 submissions/s at 100.106% speed with a 6.564 ms p99 and an 18.196 ms maximum gap.

The preview and first control both failed strict full recording and shutdown checks. Each had one gap before the final stream started and one overlapping stop. The last signals ended 114.0 and 147.3 ms before stop respectively. Between first and last signal, 4,276 preview packets and 4,248 control packets had zero timestamp error. Twelve of thirteen comparison windows produced estimates, with a median of about +24 ms. The first window after restore measured +48 ms, and the other accepted windows ranged from +24 to +30 ms.

A second originals-only run of the same build matched the preview's source intervals and polls. Four of thirteen windows gave estimates against this control, with a median of +9.5 ms. Comparing the two controls produced six estimates with a median of -7.3 ms for the first relative to the second. The estimates vary with the control and are limited by packet resolution. No fixed audio correction was applied. Dialogue sync remains unverified.

## Repeated cutscene copies

In the Disc 2 pursuit, some display intervals contain several draws to one framebuffer. Replacing the animation history after every draw gave the final render only the last part of the motion to work with. The preview now identifies packets where all copies match the displayed buffer at the same presentation tick. For those cutscene packets the replay workers clear scratch data after each draw and advance joint history only on the last copy. Different targets, a unique selected copy, missing history and count mismatches retain the previous behavior.

A trial using packet counts alone improved motion but assumed the final copy was displayed. The guarded Windows run confirmed only 42 of the 47 multi-copy packets. Original 1479 explicitly selected its first copy. The guarded run kept all 118 sampled originals byte-identical to the earlier preview. Across the two matched groups near 1190, mean RGB changes at the three steps went from 0.830, 0.128 and 0.129 to 0.776, 0.187 and 0.184. The first step remains larger. All 35 complete groups favored forward pose order. Second-worker output also varied outside this section, so differences between runs cannot all be attributed to history.

The 165 Hz offscreen schedule matched 1,951 original intervals. The full sample ran at 99.903% speed with a half-second low of 92.311%. The 720-field gameplay sample matched 1,440 polls at 100.079% speed with 162.251 submissions/s, 9.570 ms p99 and 24.429 ms maximum spacing.

At 120 Hz, the two steps around the midpoint went from 0.801 and 0.162 to 0.735 and 0.272 across five matched samples near 1190. All 52 common midpoints outside the multi-copy section matched the earlier 120 Hz run byte for byte. All 35 comparable groups passed both cross-schedule [midpoint checks](#partial-joint-history). The 120 Hz run also matched 1,951 source intervals and 1,440 gameplay polls. Gameplay reached 118.086 submissions/s at 100.144% speed with 16.664 ms p99 and 16.899 ms maximum spacing. Both schedules used silent offscreen Vulkan and D3D11 tests. Physical presentation and audio remain separate checks.

## Partial joint history

The preview discarded all previous transforms whenever a model drew fewer joints than its declared count. During the Disc 2 pursuit, some nine-joint models used only five or eight. The private replay workers now retain the preceding draw's observed joints. Conflicting tables or conflicting transforms still invalidate the model, and unseen, stale or discontinuous joints still use the source pose. The workers also use the [confirmed buffer exchange](#cutscene-display-order) check. Neither option changes the regular player.

To isolate history coverage, two silent 165 Hz offscreen runs requested the first pose at 0.001 of an interval. In four matched samples near original 790, mean absolute RGB error against the preceding original fell from 0.880 to 0.128. Near 1750 it fell from 1.147 to 0.156 across three samples. These diagnostic fractions are separate from normal playback.

At ordinary thirds, average RGB changes from original to first pose, between poses and from second pose to original were 0.976, 0.133 and 0.152 near 790 before retaining partial history. They became 0.583, 0.493 and 0.526 across the same four intervals. Four near 970 changed from 0.423, 0.146 and 0.163 to 0.334, 0.301 and 0.330. These measurements average 4x4 pixel blocks. Two intervals near 1190 still showed an uneven 0.830, 0.128 and 0.129 across multiple copies. Pixel changes alone cannot establish visual continuity.

Nine matched gameplay intervals improved from 1.284, 0.366 and 0.372 to 0.895, 0.748 and 0.752. All 118 common originals were byte-identical. All 37 complete groups in the new run scored better in forward than reverse order. The 165 Hz schedule matched 1,951 source intervals, including 720 gameplay fields after the cut with 1,440 matching polls. Gameplay reached 162.590 submissions/s at 100.093% speed with 8.185 ms p99 and 18.414 ms maximum gaps. The full sample ran at 99.877% with a half-second low of 90.052%. A separate interrupted diagnostic had no complete pacing trace and is excluded.

An offscreen 120 Hz target override used one worker with the private launcher defaults. It matched the same 1,951 source intervals and 1,440 gameplay polls. Gameplay reached 118.664 submissions/s at 100.114% with a 16.888 ms maximum gap. All 118 common original images matched the 165 Hz run. In all 37 matched intervals the midpoint was closer to each third than the thirds were to one another. Its distance from each original was greater than that of the nearer third. This tests ordering across schedules without verifying monitor scanout, audio or all camera transitions.

## Cutscene display order

The silent Windows Disc 2 pursuit replay used Vulkan at 1x, two D3D11 workers and a paced offscreen compositor targeting 165 Hz. The diagnostic delayed capture until demo27b. With TSOB_QA_TRACE_DISPLAY_ORDER, all 665 consecutive pairs of single-copy packets between originals 517 and 1182 exchanged the presented and written framebuffer addresses. The copy in packet N appeared at N+1. After the multi-copy passage, all 250 remaining single-copy cutscene packets and all 865 gameplay packets wrote the buffer displayed at N.

The experimental worker setting TSOB_TEST_ALIGN_DISPLAY_COPY checks the next packet in the same stream before advancing a pose. It requires a reciprocal exchange of two native-size buffers. An unconfirmed exchange suppresses the extra image. The worker still executes the commands. Original presentation and guest timing are unchanged.

For the visual comparison, average RGB in 4x4 blocks and sum the mean absolute errors from the first extra image to the preceding original and from the second extra image to the current original. Compare that sum with the score using the current and following originals. Only include complete groups of five images. The uncorrected run favored the following interval in all 10 groups near 606, 790 and 970. All 11 gameplay groups near 1750, 1890 and 2140 favored their scheduled interval.

With the correction, 12 of 13 early groups favored their scheduled interval. At 791 the error was 1.101 versus 1.046 for the following interval. All 36 complete four-image groups across the route had lower full-resolution RGB error in forward order than with the two poses reversed. All 10 comparable first poses in the early section matched the preceding packet's first pose byte for byte. The second poses did not match across that shift. Their phase depends on the display budget. The 21 original and 37 supplemental gameplay images common to both runs matched byte for byte.

Both runs matched 1,951 source intervals against the original-only control and 1,440 input and state polls after the cut. Between originals 548 and 1182 the corrected run submitted 1,071 extras versus 1,041 before. The corrected 720-field gameplay sample ran at 100.117% speed with 162.591 submissions/s, 6.656 ms p99 and 24.052 ms maximum spacing. The full route reached 99.917% speed with an 89.089% low over half a second. Keep this opt-in pending further phase and transition checks. The similarity scores measure pixel proximity and cannot establish perceived smoothness or physical scanout.

## Late cutscene start

When the preview misses the short gameplay opening before the Disc 2 pursuit, it can now start recording in demo27b. The first snapshot still requires fresh indexed geometry, continuous camera history, normal speed and ready workers. Other cutscenes retain their earlier rules.

The [missed opening](#severe-slowdown) had no supplemental frames between ticks 139439953224 and 148366971324. A diagnostic replay that deliberately delayed recording and enabled cutscene startup produced 1,475 extra submissions there. All 1,010 source intervals matched the originals-only control.

The rebuilt Windows preview repeated the delayed opening without the cutscene startup override. It began recording at original 517, produced 1,471 extra submissions in the same cutscene interval and ran at 99.997% speed there. The full route matched 1,951 original intervals. The 720-field gameplay sample after the cut matched all 1,440 polls at 100.059% speed and 162.922 submissions/s, with a 6.587 ms p99 gap. Both workers finished the replacement stream. All 2,347 originals drained with zero interpreter fallback. Both tests were silent and hidden. They do not establish visual accuracy or dialogue synchronization.

## Surface check

A later 2560 by 1440 borderless Mantis run reported an active G-SYNC surface on all 36 NVAPI samples. Windows never reported the compositor as foreground in 319 samples after restore, and the initial window center check failed. This establishes driver activation only. Actual foreground variable-refresh pacing remains unverified. A producer build was running concurrently.

The 720-field sample reached 159.175 submissions/s at 100.005% speed with a 12.673 ms p99 gap. All 1,440 gameplay polls matched. Both workers consumed 742 packets and exited before another snapshot. The inactive drain check accepts an optional supervisor record only for the matching lane and untouched second ring. It still requires the first recording to drain in full.

## Severe slowdown

The private preview can now stop optional gameplay recording on the same original that triggers the severe speed hold. It requires eight consecutive late NTSC fields in the current segment, each below 80% speed, with the other seven below 55% on average after discarding the worst delay. Ordinary holds still use the recovery probe. The shared schedule format, game clock and original draws are unchanged.

A native replay of producer timestamps from 87 traces found two severe entries. One occurred during an established recording. In that Disc 2 run the new decision came at original 1788 instead of 1796, avoiding a further eight fields of recording over 177.905 ms of observed wall time. This measures decision timing only. The actual time saved under equivalent load is unknown.

A silent Windows run with the rebuilt producer matched all 1,951 original intervals and 1,440 post-cut gameplay polls. It drained all 2,358 originals and exited with zero interpreter fallback. No severe entry occurred. Recording missed the opening and began at original 1533 after the cutscene. The post-cut window reached 154.846 submissions/s at 99.989% game speed. The cutscene stayed at original cadence.

## Pursuit audio

Two Windows Disc 2 preview runs matched an originals-only control at every one of 1,951 source intervals through the real-time cutscene and all 1,440 polls over the following 720 gameplay fields. These were hidden 2560 by 1440 targets at 165.003 Hz with Vulkan 1x and 1% Cubeb volume. The control disabled room-triggered recording. All runs include a 3.570 s interval in the guest timeline at tick 148366971324. The overall submission rate includes that interval.

| Run | Overall speed | Gameplay speed | Gameplay submissions/s | Gameplay p99 gap | Continuous signal packets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Originals only | 99.685% | 100.138% | 60.001 | 18.458 ms | 4,259 |
| High refresh | 99.937% | 100.243% | 162.750 | 12.064 ms | 4,262 |
| High refresh repeat | 98.457% | 96.376% | 108.050 | 30.254 ms | 4,305 |

In all three runs, packet timestamps were continuous from first to last signal. The full loopback checks still failed before the final audio stream and across its stop call. Audio continuity does not establish dialogue synchronization. The repeat slowed to 61.9% over its worst half second and retired recording before shutdown. Sustained playback under load remains open.

The current worker reports consumed packets without the older reader release message. Hidden runs now read each worker's final retired packet index from shared memory after a clean process exit. The stream checker requires the exact lane, generation, packet count and retirement index. It still rejects a worker waiting on an unused replacement stream as evidence of recording through shutdown.

A silent repeat passed the full stream check across four recordings. Both workers consumed 873 packets in the fourth stream and retired packet 872. All 2,358 originals drained, with zero interpreter fallback. The 1,951 source intervals and 1,440 gameplay polls matched. The gameplay window reached 159.086 submissions/s at 100.181% speed with an 18.163 ms p99 gap.

## Combat audio

Two hidden Windows runs used the USA revision 0 Mantis checkpoint, 1x Vulkan, a 2560 by 1440 borderless target, 165.003 Hz scheduling and Cubeb at 1% volume in separate test profiles. The control used the same preview producer with recording deferred and no supplemental submissions. Over 720 fields, all original timestamps and 1,440 gameplay polls matched, including five health changes. Both runs reached 99.999% game speed.

| Run | Submissions/s | Combat packets | Packets from first to last signal | Gap before final stream | Gap relative to stop request |
| --- | ---: | ---: | ---: | ---: | ---: |
| High refresh | 158.593 | 1,206 | 1,761 | 9.732 ms | -6.838 to +2.073 ms |
| Originals only | 59.909 | 1,207 | 1,777 | 15.277 ms | -8.804 to +1.765 ms |

The 48 kHz process loopback showed zero packet timestamp error between first and last signal, including intervening silence. The last signal ended 76.838 and 98.804 ms before stop respectively. Both full recordings still fail the strict audio check. Each had one timing gap before the final stream started and one overlapping shutdown. The checker now counts all faults by phase so a startup gap cannot hide a later one. These measurements do not identify the cause of the gaps or establish dialogue synchronization or audible quality.

## Borderless output

The private Windows preview now honors the existing fullscreen setting on the primary monitor. Explicit windowed and borderless choices override Automatic. Big Picture selects borderless under Automatic. Only the display process receives this choice. Showing the play window no longer tries to open a missing diagnostic filename.

On the 2560 by 1440 primary display at 165.003 Hz, both the hidden and visible tests created a borderless client and swap target matching the desktop. The producer ran Vulkan at 1x. The hidden Mantis run matched the 720-field reference and both worker drains at 99.996% game speed and 159.177 submissions/s.

A separate silent visible run used the normal display window, tracing and a supervised producer. The center of the monitor hit the game window. The harness hid it on input and requested a clean stop. All 558 originals drained, 415 supplemental frames were submitted and the game reported zero interpreter fallback. Over originals 289 through 529, the original cadence and all 480 polls matched the reference at 100.017% speed, 151.273 submissions/s and an 18.334 ms p99 submission gap.

DXGI frame statistics and media statistics both recorded every Present ID from 565 through 896 over 2.018 seconds. That is 331 advances over 333 refresh intervals, or 164.01 updates/s. These IDs measure display delivery, not pixel uniqueness. Across the wider four-second interval two IDs were unobserved. All 20 NVAPI surface samples reported inactive G-SYNC. The driver reported a capable display with VRR neither requested nor enabled, and the compositor stayed on fixed refresh. Foreground focus was not established. Active VRR, longer visible pacing, secondary display selection and audible playback remain unverified for this preview.

## Combat timing

Two Windows USA revision 0 Mantis checkpoint runs used Vulkan 1x, two D3D11 workers and a hidden 165.003 Hz compositor. Other processes used a median 4.12% and 3.58% of Windows 3D engine time during combat. Both runs used tracing. The first omitted the worker pixel audit to exercise the visible worker path. The second retained it. Run order and timing varied, so the difference cannot establish the cost of the audit.

| Worker audit | Game speed | Submissions/s | p99 gap | Slowest half second | Speed guard holds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Off | 99.805% | 150.547 | 18.19 ms | 87.35% | 48 fields |
| On | 99.993% | 159.757 | 17.81 ms | 91.50% | 0 fields |

The same 720 fields in both runs matched the original-only control across all 1,440 polls, including five health changes, 786 actor states and 432 camera states. The controller remained centered. The slowest windows began at originals 330 and 331, about half a second after recording started. The last 560 fields averaged 163.29 and 164.68 submissions/s. Both sessions drained all 1,317 originals with zero interpreter fallback. Each worker consumed 742 packets from originals 301 through 1042 before gameplay became inactive at 1043.

Use the following check for a single recording that retires before shutdown. Leave out `--inactive-drain` for the standard replacement-through-shutdown test.

```powershell
python scripts/check_preview_pacing.py $run 46310316624 52148148624 --guest-ticks --original-step 8108100 --nonblocking-poses --streams --inactive-drain --cadence-control $control --poll-control $control
```

This window excludes the restore itself and the later switch to double-field cadence. Startup slowdown remains measurable. Visible frame delivery, variable refresh and audio timing require separate checks.

## Visible rendering

Visible preview workers now skip the synchronous D3D11 staging copy, CPU map and pixel digest used by hidden diagnostics. The compositor also skips CPU pixel hashing when neither tracing nor the optional duplicate check needs it. Shared texture rendering and pacing decisions are unchanged.

An earlier 1x Mantis trace contained six diagnostic digests across 536 supplemental submissions, including two workers reading back at once at sequences 498 and 830. Those six 512 by 448 RGBA images account for 5.25 MiB of pixel scans. Hidden runs retain the audits. Windows Release compilation, the display bus test and worker launch checks passed. A visible comparison under light GPU load is still needed to measure the effect on pacing. This change does not address slowdowns when no extra frames are rendered.

## Windows package

The private dev.650 Windows stage passed all 10,707 file hashes. Its launcher booted the packaged high-refresh runtime and the standard runtime in separate profiles using existing prepared USA revision 0 data. These were headless Vulkan 1x checkpoint tests. Fresh disc setup, visible presentation and VRR remain unverified for this package.

At 165.003 Hz with two replay workers, the first Mantis run drained all 1,310 originals. All 1,052 common original timestamps and 2,102 controller and state samples matched the reference. Over 720 consecutive field intervals the game ran at 67.0% speed with 40.16 submissions/s, a 42.29 ms p99 gap and no supplemental frames. The standard runtime averaged about 79.7% speed from status samples over approximately the same span. Both runs exited cleanly with zero interpreter fallback and zero failed code revalidation. Median device utilization was 100% in both runs. A short Windows 3D engine sample during standard gameplay attributed roughly 89 to 93% to other processes.

A repeat preview run matched the same reference, drained 1,317 originals and measured 66.7% speed with no supplemental frames over the same interval. Across 51 samples during the fight, median Windows 3D engine usage was 91.16% for other processes, 1.62% for the producer, 0.13% for the compositor and 0% for the workers. These are per-process running-time counters. They do not measure time waiting for the GPU. Load varied, so the speed difference cannot isolate preview overhead. Repeat under light load before assessing sustained combat performance.

## Combat pressure

The private preview can now stop recording optional poses after eight consecutive 59.94 Hz intervals at stream startup. At least seven must run below 80% speed, and the eight must average below 75% even after removing the worst excess delay. Other cases retain the longer decision window. Mixed cadence, isolated hitches and resets have native regression coverage. Original rendering and the game clock continue through retirement.

A Windows native comparison replayed 52 recorded stream openings through both guards. Six severely overloaded Mantis openings retired at field eight instead of 16. The other 46 decisions agreed. The comparison uses the same timestamps for both guards, so it cannot measure performance after retiring early.

In a live hidden 165.003 Hz Mantis run, recording started at original 421. All eight intervals ran below 80%, with 73.8% speed after discounting the worst excess. Recording stopped at 429. The next eight intervals averaged 104.5% with the same adjustment during catch-up. Both controller port changes succeeded. All three streams drained (16, 8 and 161 packets), and the game shut down with zero interpreter fallback. The overall restored segment ran at 91.2% with only 222 supplemental submissions. Sustained high refresh in combat remains unverified.

Waiting for both workers to initialize before restoring did not prevent slow starts. A separate overloaded run showed 100% system GPU usage in one sample, averaged 44.1% game speed and made no supplemental submissions. All 1,052 common original timestamps and 2,102 input/state samples matched the original-rendering reference. Guest timing agreement does not imply real-time playback. Host load varied between runs, preventing a comparable throughput estimate.

## Mantis input

In the Windows high-refresh preview, press **F2** or click **both sticks together** on the active XInput controller to move the controller from virtual port 1 to port 4. Repeat to return to port 1. The window title indicates port 4 after the game acknowledges the change. The shortcut is always available while the preview has focus.

The preview owns its input window. It now passes a pending request to the game thread separately from the packed controller state. The existing Twin Snakes serial interface handles hotplug and the physical input mapping. A held chord on focus gain or controller change must be released before it can switch ports. The preview avoids polling the same chord twice. The standard release is unchanged.

In a hidden Disc 1 active Mantis run, the private harness injected two requests and stick movements through these mappings. The game reported ports 4 and 1 in order. The controller trace showed 126 downward stick samples on port 4 and 121 upward samples after returning to port 1. The producer drained 1,316 originals with zero interpreter fallback and zero failed code checks. The Windows native test covers press edges, controller changes, pending requests and acknowledgements. Physical keys, a real gamepad, title feedback and combat damage were not verified in this run.

Combat remains a performance concern. Before the input change, one-worker 120 Hz and two-worker 165 Hz runs matched all 1,067 common original timestamps and 2,132 polls against an originals-only run. All three showed a two-field interval after tick 52188689124. The two-worker run retired recording four times and the one-worker run twice. Even the originals-only comparison suffered slowdowns under varying host load. The port-switch test subsequently held back nearly all additional frames after two slow capture starts. This validates input during fallback only. The fight still needs a sustained high-refresh test.

## Refresh schedules

Windows hidden preview runs used a private test harness to supply 120/1 and 144/1 to launcher refresh selection. The desktop stayed at 165.003 Hz. These measurements cover timer scheduling and accepted compositor submissions. Physical delivery at the requested rates remains open. The 1x Vulkan producer used deterministic scheduling, Windows audio at 2% and one midpoint worker at 120 Hz or two workers at 144 Hz.

| 720 gameplay intervals | Target Hz | Speed | Submissions/s | p99 gap ms | Max gap ms | Planned slots | Accepted extras | Busy drops |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Heliport | 120 | 100.014% | 119.832 | 8.599 | 16.669 | 1442 | 720 | 0 |
| Heliport | 144 | 100.002% | 143.836 | 7.243 | 14.130 | 1730 | 1008 | 2 |
| Pursuit after cut | 120 | 100.146% | 118.917 | 8.803 | 16.851 | 1440 | 707 | 0 |
| Pursuit after cut | 144 | 100.071% | 142.334 | 7.804 | 20.938 | 1729 | 989 | 5 |

Both Heliport traces matched the 165 Hz reference for 1,075 original timestamps and 2,146 input/state records. Both pursuit traces matched 1,951 intervals and 4,168 records across the transition. The earlier 120 Hz poll divergence did not recur. All workers drained and interpreter fallback remained zero. The selected audio windows had zero packet timing error. Full capture still flagged pre-playback gaps. Only the 120 Hz Heliport recording covered the entire backend playback interval. The others missed the final 2.829 to 7.125 ms in silence.

The pacing checker now groups accepted extras by scheduled interval size and rejects overbooking. All 18 sampled traces passed this accounting check, including pressure and timer trials. A three-slot interval at 120 Hz can have one unfilled slot even when the sole worker submits successfully.

### Deadline timer comparison

Kept the 300 microsecond margin. In separate silent Heliport comparisons, shortening it to 150 reduced compositor cycles per guest second from 307.11 to 293.56 million at 120 Hz and from 352.28 to 349.50 million at 144 Hz. The p99 gaps grew by 0.132 and 0.140 ms respectively. Total process cycles rose in both samples. The 165 Hz comparison was confounded by a game-speed retirement at original 985 in the baseline. The next original arrived 17.725 ms later and recording restarted at 1061. Both workers drained. This does not resolve the prior 309 ms hitch. All six runs matched 1,058 common original timestamps and 2,112 polls.

## Replay recovery

The private Windows launcher now shares the compositor's generation-specific manual-reset event. The producer signals it before draining, skipping a synchronous file write and rename. The launcher waits up to 30 ms on the event in place of periodically checking for a file. Reader readiness and lost-worker handling still gate the next capture. Legacy standalone probes keep the file handoff.

At the Heliport, three consecutive checkpoint reloads reconnected both workers on generations 2 through 4. The first original after retirement still took 127.8 to 129.6 ms, comparable to 126.2 to 132.7 ms with marker writing enabled. The launcher gained the timed event wait after this test.

For a separate test, the hidden Vulkan producer, both replay workers and the compositor shared one logical CPU for two 2.4-second bursts. Three full queues triggered restarts. All 1,369 accepted packets drained across four streams with no failures. The next original arrived after 16.920, 16.592 and 16.684 ms. At originals 1300 to 1750 the preview recovered to 163.671 submissions/s at 100.000% guest speed with a 6.690 ms p99 gap. The file-based launcher comparison had four retirements and 8.617 to 38.284 ms gaps. Both matched the earlier Heliport run across 1,075 original timestamps and 2,146 input/state records. This small sample cannot establish a general speedup.

The original [309 ms hitch](#preview-audio) was a 311 ms source gap immediately after game-speed retirement at original 793. The compositor returned from Present in 211 microseconds on the next original. Queue saturation exercises the same restart notification but a different retirement trigger. The game-speed stall remains unresolved.

## Preview audio

The private producer uses Cubeb behind the compositor. The visible launch path no longer forces the probe's 1% volume or writes that override into the player profile. Windows tests exercised this audio path with hidden windows and isolated profiles. Doubling the setting from 1% to 2% doubled process-loopback peak amplitude from 74 to 148 at the Heliport and from 328 to 656 on Disc 2. A zero-volume Heliport run stayed at the noise floor. Both settings survived shutdown.

At 165.003 Hz, 1x Vulkan with two replay workers, these 720-interval gameplay samples measured compositor submissions. The initial probe predates the volume change.

| Checkpoint | Speed | Submissions/s | p99 gap ms | Max gap ms |
| --- | ---: | ---: | ---: | ---: |
| Disc 1 Heliport initial probe | 95.943% | 107.821 | 24.245 | 309.132 |
| Disc 1 Heliport 2% | 100.008% | 165.000 | 6.411 | 7.062 |
| Disc 1 Heliport muted | 100.002% | 165.006 | 6.367 | 6.686 |
| Disc 2 pursuit 2% | 100.078% | 162.840 | 6.986 | 24.428 |

All three Heliport runs matched 1,075 original timestamps and 2,146 input/state records. The first dropped supplemental rendering under pressure for 6.09 seconds. The cause of the stall remains open. Both pursuit audio runs matched the deterministic silent reference across 1,951 original intervals and 4,168 input/state records through gameplay reentry.

The 2% runs had zero packet timestamp error from first to last signal, including intervening silence (1,792 Heliport packets and 4,260 pursuit packets at 48 kHz). Full recordings failed the strict check before playback. Coverage also fell short of the backend stop request by 1.373 and 3.448 ms respectively, after signal ended. The checker retains both failures. Packet continuity alone cannot establish lip sync, audible quality or visible presentation. The preview remains outside the stable build.

## Visible scripted aim

On the 165.003 Hz primary monitor, Windows Graphics Capture observed the private two-worker preview during [Disc 2 scripted aim](#disc-2-scripted-aim). The 2560x1440 borderless test used a 1x Vulkan producer and a Direct3D 11 compositor. Over 6.170 seconds, 1,001 independent timestamps spanned 1,007 submitted markers. The sampled picture changed 162.083 times/s at 99.977% guest speed. The 95th percentile gap was 6.062 ms and the longest was 12.124 ms. Of 633 supplemental markers, 624 had comparable neighboring originals. All 624 sampled hashes differed from both neighbors and were unique within their gap. This measures desktop delivery in one gameplay segment. It cannot establish full-frame accuracy, panel scanout or latency.

The analyzer now pairs a successful Present with the surface probe across the output identification row. All 12 in-range probes reported inactive G-SYNC. A separate run without capture recorded 13 visible probes in 6.49 seconds. All reported a capable but inactive surface without foreground focus. Both runs used synchronized presentation. Foreground VRR remains unverified.

The no-capture run matched all 1,899 original intervals through the cut and all 1,440 scripted polls. Audio passed through the last signal but the shutdown check flagged a 4.074 ms packet timing error in the quiet tail. The workers and compositor stopped within 478 ms.

## Windows presentation fallback

The private compositor now uses the project's DXGI tearing query, swap chain creation and Present helpers. Native fault tests exercise both unsupported and invalid-call responses. A rejected VRR configuration gets one synchronized retry. The retry keeps the frame latency flag at creation and nonblocking behavior for supplemental draws. Device loss and GPU backpressure do not trigger a mode switch.

The hidden two-worker 165.003 Hz run accepted the tearing-capable chain and stayed synchronized. Across the run, 5,207 presents succeeded and five optional draws returned busy. The run matched all 1,899 original intervals through the cut and all 1,440 gameplay polls. Scripted aim averaged 162.836 submissions/s at 100.080% game speed with a 6.559 ms 99th percentile gap and a 27.237 ms maximum. At the cut into gameplay, the 3.569631 s gap between submissions 1479 and 1480 matched a 3.570233 s source interval. Both workers drained. Shutdown took 543 ms and loopback timing failed by 4.431 ms in the quiet tail after the last signal. Driver rejection was simulated only in tests.

## Local Play integration

The Windows source checkout accepts `--high-refresh-preview` for a single Play session. It needs a verified USA revision 0 pair, native 640x528, Auto or Vulkan and no temporal preview. Stage the compatible private producer as `moderngekko-run.exe`, its dependencies and Sys directory, `worker.exe`, the generic `worker-shaders` directory and `tsob-compositor.exe` under the runtime's `preview` directory. These components are not bundled in the stable download.

The launcher checks prepared files before startup and selects the worker count from the monitor refresh fraction. Unsupported settings, missing components or a failed compositor startup return to the ordinary launch path before the game starts. After startup the launcher never retries the game. Closing the compositor requests a normal game stop. The hybrid producer uses revision-specific JIT routing and captures presented framebuffers. Neither option changes the saved configuration.

A hidden Windows Disc 2 run through Play matched all 1,899 reference intervals through the cut and 1,440 gameplay polls. The 720-field sample starting at tick 150102104724 reached 163.002 submissions/s at 100.236% guest speed on a 165.003 Hz schedule. The 99th percentile submission gap was 6.602 ms, with a 30.331 ms outlier. The producer drained all 2,348 originals and exited with zero interpreter fallback and zero failed code checks. This was a single silent checkpoint run. It does not validate visible output, VRR, audio or sustained performance under load.

## Recovery during host stalls

In the 163.002 submissions/s run, a 46.100 ms gap between producer timestamps stretched one 8,108,100-tick field over six refresh slots. The first pose missed slot 2. The second reached slot 5 on retry, leaving 30.331 ms between submissions. The compositor now allows the first pose to use slot 3 if still available. It checks the remaining time against slot 4 before submission. No original deadline moves. This is restricted to two workers, a continuous room and camera, one normal field and an unrestricted producer plan.

A hidden repeat matched 1,899 intervals and 1,440 polls at 100.070% speed and 155.014 submissions/s. It had no first-pose retries. A five-slot interval still had a 30.301 ms gap. There is no free slot between poses 2 and 3 in that case.

A separate test build forced six slots and withheld the first pose until retry. All 11 retries submitted before the second pose, followed by the original in order. This tests the recovery path only. Before the first forced delay at sequence 1,591, the producer repeated the field at tick 150150753324 (sequence 1,486). Twelve poll timestamps and one actor hash differed from the reference. All polls after index 31 matched. The run failed the full cadence check and provides no evidence of a general performance gain.

The final unmodified Windows build repeated the hidden checkpoint at 162.339 submissions/s and 100.162% guest speed. All 1,899 original intervals and 1,440 polls matched. The 720-field sample had a 7.302 ms 99th percentile submission gap and an 18.599 ms maximum. No first-pose retry triggered in this run.

## Release runtime

The preview producer and replay worker linked against the Windows x64 v0.1.3 runtime libraries. The configured runtime executable SHA-256 matched the 6728722 release receipt. Both builds include the release patches for their replacement files. The producer uses the standard profile JIT routing. Worker transform processing now reads the validity byte used by deterministic FIFO preprocessing and copies valid data into aligned storage.

With ordinary FIFO scheduling, one run missed the first post-cut original and diverged during gameplay. A second run matched the 1,440 post-cut polls but differed earlier in the cutscene. Two tests with deterministic FIFO in isolated profiles then matched one another. A third run enabled it only through the opt-in preview producer, leaving GPUDeterminismMode set to none on disk. This selects the runtime's existing CPU/GPU synchronization mode in dual-core execution. The standard runtime is unchanged.

| Disc 2 test | Gameplay speed | Submissions/s | P99 gap (ms) | Maximum gap (ms) |
| --- | ---: | ---: | ---: | ---: |
| Isolated profile A | 100.125% | 161.758 | 12.047 | 24.419 |
| Isolated profile B | 100.097% | 162.420 | 11.852 | 24.228 |
| Preview launcher | 100.081% | 162.416 | 11.945 | 24.221 |

All three traces agreed exactly on the 1,951 original intervals and 4,168 common polls including guest timestamps. Against the earlier original-frame reference, every original, input and sampled state matched. Before the gameplay window 706 poll timestamps differed by at most 185 guest ticks. All 1,440 gameplay polls matched exactly. The launcher run reported 19,929,575 JIT entries, zero interpreter fallback and no failed code verification. Both replay workers drained 865 packets.

Windows selected 165.003 Hz with a hidden 1x Vulkan producer and Direct3D 11 compositor. The table covers 720 gameplay intervals. Over the full route the launcher run reached 99.920% speed but the slowest half-second fell to 93.857%. The transition hitch remains. Repeat on other checkpoints and verify visible output and audio before release. These are submissions, not measured monitor refreshes.

## Recorder build

Both [producer](BUILDING.md#preview-producer-objects) and [worker](BUILDING.md#preview-worker-objects) linked on Windows using their own freshly compiled replacements and the configured runtime libraries. No legacy preview objects were supplied. The recorder now uses the same display queue, bootstrap layout and capture limits as the worker. It checks mapped memory and shadow bounds before deferred reads. The standard runtime and launcher package are unchanged.

In a hidden, silent Disc 2 test the launcher selected 165.003 Hz with a 1x Vulkan producer and two D3D11 replay workers. The existing compositor and shader seed were reused. The run submitted all 2,353 originals in order and 3,161 supplemental images. Both workers drained 864 packets. The hybrid execution path reported zero interpreter fallback steps and no failed code verification.

- All 1,951 original intervals after restore matched the reference. Input, health, player and actor and camera hashes matched over 4,168 common polls. Fourteen pre-gameplay poll timestamps differed by up to 83 guest ticks.
- All 1,440 post-cut polls matched exactly. The 720 gameplay intervals measured 100.075% guest speed, 161.509 submissions/s, 12.125 ms p99 and 24.243 ms maximum gap.

This earlier configured runtime predates the EFB readback interface and title controls used in the [release runtime](#release-runtime). The [restore differences](#command-capture) and [transition wait](#transition-readback) remain open. This run did not test visible delivery, variable refresh or audio.

## Original transfer

The Windows preview builds the pixel pipeline from pinned sources. At this stage only the recorder still required a private object. The Vulkan producer verifies the adapter, imports the six shared textures and flushes the copy before signaling the display process. With no compatible free slot it reads the source rectangle through a reusable staging texture and publishes packed RGBA rows. The recorder still uses the synchronous publication interface.

- The hidden Disc 2 test submitted all 2,352 originals in order, with 2,351 GPU draws of originals and 3,149 supplemental submissions. Both workers drained 867 packets. All 1,951 reference intervals matched after restore. Across 4,168 common polls all inputs and state hashes matched, with 13 timestamps differing by at most 77 guest ticks before the gameplay sample.
- All 1,440 post-cut polls matched exactly. The 720 gameplay intervals measured 100.081% guest speed, 163.087 submissions/s, 6.513 ms p99 and 24.245 ms maximum gap. The hybrid runtime reported zero interpreter fallback and no failed code verification.
- Two offscreen Windows boots forced CPU transfer on frame 83 and frame 3 respectively. Each submitted 179 originals, including 178 GPU draws. Only the selected frame used CPU transfer and the next used GPU sharing. RGBA digests agreed across both runs at frames 0 through 5, 83 and 166.

These tests used 1x Vulkan with a D3D11 compositor. The private probes do not verify other adapters, visible delivery or a resolution change. The [readback hitch](#transition-readback) and intermittent [restore differences](#command-capture) remain open.

## Command capture

The private preview now builds the producer's opcode decoder and transform loader from pinned sources. The capture patch follows the indexed memory and display list range checks. It records commands before the source buffer changes and tracks position matrices per original copy. Supplemental pose calculations remain in the replay workers. At this stage two inputs were precompiled, the recorder and pixel pipeline commands.

For Disc 2 compare original timestamps from tick 136439956224 through 155939936724. Starting at 136861577424 misses the first 52 intervals after restore. Compare the reference controller trace from its first common poll at tick 136471214880 and check gameplay separately from 150102104724.

- The prior instrumented control first missed original tick 136512929124. Its actor hash first differed at zero-based poll 17 after restore, before the first replay recording. The long Vulkan wait near the return to gameplay cannot explain that earlier difference.
- The first rebuilt run missed original tick 136464280524 before recording and later skipped one gameplay field. The 720-interval check rejected the double step. The repeat requested restore by guest time instead of presentation count. This is a change in test conditions, not evidence of a fix.
- The repeat matched 1,951 original intervals and all input, health, player, actor and camera values across 4,168 common polls. Eleven timestamps differed by up to 83 guest ticks before the gameplay window. All 1,440 post-cut polls matched exactly. The 720 intervals measured 100.070% game speed, 162.004 submissions/s, 12.120 ms p99 and 24.243 ms maximum gap. Both workers drained 866 packets. The hybrid run reported zero interpreter fallback and no failed code verification.

Both tests used hidden, silent 1x Vulkan on a 165.003 Hz desktop. Restore timing and the [readback wait](#transition-readback) remain separate issues. No stable runtime change.

## Transition readback

Private Disc 2 runs at 165.003 Hz, 1x Vulkan and two replay workers captured the return to gameplay. Original 1489 took 39.102 ms between fetches in the first trace. Graphics command decoding spent 32.543 ms inside a CPU slice lasting 35.848 ms. Those times overlap. A second trace measured 32.895 ms inside vkWaitForFences. The call stack led from FlushEFBCopies through WriteEFBCopyToRAM and the Vulkan staging texture. Keep guest writes intact. This locates the wait but does not identify which GPU workload or driver behavior delayed the fence.

The pacing report now includes largest_submission_gap. Its first and last fields identify enclosing originals, lane zero is the game image and lanes one and two are supplemental renders. source_us measures the time between those originals becoming available. For example, the control's largest source delay ended at 1489, but its worst submission gap followed that image.

| Replay GPU priority in test order | Peak fence wait (ms) | Peak source gap (ms) | Peak submission gap (ms) |
| --- | ---: | ---: | ---: |
| Normal | 32.895 | 39.924 | 24.053 |
| Lower | 21.691 | 28.569 | 18.352 |
| Lower | 30.711 | 39.142 | 24.200 |
| Normal | 30.773 | 38.460 | 24.172 |

Fence timing covered the transition only. Source and submission gaps cover 720 gameplay intervals. The private experiment requested DXGI priority -3 after packet zero and restored zero after packet 12 on replacement streams. The gain did not repeat, so the change was discarded.

The initial timing trace and first two rows matched 1,899 reference intervals through the cut and 1,440 gameplay polls. The third row differed by ten guest ticks at one poll with matching state. The final control had 1,900 intervals through the cut. All 720 post-cut intervals matched, but 233 actor and 832 camera hashes differed despite matching input and health. Exclude that run from performance conclusions. A repeat without temporary instrumentation matched the full reference at 100.089% speed and 162.755 submissions/s. The peak source gap was 36.730 ms at original 1490. This does not rule out intermittent timing drift.

## Vulkan submission

The isolated Windows producer now compiles 12 pinned runtime units and one local AVX2 helper. The six replacements cover hybrid execution, Vulkan device setup and submission, texture snapshots, presentation and texture capture. Only the helper gets the AVX2 compiler option. The shared texture path attaches the keyed mutex to the existing Vulkan submission chain. The recorder combines consecutive rows only when their stride matches and the complete range fits in RAM.

At this stage the four private inputs covered FIFO recording, opcode decoding, transform commands and pixel pipeline commands. This integration still uses the older preview runtime interface. Reconcile the current EFB readback and title controls patches before combining it with the standard runtime.

Both the six-object intermediate build and the four-object build matched all 1,899 original intervals and 1,440 scripted gameplay polls against the reference across the cut. The 720 intervals after the cut measured as follows.

| Private objects | Guest speed | Submissions/s | 99th percentile gap | Longest gap |
| --- | --- | --- | --- | --- |
| 6 | 100.081% | 163.087 | 6.569 ms | 24.233 ms |
| 4 | 100.093% | 162.337 | 6.791 ms | 30.049 ms |

The timing match supports the source migration. Both longest submission gaps occurred between originals 1488 and 1489 during the original-only transition. Source timestamps there were 40.906 and 48.259 ms apart respectively against a 16.683 ms guest step. Profile production of original 1489 before tuning supplemental draws.

These were silent, hidden runs at 1x on Windows with the primary monitor reporting 165.003 Hz. Submission rates do not count displayed pictures. The first run returned inactive for all 83 G-SYNC surface samples. Neither run validates foreground VRR, audio playback or a full playthrough. The hybrid runtime used its JIT with zero reported interpreter fallback steps.

## Producer integration

The [producer build](BUILDING.md#preview-producer-objects) initially compiled seven replacements from pinned sources. Ten private object files remained. The [replay worker](#live-replay-worker) already builds from source. Both use the standard runtime link inputs from a separate configured Windows build. These are integration results only.

Mixing the old graphics queue with the newer runtime crashed at FIFO initialization. Removing the old queue and related overrides allowed a checkpoint restore but the private texture writer crashed during process teardown. The updated producer calls the readback release function before destroying the graphics backend. The next run exited normally and matched all 1,899 original intervals and 1,440 gameplay polls. It only reached 59.971 submissions/s because the camera history was unavailable. The compositor correctly withheld extra poses.

Restoring camera sampling and model tags brought the same hidden Disc 2 test to 162.922 submissions/s at 100.099% speed over 720 fields (6.670 ms p99 and 24.370 ms maximum submission gap). All reference intervals and polls matched. Both workers consumed 866 originals in the final stream. The producer drained 2,352 originals with zero interpreter fallback and zero failed code checks.

The scripted build also compiled audio instrumentation and transform tracking. It matched all intervals and polls, drained 2,345 originals, reported zero interpreter fallback and failed code checks, and exited normally. Both workers consumed 860 originals on the final stream. It reached 161.839 submissions/s at 100.082% speed (12.179 ms p99 and 18.364 ms maximum gap). These runs used the synthetic 165.003 Hz target and DXGI-only nonblocking test setup described [below](#slower-display). They did not verify visible output, audible playback, physical input or VRR. The private visible preview still selects Cubeb at 1% volume. The first scripted build omitted the headless timing patch. Its automation status showed zero FPS while the compositor submitted frames.

Restoring the existing headless timing patch brought the original-frame status back to 59.93 FPS during gameplay. The rebuilt worker and producer together matched every reference interval and poll at 161.841 submissions/s and 100.096% game speed in the same synthetic test. The 99th percentile gap was 12.118 ms and the maximum was 18.578 ms. The producer drained 2,344 originals, both workers consumed 863 originals on the final stream and the launcher exited successfully. No interpreter fallback or failed code checks were recorded. The remaining private producer objects and the display and gameplay checks in the [roadmap](ROADMAP.md) still prevent a public high-refresh release.

## Slower display

The producer can keep planning at the original rate after a display change. On synchronized output the compositor now limits optional poses to the refreshes available between guest frames on the current monitor, reserving the original. It polls the configured rate on the existing display thread. A matching or faster monitor and nonblocking presentation retain the producer plan.

A hidden Windows test supplied a 165.003 Hz launcher target with a 59.978 Hz desktop. Both runs used the same source-built replay worker and private Vulkan producer. This simulates a stale target. Normal startup still excludes this desktop rate. The post-cut comparison uses original Present completion timestamps for ticks 150102104724 through 155939936724. Speed is guest elapsed time divided by wall time between the first and last available originals in that range.

Before the limit, only 699 of 721 originals were in the window. The first arrived at tick 150118320924. Speed was 92.189% and 116 original Present calls took at least 5 ms (13.626 ms maximum). The initial limit reached 100.001% with 719 originals and no such calls (0.117 ms maximum). Two original intervals still doubled. The initial test therefore failed strict cadence despite recovering average speed.

The revised build released unused poses immediately. The same test reached 100.002% with 720 originals, no original calls over 5 ms and a 0.165 ms maximum. The producer reported a repeated framebuffer at tick 150321023424. The interval doubled and the exact poll comparison failed despite unchanged controller values. The producer detects this when fetching the framebuffer before compositing. The cause remains open.

With the DXGI-only nonblocking test flag, the revised compositor matched all 1,899 intervals and 1,440 gameplay polls. The 720-field sample reached 162.089 submissions/s at 100.077% guest speed, with an 11.743 ms 99th percentile and 24.425 ms maximum gap. No physical monitor move, visible high-refresh output, audio or G-SYNC activation was tested.

## Live replay worker

The [Windows replay worker](BUILDING.md#preview-worker-objects) now links without prebuilt replay objects. Its live reader checks the sequence tag, command length, update order, type and payload size. An incomplete direct command returns failure to the shared playback loop instead of aborting the process. The worker still uses the configured runtime libraries. The separate game producer remains a private packaging dependency.

Windows reported 59.978 Hz and the normal launcher declined the preview. A hidden harness then supplied a 165.003 Hz target without changing the display. The fixed-refresh path reached 60.072 submissions/s at 92.218% guest speed over 720 fields. The producer retired captures under pressure. The original timeline differed from the reference despite matching all 1,440 post-cut polls. This forced configuration failed pacing and is outside the launcher selection.

The revised worker with shared update checks ran with the same synthetic target and the compositor's DXGI-only test flag. All 1,899 original intervals and 1,440 gameplay polls matched. The 720-field sample reached 162.925 submissions/s at 100.101% game speed, with a 6.478 ms 99th percentile and 24.443 ms maximum gap. The producer drained 2,348 originals with zero interpreter fallback and zero failed code checks. Both workers consumed 867 originals in the final stream. This exercises the nonblocking path only. It does not validate visible refresh, VRR, or audio. Neither override is part of normal Play.

## Texture transfer

The worker now compiles BP commands and the Direct3D 11 texture writer from source. At this stage FIFO playback still required a prebuilt replay object. The producer remains a separate packaging dependency. Both workers imported their texture sets in the initial hidden Windows run. All 1,899 original intervals and 1,440 input polls matched the Disc 2 reference. The 720-field sample reached 162.171 submissions/s at 100.096% game speed.

After checking every texture import before enabling transfers, the repeat matched all intervals and polls at 163.172 submissions/s and 100.091% game speed. The 99th percentile gap was 6.569 ms and the maximum was 18.237 ms. Both workers imported their textures and consumed 868 originals each on the final stream. The producer drained 2,353 originals with zero interpreter fallback or failed code checks. The native display bus test now checks release boundaries across two slot cycles and rejects invalid lanes and wrapped sequence numbers. Failed imports were not injected. The intermittent original repeat below did not recur in these two runs.

## Replay geometry

The [worker build](BUILDING.md#preview-worker-objects) compiles replay command decoding and transform history from pinned source. It no longer needs a custom recorder. This left FIFO playback, BP commands and the separate game producer to build from source. An older incremental video library retained prototype tracing code and caused duplicate decoder symbols. A separate runtime build linked successfully. Its 81 feature-level 10.0 shader payloads matched the prior seed byte for byte.

The first hidden Disc 2 run matched all 1,899 original intervals and 1,440 gameplay polls. The 720-field sample reached 162.088 submissions/s at 100.112% guest speed. After removing scene-specific address checks, the producer repeated an original at tick 150231834324. All controller values matched but the elapsed field count between two original images doubled and state hashes diverged. Both workers drained normally. This run failed the timing check.

Repeating the same binary matched all 1,899 intervals and 1,440 polls, with zero interpreter fallback and zero failed code checks. The same 720 fields reached 161.755 submissions/s at 100.094% speed (12.088 ms p99, 24.316 ms maximum gap). The one-field repeat is intermittent. Its cause remains open. These hidden tests measure submissions, not monitor scanout or visual quality.

## Standard runtime worker

The [private link](BUILDING.md#preview-worker-objects) now uses the runtime build's normal launcher, automation protocol, netplay session and runtime implementation. The worker uses the disc root for metadata only. Its boot path requires the live graphics request, a single root and the stream and mapping settings. The controller and disc swap stay with the game. At this stage five custom replay objects and the separate producer still needed source builds.

A first hidden Windows trial using the normal runtime matched 1,899 original intervals and 1,440 input polls. Over 720 post-cut fields it reached 162.337 submissions/s at 100.093% guest speed. The producer drained 2,350 originals and reported zero interpreter fallback and zero failed code checks.

The automated link with the dedicated live-only boot path drained 2,346 originals. Both workers completed normally. The sample reached 162.587 submissions/s at 100.102% speed, with a 6.612 ms 99th percentile and 18.408 ms maximum submission gap. All 1,899 intervals matched. The exact poll comparison failed at index 466, two guest ticks early (about 4.1 ns at 486 MHz). The other 1,439 timestamps and all recorded player, health, actor, camera and controller values matched. Separate launches with no live request and a malformed request both returned boot failure before gameplay.

## Worker graphics build

The separate D3D11 replay worker now builds device startup and shutdown from the locked dependency alongside the three boot objects. It uses the stock runtime core library with its controller implementation, shared backend, shader cache and Vulkan libraries. The tested link still required private entry, FIFO, opcode and draw objects. A trial removing the recorder failed with ten unresolved symbols. No producer, renderer executable, shader data or game files are included here.

A discarded build that replaced the shared graphics backend as well as Direct3D lost a worker with Windows status 0xC0000374 on three launches. The game continued on one worker, which masked the failure in the launcher's exit code. The precise source of the heap corruption remains unknown. The current worker releases its shared frame textures from Direct3D shutdown before the device goes away. The normal game backend stays unchanged. Hidden validation now reports missing or abnormal worker exits after draining the display. Visible play records the failure in the private session log and retains fallback.

The first hidden Disc 2 run with this smaller set of replacement objects matched 1,899 reference intervals and 1,440 input polls. The 720-field sample reached 162.503 submissions/s at 100.147% guest speed, with a 6.554 ms 99th percentile and 18.314 ms maximum submission gap. The producer drained 2,356 originals. With the new worker exit checks enabled, a short startup trial and a second checkpoint run exited cleanly with both workers. The second checkpoint matched all intervals and polls at 162.920 submissions/s and 100.117% speed. Its 99th percentile gap was 6.564 ms and the longest gap was 18.540 ms. These were hidden, silent runs on one machine.

## Worker source build

The [worker object build](BUILDING.md#preview-worker-objects) replaces three private inputs to the worker link. The first hidden Windows test with these rebuilt objects matched 1,899 original intervals and 1,440 gameplay polls. It reached 162.084 submissions/s at 100.208% guest speed over 720 post-cut fields. The producer drained 2,345 originals with no interpreter fallback or failed code checks. A second run using the automated build matched the same 1,899 intervals and 1,440 polls. It reached 160.920 submissions/s at 100.178% game speed, with a maximum submission gap of 30.357 ms. Two fresh builds on the same MSVC installation matched all 458 compiled .text section payloads from the automated run. The object files differed in metadata including temporary paths. Both the producer and the remaining worker objects still require private build inputs. This result does not establish package reproducibility.

## Replay startup and replacement streams

The [command stream supervisor](../scripts/preview_streams.py) reserves one 256 MiB ring plus a 4 KiB control page per stream and initially commits only the control page. The first stream is called late. The supervisor creates at most one pending replacement and signals detached lanes before authorizing capture. It releases the previous mapping only after all surviving readers announce readiness. The [worker launcher](../scripts/preview_worker.py) uses separate temporary renderer profiles with just the three checked generic shader caches. Recording belongs to the producer. A failed process launch leaves the corresponding lane detached, preserving the phase of any surviving worker.

Three hidden Windows Disc 2 trials used the repository compositor, private Vulkan producer, 165.003 Hz schedule and the same prepared checkpoint. For the two failure trials, pre-existing worker directories forced profile creation to fail before launching those processes. The supervisor did not overwrite them. The first run exercised the launch function and restart handling directly. The failure trials used ReplayWorkers. All three retained the original order, matched 1,899 reference intervals and 1,440 gameplay polls, and reported zero interpreter fallback in the producer.

| Workers started | Original submissions overall | Extra submissions overall | Post-cut submissions/s | Guest speed | Shutdown after producer exit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Both | 2,424 | 2,957 | 152.823 | 100.205% | 589 ms |
| First only | 2,366 | 1,336 | 104.192 | 100.239% | 427 ms |
| Neither | 2,314 | 0 | 60.001 | 100.161% | 2 ms |

The post-cut sample spans 720 fields from tick 150102104724. With both workers, both released the third stream at packet 898. The sole surviving worker released the fourth at packet 893. With neither, the producer did not start capture. The original-only path retained the compositor. This does not test compositor failure, audible playback, physical scanout or ordinary Play. The private harness still starts the producer and compositor, restores the checkpoint and controls shutdown. The [prior timing failures](#standalone-compositor) remain unresolved.

## Standalone compositor

The [optional CMake target](BUILDING.md#experimental-windows-compositor) built on Windows x64 with MSVC in a separate source directory containing only the project's CMake inputs, src, tests and checked dependencies. The executable reported 165003/1000 Hz. The VRR query completed and four invalid argument pairs were rejected. Neither query proves physical presentation pacing. The shared image buffer defaults to a bounded ring when the old linear allocation would overflow a 32-bit mapping size. Its native test publishes and retires two complete turns of all three lanes, rejects invalid writes and verifies stale tags cannot retrieve a replacement image.

The private Disc 2 checkpoint trials used this compositor with the existing producer and replay binaries. Both used a hidden window and silent playback. The one-worker trial requested a 120 Hz schedule on the same 165.003 Hz display. A system-wide CPU snapshot between trials read 80%. There is no continuous load trace attributing the results to other activity.

| Schedule | Submissions/s | Guest speed | Longest gap | Reference comparison |
| --- | ---: | ---: | ---: | --- |
| 165.003 Hz | 98.010 | 93.354% | 98.995 ms | First 1,200 gameplay polls matched |
| 120 Hz | 116.395 | 100.385% | 33.378 ms | Poll 1,191 differed |

Both rows use the first 600 fields from tick 150102104724. The full 720-field check at 165.003 Hz missed original tick 155396694024 and diverged at poll 1,305. At 120 Hz the source repeated tick 154934532324 and the session ended before 720 fields. The cutscene sample fell to 91.897% speed at 120 Hz. Both runs failed qualification. The worker count comparison cannot establish a faster profile from these two samples. The high-refresh producer, replay workers and supervisor still require reproducible builds and launcher integration.

## Worker shader generation without a game

Build the [generator](../scripts/preview_shader_generator.cpp) with the FL10 replay backend in place of the worker entry point. Stage with `python scripts/preview_shader_seed.py REFERENCE NEW_DIRECTORY --generator GENERATOR_EXE --revision WORKER_REVISION`. Use the Windows package's generic shader seed as the reference. The tool runs the generator in a new temporary profile, strips replay environment switches, verifies the revision and matches the complete generic shader set before staging. It leaves the original runtime alone.

On Windows x64 the first standalone run took 27.31 seconds during build preparation. It used no game path, module, card or player profile. It matched all 81 entries and excluded both empty specialized files. The second build used the checked-in entry point with local worker objects. The staging command produced exactly three files totaling 2,583,816 bytes. Rebuilding those worker objects and the compositor from pinned sources remains a release dependency.

- The first seed loaded in 40.26 and 43.64 ms. Its hidden Disc 2 run missed tick 152558859024 about five seconds after gameplay returned. Starting at poll 605, 411 timestamps, 605 actor hashes and 102 camera hashes differed across the 1,440 polls. Health and controller values agreed. The 156.499 submissions/s at 100.191% game speed do not override the timing failure.
- With the second seed, the portable launcher selected Disc 1 from prepared data without a disc override. A fresh profile had no supplied memory card, SRAM, copied producer cache or restored state. At 486 MHz, the compositor submitted 1,747 originals and no extra poses before the manual close. The native runtime logged 43,396,174 native executions and zero fallback. The compositor and workers exited within 432 ms of the producer. This silent hidden boot still used the private supervisor with automation for status and shutdown. It did not reach player-controlled gameplay or validate RecompLauncher installation.

## Fresh profiles for public high refresh

The release target is an optional high-refresh mode alongside original timing. The private launcher used to copy both a producer cache and two complete replay profiles from previous runs. The fresh-profile trial removed all three copies. The worker rejected the ordinary package's generic Direct3D shader cache because the build revisions differed. With the ordinary seed, the two simultaneous shader compilation waits lasted 63.002 and 62.752 seconds.

For private staging run `python scripts/preview_shader_seed.py REFERENCE GENERATED NEW_DIRECTORY --revision WORKER_REVISION`. Use the trusted Windows runtime's d3d-shader-seed for REFERENCE and the matching FL10 worker build's generated shader folder for GENERATED. Supply the expected revision independently from that build. The tool checks the generic geometry, vertex and pixel files against the package by key and exact bytecode. Both workers matched all 81 entries (18, 9 and 54). It keeps the worker headers intact. No specialized caches, pipelines or profile trees are staged. The inputs and output remain local. See [standalone generation](#worker-shader-generation-without-a-game) for the build-time path.

Two new Windows profiles with only these generic worker shaders reported cache loading times of 36.32 to 40.25 ms and 34.43 to 35.59 ms. The shader queue drained in 0.05 to 0.08 ms per worker. This measures a startup phase, not total time to play. The producer had no copied Vulkan cache. Both runs still used the private prepared installation, checkpoint and silent hidden compositor.

| Trial | 1,899 original intervals | Gameplay polls | Post-cut submissions/s | Guest speed | Cutscene extra draws |
| --- | --- | ---: | ---: | ---: | ---: |
| Ordinary package seed | Match | 1,440 matched | 163.754 | 100.169% | 15 |
| Worker seed | Mismatch | 1,440 matched | 155.071 | 98.522% | 0 |
| Worker seed repeat | Match | 1,440 matched | 162.253 | 100.152% | 36 |

The mismatched run lacked tick 144848055924 and had an extra original at 145229136624. Its peak cutscene submission gap was 98.213 ms. Keep this failure open. Only startup compilation improved consistently. See [restart timing](#restart-pacing) for sampling windows. Public staging still needs a reproducible worker and compositor build, ordinary Play without checkpoint automation, and the [frame-rate checks](ROADMAP.md#5-frame-rate-work).

## Measuring publication stalls

Use `--manual-close --nonblocking-poses` in check_preview_pacing.py for a session ended by closing the preview window. This requires the close marker and terminal summary. It permits one unsubmitted grid slot without an image. It does not certify a producer drain or accept worker drain checks. Ordinary checks still require a drain. For traced builds add `--source-decode` and select the first 34 post-cut intervals with `--guest-ticks --original-step 8108100` and boundaries 150102104724 and 150377780124.

Two Windows traces had peak publication gaps of 22.912 and 33.914 ms. Video decode samples covered 11.211 and 10.955 ms respectively. The second gap included 16.842 ms from the end of decoding until the next sampled async event. The other time cannot be assigned to GPU waits from these counters. A separate trial suppressed 53 expired worker copies but needed six streams and did not establish a pacing benefit.

## Restart pacing

In the default run below, original 1489 arrived 48.587 ms after 1488. The graphics snapshot had already been published. No extra image was submitted in the resulting 36.236 ms gap. This locates a delay upstream of presentation but does not explain why the source was late.

The private two-worker trial lets a replacement recording use up to three refreshes of its existing 40 ms reserve on a late single-field original at 144 to 180 Hz. It leaves two refresh periods of lead, tapers to two then one slot on packets 14 and 15, and retains the continuous clock projection. The existing two-slot policy stays the default. Native tests cover camera changes, repeated fields, six refresh rates and the end of the restart window.

Replaying 69,217 original timestamps from 26 sessions at 165.003 Hz reduced gaps above four planned refresh intervals from ten to five across the first 17 originals of each sampled post-cut restart. This replay assumes continuous camera history and omits repeat markers. It includes diagnostic runs. The recorded 48.587 ms delay went from six planned slots to five, followed by four in both plans.

A hidden Windows Vulkan trial had a smaller source delay of 41.566 ms. At that point the timestamp replay predicted five slots with the default and four with the trial. The live trial used four, followed by four, with Present entry gaps of 24.399 and 24.117 ms. All 1,899 original intervals and 1,440 gameplay polls matched the reference. During the same 720-field window as below, submissions averaged 162.670/s at 100.091% guest speed with a 6.676 ms 99th percentile gap. Neither physical scanout nor a fix for rare guest field loss follows from these measurements.

## Segment offset publication

The private Windows preview now queues an immutable original number and guest tick with the first graphics packet. The existing writer closes and checks the temporary offset file before publishing it and only then starts publishing the graphics snapshot. A failed write or rename retires the optional stream. The producer no longer opens, writes or renames this file. The public helper and tests cover the offset protocol. The producer integration remains in the private build.

In three preceding runs, the first packet after the cut took 693, 768 and 744 microseconds to enqueue. In two hidden Vulkan runs with the writer change, it took 63 and 56 microseconds. The writer spent 641 and 695 microseconds publishing that offset. All six offsets across the two runs matched the original frame and tick recorded by the compositor.

| Presentation reserve | Original intervals matched | Gameplay polls matched | Submissions/s | Guest speed | Longest gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Steady trim | 1,899 | 1,440 | 158.840 | 100.101% | 22.994 ms |
| Default | 1,899 | 1,440 | 160.336 | 100.151% | 36.236 ms |

Intervals start at tick 136861577424. Rates and gaps use the 720 fields after tick 150102104724 with neutral input. Both runs retained 42 extra cutscene draws in the earlier sample. The measurements show less synchronous work at restart. They do not establish better overall pacing or rule out the intermittent missing field below.

A separate fault build rejected the third offset rename. The temporary file and failure marker remained, with no published offset. Both replay workers exited with code zero. All 2,368 originals were submitted in order. The post-cut tail contained 888 originals and no extras over 14.794 s at 100.030% guest speed. All 1,899 reference intervals and 1,440 gameplay polls matched. This tests a failed rename, not a blocked filesystem.

## Steady field reserve

The opt-in two-worker scheduler can advance an original by one refresh after 32 consecutive single-field intervals. It computes the change from the original projection, keeps at least two slots since the previous original and 25 ms of source lead, and recalculates worker eligibility. The option requires a 40 ms reserve, 144-180 Hz, speed protection and no separate smoothing. It uses cadence rather than a scene identifier. Full-rate cinematics could also qualify.

A scheduling replay of 105,349 timestamps at 165.003 Hz advanced 95,532 single-field originals and no other intervals. Slots stayed strictly increasing. That replay omitted camera and restart metadata. Native tests cover those exclusions separately.

Three hidden Windows Vulkan runs used the same binary with neutral input. Across the [original delay](#original-frame-delay) measurement window, median publication-to-Present time was 34.508, 39.888 and 34.505 ms. The sampled cutscene retained 41, 42 and 42 extra draws. The first two runs matched all 1,440 polls. The repeat failed exact timing. It contained a two-field interval beginning five fields after the return, 12 differing poll timestamps and one actor hash mismatch at poll 29. These occurred before the new 32-field threshold in that segment. The cause is unresolved.

The following breakdown excludes the first 64 fields to measure steady delivery separately. All 1,312 polls in this shorter interval matched in each run. It does not override the full-window failure.

| Adjustment | Median age (ms) | Present calls/s | Guest speed | Present gap p99 / max (ms) |
| --- | ---: | ---: | ---: | ---: |
| On | 34.238 | 161.530 | 100.000% | 12.084 / 24.125 |
| Off | 39.935 | 161.805 | 100.000% | 12.092 / 20.570 |
| On | 34.249 | 161.893 | 99.999% | 12.053 / 24.228 |

Keep the adjustment disabled by default. The reduction measures only buffered presentation time. No physical input or panel latency was measured.

## Original frame delay

The [pacing checker](../scripts/check_preview_pacing.py) reports original_present_age from publication to successful DXGI Present entry, including both selected originals and excluding supplemental draws. This interval excludes time before publication and after Present entry. It cannot establish controller latency, panel scanout or G-SYNC activation. Five archived drained traces each supplied 721 original measurements at the normal 40 ms reserve, with medians of 38.630 to 39.970 ms.

A private hidden Windows Vulkan build varied the producer and compositor reserve together on a 165.003 Hz desktop. The manual sessions ended by window close. The same age calculation used their matched successful calls separately from the full producer drain check. Gameplay spans 720 intervals from tick 150102104724 with neutral input. The cutscene sample spans ticks 145221028524 through 146331838224.

| Reserve (ms) | Gameplay age median / p95 (ms) | Present calls/s | Guest speed | Present gap p99 / max (ms) | Cutscene extras |
| --- | --- | ---: | ---: | --- | ---: |
| 32 | 31.993 / 34.774 | 159.837 | 100.100% | 17.891 / 24.001 | 34 |
| 40 | 39.943 / 42.792 | 160.504 | 100.118% | 12.768 / 24.387 | 41 |
| 32 | 32.008 / 34.813 | 159.921 | 100.096% | 12.223 / 30.977 | 36 |

All original submissions were consecutive. Both shorter runs matched all 1,440 reference gameplay samples. The 40 ms control failed the exact tick check at poll 42 by two guest ticks. All other timestamps and all measured input, actor, health and camera values matched. The shorter reserve saved about 8 ms of buffered time but reduced cutscene coverage in both trials. Keep 40 ms as the default.

## Severe gameplay slowdown

The preview now holds supplemental rendering after eight consecutive NTSC fields below 80% speed when the other seven still average below 55% after excluding the worst interval. A repeat, cadence change, restore, clock discontinuity, interval over 100 ms or recovery interrupts the count. The normal speed guard still handles sustained milder slowdowns and decides when to resume.

Replaying 105,349 original timestamps from 38 private Windows traces through the old and new guards changed one run. In the first quiet run below, the hold moved from original 2,168 to 2,143, 504.062 ms earlier. This is a decision replay. It cannot establish the cause of the slowdown or how much time the earlier hold saves.

The updated hidden Vulkan control kept 2,365 originals in order and submitted 159.705 frames/s at 100.057% guest speed after the cut. A separate diagnostic producer deliberately slept 34 ms on twelve frames. The hold began at original 1,808, recording retired at 1,816, the hold cleared at 1,856 and extra submissions resumed at 1,862. All 2,349 originals remained in order. The post-cut interval including the delay averaged 98.591% game speed. From original 2,000 through the end, submissions averaged 162.420/s at 99.998% game speed over 5.806 seconds. Both runs matched all 1,440 gameplay polls against the earlier control. The deliberate delay is confined to the diagnostic producer.

## Manual session logging

The quiet preview skips polling and frame state checksums unless TSOB_QA_STATE_CHECKSUMS is set. Cutscene geometry and entry diagnostics follow the frame tracing option. Gameplay input and health checks still run. The original two-worker startup control below and the explicit validation run each recorded 4,526 controller polls and 1,113 frame state lines. All 1,440 post-cut samples across 720 fields matched the control, including one health change, 776 actor states and 272 camera states. The same comparison passed with one or both workers lost before warmup.

| Hidden session | Session log bytes | Post-cut submissions/s | Guest speed |
| --- | ---: | ---: | ---: |
| Prior control | 556,937 | 161.956 | 100.039% |
| Quiet | 18,195 | 141.790 | 97.950% |
| Quiet repeat | 15,983 | 160.392 | 100.020% |
| Explicit checksums | 459,108 | 160.928 | 100.029% |

The first quiet run had a 60.409 ms gap between source images and a 60.598 ms submission gap. Speed protection retired extra capture at original 2,194 and the replacement stream began at 2,281. Both quiet runs preserved original order. The smaller log is reproducible. The measurements do not establish a speedup or explain the source stall.

## Startup recovery and continuous playback

A hidden, silent Windows Vulkan pursuit run on the 165.003 Hz desktop submitted 9,203 originals in order and 15,083 extras. From original 6,400 onward, the preview submitted 164.189 frames/s over 46.745 seconds at 100.004% guest speed. Combined process-tree private memory was 3,025.35 MiB at 60.36 seconds and 3,027.49 MiB at 155.95 seconds. The handle count went from 2,871 to 2,845. This measures one route beyond the 6,400-frame replay length, without proving long-term memory stability.

The private supervisor now finishes warmup once each renderer has either reported ready or exited. The native recorder requires at least one surviving renderer and waits for every survivor. It ignores stale ready markers from exited workers. Tests stopped optional processes immediately after launch, before they wrote ready markers. A separate control left both running. All submitted originals were consecutive. Rates cover gameplay after the cut, beginning at guest tick 150102104724.

| Workers available | Originals | Extras | Post-cut submissions/s | Guest speed |
| --- | ---: | ---: | ---: | ---: |
| None | 2,314 | 0 | 59.943 | 100.006% |
| First only | 2,364 | 1,357 | 104.044 | 100.112% |
| Both | 2,367 | 3,192 | 161.956 | 100.039% |

These were hidden manual input runs with neutral input. The supervisor handled exits after process creation. Launch errors and compositor loss remain separate cases.

## Stalled replay worker

The hidden, silent Disc 2 Vulkan preview used two optional renderers at 165.003 Hz. With no intervention, a three-second pause of one renderer let both recover on stream 4. A ten-second pause exceeded the eight-second command writer timeout. Both renderers exited and the final 5.824 measured seconds contained only originals.

The [supervisor](../scripts/preview_worker_exit.py) now watches for one established worker exactly 16 packets behind with the other fully caught up. It requires a complete ring of consecutive tags unchanged for six seconds, at least five seconds of guest progress and a fresh clock advance. A new stream, progress, a terminal marker or an observation gap over 250 ms clears the evidence. It checks both processes and rereads the header before stopping the stalled optional process. Slot release still requires confirmed exit. Healthy counter pairs bypass the status file read. This applies only to the private two-worker preview after warmup.

| Stalled worker | Original submissions in order | Guest speed during full queue | Extras from remaining worker after recovery | Measured recovery window |
| --- | ---: | ---: | ---: | ---: |
| Second | 2,666 | 99.992% | 381 | 8.503 s |
| First | 2,666 | 100.039% | 510 | 8.557 s |

Recovery measurements start one second after the last full queue sample. The first-worker trial included one two-field source interval before the injected stall. Both sessions shut down within 550 ms of producer exit. An unmodified gameplay control with the monitor active submitted 2,367 originals and 3,211 extras. Neither worker was stopped early. With the final guard enabled, a three-second pause preserved all 2,367 originals. Both workers recovered and submitted 799 extras over 7.836 seconds. These tests do not cover simultaneous stalls, single-worker stalls or physical display pacing.

## Manual worker recovery

The Windows manual preview used to abort the session if either optional rendering process exited. The [supervisor](../scripts/preview_worker_exit.py) now waits for a confirmed process exit, signals the active command stream and carries the loss into pending streams before they become ready. Only surviving workers must acknowledge a restart. The supervisor holds the Windows events open for late consumers and releases obsolete handles.

Two hidden, silent Vulkan pursuit sessions used the 165.003 Hz schedule. The test harness terminated only its own optional worker processes. Both sessions submitted every original from 0 through 2,367 in order and closed normally. After each final loss, all measured guest intervals were 8,108,100 ticks.

| Failure sequence | Surviving worker submissions on stream 3 | Original-only seconds | Originals/s | Guest speed |
| --- | ---: | ---: | ---: | ---: |
| First worker then second during gameplay | 237 | 9.079 | 59.921 | 99.968% |
| Second during cutscene then first after transition | 310 | 7.624 | 59.942 | 100.004% |

The second run confirmed the missing worker stayed detached when stream 3 opened. A control without injected failures submitted 2,367 originals and 3,213 extras. Both workers rearmed twice and exited successfully within 620 ms of the producer. This covers process exit after warmup. See [startup recovery](#startup-recovery-and-continuous-playback) for exits before warmup.

## Manual input and worker shutdown

The private Windows Disc 2 playtest now combines monitor-based worker selection, the shared DXGI fallback and midpoint retry with the manual input path. It uses the producer without the scripted aim override. The supervisor inherits process affinity instead of requiring the lab machine's 12 logical processors. This remains a checkpoint-specific playtest with private JIT routing.

Two hidden, silent runs at 165.003 Hz reached live input readiness, rearmed graphics streams twice and closed via a window close message after 42 seconds from the checkpoint. Before the controller change, the compositor counted 2,367 originals and 3,228 supplemental submissions. With the change and inherited affinity it counted 2,361 originals and 3,229 supplemental submissions. The producer, compositor and both workers returned success. The last child stopped 412.5 and 530.4 ms after producer exit respectively. Background input was neutral. These runs check lifecycle, not physical input, audible playback or foreground pacing.

[PreviewController](../src/preview_controller.h) waits 250 ms between checks of disconnected XInput slots. Focus gain and device changes clear that delay. Connected slots and transient failures remain eligible every poll. A native test with 1,000 polls spaced one millisecond apart made 16 empty-slot calls instead of 4,000. A controller in slot three received all 250 consecutive polls. The test also covers disconnect, immediate handoff, clearing stale buttons and retry after a transient error.

## Faster desktop modes

The private preview divides the reported Windows refresh fraction before rounding to millihertz. It selects the smallest integer divisor that brings the nominal rate to 180 Hz or less, then caps the target at 180 Hz. Nominal rates through 60 Hz keep originals. A nominal 120 Hz target uses one worker even at 120.003 Hz. Producer and compositor receive the same target. This does not change the desktop mode or guest clock.

These hidden tests supplied simulated display fractions on a 165.003 Hz desktop. Both matched 1,899 original intervals and 1,440 input samples. Both drained and passed audio through the last signal. The full recording checks failed in the quiet tail by 7.586 and 4.209 ms respectively.

| Simulated Hz | Scheduled Hz | Workers | Gameplay submissions/s | Game speed | Busy optional draws across run |
| --- | --- | --- | --- | --- | --- |
| 240.006 | 120.003 | 1 | 118.337 | 100.109% | 0 |
| 360 | 180 | 2 | 161.251 | 100.140% | 400 |

The 180 Hz schedule exceeded the physical desktop rate. Neither run verifies visible pacing on a faster monitor. Full 240 or 360 FPS rendering remains outside this two-worker path.

## Replay worker selection

The private Windows supervisor uses [replay_lanes](../scripts/preview_worker_budget.py) before creating streams. For nominal targets above 60 through 120 Hz it launches one midpoint worker. Above nominal 120 through 180 Hz it launches two workers at thirds. An empty selection means no preview. The stable launcher is unchanged. The [119.880 Hz comparison](#single-worker-at-120-hz) motivated this policy.

The same compositor build combined the midpoint retry and shared DXGI fallback. Both hidden runs on a 165.003 Hz desktop matched 1,899 original intervals through the cut and 1,440 gameplay polls. Both passed stream restart and drain checks. Results below cover the 720 scripted gameplay intervals. The different targets preclude attributing their CPU difference solely to worker count.

| Target (Hz) | Workers | Submissions/s | Game speed | Worker CPU ms per guest second | P99 gap (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 165.003 detected | 2 | 161.088 | 100.133% | 571.77 | 12.197 |
| 100.000 scheduled | 1 | 99.084 | 100.108% | 250.14 | 10.698 |

The 100 Hz run passed the full recording check. At 165 Hz the check failed by 7.165 ms after the last signal. In six preceding recordings the first discontinuity overlapped the Cubeb stop call, 85.411 to 112.377 ms after the last signal. No change to audio output or check tolerances.

## Single worker at 120 Hz

The private Windows preview scheduled a hidden surface at the listed rates on a 165.003 Hz desktop. Gameplay covers the same 720 intervals of [scripted aim](#disc-2-scripted-aim). The cutscene column counts accepted extra submissions between ticks 145221028524 and 146331838224, including 37 three-field intervals. Measurements use guest boundaries because restore indices varied.

| Target (Hz) | Workers | Gameplay submissions/s | Guest speed | Worker CPU ms per guest second | Cutscene extras |
| --- | ---: | ---: | ---: | ---: | ---: |
| 119.880 | 2 | 118.464 | 100.080% | 565.49 | 31 |
| 119.880 | 1 | 118.712 | 100.084% | 285.98 | 4 |
| 119.880 | 1 with retry | 118.881 | 100.072% | 277.09 | 34 |
| 120.000 | 1 with retry | 118.750 | 100.115% | 244.24 | 32 |
| 144.000 | 2 | 142.333 | 100.146% | 572.86 | 36 |

At 119.880 Hz two workers consumed all 742 final packets each, but only lane 2 submitted after the cut. The strict two-worker stream check rejected that run. Cadence and input were checked separately. Prefer testing one midpoint worker for this target. Use `--streams --single-worker` to require that worker's complete restart and drain history and reject unexpected lanes. The other four runs passed their stream checks. All five matched 1,899 original intervals and 1,440 controller and state samples. Loopback timing passed through the last signal but failed in the quiet tail.

The single worker initially published the cutscene images a median 18.948 ms before their originals. The intended midpoint needed about 25 ms of lead. [CanRetryMidpoint](../src/pose_frame_schedule.h) allows one more display slot for a missed midpoint only on continuous three-field intervals spanning six refreshes, after room and camera checks and with no exclusion flags. The presenter rechecks the deadline and keeps two slots for the original. At 119.880 Hz, 23 of 28 retries submitted, at least 16.198 ms before the original target. At 120 Hz, 25 of 32 submitted with at least 16.313 ms left. All 60 original targets stayed unchanged.

The native grid test simulates 36,000 fields each at 119.880, 120 and 120.003 Hz and checks alignment with every other refresh at 239.760, 240 and 240.006 Hz. It does not test 240 FPS rendering. Visible pacing and cutscene motion quality still need verification.

## Worker overlap after the cut

Keep the workers independent. A private Windows test used a shared mutex around the first six replay packets of each replacement stream. Only the two optional workers requested it. After an 8 ms timeout the worker continued with normal replay. The same executable ran with the limit on, off and on again. Each run followed the [scripted aim](#disc-2-scripted-aim) route.

| Limit | GPU / memory MHz before original 1489 | Longest source gap (ms) | Longest submission gap (ms) | Extra submissions | Timeouts |
| --- | ---: | ---: | ---: | ---: | ---: |
| On | 465 / 810 | 20.575 | 18.402 | 30 | 5 |
| Off | 405 / 810 | 19.966 | 18.585 | 30 | 0 |
| On | 555 / 810 | 21.131 | 18.361 | 34 | 4 |

The first 34 gameplay intervals showed no reduction in peak source delay. A worker spent up to 9.555 ms waiting including scheduler overhead. The earlier 52.519 ms source delay occurred at 255 / 405 MHz and did not recur here, even without the limit. The low-clock case remains unresolved. Across the full 720 gameplay intervals, the runs reached 162.007, 161.341 and 162.251 submissions/s. All three matched the 1,899 original intervals across the cut and all 1,440 scripted polls. The workers drained and loopback remained continuous through the last signal. Full recording timing failed in the quiet tail.

## Disc 2 scripted aim

After the unskipped cut, a private port 1 test changed aim every field for 720 fields starting at tick 150102104724. The horizontal axis swept from 68 to 188 and back over 120 fields. Vertical input alternated between 152 and 104 every 90 fields. The A button alternated between pressed and released every 30 fields. Both runs used the same instrumented producer binary. The control used the older CPU routing with capture off. The preview used two additional JIT ranges and two render workers.

Use `scripts/check_preview_pacing.py ACTIVE 150102104724 155939936724 --guest-ticks --original-step 8108100 --poll-control CONTROL --aim-sweep --streams --nonblocking-poses --cpu --audio --audio-shutdown`. The checker rejects identical missing inputs by checking the expected script as well as comparing both runs. All 1,440 time, player, health, actor, camera and controller samples matched, with 23 button transitions. Compared with the earlier neutral route, the scripted control differed at 1,435 actor and 1,432 camera samples. A separate cadence comparison starting at 136861577424 matched 1,899 intervals including the cut.

| 12.012 guest seconds | Control | Preview |
| --- | ---: | ---: |
| Game speed | 100.036% | 100.083% |
| Slowest half second | 97.897% | 98.842% |
| Submissions/s | 59.940 | 161.920 |
| P99 gap (ms) | 18.521 | 12.088 |
| Maximum gap (ms) | 23.997 | 36.518 |

At original 1489 the source gap was 52.519 ms. The [single-field retry](#single-field-retry) triggered without injection. Worker 2 published 1.897 ms after the retry target. The compositor omitted that pose and started submitting the original 0.190 ms after its unchanged deadline. No speedup from this retry. Both workers drained 741 packets. The preview reported 44,601,238 native calls, zero fallback and no failed code verifications with private JIT routing. Both recordings were continuous through the last signal but failed the quiet tail check. This hidden Windows test does not establish physical input latency or visible delivery.

The earlier 88.511% cutscene sample had a 54.696 ms source gap at original 598, 128 originals after recording resumed. The same gap was 17.000, 16.594 and 16.623 ms in the preceding control and two previews. No repeatable worker-start regression was identified.

## Background display queries

The 25.241 ms gap in the [extended control](#sustained-disc-2-return) followed original 3621. Present returned in 73 microseconds, but the compositor took another 21.769 ms to finish the submission while checking the driver. Both optional deadlines expired. The pacing checker now measures this time separately for accepted presents containing a surface sample, excluding the closing frame.

The private preview uses [one background thread](../src/windows_present_mode.h) for display ID and VRR information queries. Only the copied monitor information crosses to the worker. The compositor polls without waiting, checks the device name again and keeps the swap chain and active surface query on its original thread. The trial falls back to synchronization for a mismatched monitor or a sample at least half a second old. No additional probe can queue behind an outstanding one.

Same hidden 165.003 Hz test, 3,400 post-cut gameplay intervals. Each row covers 113 accepted presents with a surface sample. Times measure the remaining work after Present returns, excluding driver work on the background thread.

| Query | Median (ms) | Maximum (ms) | Submissions/s | P99 gap (ms) | Worst gap (ms) | Slowest half second |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Inline | 10.356 | 21.769 | 161.160 | 13.592 | 25.241 | 96.526% |
| Background | 0.168 | 0.911 | 159.749 | 12.420 | 36.308 | 81.474% |
| Background repeat | 0.188 | 0.349 | 163.310 | 6.587 | 18.448 | 97.988% |

The driver check no longer blocked the next submission for several milliseconds in these samples. Overall pacing still varied. In the first background run, other work consumed an estimated 10.688 logical cores during the slowest half second. The speed guard held 48 intervals and resumed. In the repeat that load was 3.429 cores during the slowest gameplay sample. The cutscene still dipped to 88.511% for half a second. Both runs matched all 4,579 original intervals and 6,800 post-cut polls. Both workers drained. Loopback passed through the last signal but the full recording failed in the quiet tail. Active VRR and physical scanout remain unverified.

## Sustained Disc 2 return

Two hidden Windows runs at 165.003 Hz and 1x used the same after-second-gate checkpoint and neutral input. One used the earlier CPU routing without capture. The preview used the additional JIT ranges, two workers and nonblocking supplemental presentation. Compare ticks 150102104724 through 177669644724 with `--guest-ticks --original-step 8108100 --poll-control CONTROL --streams --nonblocking-poses --cpu --audio --audio-shutdown`. The 85-second harness limit left 56.72 seconds of matched guest gameplay after the cut. Two earlier controls with incomplete audio and display logs were discarded.

| Post-cut measurement | Originals only | Preview |
| --- | ---: | ---: |
| Guest speed | 100.006% | 100.016% |
| Slowest half second | 98.010% | 96.526% |
| Submissions/s | 59.937 | 161.160 |
| P99 submission interval (ms) | 18.477 | 13.592 |
| Longest submission interval (ms) | 18.965 | 25.241 |
| Total CPU ms per guest second | 845.18 | 1569.30 |

All 4,579 ordered original intervals starting at tick 136861577424 matched, including the cut. Both gameplay spans matched all 324 and 6,800 polls respectively, including ten post-cut health changes. Of 3,400 post-cut intervals, 2,425 had two extra submissions, 891 had one and 84 had none. The longest original-only stretch was 145.269 ms at restart. The 55 rejected optional presents were excluded. No single-field retry occurred. The slowest half second ended with two source gaps of 27.931 and 22.756 ms. Relative to original 2820, the source was 17.32 ms behind at 2822 and within 0.012 ms by 2829. The largest submission gap was a separate event at 3622.

Both workers drained the final 3,427 packets. Preview shutdown logged 74,388,898 native calls, zero reported fallback and zero failed code verifications with the private JIT routing in use. Loopback remained continuous through the last signal. Full recording timing failed after the selected interval in both runs. These results cover one neutral route and do not verify physical refresh, active steering or all scenes.

The pacing checker reports accepted extras per original interval and the longest stretch with none. Its retry checks now honor the same optional nonblocking mode in both the full and startup windows.

## Single field retry

In the shared-helper trial below, a 47.481 ms publication gap led to a six-slot interval. Worker 2 published 6.641 ms before the original target. The later pose had missed its intended slot but had 0.58 ms until the last free refresh. Publication alone does not establish GPU readiness.

The private preview now tests one retry of the later pose on an exact single field when the plan has no exclusions, the room and camera checks pass and exactly two refresh intervals separate its planned slot from the original. The existing deadline check reserves the last refresh for the original and rechecks spacing before submission. A busy Present is never retried. The native test replays the observed margin.

Two hidden Windows runs at 165.003 Hz had no retry opportunities. Their longest gaps across 400 post-cut intervals were 18.365 and 19.495 ms. A separate diagnostic moved selected preceding originals two slots earlier to create five-slot intervals and withheld the later pose at its normal deadline. All nine retry targets retained their producer slots. Four renders released for the retry were submitted 5.859 to 5.993 ms before the original targets. Five withheld through the retry were skipped. The original submissions started 6 to 157 microseconds after their targets. This verifies the fallback under injected delays only.

All three runs matched 1,579 original intervals and 1,124 gameplay polls and drained both workers. Audio remained continuous through the last signal. Full recording timing still failed. The busy-pose check allows periodic VRR status records between a rejection and its confirmation while rejecting intervening frame events.

## Nonblocking optional presentation

The hidden Windows preview tested synchronized DXGI with DO_NOT_WAIT on lanes 1 and 2 only. Originals keep normal presentation. The last trial uses [the shared helper](../src/windows_present_mode.h). A busy result retires an optional pose without counting it as submitted. The pacing checker requires explicit `--nonblocking-poses` for these traces. It validates the flags, rejects injected results and requires a matching drop record before advancing. Other Present errors still fail.

| Mode | Longest optional call (ms) | Busy drops | After cut submissions/s | After cut longest gap (ms) |
| --- | ---: | ---: | ---: | ---: |
| Blocking | 8.320 | 0 | 157.356 | 24.133 |
| Nonblocking | 0.163 | 7 | 156.459 | 36.366 |
| Repeat | 0.301 | 4 | 158.550 | 30.309 |
| Shared helper | 0.246 | 10 | 158.391 | 36.564 |

Call durations and drops cover the whole measured route. After-cut measurements cover 400 gameplay intervals. Each run matched all 1,579 original intervals and 1,124 gameplay polls. Both workers drained. Audio remained continuous through the last signal but the full recording checks failed. The worst after-cut gaps ended at originals 1489, 1493, 1492 and 1489 respectively. None contained a busy rejection. This limits optional blocking in these samples but does not establish better overall pacing or physical scanout. Keep it isolated to the preview.

## Preview monitor selection

Run `test_refresh_grid.exe --monitors` on a Windows desktop to move a hidden window to each monitor and check its GDI device name. The private preview resolves that name to a fresh NVAPI display ID at creation and on each driver probe. A missing monitor or failed lookup keeps presents synchronized. When requested and supported by DXGI, reserve the swap chain flag even if the initial output lacks VRR. Only permit tearing on a capable output with driver permission. A rejected chain still falls back to synchronized presentation.

The test passed on two displays. NVAPI returned distinct IDs and reported VRR capability on just one. On the 165.003 Hz display, the first hidden run checked the output only at creation. Original timestamps at offsets 863 through 881 were one field late in the cutscene. The remaining 1,561 timestamps matched. A second hidden run also sampled the output and surface every half second. All 69 probes succeeded and reported inactive G-SYNC. All 4,276 present calls succeeded in synchronized mode. The measured route matched 1,579 original intervals at 100.002% guest speed. Both runs matched 324 pre-cut and 800 post-cut gameplay input polls and drained both workers. The repeat passed audio timing through the last signal but failed the full recording check. These runs do not establish the cause of the first timing shift or verify visible variable-refresh delivery.

### Cutscene timing discrepancy

Across 22 archived preview traces covering the exact same guest boundaries, 21 matched all 1,579 control intervals. The traces include different diagnostic settings. This count describes those traces only. In the exception the producer logged a repeated field at tick 145075082724, then two framebuffer copies at the next original. The host gap was 40.276 ms. The submitted originals lacked that one timestamp and included tick 145229136624 ahead of a three-field cadence. All 62 input and sampled state records between ticks 145030000000 and 145280000000 matched the control when compared by poll order, excluding timestamps. This does not verify the pixels of the two copies.

The pacing checker still rejects the run. Its `--cadence-control` error now separates changed offsets from missing and extra timestamp occurrences, even when the total count matches. Here 19 displaced offsets came from one missing and one extra timestamp. Preserve the repeated-field guard and the original rate change.

## Vulkan submission during replay restart

The private Windows preview tested submitting queued Vulkan work on every 512th 32-byte gather instead of every 1,024th. With the shorter interval throughout the route, sampled video thread cost rose from 11.97 to 12.43 million cycles per original in the same 620 cutscene intervals. The limited trial uses the shorter batches only during the first 16 originals of a replacement stream. Each FIFO drain starts a fresh counter. No extra wait, guest command removal or clock adjustment is requested. The default stays at 1,024 gathers.

Compare the first 34 gameplay intervals after the unskipped escape cut using `scripts/check_preview_pacing.py CASE 150102104724 150377780124 --guest-ticks --original-step 8108100 --gpu-clocks --streams`. The optional clock report uses the last complete query before the largest source gap and the first complete query after it. It gives offsets from each boundary in microseconds. The table shows the clocks before the gap. Each private clocks.csv row contains host start and end microseconds followed by graphics and memory MHz. Samples cannot establish the exact frequency within a wait.

| Submission policy | Graphics / memory MHz | Peak original gap (ms) | Peak submission gap (ms) | Extra submissions |
| --- | ---: | ---: | ---: | ---: |
| 1,024 | 600 / 810 | 21.547 | 18.349 | 29 |
| 512 throughout | 585 / 810 | 19.633 | 18.233 | 43 |
| 512 during restart | 1,695 / 7,001 | 20.348 | 18.329 | 44 |
| 512 during restart | 375 / 405 | 31.421 | 18.255 | 38 |
| 1,024 | 405 / 405 | 43.728 | 24.357 | 37 |
| 512 during restart | 675 / 810 | 26.105 | 24.200 | 37 |

At 405 MHz memory speed, the limited run had a shorter original gap than the control even at a lower graphics clock. At 810 MHz memory speed, the limited run had a longer gap. The samples do not establish a consistent speedup. Leave this switch experimental. Across all six runs, 1,579 original intervals and 1,124 gameplay polls per run matched the control. Both workers drained. In-cut input and sampled state agreed on 2,306 polls per run, with up to 23 timestamps differing by at most 152 ticks. The full audio recording checks still reported timing errors after the last signal.

## Audio shutdown timing

Four private Windows process-loopback runs recorded host timestamps immediately before and after the Cubeb stream stop call. Each recording had one packet timing discontinuity, overlapping the stop call. Every selected interval, the final original and all packets through the last signal passed continuity checks. The final signal here means a packet with peak amplitude above one, not a listening test.

| Run | Last signal to stop request (ms) | Stop call (microseconds) | Packet timing error (ms) |
| --- | ---: | ---: | ---: |
| Full Disc 2 transition | 102.163 | 351 | 4.160 |
| Early shutdown | 95.470 | 323 | 7.673 |
| Early shutdown repeat | 111.413 | 376 | 3.352 |
| Early shutdown with a 250 ms delay before stop | 366.146 | 261 | 8.140 |

The deliberate delay moved the fault with shutdown. It exists only in the diagnostic build. The evidence points to loopback timing at stream shutdown. It does not establish whether a particular driver or the audio backend produced the discontinuity. The full run matched all 1,579 original intervals and 1,124 gameplay polls and drained both workers. The three shorter runs matched all 324 pre-cut polls and ended during cutscene warmup, before both workers resumed. They cannot validate replay recovery.

Use check_preview_pacing.py --audio-shutdown on an instrumented trace. Sound clock records use the form `[sound clock] EVENT us=VALUE` on the host monotonic clock. Each start and stop needs a matching completion (started or stopped), followed by destroyed on teardown. The selected interval must lie inside the last running stream. Negative fault offsets precede the stop request. A positive last-signal-to-stop interval means the signal ended before stop. The checker preserves the original full-recording error and nonzero exit even when the fault overlaps stop. A later signal still fails signal continuity.

## Presentation after replay restarts

On return from the Disc 2 escape cutscene a 46.203 ms original publication gap included a 39.406 ms video-thread sample with only 0.72 million thread cycles. The corresponding compositor Present took 51 microseconds. The cause of this specific wait is unresolved.

The private two-worker preview can use up to two refresh slots of the existing 40 ms presentation reserve on delayed single-field originals. It retains at least 20 ms between source publication and the planned original deadline, leaves the continuous clock projection unchanged and preserves every original. The option is limited to the first 16 frames of a replacement recording, with one slot available on the last frame. The worker start must have continuous camera history. Clock resets, repeats, pressure holds, larger guest steps and rates outside 120 to 180 Hz keep their existing scheduling. No change to the stable renderer.

The native test exercises 14 stall positions at six simulated refresh rates. It checks ordering, remaining reserve and return to the control schedule, including the first frame after the restart window. Windows measurements below used the same checkpoint at 165.003 Hz. For the slot comparison, the captured original host and guest timestamps were replayed through both scheduling paths. Slots are planned refresh intervals, not physical display measurements.

| Live run | Largest source gap (ms) | Planned slots at that gap, control to trial | Largest submission gap (ms) | Submissions/s |
| --- | ---: | ---: | ---: | ---: |
| Previous scheduling | 46.203 | 7 to 5 | 42.142 | 159.903 |
| Trial | 42.993 | 7 to 5 | 30.350 | 160.803 |
| Repeat | 54.231 | 9 to 7 | 27.762 | 160.057 |
| Final frame allowance reduced | 40.672 | 6 to 4 | 26.183 | 161.671 |

Rows cover the 400 intervals after gameplay returned. The first two trials used the full allowance throughout the restart. In the last trial the following original moved from three to four slots relative to its predecessor. Across the entire route each trial matched 1,579 original intervals, 324 pre-cut and 800 post-cut polls. Both replay workers drained. Loopback passed through the last signal but the full recording failed in the quiet tail. Scheduling can shorten a presentation gap while the source wait persists. The visible result still needs verification.

## First launch CPU contention

On the Windows i5-11400 and RTX 3060 Ti test PC, two already used D3D11 worker builds gave similar results before the Disc 2 escape cut. A byte-identical copy of the newer worker under a fresh executable name reproduced the slowdown. The two workers consumed almost eight logical processors together during the initial burst. This isolates a first-launch cost but does not identify the driver or compiler responsible.

All rows cover the same 162 original intervals and 324 matched gameplay polls. CPU figures are process CPU seconds per second of host time. The deficit is the largest accumulated loss of guest time in the interval. The older control completed and drained, then the separate audio collector exceeded its shutdown wait because its duration still targeted the long test. Later short tests used a 12-second collector.

| Worker launch | Producer CPU | Workers CPU | Submissions/s | Peak deficit (ms) |
| --- | ---: | ---: | ---: | ---: |
| Older, repeat | 0.717 | 0.491 | 159.824 | 13.05 |
| Updated, repeat | 0.715 | 0.488 | 159.084 | 12.42 |
| Updated, fresh name | 1.117 | 7.996 | 143.497 | 33.90 |
| Fresh, four logical processors from startup | 0.887 | 3.950 | 156.124 | 15.99 |
| Fresh, temporary limit | 0.915 | 3.931 | 152.790 | 24.51 |
| Fresh, temporary limit, full route | 0.853 | 3.873 | 156.475 | 16.01 |
| Short trial repeated, no limit triggered | 0.655 | 0.375 | 160.203 | 13.10 |

The private supervisor uses scripts/preview_worker_budget.py at the first checkpoint. Two busy polls during the first second trigger a temporary budget. Two quiet polls, invalid counters or the eight-second deadline release it. On this host only, the supervisor assigns each worker two separate logical processors and restores its inherited mask. The short trial restored both masks at 3.953 seconds. No changes to the original renderer, compositor or desktop affinity. Retain this as an experiment until other CPU topologies and cold starts have been measured.

The long run restored both masks at 3.891 seconds. All 1,579 original intervals and 1,124 gameplay polls matched and both workers drained. Guest speed averaged 100.038%. After the cut the preview reached 159.903 submissions/s but had a 42.142 ms gap, with the largest source gap at original 1490. Loopback remained continuous through the last signal. The full recording failed on a 9.351 ms timing error in the quiet tail.

## Replacement cutscene motion

The [earlier crop matches](#escape-cutscene-rendering) came from the replay textures themselves. Different transform writes did not guarantee different visible RGB. The private Windows workers had applied their six-interval motion check only to recording one. They now read the published stage on each original and reset motion history when the stream changes. They replay the cutscene opening without displaying extra poses until enough changed positions have accumulated. Gameplay keeps its ordinary geometry check.

The diagnostic compositor compared all 229,376 RGB pixels of each pair of worker textures before scaling. In three windows aligned by guest time the earlier workers produced 39 identical pairs among 54 in the opening and zero among 37 later. The replacement produced zero among 20 in the opening and zero among 39 later. The smallest difference covered 1,619 pixels. Across the entire instrumented windows, including their unmatched edges, all 63 replacement pairs differed. These tests cover only intervals with both workers submitted. RGB differences alone cannot verify smooth motion or correct geometry.

Use check_preview_pacing.py --guest-ticks --source-pairs with a private readback trace. Each source_rgb record contains the original number, pixel count, changed pixel count, peak absolute channel difference and sum of absolute RGB differences. The check requires a comparison for every two-pose interval and rejects identical pairs, unpaired probes and empty coverage. Performance measurements exclude the readbacks.

Without readback the same 715 single-field intervals averaged 147.061 submissions/s at 100.022% guest speed, down from 157.203 submissions/s with the duplicate-prone opening. The last 620 averaged 160.460 submissions/s. Gameplay before and after the cut averaged 140.474 and 161.846 submissions/s. The short pre-cut span cost 1,113 producer CPU ms per guest second, up from 709 in the earlier run. Repeat that comparison before attributing the difference to worker changes. All 1,579 original intervals and 1,124 gameplay polls matched, both workers drained, and the 3,395 measured audio packets had zero timing error. The complete route averaged 100.042% game speed.

## Escape cutscene rendering

The private 165 Hz preview now tests the full unskipped Disc 2 escape cutscene with its own replacement recording. It retires gameplay commands on entry and cutscene commands on return. Previously, geometry from a repeated 146-field interval counted toward a restart at original 466, one frame before a six-field hold. Both initial and replacement recording now require two consecutive indexed samples with a clean camera and one new field each. In this test recording resumed at 469.

In a hidden run without pixel readback, originals 467 through 1182 covered 715 consecutive single-field intervals. The compositor went from 59.948 submissions/s with no extra poses to 157.203 with 1,160 extras. Guest speed was 100.003% and 100.004% respectively. Producer CPU time rose from 690 to 814 ms per guest second. The rest of the cut included slower original cadence and 387 further submissions beyond the originals. No poses crossed the 214-field return gap. The original game also had that gap.

Across the [matched route](#disc-2-escape-transition-timing), both workers drained three streams. All 1,579 intervals and 1,124 gameplay polls matched the control. Among 2,306 in-cut polls, input and sampled state agreed but 22 timestamps differed by up to 119 guest ticks. Loopback passed through the last signal and failed in the quiet tail.

Two separate diagnostic runs sampled RGB before the frame marker and presentation. In 90 intervals with both adjacent originals sampled, all 155 extra center crops differed from those originals, but 12 pairs matched each other. A second run sampled every sixth pixel in each direction across the entire target. All 129 extras in 78 comparable intervals differed from the adjacent originals. Four of 51 pairs matched each other at originals 542, 544, 545 and 546. Different samples can reflect rendering differences alone. Inspect the dark sequence around 540 for missing motion before enabling this route for players. These readbacks are excluded from performance figures.

## Late variable refresh detection

The private Windows preview can now start synchronized on a VRR-capable flip chain and change the interval and flags of later presents. Creation still requires an explicit preview request, DXGI tearing support and a capable output to reserve the flag. The visible compositor checks the driver at half-second intervals. A failed query or loss of driver permission restores synchronized presentation. A rejected chain or rejected variable present disables further switching for that chain. The display checker keeps the surface observation paired with the preceding present across a mode decision.

Two hidden 2560 x 1440 Windows trials used the unskipped [escape route](#disc-2-escape-transition-timing). The first stayed synchronized with 2,952 successful calls. In the second a test hook alternated the request bit at probe time without changing the driver. All 15 changes took effect on the following present. DXGI accepted 1,679 calls with ALLOW_TEARING and 1,284 synchronized calls on the same chain. Both runs matched 1,579 original intervals and 324 plus 800 gameplay polls against the originals-only control at 100.000% and 100.001% game speed respectively. Audio passed through the last signal but failed the quiet tail check. This tests mode changes under load. Actual G-SYNC activity and visible pacing still require a visible surface test.

## Disc 2 escape transition timing

Windows private 165 Hz tests started after the second gate. Each pair used the same checkpoint and inputs. The reference kept the older CPU routing and disabled supplemental rendering and recording. The candidate also routed two small guest code ranges through the JIT as in the [Mantis tests](#short-vertex-comparisons). Both workers drained the replacement stream on each active run.

| Route | Original intervals matched | Gameplay polls before / after | Game speed over route | Submissions/s after return | P99 gap after return |
| --- | ---: | ---: | ---: | ---: | ---: |
| Start during cut, older routing | 848 | 324 / 856 | 100.004% | 162.482 | 11.951 ms |
| Start during cut, candidate | 848 | 324 / 856 | 100.010% | 162.482 | 11.942 ms |
| No skip, candidate | 1,579 | 324 / 800 | 100.001% | 161.850 | 12.128 ms |

With Start, producer CPU milliseconds per guest second fell from 832 to 742 before the cut and 934 to 873 after it. These are single runs. Without Start the candidate submitted 269 extra poses before the cut, zero during it and 680 afterward. Original timing changed within the cut, including three-field steps. The longest submission gap across loading was 3.570 seconds. This route still needs cutscene rendering and visible pacing checks. Loopback was continuous through the last signal but failed the full recording check in the quiet tail.

Use check_preview_pacing.py with --guest-ticks --streams --cadence-control CONTROL over the complete route. It compares each ordered original timestamp, including the exact endpoints, even where field spacing changes. Use --original-step 8108100 --poll-control CONTROL separately on the two gameplay spans. All sampled gameplay state and timestamps matched. Inside the cut the sampled state and input matched, but two of 570 poll times differed with Start (up to 41 ticks), and 16 of 2,306 without Start (up to 152 ticks at 486 MHz). The cadence comparison alone cannot establish identical input timing or physical display refresh.

## Short vertex comparisons

The held-stick Mantis preview sampled eight million immediate vertex comparisons. Of these, 1,366,927 requested three bytes, 2,051,933 requested 16 to 31 bytes and 1,392,233 requested 32 to 63 bytes. The [short-range helper](../src/vertex_index_bounds.h) compares three bytes directly and uses SSE2 for 16 to 128 bytes. Loads at the ends can overlap but stay inside the request. Larger AVX2 comparisons and page checks are unchanged. Every request reads current bytes. There is no address-only reuse.

A separate Windows MSVC /O2 test retained the order, sizes and low 20 offset bits of the first 1,048,576 sampled requests. It compared the 939,469 shorter than 512 bytes using two equal synthetic buffers. After four warmups, 12 alternating measurements per implementation took a median 16.132 ms with variable-length memcmp and 8.758 ms with the helper. This isolates comparison work and omits live memory contention. The native guard-page test checks unaligned nonzero inputs at 16 offsets and every high-bit mismatch position through 129 bytes, plus the existing immediate recorder checks through 512 bytes.

In the [held-stick comparison](#matching-game-thread-state) two helper runs matched all 1,108 polls and 554 original intervals each. They reached 97.573% and 99.614% game speed with 915 and 817 supplemental submissions. Both stopped recording under pressure. Audio remained continuous through the last signal with later tail errors. The isolated savings do not establish a sustained gameplay improvement.

Sampling native dispatches in a third run identified two frequently visited ranges also seen in earlier pursuit measurements. Adding 80020680-800206d0 separately to the private JIT override changed 550 controller timestamps by up to 60 guest ticks. Reject this option even though the sampled player and camera values agreed.

With the short-range helper and private routing `80003100-80020000,80025090-8002515c,80025220-800252a4,80025c04-80025fd8,80030000-8004be00`, both held-stick runs matched all 1,108 polls against the earlier originals-only control. Between complete graphics waits the game thread used 8.847 and 8.887 billion cycles versus 10.353 and 10.354 billion with the previous routing and same helper. This measures the CPU work between waits, not the whole process. Do not configure these overrides in the public runtime.

| Held stick | Speed | Submissions/s | Extras | p99 gap | Guarded intervals | Packets drained per worker |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First | 99.271% | 152.972 | 870 | 18.207 ms | 48 | 764 |
| Repeat | 99.924% | 165.004 | 971 | 6.324 ms | 0 | 767 |

Both ran without recording retirement. Outside load was 2.046 and 1.762 CPU seconds per second respectively. Loopback remained continuous through the last signal and failed during the quiet tails. These hidden submissions do not establish sustained 165 Hz display output.

The centered-stick cross-check reached 100.001% game speed and 164.539 submissions/s, matching 1,108 polls including three health changes. Recording retired after the measured interval when gameplay became inactive. The quiet audio tail failed by 4.881 ms.

## Matching game-thread state

The three-field interval after Mantis Continue occurred exactly 126 originals after a nine-field interval in nine preview runs and two originals-only controls. Over the first 200 intervals from the end of the nine-field step, all had 199 single-field steps and one three-field step. Both controls submitted zero supplemental frames. One used the earlier CPU routing and had one failed verification chunk at shutdown. This shows the pattern survives disabling supplemental recording and changing the routing. It does not prove console parity. Preserve the repeated field.

Compare matched pre-Continue runs with `python scripts/check_preview_pacing.py ACTIVE 47007613224 51499500624 --guest-ticks --original-step 8108100 --poll-control CONTROL --audio --capture --cpu`. The private SI probe samples on the game thread when applying port 1 input. Each `[poll410]` line records the decimal tick, hex player address, health and two 64-bit FNV-1a hashes, followed by decimal button mask and main stick axes. Hash the first 0x5b4 player bytes and 0x80 bytes at the camera base. Keep logs private. This check requires two polls per field in the half-open window, identical state and inputs at every poll, exact original boundaries and cadence, supplemental submissions in the candidate and recording disabled throughout the control.

An earlier video-thread probe matched the camera at 555 ticks but disagreed on the player hash at 31 and health at one. That thread can sample during a game update. At the SI boundary all 1,108 polls matched their respective controls in each run, including all three neutral-stick health changes. The centered run had 605 unique player hashes and 425 camera hashes. Holding the stick at (206, 162) yielded 253 and 78. These are sampled regions and input fields, not proof of complete memory equality.

| Input | Game speed | Submissions/s | Supplemental submissions |
| --- | ---: | ---: | ---: |
| Centered | 100.441% | 161.852 | 936 |
| Held stick | 97.802% | 152.198 | 884 |
| Held stick repeat | 98.242% | 143.089 | 791 |

Both controls ran at 100.000% speed. The two held-stick runs retired recording under pressure at originals 928 and 809 respectively. All three active runs had continuous loopback through the last signal and later quiet-tail failures. Target the held-stick slowdown separately from the three-field step.

## Pacing replacement workers

In the private Windows preview a slow Vulkan fence wait led back through staging texture readback to the pending EFB copies to guest RAM. Stack captures identified that path in Mantis (53.482 ms) and Disc 2 escape (49.705 ms). The compositor's 45.252 ms Mantis Present call fit inside the fence wait. The Disc 2 GPU reported 255 MHz graphics and 405 MHz memory before the wait, then 1,695 and 7,001 MHz after it. These are sampled clocks, not evidence that a particular power transition caused the wait. The original renderer still completes every required guest copy.

The [D3D11 worker helper](../src/preview_pose_pacing.h) issues an event after releasing each of the first 12 replacement packets and handling its image. It polls without repeatedly flushing. Completion, query failure or a 16 ms polling deadline releases the worker to process more commands. Driver calls and scheduling can exceed that deadline. No wait is added to the original renderer, compositor, initial stream or later packets. This does not change system settings. Lowering worker GPU priority alone still left a 37.341 ms fence wait and is excluded.

Use `scripts/check_preview_pacing.py CASE ARM END --original-step 8108100 --decode-overlap --streams --audio --cpu` from the logged replacement arm through ARM + 34. These Windows tests targeted 165.003 Hz at 1x on an RTX 3060 Ti. The trigger varied by several originals. Longer Disc 2 windows cover 420 intervals from the same arm.

| Disc 2 run | Peak original gap (ms) | Peak Present entry gap (ms) | Peak Present duration (ms) | Extras | Longer game speed | Longer submissions/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 45.067 | 35.777 | 32.390 | 50 | 100.002% | 163.009 |
| Control with stack sampling | 57.590 | 44.090 | 40.875 | 43 | 99.976% | 161.576 |
| Worker event probe | 23.475 | 24.154 | 0.096 | 47 | 99.997% | 162.862 |
| Worker event repeat | 36.013 | 18.330 | 9.186 | 50 | 100.000% | 163.290 |
| Worker helper | 25.958 | 18.352 | 0.134 | 39 | 100.004% | 162.004 |

All five Disc 2 runs kept all 420 single-field steps and passed the stream checks. Both workers consumed all 494 replacement packets with the helper. The tradeoff was fewer supplemental frames during startup in that run. Host load and GPU clocks varied. The data supports further testing in the private preview.

Mantis also reduced the 34-interval peak original gap from 66.932 to 22.080 ms and the peak Present entry gap from 48.507 to 18.270 ms. The final build recovered after an earlier game-speed retirement and both workers drained all 777 replacement packets. Over 420 intervals it reached 100.001% game speed and 163.011 submissions/s. Like the control, one interval lasted three fields. The longer window still had a 51.234 ms original gap. Omit the fixed step when inspecting this mixed window. An earlier event probe stopped recording under game-speed pressure near shutdown and failed the stream check. The successful runs had continuous loopback through the last signal but later quiet-tail timing errors. Physical refresh pacing and visual equivalence remain unverified.

## Gameplay restart spacing

On Windows with the private hybrid profile, the video thread spent 42.870 ms on the last 250 gathers of a Mantis drain while consuming 0.921 million thread cycles. A compositor Present call overlapped 35.565 ms of that span. Disc 2 showed 31.330 ms of overlap with a 38.429 ms sample. These elapsed times overlap and cannot be added. The checker reports intersection time in nanoseconds and keeps cycle and gather counts for the entire sample. Removing recorder timing probes still produced 44.467 ms of overlap in Mantis. Keep the probes available.

A private trial waited eight original frames from the first eligible four-frame polling slot before asking for a replacement gameplay recording. It observed every original and reset when readiness dropped or the sequence broke. Only supplemental recording waited. Initial capture, cutscene scheduling and the game clock are unchanged.

Use `scripts/check_preview_pacing.py CASE FIRST LAST --guest-ticks --original-step 8108100 --decode-overlap --streams --audio --cpu` for the matched 34 intervals. Mantis starts at 60,783,275,124 ticks and Disc 2 at 143,112,922,524. Add 275,675,400 ticks for each end. Compare the maximum gap between original publications, maximum time between Present entries and supplemental submissions across that same window.

| Route | Additional originals before rearm | Original gap (ms) | Present gap (ms) | Extras |
| --- | ---: | ---: | ---: | ---: |
| Mantis | 0 | 61.148 / 21.175 | 38.849 / 18.331 | 44 / 49 |
| Mantis without probes | 0 | 57.762 | 48.568 | 40 |
| Mantis without probes | 4 | 25.779 | 18.600 | 42 |
| Mantis without probes | 8 | 21.302 | 18.308 | 42 |
| Disc 2 | 0 | 44.772 | 34.526 | 48 |
| Disc 2 without probes | 4 | 44.961 | 20.742 | 41 |
| Disc 2 without probes | 8 | 20.077 | 18.263 | 40 |
| Mantis repeat with probes | 8 | 55.176 | 39.447 | 33 |
| Disc 2 repeat with probes | 8 | 44.921 | 34.250 | 30 |

All ten runs preserved the 34 single-field intervals and passed the stream checks. Loopback stayed continuous through the last signal but failed later in each recording. The last two trials used consecutive readiness checks and restored the normal recorder instrumentation. Their largest individual overlaps reached 34.018 and 29.042 ms. Outside load and restart alignment varied. A fixed delay lost supplemental frames without reliably removing the stall, so keep the current polling behavior. Investigate which graphics operation blocks both paths before changing game timing.

## Recording recovery across transitions

Use `scripts/check_preview_pacing.py CASE FIRST LAST --streams --audio --cpu` on the Windows preview. Timing uses the selected originals. Stream checks cover the entire session. They match every recording offset with both worker logs and each display restart, reject supplemental submissions outside the active recording and require both workers to submit again and consume the entire last recording through shutdown. Earlier retired recordings have publication counts but no final consumption counters. Keep using `--retry-drain` for the specific inactive, room return and readiness sequence. A same-room restart alone cannot establish that sequence.

With the [private hybrid profile](#mantis-original-cadence) and normal protection, a Start press at 55.84 billion ticks produced no Mantis restart before shutdown. A later A press around 58.56 billion ticks resumed recording in two runs. Disc 2 crossed from area27b through demo27b and back with Start at 141.04 billion ticks. All three restarts passed stream checks.

| Hidden 165.003 Hz run | Originals | Game speed | Submissions/s | p99 gap | Max gap | Final packets per worker |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Mantis | 2036-2800 | 99.999% | 162.656 | 7.149 ms | 54.545 ms | 842 |
| Mantis repeat | 2036-2800 | 98.886% | 123.849 | 24.090 ms | 48.624 ms | 168 |
| Disc 2 escape | 728-1190 | 100.002% | 162.407 | 8.863 ms | 34.656 ms | 500 |

Both Mantis windows had 763 single-field steps and one three-field step near 61.8 billion ticks with an explicit repeated-original marker. The repeat had 39 protected intervals and two further recorder stops. Outside CPU usage rose from 0.812 to 2.532 CPU seconds per second. This comparison does not isolate the cause. Disc 2 kept all 462 single-field steps but publication at original 733 took 44.772 ms between originals. Loopback was continuous through the last signal in all three runs and failed timing checks later in each tail. These measurements do not establish physical refresh timing or visual correctness.

## Mantis original cadence

[The pacing checker](../scripts/check_preview_pacing.py) now counts intervals by original tick step independently of supplemental submissions. Use `--guest-ticks --original-step 8108100` for a known single-field NTSC window. This requires exact endpoints as well as every intermediate step. Omit the step on mixed-cadence gameplay or movies. The report still includes their distribution.

On the same private Windows Vulkan producer with recording deferred until a cutscene, Mantis ran at 95.169% over ticks 47,007,613,224 to 48,499,503,624. With recording forced on, two earlier runs measured 87.428% and 82.136%. A diagnostic routing the entire boot range through the fallback JIT measured 100.002% over the clipped window but included 24 double-field intervals and missed the requested end. It also had no sampled CPU flush waits. Reject that comparison. Routing through 0x8004be00 instead still lost the first boundary.

The selected diagnostic uses `80003100-80020000,80025c04-80025fd8,80030000-8004be00` in the private hybrid preview, leaving most of the middle region and the idle loop available to the native dispatcher. This producer sends manual overrides through its JIT. The public runtime has different manual fallback semantics. Do not apply these overrides to player settings.

All 184 intervals matched in a short forced run at 100.307% speed, 163.364 submissions/s, 316 extras and 8.142 ms p99. Game thread cycles between complete waits fell from 5.289 to 3.423 billion against the 82.136% control. Graphics waits were 1,621 versus 1,662 ms. Outside CPU usage also fell from 1.605 to 1.000 CPU seconds per second.

The longer window spans ticks 47,007,613,224 to 51,499,500,624. All 554 original intervals were single fields. Forced recording ran at 98.156% speed with 111.700 submissions/s, holding both lanes for 240 intervals. Normal protection retired the first 16-packet stream at original 317, restarted at 388 and published 654 more packets before retirement at 1043. It measured 100.174% speed, 160.125 submissions/s, 924 extras and a 12.138 ms p99 interval. Outside CPU use differed (2.851 versus 2.100). The last 369 intervals measured 164.346 submissions/s. Normal shutdown reported 14,807,090 native dispatches, 91 native exceptions and zero ordinary fallback steps alongside JIT routing.

The first 24-second extension outlasted the 19-second loopback process and failed its harness assertion. With a 28-second audio probe the repeat ran the same 554 intervals at 100.775% speed, 164.461 submissions/s, 954 extras and 6.384 ms p99. All 742 accepted packets were published. The inactive gameplay guard retired recording at original 1043. The generic stage-change message came from teardown. No room transition was established. The compositor drained all 1,678 originals. Loopback remained continuous through the last signal with a 7.862 ms quiet-tail error. Retry input was absent. Check recovery after Continue separately.

Heliport originals 500 to 930 preserved 430 single-field intervals at 100.000% game speed, 164.728 submissions/s and 6.465 ms p99. Both workers received all 759 packets. Windows loopback stayed continuous through the final signal but failed the full recording check with a 2.859 ms quiet-tail timing error. These hidden tests cannot establish scanout, image equivalence or full gameplay compatibility.

## Dynamic framebuffer updates

The Windows Vulkan Mantis preview tested the sparse snapshot worker again. Over 184 uninterrupted intervals, deferring vertex and transform reads measured 79.917% speed. Grouped vertex requests reached 82.952% against 82.707% for immediate recording. A probe checked up to the first 64 bytes of 699,628 sampled vertex requests against the later snapshots without differences. This does not prove whole-frame equivalence. Immediate data still occupied 5 to 8 MB per frame. Allowing dynamic updates to share matching earlier payloads saved 370,073,600 bytes in 4,096 requests, but the audited run reached only 80.207%. Keep reads at their original command positions.

In the immediate recorder all 4,096 sampled dynamic updates of at least 16 KiB matched the shadow. Comparing before every copy with one cached range cost more than copying in the alternating trial. Large updates alternated between two buffers with 448 or 896 KiB spans. [TextureShadow](../src/texture_snapshot_avx2.h) now retains two verified zero ranges and recognizes fully contained reads. A dynamic update can skip writing only if the whole shadow span and all current source bytes are zero. Overlapping writes invalidate both entries as needed. The recorder clears this state on reset. Unsupported CPUs still copy, and explicit snapshots and extended memory stay on the original path.

One run verified 1,280 skipped updates totaling 695,009,280 bytes and 22,528 large texture comparisons against full byte comparisons with no disagreements at those checkpoints.

Across ticks 47,007,613,224 to 48,499,503,624 with recording forced on, speed moved from 82.707% to 87.427% and from 77.109% to 82.137% on repeat. Outside CPU load also fell from 1.370 to 0.534 and from 3.140 to 1.605 CPU seconds per second. At closer outside loads the first control and second trial measured 82.707% and 82.137%. The write reduction is verified, but a gameplay speedup is not established. Both workers consumed all 386 and 358 packets in the revised runs. The speed guard withheld supplemental frames throughout both measured intervals.

Heliport originals 500 through 930 measured 99.999% game speed, 164.660 compositor submissions/s, 752 supplemental submissions, zero holds and a 6.441 ms p99 interval. Both workers consumed 761 packets. Windows loopback remained continuous through the last signal but the full recording failed with an 8.648 ms timing error in the quiet tail. The hidden run does not establish scanout.

## Alternating cleared textures

In 262,144 Mantis texture range checks, writable pages covered 1,118,363,712 of 8,060,284,288 bytes. A separate probe found two 16 KiB ranges whose private shadow stayed zero on all 37,877 reads. The preview's [two-entry check](../src/texture_snapshot_avx2.h) handles fully writable 16 KiB textures on AVX2 systems. It verifies zeroes in the shadow, invalidates overlapping entries before writes, clears both on reset and checks live memory on every call. Mixed pages, other sizes and unsupported processors keep the ordinary comparison.

Alternating which check ran first on 81,920 requests gave 157,578,568 timestamp-counter ticks for the original range comparison and 45,884,085 for the trial. Both agreed throughout. This measures eligible calls only. Tests cover partial pages, changed live bytes, simultaneous invalidation, replacement and forced fallback.

The same 184 continuously recorded intervals from guest ticks 47,007,613,224 to 48,499,503,624 measured 82.707% speed versus 83.524% previously. Sampled graphics thread cycles fell from 4.110 to 4.018 billion and graphics waits from 1,667 to 1,656 ms, while game thread cycles between waits rose from 5.137 to 5.267 billion. Outside CPU use was similar (1.37 versus 1.40 CPU seconds per second). Both workers consumed every packet in both runs. Neither run submitted supplemental frames in the measured interval. Keep this confined to the preview. The local savings did not improve game speed.

Heliport originals 500 through 930 measured 99.997% game speed and 164.304 compositor submissions/s with 749 supplemental submissions, no speed holds and a 6.523 ms p99 interval. Both workers consumed 760 packets. Loopback stayed continuous through the last signal but the full recording failed on a 7.743 ms quiet-tail timing error. The hidden run does not measure scanout.

## Initializing the recording shadow

The Windows preview allocated a 32 MiB byte vector with zero initialization and immediately cleared it again. [ResetCaptureShadow](../src/pose_copy_boundary.h) now assigns zeroes once for a fresh or changed allocation. Clearing only written pages requires the same storage, current size and tracked length. The caller still disables tracking for unsupported configurations. Tests cover stale sizes, replacement storage, missing tracking, zero length and resizing within reserved capacity.

The Mantis audit checked all 33,554,432 bytes after each of three starts, including two sparse resets. All were zero. With auditing off, the previous build spent 5.602 ms on initial shadow setup including a 1.303 ms redundant clear. The revised runs took 4.414 and 4.358 ms. Use the full shadow setup timer because the revised reset timer includes allocation.

Across guest ticks 46,107,614,124 to 51,994,094,724 the previous build measured 100.328% game speed with 68 supplemental submissions. The revised runs measured 99.166% and 98.402% with 58 and 51. Outside CPU usage was higher in both revised runs (1.678 and 1.751 CPU seconds per second versus 1.329). All three streams in each run published every accepted packet. Recording still retired under pressure each time. This saves setup work without demonstrating better sustained pacing. Windows loopback stayed continuous through the final signal but the revised runs had 7.950 and 12.587 ms quiet-tail timing errors.

## Retaining indexed transform bytes

The private preview previously compared a 36- or 48-byte transform with its shadow and read the live matrix again after invalidating page tracking. The [recorder](../src/vertex_index_bounds.h) now retains the first sample through comparison, marking and emission. The native test changes every live byte during marking, requires the first payload to retain the compared sample, then checks that the next request emits the new matrix only once. This closes the second-read window. It cannot guarantee an atomic guest write during the initial copy.

A hidden Windows Vulkan Mantis run at guest ticks 47,007,613,224 to 48,499,503,624 measured 83.515% speed, 1,683 ms waiting for graphics and zero supplemental submissions over 184 intervals. Earlier controls measured 84.116% and 82.544%. Both workers consumed all 376 packets. Native dispatches reached 28,151,236 with zero ordinary fallback, 30,641 native exceptions and 433,480 hook fallbacks. This is a consistency change with no established speed gain.

Heliport originals 500 through 930 measured 99.981% game speed and 164.163 compositor submissions/s with 748 supplemental submissions, zero speed holds and a 6.470 ms p99 interval. Both workers consumed 759 packets. Loopback stayed continuous through the last signal but the full recording check failed on an 8.373 ms timing error in the quiet tail. Hidden submissions do not measure physical scanout.

A separate probe counted 807,256 six- or seven-index groups among 1,048,576 groups. A trial replacing variable-width tail stores matched all 1,048,576 wide-group comparisons but none used the full-width input branch. Those packed inputs already use constant lane counts. The trial took 84,277,574 timestamp-counter ticks against 82,015,221 with the original code, alternating which ran first. Dropped the change.

## Matched Mantis recording pauses

Use `scripts/benchmark_fifo_overlap.py FIRST LAST ACTIVE CONTROL --capture-session ACTIVE_LOG --capture-session CONTROL_LOG --paused-control` for an active recorder against a run that paused. It checks both capture histories, intersects accepted originals with gaps bounded by two captures in the control and excludes the last accepted original and the next start observation. Even a one-frame restart splits the gap. Inspect the retirement reason in the session log before attributing pauses to pressure.

A hidden Windows Vulkan run retired recording three times under game speed pressure. Across the same 288 original intervals (46,553,559,624 to 47,323,829,124 and 47,534,639,724 to 49,099,503,024 guest ticks), two forced recording runs measured 82.669% and 81.371% speed against 102.250% during the pauses. This control covers recovery periods and is not a steady-state speed estimate.

| Run | Elapsed ms | Waiting for graphics ms | Sampled decode during wait ms |
| --- | ---: | ---: | ---: |
| Recording A | 5812 | 2644 | 2620 |
| Recording B | 5905 | 2683 | 2666 |
| Paused | 4699 | 1426 | 1419 |

The extra wait averaged 4.23 and 4.36 ms per interval. Focus on decoding and recording on the graphics thread. Preserve the game thread's synchronization point.

Separately, the two optional vector JIT ranges measured 82.268% versus 84.116% and 83.564% versus 82.544% at default routing over 184 continuously recorded intervals from ticks 47,007,613,224 to 48,499,503,624. No repeatable gain. Both workers received all 378 packets on the second vector trial. The loop had no completed packet pending at exit and the writer finished with zero queued and zero failed.

## Reserving the next command buffer

A hidden Windows Vulkan Mantis sample found 1,150,696 adjacent source spans in 1,572,864 command flushes. However, the 51,702 spans at least 1 KiB long accounted for 395,827,392 bytes and none started where the previous span ended. A private trial retained commands across gathers and flushed before buffer compaction, queued video events and drain exit. It measured 83.850% speed versus 84.327% for ordinary flushing. Keep ordinary flushing.

The recorder hands off its vector to a separate publisher. Reserving only the previous command count can force another allocation just before the end of the next frame. The [fresh-buffer trial](../src/pose_copy_boundary.h) adds one sixteenth of the previous size up to 32 KiB, rounds up to a 4 KiB boundary and caps the prediction at 4 MiB. Larger requests remain exact. It does not retain a spare buffer.

Over 320 frames the previous-size threshold would have been exceeded 28 times with 40,991,449 bytes already appended. The trial grew three times with 4,421,616 bytes appended. All six sampled packet audits passed and both workers consumed all 347 packets. Without audit counters, ticks 47,502,207,324 through 48,499,503,624 measured 83.835% speed and 1,099 ms waiting for graphics versus 84.327% and 1,101 ms. Both lanes were held across all 123 intervals. The change reduces allocation churn without an established gameplay speedup. Keep it confined to the preview.

Heliport originals 500 through 930 measured 100% speed, 164.862 submissions/s, 753 supplemental submissions, zero speed holds and a 6.460 ms p99 interval. Both workers consumed 761 packets. Loopback remained continuous through the last signal, followed by a 4.694 ms timing error during silence. Hidden submissions do not establish physical scanout.

## Mixed vertex pages

A Windows Mantis profile sampled roughly one in 32 calls over 288 recorded frames. Estimated timestamp-counter ticks per frame were 4.54 million in vertex capture, 1.57 million flushing command spans, 1.41 million reading textures of at least 256 KiB, 1.10 million reading smaller textures and 1.00 million in indexed transforms. Timers add overhead and nested categories can overlap. Of 1,023,885 vertex requests from 8 KiB to below 32 KiB in a separate run, the existing tracker already verified 1,016,960. In contrast, 491,698 of 1,599,467 requests from 2 KiB to below 8 KiB needed a comparison.

For that middle range, [CompareVertexPages](../src/vertex_index_bounds.h) tries individual pages after a whole-range miss. It compares every unverified fragment in order. A mismatch still passes the complete original range to the recorder. One trial avoided comparing 984,583,750 of 1,792,375,021 bytes over 458,752 crossing requests. Another trial alternated execution order on the same data. At 458,752 comparisons both paths agreed throughout, using 120,790,646 elapsed timestamp-counter ticks for whole reads and 107,516,985 for fragments.

With comparison timers removed, the fragment trial reached 84.468% speed and 1,104 ms of graphics waits versus 84.327% and 1,101 ms for the original path. Both trials covered ticks 47,502,207,324 through 48,499,503,624, with both lanes held throughout and all accepted packets consumed. Keep this experimental helper outside the default recorder. The aggregate difference is inconclusive.

The same trial in Heliport measured 99.998% speed, 164.580 compositor submissions/s, 750 supplemental submissions and a 6.456 ms p99 interval across originals 500 through 930. Both workers consumed 760 packets. Loopback passed through the last detectable signal with a 3.451 ms gap in the quiet tail. Hidden tests do not establish physical refresh pacing.

## Mantis worker controls

Four hidden Windows trials kept capture active through guest ticks 47,502,207,324 to 48,499,503,624 (123 intervals). Both lanes were held throughout. In the diagnostic control, each worker validated packet headers and released buffers without replay after ten packets. This discards graphics history and must stay out of gameplay. All four runs published and consumed every accepted packet on both workers with no remaining queue.

| Replay | Game speed | Producer waiting for graphics | Worker CPU | Compositor CPU | Outside CPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| Disabled | 83.555% | 1,099 ms | 0.070 | 0.045 | 1.178 |
| Normal | 76.180% | 1,223 ms | 0.689 | 0.031 | 2.596 |
| Normal | 80.984% | 1,134 ms | 0.563 | 0.054 | 1.520 |
| Disabled | 83.271% | 1,110 ms | 0.025 | 0.038 | 1.185 |

CPU columns give CPU seconds per host second. Background load varied, so the difference in game speed cannot be attributed to replay alone. Even with both workers mostly idle the producer lost over a second to graphics waits in about 2.46 seconds. Prioritize the producer's recording and decoding work.

Two further trials disabled only pose calculation for held images on one worker, alternating lanes. For 124 held originals per trial, paired input digests matched. The modified worker used 1.584 versus 1.633 billion thread cycles and 1.590 versus 1.697 billion respectively. Both workers consumed all 373 and 345 packets. Keep this option disabled pending visual recovery checks. A packet may prepare transforms for the next image.

The [pacing checker](../scripts/check_preview_pacing.py) now separates compositor and combined worker CPU cost, including the span with the largest guest deficit if it lasts at least 500 ms and the sampling gaps stay within 200 ms. In the earlier 757 ms deficit, the producer used 1.499 CPU seconds per host second, the workers 0.232, the compositor 0.039 and other processes 2.540.

## Loopback at stream closure

Rechecking nine Mantis and three Heliport Windows recordings found continuous packet timing through the last above-floor packet in all twelve. One recording passed throughout. Eleven retained a full-recording failure, each a single 3.003 to 15.129 ms timestamp gap 6 to 14 packets after the last signal packet. In those eleven runs that packet ended 45.2 to 106.6 ms after the final original submission returned.

A separate silent control captured its own process with WASAPI loopback at 48 kHz while opening, stopping and releasing three shared-mode render clients. The process continued recording for about 260 ms between each stop and release. Of 943 packets, three gaps coincided with starts and three with releases. The three gaps measured 11.843, 9.185 and 13.769 ms. Each following packet carried a timestamp within 1 ms of the corresponding release. No gap coincided with stopping alone. This reproduces the symptom without game playback. It does not establish the cause of every game trace or validate audible quality.

On full-recording failure with verified coverage through the final original, the [audio checker](../scripts/check_preview_audio.py) now reports `continuous_through_last_signal` when the tail can be read reliably. It checks intervening silence if signal returns. A packet has signal when its peak exceeds one and it is not flagged silent. Keep the full failure and the existing 2 ms tolerance. Give priority to timing errors during playback, including any continuing signal after the final image.

## Packed byte indices

In two Mantis traces the combined pose workers used 0.052 and 0.050 CPU seconds per second during their longest recording pauses. The main opportunity remains active recording. A separate sample found 2,890,086 individual byte indices in 33,477 draws using three adjacent one-byte indices.

The private recorder now uses [ScanByteTriples](../src/vertex_index_bounds.h) for groups of at least six vertices with a three-byte stride and exactly three indexed bytes at offsets zero through two. Other layouts retain their previous paths. Live array reads remain in component order. The scanner uses SSE2 and treats 255 as a skip in each lane independently. The native test covers guarded buffers, an unaligned 65,535-vertex draw and the short-draw fallback.

Alternating execution order on identical Mantis commands produced 32,768 matching comparisons over 1,058,416 vertices. The three scalar scans took 8,089,132 timestamp-counter ticks versus 2,232,046 for the packed scan including measurement overhead. The savings apply only to this operation.

With instrumentation removed and normal speed protection enabled, guest ticks 46,107,614,124 through 51,994,094,724 measured 99.896% average speed, 64.020 submissions/s and 50 extra submissions. The slowest half-second still fell to 77.929% with a peak deficit of 185.748 ms over the selection. This run does not establish an overall speedup.

Heliport originals 500 through 930 measured 100.002% game speed, 163.999 submissions/s, 747 extra submissions, zero speed holds and a 6.532 ms p99 interval. Both workers consumed 760 packets. Windows loopback was continuous through each final original. Full recordings still failed with timing errors during shutdown (4.846 ms Mantis and 9.264 ms Heliport). Hidden tests do not verify physical display pacing.

## Slow recording restarts

The preview [startup guard](../src/guest_speed_guard.h) still stops recording after two consecutive samples below 85% game speed. It now also stops after three consecutive samples below 93%. Each sample covers at least 133.33 ms of guest time and four intervals, discounting the largest hitch. Recovery ends this startup check. Pauses and discontinuities leave the decision to the ordinary guard.

Two Mantis restarts previously continued for 40 and 48 fields. After field 25 they lost another 35.6 and 81.9 ms while submitting zero and six additional poses respectively. Both new runs stopped the first retry 25 fields after arming, including 24 measured intervals. This trades some extra poses for earlier protection of the game clock.

The [pacing report](../scripts/check_preview_pacing.py) measures the maximum excess of host time over guest time across any contiguous span of original frames in the selection. This exposes temporary delays even when the game catches up. Windows Mantis results for ticks 46,107,614,124 through 51,994,094,724 follow.

| Startup check | Game speed | Largest deficit | p99 interval | Extra submissions | Other CPU seconds per second |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous | 98.724% | 312.6 ms | 24.452 ms | 69 | 1.223 |
| Revised | 100.231% | 154.9 ms | 24.242 ms | 59 | 1.254 |
| Revised repeat | 94.666% | 757.1 ms | 30.341 ms | 54 | 2.425 |

The different background loads and capture timing preclude a general performance claim. Sustained Mantis recording remains too expensive. Heliport originals 500 through 930 reached 100.008% speed, 165.008 submissions/s, 754 extra submissions, zero speed holds, a 9.067 ms maximum deficit and a 6.310 ms p99 interval. Both workers consumed all 757 Heliport packets. Loopback stayed continuous through the last original but shutdown timing errors persisted in all three revised runs (3.003, 12.021 and 6.962 ms). Hidden submissions do not verify physical refresh pacing.

## Packed vertex scans

The preview [index scanner](../src/vertex_index_bounds.h) now uses constant output widths for packed five- and seven-index vertices, as it already did for six. The final vertex seeds the bounds even for longer draws. An alternating Windows comparison matched 173,917 scalar checks at a protected page boundary. For four vertices with five indices and a ten-byte stride, median thread cycles per call fell from 36.71 to 30.56. With seven indices and a 17-byte stride they fell from 38.91 to 31.80.

The same 184 sustained Mantis intervals measured 84.641% speed and 1,651 ms waiting for graphics, versus 82.162% and 1,684 ms previously. Outside CPU load also fell. A single run cannot establish a gameplay gain. All 368 optional draws in that interval were held. Both workers consumed all 368 recording packets over the entire run. A separate trial rechecking protected pages for 128 to 511 byte reads measured 82.090% and 1,720 ms of waits. Keep direct comparisons for these reads.

Heliport originals 500 through 930 measured 100.001% game speed, 164.862 submissions/s, 753 supplemental submissions, no speed holds and a 6.330 ms p99 interval. Both workers consumed all 763 packets. Windows loopback stayed continuous through the final original in both scenes. Full recordings failed with 10.492 ms and 6.903 ms timing errors respectively during shutdown. Hidden compositor submissions do not establish visible refresh pacing.

With normal capture pauses enabled, the same Mantis tick range reached 98.948% speed, 67.808 submissions/s and 26 supplemental submissions. The guard held both lanes for 16 intervals. Loopback remained continuous through the final original with a 6.654 ms shutdown error. This remains a fallback under pressure, with uneven delivery (24.241 ms p99).

## Reusing published commands

The hidden Windows Mantis producer already batches commands and extends contiguous spans. Explicitly enabling both measured 82.162% speed and 1,684 ms of graphics waits. Disabling both measured 79.644% and 1,829 ms over the same 184 uninterrupted intervals. Keep batching enabled.

A separate instrumented run measured a median of 4,850 copies and 1,455,784 command bytes per original. Reserving exactly the previous frame size still required 28 mid-frame reallocations across 353 packets, moving another 40,991,449 bytes. The existing experimental recycling path required two across 352 packets, moving 2,930,125 bytes. Median summed timestamp-counter ticks inside command appends fell from 977,316 to 356,385. This includes instrumentation and excludes queue management.

The [bounded spare](../src/pose_copy_boundary.h) keeps at most one completed command buffer up to 4 MiB under the writer lock. A new reservation rounds to a 64 KiB block within that limit. Larger frames still use their full size. Displaced storage remains with the publisher until after unlocking. Both the audited and timing runs retrieved a spare 253 times before packet 256 and made two explicit reservations. All six sampled packets matched command bytes, update positions, metadata and payloads. Both workers consumed all 350 audit packets and all 306 timing packets.

The bounded run measured 80.557% speed and 1,720 ms of waits. The speed guard held both lanes on 183 of 184 intervals. Only one supplemental submission reached the compositor. The completed audio file was continuous through the last original and reported a 5.220 ms shutdown timing error. A preliminary read during recording had an incomplete timestamp. There is no established end-to-end gain. Keep reuse opt-in.

Heliport originals 500 through 930 measured 99.999% game speed, 165.004 compositor submissions/s, 754 supplemental submissions, zero speed holds and a 6.401 ms p99 interval. Both workers consumed 761 packets through original 1061. Loopback remained continuous through that original. The full recording failed on a 7.915 ms timing error during shutdown. Hidden submissions do not measure physical scanout.

## Mantis CPU placement

Five hidden Windows Vulkan runs used the same producer and two below-normal-priority Direct3D 11 workers on an i5-11400. Windows reported six physical cores with two logical processors each. The compositor and loopback retained all twelve logical processors. The sustained diagnostic below kept recording active. Each run covered guest ticks 47,007,613,224 to 48,499,503,624.

| Producer placement | Worker placement | Game speed | CPU waiting for graphics |
| --- | --- | ---: | ---: |
| Four cores, both threads | Remaining two cores | 83.107% | 1,648 ms |
| Unrestricted | Unrestricted | 78.510% | 1,770 ms |
| Four cores, one thread each | Remaining two cores | 83.749% | 1,643 ms |
| Four cores, one thread each | Remaining two cores | 79.994% | 1,724 ms |
| Unrestricted | Unrestricted | 82.585% | 1,685 ms |

The [pacing checker](../scripts/check_preview_pacing.py) now reports how many intervals and individual supplemental lanes the guest speed guard held. For all five windows it held both lanes in all 184 intervals. There were zero supplemental submissions. Both workers consumed all accepted packets. These tests measure recording under pressure and cannot estimate the cost of active supplemental drawing. Preview CPU usage ranged from 2.04 to 2.17 CPU seconds per wall second, with outside load ranging from 1.19 to 2.10. Placement results overlapped, so leave scheduling unrestricted.

Audio was continuous through the last original in each run. Four full recordings reported timing errors during shutdown. Reading one CSV before the loopback process stopped exposed a diagnostic crash on a partial packet. The checker now reports malformed fields and preserves earlier timing errors if a truncated suffix prevents locating the last signal.

## Sustained Mantis recording

Use [the overlap benchmark](../scripts/benchmark_fifo_overlap.py) with `--sustained` and one `--capture-session` per folder, in order. It rejects incomplete windows and restarts. Ordinary comparisons now report matched and requested interval counts. The normal speed guard left only 14 and 3 shared intervals with two earlier runs, too little to evaluate the short-read trial.

For this hidden Windows diagnostic only, the existing after-cut pressure setting kept recording active before the cut. The preview's normal protection is unchanged. All five runs covered the same 184 intervals from guest tick 47,007,613,224 to 48,499,503,624. Both workers consumed every accepted packet in each run. These are game speed measurements during sustained recording, not physical display rates.

| Producer | Speed | CPU waiting for graphics | Sampled video thread cycles |
| --- | ---: | ---: | ---: |
| Before page miss optimization | 80.859% | 1,741 ms | 4.246 billion |
| Page misses and AVX2, first run | 83.694% | 1,660 ms | 4.025 billion |
| Page misses and AVX2, second run | 82.343% | 1,696 ms | 4.097 billion |
| Additional short comparisons, first run | 78.375% | 1,757 ms | 4.287 billion |
| Additional short comparisons, second run | 78.460% | 1,767 ms | 4.331 billion |

The second page miss sample was initially intended for an alternating test. The executable hash and session trace identified it as another baseline run. The corrected alternating test was separate and excluded from the table.

A probe counted 725,046 reads below 64 bytes among 1,163,774 comparisons. A fixed-width SSE2 trial kept overlapping reads independent and reduced elapsed timestamp-counter ticks from 77,421,108 to 68,518,382 over 98,304 groups per implementation. Both integrated runs were slower and the game thread also consumed more cycles between waits. Keep the previous comparator. The earlier page miss change retained its advantage here, though one pre-change run cannot establish a general speedup.

## Vertex page misses during recording

The Mantis recorder sampled 112 frames. Grouped primitive capture was the most expensive sampled callback, at a median estimated 4.92 million timestamp-counter ticks per frame. This estimate includes timer overhead and nested calls.

The [page miss table](../src/vertex_index_bounds.h) uses one byte per 4 KiB page in a 32 MiB window. After a failed page proof, another read that starts on the same page and covers at least those pages goes straight to byte comparison. The table never grants permission to skip a read. The recorder clears it on reset and each frame. Bounded comparisons of at least 512 bytes can use the existing AVX2 kernel when supported and enabled. The standard comparison remains available.

A randomized trial of 131,072 groups per path measured 106,588,024 ticks for the previous visitor, 99,106,898 with the miss table, 97,759,794 with AVX2 and 89,990,094 with both. These were different groups. The combined trial skipped 57,680 of 231,242 page probes. Tests cover changes between repeated reads, different starting pages, narrower requests and reset.

For the integrated trial, repeat `--capture-session` in folder order with [the FIFO benchmark](../scripts/benchmark_fifo_overlap.py) to intersect recording spans by guest tick. A single session still allows comparison against a control without capture. Both pairs used guest ticks 46,504,911,024 through 51,499,500,624. Only intervals recorded by both runs are included below.

| Order | Shared intervals | Previous speed | Revised speed | Previous graphics wait | Revised graphics wait |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous first | 37 | 79.595% | 83.867% | 358.68 ms | 327.21 ms |
| Revised first | 16 | 75.053% | 76.917% | 165.60 ms | 153.80 ms |

Sampled graphics thread cycles fell from 858.74 to 782.72 million and from 405.05 to 368.90 million. Shared windows were short. The two revised runs published all 116 and 48 accepted packets respectively with zero ordinary interpreter fallback. Both still retired capture under pressure.

Heliport originals 500 through 930 held 99.999% speed with 164.809 submissions/s, 753 supplemental submissions and a 6.393 ms p99 interval. Both workers consumed all 761 packets through original 1057. Loopback was continuous through that original. The full recording failed with an 8.651 ms timing error during shutdown. These hidden runs do not measure scanout.

## Matched Mantis capture windows

The Windows Vulkan preview used the same producer binary and a 1,024-gather submission interval in two hidden runs. The control deferred recording to a cutscene and had no capture starts. The first run published four streams. [The FIFO benchmark](../scripts/benchmark_fifo_overlap.py) accepts `--capture-session` with the first run's private session log to compare only intervals between accepted originals in that run. Supply the capture folder first and the control second. It matches every guest tick within each span, clips elapsed time at the selected boundaries and counts cycles only for whole samples. It does not assume that controls also recorded those frames.

Across originals 297–312, 421–466, 669–684 and 893–930 (112 intervals, guest ticks 46,423,830,024 through 51,556,257,324 with gaps excluded), the results were:

| Measurement | Active recording | Deferred |
| --- | ---: | ---: |
| Game speed | 78.804% | 101.367% |
| Elapsed time | 2,371 ms | 1,843 ms |
| CPU waiting for graphics | 1,083 ms | 512 ms |
| Wait overlapping command decode | 1,081 ms | 510 ms |
| Sampled graphics thread cycles | 2.624 billion | 1.216 billion |

The sampled waits originated in the guest idle handler. The wait and decode times overlap and must not be added. In a separate alternating sweep, median active drain times at 256, 384, 512, 768 and 1,024 gathers were 9.63, 9.99, 10.82, 9.52 and 10.32 ms respectively, with only 14–18 drains per setting. During inactive intervals the existing 1,024 setting had the lowest median. Leave the submission interval and guest synchronization unchanged. Target recording work inside command decoding. This pair isolates the combined cost of capture and replay, not individual callbacks.

## Checking cleared framebuffer copies

In a Windows Mantis capture, 5,201 of the first 5,632 texture reads of at least 256 KiB resolved to compatible GPU framebuffer copies of the same size with a matching hash and no palette. The producer and renderer run concurrently. Neither an address repeat nor a matching sampled hash establishes that guest RAM is unchanged.

The private preview now keeps one [verified zero range](../src/texture_snapshot_avx2.h) in the recorder's own shadow. A hit requires the same storage, offset and length. The recorder clears the entry on reset and invalidates overlapping writes before updating the shadow, including indexed transforms, dynamic framebuffer copies and recorded memory changes. Every live read still checks the current bytes. Smaller textures, extended memory, supplied snapshots and systems without AVX2 retain the previous path. This optimization does not change the public runtime.

In the first 15,872 large reads of a probe, 14,650 used the cleared range. Alternating the order on those same inputs measured 500,930,352 timestamp-counter ticks for comparing both buffers and 245,367,454 for checking live bytes against zero, a 51.0% reduction excluding discovery and invalidation. All agreed. A separate integrated run checked 3,072 large reads against the standard comparison, including three changes, with no disagreements. Guard-page tests exercise every changed byte in reads up to one page. Large-range tests change live data, replace buffers and invalidate overlaps.

Without instrumentation, Mantis measured 99.679% overall across 617 originals, 78.585% while recording and 73 supplemental submissions. All 88 accepted packets were published across four streams. The earlier grouped triangle run covered the same numbered spans and measured 78.740% while recording. These results establish no overall improvement. Pressure stops remain necessary.

Heliport originals 500 through 930 held 99.999% game speed at 164.444 submissions/s with 749 supplemental submissions and 6.319 ms p99 spacing. Both workers consumed 760 packets through original 1060. Audio continued through the last original. The full recording failed with a 6.186 ms timing error during shutdown. Hidden submissions do not establish visible display cadence.

## Audio coverage and large texture trials

The pacing check now reports a full recording failure if an otherwise continuous loopback ends after the chosen interval but before or exactly at the final original submission return. A valid shorter interval retains its own metrics. When an ordered recording fails after a continuous prefix, the report also locates the end of the last packet above the noise floor relative to the final original.

Across eight private Windows Mantis and Heliport captures, each timing gap began 50 to 100 ms after the final packet with peak above 1. The first packet after the gap arrived 355 to 432 ms after the stop request. In the two Heliport captures, signal ended 53.9043 and 78.6514 ms after the final original. Both retained their full recording failures. These measurements localize the errors to quiet shutdown packets and do not establish their cause.

The Mantis texture trial found 3,660 consecutive address repeats in 3,720 reads of 448 KiB. Each read still needs current bytes. Prefetching 2 KiB ahead looked promising in a separate loop. Adding it to the existing AVX2 loop saved only 1.6% on 2,837 paired 448 KiB comparisons and saved 5.2% on 235 other large reads. On the smaller sample the loop that ran first cost roughly twice as much in either order. All 3,072 results agreed with the original loop. Prefetching was dropped.

## Small vertex reads

During the private Windows Mantis test, 720,896 range checks found no stale page proofs. On reads of 4 KiB and above, tracking used 24.9 million timestamp-counter ticks while byte comparison of the hits alone used 216.0 million. Large reads retain tracking.

A second run alternated tracking with direct comparison on successive requests within each size band. For 128–255 bytes, 101,450 requests per path took 20,572,463 and 13,824,361 ticks respectively. For 256–511 bytes, 78,774 per path took 15,454,942 and 12,317,774. These are different requests. The preview now compares bounded reads below 512 bytes directly in command order. Tests exercise every mismatch position for sizes 1 through 512 against a guard page.

Without instrumentation, 617 Mantis originals measured 100.783% speed overall, 77.241% while recording and 35 supplemental submissions. All 48 accepted packets were published. Capture stopped under pressure and covered different spans than the prior run. The local savings do not demonstrate a gameplay speedup.

Heliport originals 500 through 930 measured 99.999% speed, 164.929 compositor submissions/s, 753 supplemental submissions and a 6.412 ms p99 interval. Both workers consumed all 760 packets through original 1060. Audio was continuous through that original. The full recording failed with an 11.710 ms packet timing error during shutdown. The hidden run measures submission timing only.

## Grouped triangle indices

A Windows Vulkan Mantis recorder sample counted a median of 1,265 draws with fewer than four vertices per frame across 47 frames after the first handoff. The previous threshold excluded triangles from the grouped index scan. The [preview eligibility check](../src/vertex_index_bounds.h) now allows three vertices with matching nonzero strides. Display-list bounds replay and detailed profiling retain their per-component path. Grouping still requires adjacent 16-bit indices.

Alternating successive three-vertex draws produced 57,344 observations per path. The scalar path used 60,153,476 elapsed timestamp-counter ticks and grouped scanning used 30,760,736 (48.9% fewer). This compares different draws. A separate run checked 147,351 grouped component bounds against the scalar reader on the same inputs with zero mismatches. Guard-page tests place the only valid index at each of the three vertex positions in unaligned groups of two through eight lanes.

Without instrumentation, the 617-original Mantis interval measured 99.751% overall and 78.740% during recording, with 72 supplemental submissions and all 88 accepted packets published. The earlier 76.506% recording result covered different spans. Mantis still required pressure stops.

Heliport originals 500 through 930 measured 99.999% game speed, 165.005 compositor submissions/s, 753 supplemental submissions and a 6.349 ms p99 interval. Both workers consumed all 758 packets through original 1058. The full audio check failed on an 8.363 ms timing error after that original. The prefix through the last original was continuous. Hidden submissions do not measure physical scanout.

## Contiguous framebuffer rows

The private recorder uses [CanCombineEfbRows](../src/pose_copy_boundary.h) when refreshing its shadow of a dynamic framebuffer copy. A single call covers all rows only when stride equals row length and the entire copy fits in physical main RAM. The bounds check uses division before multiplying. Padded and overlapping rows keep their individual addresses. The change does not suppress texture comparisons or alter the game's framebuffer writes.

A Windows Vulkan Mantis run alternated the two paths. Across the first 1,216 copies (79,072 rows), each path handled 84,697,088 bytes. One call per copy cost 9,509,210 timestamp-counter ticks against 12,892,170 for the row loop. This is a 26.2% reduction in that operation across different copies. The integrated run reached 99.985% overall speed and 76.506% during recording with 43 extra submissions. All three streams published 16 packets each. The slowdown during capture remains unresolved.

At Heliport, originals 500 through 930 reached 99.998% guest speed with 164.447 submissions/s and a 6.355 ms p99 interval. Both workers consumed all 759 packets through original 1055. Audio remained continuous through that original. The full recording failed with a 10.024 ms packet timing error in the tail. This preview does not change the v0.1.3 release.

## Live texture comparison

The private Windows Vulkan Mantis recorder now uses the existing AVX2 comparison for eligible live texture reads of at least 256 bytes when the baseline caller confirms processor and OS support. Smaller reads and forced or unsupported configurations retain the standard comparison. The [helper](../src/texture_snapshot_avx2.h) compares current bytes even for repeated addresses. In one sample the first 100 reads visited three ranges, 90 of them 448 KiB and ten 280 KiB.

Alternating which comparison ran first on each read, the 3,072-read checkpoint covered 1,368,858,624 bytes. All results agreed, including three changes. Standard comparison used 155,930,929 timestamp-counter ticks and AVX2 used 107,397,564. A proposed 256-byte loop saved only 1.05% against the existing AVX2 loop on 3,200 paired live reads and was dropped.

The first unpaired AVX2 run reached 77.928% active speed and 99.138% overall. The integrated helper reached 75.984% active and 100.675% overall with 35 extra submissions. All three streams published all 16 accepted packets each. Capture spans varied. The 76.580% active reference below falls between those two results, so the comparison savings do not establish a gameplay speedup. These trials affect the preview only.

## Recording startup pressure

The private Windows Vulkan preview checks two consecutive 133 ms intervals of game time at recording startup. Each must run below 85% speed even after discounting its largest excess delay to trigger early retirement. Repeated measured failures extend the retry delay to at most 6.4 seconds. The normal speed probe still handles later pressure.

Across the same 617-original Mantis interval, early retirement alone raised overall speed from 94.794% to 99.551% with 51 extra submissions instead of 106. Spacing out retries yielded 100.073% overall, 47 extras and three stops. Each stream published all 16 accepted packets. Active capture still ran at 76.580%. The improvement comes from spending less time recording. Mantis cannot sustain high refresh in this test.

| Hidden 165.003 Hz run | Originals | Game speed | Submissions/s | p99 interval | Extras |
| --- | --- | ---: | ---: | ---: | ---: |
| Heliport movement | 500-930 | 100.002% | 164.724 | 6.358 ms | 751 |
| Disc 2 after Continue | 1700-2470 | 100.005% | 164.337 | 6.474 ms | 1343 |

Both workers consumed the complete final streams (758 and 905 packets). Loopback timestamps were continuous from the measured starts through the last originals (1058 and 2569). Full recordings failed the audio check with 8.167 and 2.412 ms timing errors respectively, both about 180 ms after the last submission. The pacing checker now reports whether the entire loopback prefix remained continuous through the final original when a full recording fails. All three trials passed this prefix check. Gaps occurred after the stop request and before process exit. Full recording failures still return a nonzero status. Disc 2 logged a chunk verification mismatch at 0x800495E0 and interpreter routing until invalidation despite a zero fallback counter. These are submission measurements only. Visible pacing and sustained high refresh across gameplay remain unverified.

## Indexed transforms and first capture

A Windows Vulkan Mantis trace kept the grouped vertex path active during sampling. It observed roughly 5,000 indexed transform loads per captured frame. For immediate packed updates only, [the recorder helper](../src/vertex_index_bounds.h) compares 9- and 12-word matrices directly against the recorder shadow. On change it marks dirty pages before updating the shadow and emitting its bytes at the current FIFO position. Other sizes, extended RAM, invalid bounds and deferred reads keep the original path.

A mixed run checked each eligible request against its live bytes and the prior shadow, including the emitted command position, address, type, length and payload on changes. All 525,150 checks matched. The old path handled 262,578 requests with 121,153 updates at 138.6 timestamp-counter ticks per call. The new path handled 262,572 requests with 121,019 updates at 104.9 ticks per call. The two samples contain different requests. This measures the record operation alone.

The preview previously requested a local test recording to start its first stream. That kept the first frame in a file object, even when the only consumers were the render workers. [Direct transfer](../src/pose_copy_boundary.h) now requires a live preview, a stream destination, transfer and bootstrap ownership enabled, and no file request. Mantis transferred 14,739,619 bytes without a duplicate copy. The file-backed control had spent 5.866 ms duplicating the same size. The first stream packed 87,099 updates over the following 39 frames. The combined trial ran at 94.794% overall and 74.207% during capture over the 617-original interval below, with 106 extra submissions. It did not sustain high refresh.

The same transform audit during Heliport movement matched all 745,414 requests. With direct transfer enabled, original frames 500 through 930 measured 99.880% game speed, 164.442 compositor submissions per second, 751 supplemental submissions and 6.418 ms at the 99th percentile. The selected audio packets had no timestamp error. Both workers consumed all 762 packets from original 301 through 1062. This checks recorded updates and submission timing, without establishing pixel equivalence or physical display pacing.

A separate large-texture trial split reads across 64-page lookup plans. All 7,598 classifications matched ordinary comparisons, but writes to the newly protected pages increased fault handling. Releasing contiguous protected pages together matched all 8,246 additional checks. Active recording speed with grouped release was 78.547% versus 78.491% previously. Neither texture experiment is enabled.

## Mantis recording speed

The full-interval game speed includes recovery with recording suspended. Use the pacing checker's optional recording breakdown to measure how quickly the original frames progress while the recorder is actually running.

```powershell
python scripts/check_preview_pacing.py $trace 46504911024 51499500624 --guest-ticks --capture
```

The checker matches each capture start tick to the original preceding the first accepted packet. It requires the entire stream to drain and counts only intervals between accepted originals in the same stream, clipped to the selected window. It divides total guest time by total host time across those intervals. No overlapping interval yields a null speed.

| Workers | Full interval speed | Within recording | Recording time sampled |
| --- | ---: | ---: | ---: |
| Both rendering | 96.782% | 78.491% | 2.614 s |
| Both consuming commands without drawing | 90.776% | 77.038% | 2.144 s |

Both Windows Vulkan runs used the revised vertex visitor and early submission. The command-only control decoded shared packets and retired them before replay, producing zero extra submissions. Capture started and stopped at different points, so these rates cannot quantify the rendering cost. They establish that removing worker draws alone leaves substantial slowdown. Prioritize the recorder on the original graphics thread.

## Mantis vertex reads

In one hidden Mantis replay the recorder classified 6,722,130,560 texture bytes. Only 1,030,316,224 bytes fell in writable spans submitted for comparison. The callback sampler also disables grouped immediate vertex reads, so its per-component counts cannot estimate the normal cost of those groups.

For an immediate vertex request of at least 128 bytes, [the group visitor](../src/vertex_index_bounds.h) first asks the page tracker for proof that the bytes match. A writable page used to send even unchanged data back through the recorder, which repeated the lookup. The visitor now compares the requested bytes on a miss when both buffers cover the entire range. Changes still reach the recorder in order, including changes at overlapping addresses. Guard-page tests cover every one-byte difference and equal inputs for lengths 1 through 512.

One Windows Vulkan recording interleaved the two implementations across eligible groups. The previous path recorded 293,320 fallback calls for 400,917 groups and averaged 822.9 elapsed timestamp-counter ticks per group. The revised path recorded 8,733 for 400,916 groups and averaged 744.0 ticks. The 9.6% reduction includes instrumentation and thread interruptions. The two samples contain different groups. Neither the per-group result nor the call count measures end-to-end speed.

With the revised visitor alone and no group timing probes, the 617-original Mantis interval ran at 96.78% game speed against 96.90% previously. Three streams stopped under pressure and a fourth was active at exit. All 154 accepted packets were published, with zero ordinary interpreter fallback. This does not demonstrate a sustained gameplay gain. In an earlier phase trace the graphics decoder averaged 10.76 ms over originals 700 to 720 during capture versus 5.00 ms over 600 to 620 without capture. See the [recording control](#mantis-recording-speed) above.

## Vulkan FIFO submission during Mantis

The Mantis, Heliport and recent Continue tests used Vulkan for original frames and D3D11 for pose workers and composition. Earlier DX11 labels referred to the output side. The private preview checks the [submission counter](../src/fifo_submission.h) before decoding each 32-byte gather in a continuous graphics FIFO drain. When enabled on Vulkan it calls the backend flush every 1,024 gathers. It leaves guest cycles, command order and RAM copies intact. The stable release has no change.

The initial trace measured 1.951 seconds of game-thread flush waits in 4.949 seconds. Of those waits, 1.944 seconds overlapped graphics command decoding. One attempt to repeat an early flush used a D3D-only switch, so both runs left the optimization off. In a subsequent Vulkan run the graphics thread alternated submission intervals in forward and reverse order. These are drains with at least 1,024 gathers between guest ticks 48,604,908,924 and 50,899,501,224.

| Submission interval in gathers | Drains | Mean ms | Median ms |
| --- | ---: | ---: | ---: |
| No extra submission | 70 | 8.017 | 7.944 |
| 1,024 | 71 | 5.516 | 5.480 |
| 2,048 | 70 | 6.166 | 6.135 |
| 3,072 | 72 | 7.297 | 7.249 |

With capture deferred, the same executable then ran with the Vulkan switch on and off. Producer logs confirmed the submission path only ran in the enabled case. The FIFO overlap benchmark matched all 284 original timestamps in the interval above. Game speed was 100.002% enabled and 89.674% disabled. The slowest rolling 30 intervals measured 99.411% and 83.144%. Game-thread flush waits fell from 2.318 to 1.496 seconds. Sampled graphics thread cycles rose from 2.930 to 2.986 billion. This is a latency result on one machine, with no reduction established in total CPU or GPU work.

With both pose workers enabled, the wider 617-original Mantis interval below measured 96.90% game speed. The recorder retired four times under pressure. Each stream drained all its accepted packets (43, 47, 47 and 47). Static-recompiler fallback calls stayed at zero. High refresh was intermittent. Profile the extra recording work during the first 40 packets before promoting this switch. These checks did not verify pixel equality or display scanout.

## Disc 1 retry timing

Two hidden Windows runs restored Heliport at 1x, moved with live stick input and targeted 165.003 Hz. Over originals 500 to 930 the normal-priority workers delivered 164.994 submissions/s at 100.000% game speed after one early retirement. Both consumed all 656 packets of the restarted stream. Keeping both workers below normal priority avoided that retirement in one run, with 164.723 submissions/s at 99.992% speed and 759 packets consumed each. The maximum submission gap rose from 6.596 to 13.156 ms. Each selected interval had 723 continuous audio packets, with timing errors later in both recordings. These are compositor submissions. Physical display pacing remains unmeasured. Worker priority defaults are unchanged.

Mantis still ran slowly with either priority. After two short capture attempts the 3.2 s timer could allow another expensive snapshot while the game was behind. For measured repeat failures within one second, the [transition guard](../src/pose_capture_transition.h) now requires the full delay and at least 800 ms of steady game and host time. Clock gaps restart measurement. Room changes and restores clear the requirement.

Replaying the recorded host and guest clocks through both C++ versions showed the old timing check allowed the actual restarts at originals 896 and 984. The revised check withheld both. In the second trace it allowed an earlier poll at 944, then withdrew eligibility as timing worsened. Other readiness checks still apply. The separate live guard run retired once at 335 and never exercised a second failure. No combat performance gain from the retry guard alone is established.
A control deferred capture until a cutscene. The Mantis room logged zero capture starts, zero supplemental submissions and zero static-recompiler fallback calls. Over the same 617 originals (guest ticks 46,504,911,024 through 51,499,500,624) game speed was 96.57% without capture and 93.09% with the earlier below-normal workers. Across the middle 308 originals in the 48.5 to 51 billion tick range, both runs were on originals alone and measured 95.15% and 95.12% respectively. The control producer used 1.34 CPU seconds per wall second there. This isolates a slowdown in the preview even with capture off. Profile the original CPU and graphics threads in this interval before tuning worker scheduling again.

## Final packet handoff

The private dual-threaded preview normally hands off a frame on the graphics command following a presentation event. If the video interface presents a new original and decoding stops before that command arrives, the recorder can have a complete packet waiting. A video-thread exit callback now checks the latest presentation before graphics teardown. It consumes the pending callback once and uses the existing handoff without appending any command bytes. [The guard](../src/pose_copy_boundary.h) excludes unfinished frames, stale presentations, empty buffers and retiring streams. Immediate swaps stay on their existing path because their copy command may still be in progress.

A controlled Windows test invoked the exit callback twice immediately after original 645. It handed off one 688,261-byte packet. Both workers published 644, 645 and 646 in order and consumed all 469 packets through original 769. At actual exit the next 696,792 bytes belonged to an unfinished frame and were left out.

A separate Continue replay passed the strict recorder and worker checks through original 2572. Both workers consumed 908 packets. The final partial buffer held 478,359 bytes. Post-rearm submission rate was 163.744/s at 100.378% guest speed. Loopback timing was continuous over the selected window, with a recording error 167.603 ms after the final submission. The run reported zero ordinary fallback steps and one failed verification chunk.

Four shorter gameplay stops also matched through originals 766, 645, 680 and 720. All five ordinary exits ended with partial next frames. A later [Heliport run](#indexed-transforms-and-first-capture) reached the pending-packet case during ordinary shutdown. At original 1062 the loop handed off 700,629 bytes. Both workers finished through 1062, with no failed or queued packets. The previous one-original discrepancy affected supplemental capture at shutdown. The authoritative original was submitted in both affected traces.

## Worker display copies

A hidden Windows Continue trace put 45.448 and 45.155 ms of the first replacement packets in the last graphics command span. The initial GPU idle check took at most 1 microsecond. Omitting export of the blocked bootstrap image still left 56.653 and 56.359 ms in copy commands. Keeping worker display copies on the GPU reduced the first packet to 19.307 and 18.586 ms in one instrumented run. The original producer still writes its display copy to guest memory for Codec and Photo Album.

Two live-input runs used the same worker executable at 165.003 Hz and 1x. These are steady intervals from originals 1700 to 2470, with separate input timing. Combined CPU includes the producer, compositor and both workers.

| Worker copy | CPU ms per guest second | Guest speed | Submissions/s | P99 Present gap |
| --- | ---: | ---: | ---: | ---: |
| With RAM copy | 1284.83 | 99.997% | 164.456 | 6.381 ms |
| Texture only | 1150.08 | 100.002% | 164.381 | 6.407 ms |

Combined CPU fell 10.5% in this pair. The first 16 intervals after room readiness peaked at 36.366 and 18.069 ms between originals respectively, but another texture-only run reached 61.954 ms. The restart hitch remains unresolved. Both steady-test runs had continuous loopback timestamps through the selected post-rearm submissions and timestamp errors after shutdown began.

The private worker uses [copy-source selection](../src/pose_copy_boundary.h) to avoid reading placeholder memory. A forced shared-texture failure at original 1745 produced 512x448 readbacks in both workers. The compositor held the unpaired images and submitted the original. The deferred multi-copy failure path omits the optional image when its target cannot be recovered safely. That branch has source tests only.

The stricter `--retry-drain` check reconciles accepted, published and consumed packets before checking display coverage. In the texture-only timing run the recorder accepted and published 909 packets through original 2577. Both workers consumed all 909. Original 2578 still reached the display without a supplemental packet, so the strict check failed. The same one-original shutdown discrepancy also occurred with RAM copies in the fixed-input audit.

Separate fixed-input audits compared worker textures at identical guest ticks, stream segments and pose phases. All 605 first-worker and 612 second-worker pairs matched byte hashes, including 889 pairs after Continue. The RAM run had 886 unmatched images and the texture-only run had 1,162. There were 589 shared lane and tick combinations with changed phases. The strict overlap check failed because coverage differed. This supports a limited worker-only trial, with no change to the shipped renderer or default settings.

## Recording versus replay on Continue

The following hidden Windows tests use the same 16 intervals from room readiness as the [restart timing comparison](#continue-restart-timing). In the command-only controls each reader still loads the replacement graphics state, decodes and releases shared packets. In both recording controls, each reader consumed 886 replacement packets. Only the designated rendering workers executed the graphics commands.

| Replacement stream | Longest original gap | Longest Present gap | Extra submissions |
| --- | ---: | ---: | ---: |
| Recording off | 16.732 ms | 18.255 ms | 0 |
| Recording, both readers consuming commands only | 21.987 ms | 24.240 ms | 0 |
| Recording, first worker rendering | 22.112 ms | 24.246 ms | 6 |
| Both rendering with previously populated worker caches | 39.004 ms | 24.346 ms | 13 |
| Both rendering, one-field spacing limit | 43.715 ms | 30.659 ms | 11 |
| Both rendering, three-field spacing limit | 34.320 ms | 36.407 ms | 11 |
| Both rendering, same executable with spacing disabled | 28.689 ms | 30.228 ms | 15 |

With only the first worker rendering, its initial packet took 43.553 ms and 47.0 million thread cycles. Under the one-field limit the second worker started with a packet already 16.214 ms old and waited only 0.811 ms. The three-field limit made it wait 32.771 ms. Both workers submitted by nine originals after rearm versus eight with spacing disabled. Leave the delay disabled. The cache trial also had a later 66.790 ms publication gap, outside this comparison. Single samples with variable host load cannot establish a general cache benefit.

The largest delays occurred with both workers drawing. Profile the first graphics packet in the workers, including time waiting for GPU completion, before changing recording or presentation policy.

For a single replacement stream lasting to exit, run `python scripts/check_preview_pacing.py DIRECTORY FIRST LAST --retry-drain`. In addition to the regular retry check, this verifies both worker logs against the new stream number, first packet offset and final original count. All 11 two-worker retries passed with 458 to 913 packets per worker. The three partial or idle controls failed the retry requirement as intended. Use `--retry` for longer recordings containing further replacements.

## Continue restart timing

The preview pacing tool's `--retry` report now separates the interval from recording rearm through the first original with both workers back in use. It measures original publication gaps, submission gaps, time between Present entries and time spent inside Present. Missing Present telemetry leaves those two measurements absent.

For a control without rearm, compare the same 16 game intervals from area27a readiness instead. All windows spanned 266.9 ms of guest time in hidden Windows runs at 165.003 Hz. The idle control loaded the same checkpoint, retired after death and accepted Continue. It left recording and supplemental playback off for the rest of this run, so the retry check correctly rejected it.

| Configuration | Longest original gap | Longest Present gap | Extra submissions |
| --- | ---: | ---: | ---: |
| Three earlier retries | 28.982 to 34.162 ms | 24.006 to 30.394 ms | 10 to 16 |
| Two camera schedule trials | 46.474 to 50.861 ms | 42.440 to 54.531 ms | 13 each |
| Below-normal worker priority | 46.405 ms | 48.589 ms | 6 |
| Omit late image copies | 47.446 ms | 48.707 ms | 13 |
| No recording restart | 16.732 ms | 18.255 ms | 0 |

The control ran at 127.767% speed in this short window while catching up after loading. Active runs ranged from 80.507% to 96.709%. These are transient measurements. The camera schedule adjustment occurred later in play. During rearm through recovery, the longest Present call in each active run lasted at most 124 microseconds. Lowering priority and omitting eight image copies for packets already over 44 ms old both left a large source gap. Neither trial was adopted.

The control implicates restarting recording and playback together. It does not isolate the capture thread from concurrent graphics replay. Compare their costs separately before changing startup scheduling. Do not disable recovery to avoid the hitch.

## Repeated field at a camera cut

The experimental producer passes a confirmed camera cut to the scheduler. After regular single-field updates, an exact two-field interval with a repeated first field can land on six refresh slots followed by two. With enough timing reserve and no slowdown, the scheduler moves the new view one slot earlier when the next field projects to the same eight-slot total. Both workers still hold across the cut. The following interval can use two supplemental renders. The default path remains unchanged.

Replaying the original timestamps from all five hidden Windows Continue trials at 165.003 Hz reproduced every recorded grid slot using the corresponding policy. The new rule changed six plus two to five plus three in three traces, preserving the following original deadline. One six plus three and one five plus three remained unchanged. Only the first new live run needed the adjustment. Its Present gap across the cut was 30.326 ms versus 36.293 and 36.369 ms in the two eligible earlier recordings. The second new run naturally took 30.239 ms. Both submitted two poses in the next interval.

After rearming, the two new runs averaged 163.477 and 163.422 submissions/s at 100.292% and 100.212% guest speed. Both passed retry checks and showed continuous loopback timestamps through final submission, followed by a recording error. Both reported zero ordinary fallback steps and one failed verification chunk. The worst gaps occurred earlier, between originals 1664 and 1665 during worker startup. Producer publication took 50.861 and 46.474 ms between those originals despite a single guest field. Present gaps reached 54.531 and 42.440 ms. Neither schedule moved those originals. Investigate startup costs separately before claiming improved overall pacing.

## Continue menu

Three hidden Windows preview runs loaded a late Disc 2 pursuit checkpoint once, reached zero health in area27b and selected Continue with a simulated A press. All three returned to area27a without another restore. The third also showed Snake moving in response to a downward stick input. An earlier benchmark build substituted timed Start for live buttons and stayed at the menu. That fixture is unsuitable for input tests.

| Run | Room return | Capture armed | Both workers submitting | Post-arm submissions/s | Guest speed | P99 Present interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1656 | 1660 | 1666 | 162.636 | 100.734% | 6.431 ms |
| 2 | 1656 | 1660 | 1668 | 162.604 | 100.365% | 6.579 ms |
| 3 | 1654 | 1660 | 1670 | 163.409 | 100.406% | 6.411 ms |

Intervals cover originals 1661 through 2118, 2386 and 2565 respectively. Each longest gap (36.257 to 36.369 ms) coincided with a camera cut, two guest fields between originals and six 165 Hz display slots. The compositor withheld extra poses across the cut. Loopback timing was continuous in each measured interval, with errors 157 to 179 ms after final submission. Shutdown reported zero ordinary fallback steps and one failed verification chunk per run. These measurements cover one checkpoint and do not verify physical controller input, monitor scanout or VRR.

Run `python scripts/check_preview_pacing.py DIRECTORY 1661 LAST --retry` with the appropriate original range. The retry check uses the complete display and session traces to verify retirement, room readiness, pose restart and submissions by both workers. Check menu selection and movement separately.

## Inactive gameplay capture

A second pass at the later pursuit checkpoint identified zero player health at original 773, followed by an unavailable actor at 1076. The combat gate already excluded optional poses but workers continued consuming packets. The private preview now drains the recording stream after the same previously live actor has zero health for half a guest second. Missing actor or camera data, a changed actor, repeated ticks, clock gaps exceeding three fields, stage changes and restores discard that history. A revival restarts the observation period. Original game execution continues. The recorder uses its stage retirement path and logs an inactive gameplay marker before the generic stage-change message.

Three hidden Windows runs used the same 957 original guest timestamps from 230007430224 through 237993908724. No run submitted supplemental poses during that interval. Combined CPU includes the native producer, compositor and two workers. Use `python scripts/check_preview_pacing.py DIRECTORY 230000000000 238000000000 --guest-ticks --cpu` to reproduce the comparison.

| Run | Producer CPU ms per guest second | Combined CPU ms per guest second | Game speed |
| --- | ---: | ---: | ---: |
| Existing capture | 670.65 | 1109.27 | 97.849% |
| Drain after zero health | 623.99 | 712.57 | 100.001% |
| Repeat | 624.76 | 705.14 | 100.003% |

Combined CPU fell 35.8% and 36.4% in this interval. Both revised runs submitted their last extra at 769 and retired at 800. The first automation command for the second restore was malformed and rejected. A corrected command restored gameplay at 2231 and both workers submitted at 2239. The clean repeat restored at 1949, armed at 1952 and both workers had submitted by 1961. It drained 2,343 originals and 1,445 extras. Both runs shut down with zero ordinary fallback steps and zero failed verification chunks. The post-restore loopback packets were continuous through the final submission, with full-recording timestamp errors afterward. This saving is specific to sustained zero health.

## Direct gameplay restores

The private Disc 2 pursuit producer can begin recording from an already playable room without seeing a cutscene first. The older pressure path required a prior cutscene even after startup succeeded. A direct restore at the chase controls reached gameplay readiness at original 252, armed at 300 and retired recording immediately when the speed guard held at 441. The first optional frames after release reached the compositor at 495. No recording probe ran.

For the direct restore test, disable the cutscene-only start and pause options. Record the initial gameplay start tick after the recorder confirms it started. The producer now accepts [capture history](../src/pose_capture_transition.h) for the current gameplay room after its entry frame as an alternative to an earlier cutscene. Retirement clears the start tick but retains the retry delay. A restore or stage change clears both. The speed, actor, geometry, stream and camera checks remain in force.

In the revised hidden 165.003 Hz run at the same checkpoint, a short deliberate delay began at 680 and stopped when the guard held at 705. The probe kept recording at 721 and 737. The guard released at 753. Both workers submitted by 756, 71.2 ms after release, without a new graphics snapshot. A second delay continued from 1250 through 1309. The guard held at 1273 and the probe retired at 1279. The guard released at 1369, capture restarted at 1372 and both workers submitted by 1376, 166.1 ms after release. The full measured window including both delays ran at 96.581% game speed. The final 600 intervals reached 99.998% and 164.005 submissions/s. The initial run and the stress run had different load, so their recovery times are descriptive.

The later pursuit checkpoint entered the same room at a different guest tick without injected stalls. Readiness passed at 248, capture armed at 296 and both workers submitted by 305. Originals 310 through 768 ran at 99.996% guest speed and 163.560 submissions/s. From 769 through 2085 the combat gate excluded extra poses. Both workers consumed all 1,789 packets. The entire audio-covered sample reached 84.033 submissions/s and 99.057% guest speed. The final 600 intervals ran at 59.928 submissions/s with 99.999% guest speed.

All three runs used native dispatch with zero ordinary fallback steps and zero failed verification chunks. All had continuous 48 kHz loopback timestamps through the closing submission. Each full recording reported a timestamp error after that submission (156.900, 159.402 and 160.794 ms later respectively). Both checkpoints are in the same pursuit room. Other rooms and the behavior of a user-facing launcher mode are unverified.

## Audio through final submission

The pacing checker accepts `--audio` with 48 kHz Windows loopback captures. It checks packets covering the first selected original's publication through completion of the closing submission, including the boundary packets. An error elsewhere in the recording remains visible and returns a failing exit status. This check also works on ordinary runs without pressure stops. Use `check_preview_audio.py --require-settled` separately to check worker recovery after deliberate pressure.

Nine hidden runs covered the first original published after loopback began through the last completed original submission. All nine had zero packet timestamp error over those intervals. All nine failed full-recording continuity. The first missing or delayed packet was expected 150.408 to 189.307 ms after the last submission. In the earlier six-field stress case this was 176.457 ms after submission, or 215.950 ms after publication.

A fresh build with the revised pressure probe and no injected stalls drained 2,709 originals and 3,693 supplemental submissions. No pressure hold occurred. Between guest ticks 144.1 and 159 billion, the 165.003 Hz target averaged 163.763 submissions/s and 99.981% game speed. Present entry P99 was 6.551 ms and the lowest half-second was 93.759%. Shutdown reported zero ordinary fallback steps and one previously observed failed verification chunk.

For this run, `python scripts/check_preview_pacing.py DIRECTORY 450 2708 --audio` covered 4,345 packets. The stop request preceded the final submission by 262.420 ms. A 10.145 ms loopback timestamp error occurred after the selected interval. The expected packet was 171.819 ms after the last submission and the launcher returned 546.428 ms after that submission. The error therefore occurred during shutdown. Packet timestamps alone cannot establish audible fidelity, distinguish a recorder error from a device issue or verify audio content.

## Severe recording pressure

While the guest speed guard already holds supplemental output, retire optional capture if six or more intervals cover at least 100 ms of guest time and speed is still below 60% after discounting the largest single excess delay. The existing 80% half-window test, full decision window and recovery rules remain. This affects the private preview with the recording pressure probe enabled.

The earlier and revised C++ probes replayed 377 complete decision windows from private Windows traces using original publication times and guest ticks. Both retained all 56 keep decisions. Of 321 retirement cases, 313 stopped at the same point. Eight moved from eight fields to six, 37.25 to 117.06 ms earlier on the recorded clocks. These are decision times. Replaying a trace cannot measure how the game would have run after an earlier stop.

A hidden 165.003 Hz Direct3D 11 stress run delayed recording on originals 1000 through 1059. The speed guard held output at 1021. The probe retired recording at 1027 after 221.023 ms. The guard released at 1117 and capture restarted at 1124. Both workers submitted again by 1127, 209.187 ms after release. The compositor drained 2,092 originals and 1,986 extras. Native shutdown reported zero ordinary fallback steps and one previously observed failed verification chunk.

The full loopback check failed with a 9.922 ms timing error 215.950 ms after the last original. Through that original all 3,399 packets had continuous timestamps. Game speed averaged 96.852% under injected stress and 102.043% in the settled tail. No claim of audio content equality or stable high refresh follows from this stress test.

### Diagnostic overhead

In five prior runs, median time from original publication to supplemental publication was 10.10 to 10.65 ms on every 83rd original selected for pixel checks versus 8.23 to 8.47 ms otherwise. A separate run disabled worker pixel checks and the continuous per-frame trace option in the game and workers. Palette and display-bus logs remained active. Over guest ticks 144.1 to 173.7 billion it reached 151.027 submissions/s and 98.046% speed with three capture retirements and a 36.091% worst half-second. All 6,211 sampled loopback packets had continuous timestamps. A 392.180 ms CPU sampling gap prevented reliable load attribution. The run does not isolate the cost of diagnostic settings. Keep pixel checks for validation.

## Present waits

Use `python scripts/check_preview_pacing.py DIRECTORY 144100000000 173700000000 --guest-ticks --cpu` for the sustained sample. The checker uses complete original intervals inside the requested 486 MHz tick range. Both bounds must be covered by exactly one continuous clock segment. This prevents a late restore or an incomplete run from silently changing the selected scene.

The longer hidden pursuit run with pose recovery reproduced the transition result at 163.431 submissions/s and 6.309 ms P99 between Present entries (ticks 143.243 to 145.430 billion). Over the following sustained sample of 3,650 original intervals, 13 of 62 gaps of at least 10 ms coincided with camera cuts and 20 with a reduced pose budget. The slowest half-second was 94.669%. All 6,090 sampled Windows audio packets had continuous device timestamps. This checks transport only.

The timer-driven compositor previously waited at least half a refresh after each Present returned. Across 13 captures from 144.1 billion ticks through the earlier of 173.7 billion or capture end, 104 originals followed calls longer than 3.030 ms. In 85 cases the return-based wait extended past the original target. Every one of those 85 submissions started within 0.5 ms of the predicted wait boundary. The private candidate subtracts time spent inside a successful Present from this wait, capped at 1.515 ms at 165.003 Hz. It retains the target deadline and applies only to absolute, source-timed output. The swap-chain wait path is unchanged.

The candidate was tested privately and set aside. Both hidden Direct3D 11 runs used the 165.003 Hz target, fixed presentation mode and the same 3,650 sustained original intervals, about 60.9 guest seconds. Present duration counts calls from the opening original up to but excluding the closing original. It measures host time inside the API, which can include waiting.

| Sample | Submissions/s | Guest speed | Lowest half-second | Present entry P99 | Present duration P99 | Total in Present | Minimum return to next submission |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing wait | 163.821 | 100.000% | 94.669% | 6.448 ms | 2.620 ms | 12.777 s | 3.039 ms |
| Shortened wait | 162.540 | 99.978% | 82.635% | 10.276 ms | 4.505 ms | 17.120 s | 1.521 ms |

The candidate advanced 1,294 originals relative to the previous wait bound by a median 1.484 ms, but calls spent more time blocked. Outside CPU activity reached 6.645 CPU seconds per host second during the worst half-second. The guest speed guard held extras for 48 originals and recovered. The candidate recorded 6,091 continuously timestamped loopback packets. Both runs shut down with zero ordinary fallback steps and one previously seen failed verification chunk. Load differed between runs, so the pair cannot isolate causation. Keep the existing wait. Neither run establishes physical scanout or audio content equality.

## Pose recovery

After one slow window, the preview may restore the earlier of two supplemental poses after six samples covering at least 100 ms of guest time. The guest must have recovered at least half the delay with at most 16,683 microseconds left. Recheck on every sample. A renewed slowdown can immediately reduce the budget again. The original slot calculation, severe first-window response, full hold, camera cuts and repeated-field exclusions are unchanged.

Replaying publication timestamps, guest ticks, restores and repeated fields through both schedules reproduced all recorded plans for their respective versions across 12 pursuit runs. All 25,437 original slots were identical between versions. Every changed plan went from excluding the earlier pose (66) to allowing both (0). In the revised hidden Windows run, 10 of 11 newly eligible poses reached Present. Gaps immediately before and after these poses were 5.88 to 6.29 ms. Camera cuts still held both workers at originals 1197 through 1199. Shutdown recorded zero ordinary fallback steps and one previously seen failed verification chunk.

The checkpoint restored at original 602 instead of 249. Comparing fixed original indices 838 to 2046 crossed a 3.26-second source gap and measured 134.187 submissions/s. The following comparisons instead select the same guest tick ranges at 165.003 Hz. The two earlier controls used the priority crossover described in [Host load](#host-load). The revised run used normal worker priority.

| Guest ticks in billions | Run | Submissions/s | Guest speed | Present entry P99 |
| --- | --- | ---: | ---: | ---: |
| 143.243 to 145.430 | Prior pair | 162.307 / 161.386 | 100.628% / 101.040% | 12.115 / 12.099 ms |
| 143.243 to 145.430 | Revised | 163.877 | 100.693% | 6.587 ms |
| 144.100 to 153.700 | Prior pair | 164.751 / 164.093 | 99.999% / 99.999% | 6.427 / 6.387 ms |
| 144.100 to 153.700 | Revised | 163.788 | 99.936% | 6.560 ms |

The samples overlap. Timing varied between launches. The transition result warrants further testing, while later gameplay showed no consistent gain. The slowest half-second in the revised later sample was 94.798%. Physical scanout, other scenes and long sessions remain unverified.

## Host load

Run `python scripts/check_preview_pacing.py DIRECTORY 838 2046 --cpu` on a private capture. Nine-column CPU traces include cumulative Windows idle, kernel and user counters after the four process counters. Kernel time includes idle. Subtract idle and all four process totals to estimate other CPU use, including the test harness and system activity. Each unit is one CPU second per host second. The report aligns samples to original publications, ignoring stale polled guest ticks. It omits the comparison for six-column traces, intervals shorter than half a second or sample gaps over 200 ms. Accounting granularity and interpolation limit precision.

Across nine hidden 165.003 Hz pursuit runs the worst half-second in each ran at 79.243% to 96.672% game speed. The same interval measured directly at original production differed in duration by at most 29 microseconds from publication. Delays had accumulated before compositor submission. In all five runs dipping below 93%, outside CPU use was 3.12–5.58 CPU seconds per second during the dip versus 1.59–1.94 across each full sample. The slowest case rose from 1.94 to 5.58. This association cannot identify a particular process or exclude contention within the preview.

When Present records exist, the pacing checker requires one successful call inside each matching submission. It reports gaps between Present entries separately from submission starts. Older logs without these records retain submission-only measurements. Neither clock measures scanout.

Two complete hidden runs alternated the two supplemental workers between normal and below-normal priority in opposite orders. Four 5.5-second guest blocks began at tick 143,000,000,000. Each excluded 0.5 seconds at both ends. Priority was read back for both workers. An interrupted reverse run without a drain or CPU samples was excluded and repeated. Both completed runs drained normally with zero ordinary fallback steps and one previously observed failed verification chunk each.

| Worker priority | Mean submissions/s | Mean minimum half-second speed | Mean block P99 at Present entry | Mean outside CPU seconds/s |
| --- | ---: | ---: | ---: | ---: |
| Normal | 163.706 | 96.814% | 7.836 ms | 1.137 |
| Below normal | 163.829 | 96.898% | 7.805 ms | 1.225 |

Keep normal priority. Differences were small and the pair did not reproduce the heaviest external CPU loads. In both first blocks the submission P99 was 12.120 ms and Present entry P99 was within 0.021 ms of that value. Both producers deliberately excluded the earlier pose on originals 757 and 758 (flags 66). Both compositors held poses at the camera cut on 844 through 846. Preserve the camera cut checks when evaluating the earlier reduction.

## Texture comparison

The private Windows preview linked one static CRT texture object with 103 inputs requesting the DLL CRT. Building the AVX2 unit with /MD removed LNK4098 without suppressing linker diagnostics. Only that translation unit uses /arch:AVX2. Keep the Windows processor check in the baseline caller and retain SSE2 as the preview default. The separate packaged launcher keeps its own runtime settings.

The Windows native test reserves inaccessible pages immediately after both buffers. It checks equal data and a one-byte difference at every position for lengths from zero through 4,096, then repeats with the second buffer seven bytes earlier through 4,089. Hosts without AVX2 skip this test.

Advancing by 32 bytes after the prefix check cost 1.593 vs 1.405 ms for a mixed 256-byte batch. Reusing the prefix inside the first 128-byte block instead measured 0.725 vs 0.786 ms on a fresh comparison with the original. Equal 4 KiB batches took 6.361 vs 6.080 ms. These are seven-round medians within each run. The mixed results do not support a general speedup claim.

The native dispatch harness matched all 49,155 comparisons across standard, forced SSE2 and automatic AVX2. A hidden Windows run of the revised build at 165.003 Hz covered source sequences 838 through 2,046 at 99.999% average guest speed and 162.919 submissions/s including 2,076 supplemental submissions. P99 was 10.025 ms and the slowest half-second reached 94.14%. Shutdown reported fallback=0 and the previously observed smc_failed=1. No kernel selection message appeared, so the gameplay sample verifies integration only. Visible delivery and variable refresh were outside this test.

## Steady gameplay retry

The preview may restart optional recording earlier after more than two guest seconds of measured gameplay capture. It requires 32 consecutive single NTSC fields with at most 1 ms of cumulative timing error against a fixed anchor. A cadence change or drift restarts the count. The wider clock comparison must still pass in both directions at 98%. A stale or discontinuous sample disables early recovery for that hold. The speed guard, room, actor, geometry and stream checks still apply. Cutscenes, missing restart timestamps and rapid repeat failures retain their existing delays.

Two compiled policies replayed 52 archived first-delay windows with measured capture starts and timestamps through the next restart or trace end. Checking every fourth original, ten windows qualified 4 to 40 frames earlier and 42 were unchanged, including two with no eligible poll before the trace ended. In the earlier post-transition slowdown, eligibility moved from original 1132 to 1116. Replay measures timing eligibility only.

A hidden Windows stress pair delayed the video thread on originals 1000 through 1059. Both runs held supplemental output at 1021, stopped capture at 1029 and released the speed guard at 1117. The earlier retry was eligible at 1112 in the new build, but the guard still prevented recording until the next eligible poll after release.

| Policy | Recording rearmed | First extra submission | Time from original 1117 to first extra | Originals drained |
| --- | ---: | ---: | ---: | ---: |
| Previous | 1128 | 1131 | 236.493 ms | 1473 |
| Steady fields | 1120 | 1122 | 78.833 ms | 1483 |

Both submitted every original in order and exited with native dispatch and zero interpreter steps. Windows loopback showed no packet discontinuity or timing error between originals 1000 and 1440. The injected stress started one guest field apart. Over matching post-recovery guest ticks 146931837624 to 148877781624, speed was 100.012% and 99.997% respectively. These private builds retained the diagnostic CRT link warning. One pair cannot establish sustained visible pacing or broader hardware compatibility.

## Post-transition pacing

Six hidden Windows runs at 165.003 Hz compared original sequences 838 through 2046, guest ticks 144004813524 through 153799398324 (20.15 seconds). Start used the guest clock. The room change at original 725 is outside this gameplay interval. The game supplied no new original for 3.253 guest seconds there. The first baseline measured 3.285 host seconds between source frames. The compositor kept every original in order.

The first pair retained per-entry JIT diagnostics. The earlier and specialized six-index scans respectively yielded 163.216 and 161.935 submissions/s, 100.000% and 99.715% speed and 2114.46 and 2076.51 combined CPU ms per guest second. This pair cannot establish a whole-game gain from the scan optimization.

The following runs kept the specialized scanner and removed per-entry JIT tracing and additional startup byte comparisons from the private runner. They preserved normal code verification. Both configurations retained the preview cache and 0x80025C04 routes. Only the vector cases added the two vector math ranges. CPU counters were interpolated at publication times and include both workers and the compositor in the combined column.

| Order | Submissions/s | Game speed | Lowest half-second speed | 99th percentile gap (ms) | Producer CPU ms/guest s | Combined CPU ms/guest s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 154.361 | 99.639% | 79.243% | 18.194 | 1247.92 | 2035.36 |
| Vector | 163.714 | 100.000% | 92.267% | 6.652 | 1216.53 | 2055.93 |
| Vector | 164.159 | 99.999% | 96.527% | 6.494 | 1177.65 | 2017.63 |
| Baseline | 163.464 | 100.017% | 96.672% | 8.184 | 1188.16 | 2010.53 |

The first baseline held optional rendering at original 1045, released the speed guard at 1093 and restarted capture at 1133. The other three runs avoided that hold. The reverse pair narrowed the submission difference to 0.695/s. Both vector runs used slightly more combined CPU per guest second than their paired baseline. Keep vector routing optional. A mean near 100% can include a slowdown followed by catch-up. The lowest speed uses the shortest trailing whole-frame window covering at least 500 ms at each original.

All six runs shut down normally with native dispatch, zero ordinary interpreter steps and one failed verification chunk. Aligned Windows loopback packets had no reported discontinuities or timestamp gaps in the measured interval. These are submission rates from private builds with the known CRT link warning. They do not establish visible delivery, audio content equality or stability in other scenes.

## Vector routing through a transition

Four hidden Windows preview runs used the same instrumented producer, two pose workers, a 165 Hz target and the same checkpoint. Both configurations kept the cache loop and 0x80025C04 routes. The candidate added only the two verified vector math ranges. Start was pressed near tick 141 billion. All runs rearmed the graphics worker, exited cleanly and recorded native dispatch with zero interpreter fallback steps.

CPU milliseconds per guest second use process times interpolated at the host timestamps of the same two original frames, ticks 139366980324 and 144199407924 (9.943 guest seconds). Combined CPU includes the producer, two workers and compositor. JIT entries cover the entire second execution period, whose end varied slightly.

| Run in order | Producer CPU | Combined CPU | Host busy | Game speed | JIT entries |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 918.73 | 1380.35 | 32.1% | 100.178% | 9,455,061 |
| Vector | 802.71 | 1319.70 | 24.0% | 100.071% | 7,131,825 |
| Vector | 893.14 | 1391.22 | 32.2% | 100.177% | 7,093,638 |
| Baseline | 927.44 | 1360.02 | 27.3% | 100.133% | 9,289,597 |

Producer cost fell 12.6% and 3.7%. Combined cost fell 4.4% then rose 2.3%. Host load varied and the diagnostic runner counts JIT calls, so lower call volume may also reduce instrumentation overhead. Windows loopback showed zero discontinuity flags and no packet gaps over 2 ms beyond expected spacing in the aligned interval. Audio content and image equivalence remain unverified. The worker trace used placeholder checksums. Keep vector routing opt-in pending longer uninstrumented gameplay and visual checks.

Use the boot benchmark option `--compare-jit-vector` to isolate the vector ranges against standard routing in both orders with a verified boot executable. This separate test uses the normal boot path without the preview's extra baseline routes or checkpoint. It requires a runner reporting JIT entries.

### Vector texture comparison

Three hidden Direct3D audit runs with host-timed Start input diverged after the transition, including two runs with identical routing. The host sent Start at different guest ticks. A private controller fixture then scheduled the button using guest time. Both the baseline and vector runs recorded Start down at tick 141052291390 and up at 141254993880. Both restarted graphics and exited normally with zero interpreter fallback steps. The private fixture retained the diagnostic CRT link warning.

The first audit applied lane one selection, copy and fade rules to both workers, so it missed the second lane midpoint path. Full RGBA texture digests matched for all 452 paired images in that limited check. Each of the two workers had 107 matches in the first segment and 119 in the second, all distinct within each lane. The comparison used the same lane, segment and source tick with no time offsets. Per lane, 28 baseline and 30 candidate images lacked a partner. The other run recorded exclusion code 18 for 55 of those 58 source ticks. The remaining three occurred with code zero. The overlap checker correctly returned nonzero for incomplete coverage.

This narrows the concern about vector routing changing rendered poses. Original frames, final presentation, audio content and the unpaired textures still lack an equivalence result. Use the game clock for future input comparisons and control the frame selection before drawing conclusions from the missing pairs. Full texture readback adds synchronization, so exclude these runs from performance measurements.

### Dual-worker transition comparison

The next Windows audit restored the preview's individual worker policies for scheduling, copies and fades. Two hidden runs used the same Start ticks as above. A private test fixture used guest time to repeat the choice between regular poses and a midpoint at 165.003 Hz when both the live and controlled plans allowed those choices. It retained live pressure and safety holds. This deliberately changes frame selection for image comparison only. It cannot measure live pacing. Both runs exited with native dispatch and zero interpreter fallback steps. The diagnostic producer retained the CRT link warning.

The first pass found two different images at source tick 143153463024. The baseline restarted at original 729. At original 733 it published two poses, while the vector run was just initializing both workers from the same framebuffer. Both compositor traces submitted only the original at their respective restart frames. The worker textures from those different stages cannot establish a rendering regression. The comparison now reports these as unmatched and keeps an incomplete result.

| Worker | Comparable | Different | Baseline only | Vector only |
| --- | ---: | ---: | ---: | ---: |
| First | 229 | 0 | 21 | 17 |
| Second | 328 | 0 | 25 | 8 |

The second worker matched 76 midpoint textures. Seven other common second-lane ticks switched between midpoint and regular phase. Each lane had one bootstrap change. These changes count toward the unmatched totals. In the earlier live test, plan 18 excluded the first lane and assigned a midpoint to the second. Applying lane one rules to both workers had hidden that distinction. The remaining coverage differences include pressure holds, different stream start times and different end ticks. Keep vector routing optional.

## Startup code verification

Windows build 2bb7cb7 separates JIT entries, interpreter steps and chunk verification state. An earlier high-refresh replay recorded 17 JIT entries into the failed block in the first execution period and zero in the second. All 62,119,668 second-period JIT entries were for unmapped code. A later replay recorded 36,476,215 with the same distribution.

Two instrumented Windows preview runs on USA Disc 1 revision 0 exited cleanly. In each run the module reference matched the original 4 KiB executable range [0x800495E0,0x8004A5E0). Six live comparisons differed by 4, 4, 8, 12, 16 and 16 bytes. Four no-op slots at 0x80049A9C, 0x80049AA0, 0x80049C44 and 0x80049C48 became register writes and branches. Startup stores and instruction cache invalidations at the corresponding addresses are consistent with deliberate guest code changes. Keep verification and JIT fallback enabled.

Both runs recorded one failed chunk at shutdown, zero interpreter fallback steps and 17 JIT entries into that chunk during the first period. All second-period JIT entries (11,818,180 and 2,894,403) were for unmapped code. Investigate those dispatches for sustained CPU cost. These measurements cover the preview only. Private diagnostic builds emitted a CRT linkage warning that needs review before reusing that build configuration.

The boot benchmark groups logged mismatches by half-open address range independently of shutdown state. All three recent logs showed six events in the same range. Missing event data gives no location evidence.

### JIT returns during replay

The three recent second-period traces sampled every 1,009th JIT entry and retained edges seen at least three times per run. Three entry addresses accounted for 4,970 of 35,887 retained samples in the longer replay and 2,274 of 11,355 and 488 of 2,602 in the shorter diagnostics. In the longer replay, 4,859 of those 4,970 returned into the existing vector math profile. The common entry and return pairs were 0x7F0FCA8C to 0x80025FFC, 0x7F0FCAC0 to 0x800260DC and 0x7F0FCB08 to 0x80026020.

These counts measure dispatch frequency. Measure CPU time per guest second with the isolated vector profile and check timing, interpreter steps and visual output before considering any routing change. Avoid assuming the same addresses across overlays.

## Packed six-index scans

In one hidden Windows transition replay, 1,078,258 of 1,553,795 grouped vertex scans had six packed indices, at least two vertices and fewer than 16 bytes available after the index offset. The SSE2 scanner now passes a constant width in this case, seeds both extrema from the existing shifted tail and clamps the maximum after reduction. It preserves the bounded final load. The native test matched 257,511 scalar ranges, including six-index layouts with zero to three bytes of trailing padding at an inaccessible page boundary.

Two i5-11400 runs randomly assigned eligible scans to the old or new implementation, sampling about one in eight and reversing the assignment in the second run. Mean timestamp-counter ticks fell from 96.66 to 75.74 over 133,000 samples and from 101.21 to 76.04 over 135,000 samples. Removing one interval above 100,000 ticks per implementation in the second run gave 96.99 and 74.55. A separate replay compared both implementations on the same inputs. At least 1,050,000 scans matched with zero reported differences. All three runs exited cleanly with native dispatch and zero interpreter fallback steps.

These measurements apply to the scan alone. The private preview retained the diagnostic CRT linkage warning. No whole-game speedup or stable runtime update is implied.

## Short index stores

The preview's SSE2 vertex scanner copies exactly two, three or four min/max pairs with constant-sized stores. This allows the compiler to inline each copy while preserving every unused output slot. The five-to-eight lane path stays unchanged because specializing its copies regressed the packed five-to-seven lane fixture. The Windows native fixture matched 257,367 scalar ranges, including zero vertices, guard-page boundaries and skipped indices. It now checks every unused output slot.

Two hidden Windows pursuit replays on the i5-11400 assigned eligible groups pseudorandomly to the previous and new implementations, sampling about one in eight. The second run inverted the assignment and ended earlier. Mean elapsed timestamp-counter ticks per sampled scan fell from 67.41 to 63.10 across 279,000 samples and from 67.85 to 62.81 across 136,000 samples. No measured interval exceeded 100,000 ticks. The 6.4% and 7.4% reductions apply to this scan only.

The native producer and compositor agreed on the guest timestamps and original order for 2,819 and 1,588 originals respectively. All 6,659 and 3,319 present calls succeeded. Both runs reported zero ordinary interpreter fallback and one code verification failure. The comparison does not measure a change in visible frame rate.

## Held pose equivalence

Keep joint calculations enabled during withheld frames. Two private Direct3D 11 workers received the same command stream, one-third pose fraction, earlier-worker budget, fade and copy rules. Each hashed every row of every offered texture. The hidden test measured equivalence between workers. Its duplicate poses and synchronous readbacks make it unsuitable for estimating gameplay frame rates.

| Skip joint calculations on withheld frames | Matched input packets | First segment differing images | Total differing images | Median worker 1 / worker 2 cycles on midpoint holds |
| --- | ---: | ---: | ---: | ---: |
| Worker 1 only | 2,297 | 117 / 118 | 117 / 1,534 | 0.924 |
| Neither, short control | 563 | 0 / 122 | 0 / 373 | 1.001 |
| Worker 2 only, short repeat | 571 | 123 / 123 | 123 / 363 | 1.075 |

Both trials reduced the cost of held packets on the worker using the shortcut. The first mismatches occurred at originals 565 and 568 respectively. Every compared image after the stream restart matched, which would hide the regression in a late-only comparison. The traces establish a change in texture contents. They do not isolate the affected pixels or prove a specific cause. All three runs ended with zero ordinary interpreter fallback and one code verification failure each. The [paired checker](../scripts/check_pose_replay.py) rejects both trials and accepts the control. See [build instructions](BUILDING.md) for the required audit settings.

## Earlier optional render reduction under severe load

In a two-worker interval, the preview can now skip the earlier extra pose after at least four samples and 133.333 ms of guest time when speed remains below 75% after discounting the largest single excess delay. It checks again each original. Smoothing runs before this early reduction so the decision cannot shift original slots. The existing full hold and recovery rules still apply.

Two compiled schedulers replayed the producer's display bus timestamps from 74 private Windows traces, with 205,198 originals per configuration. Every original slot and full hold matched the previous scheduler at 119.88 Hz with one pose, 143.856 Hz, 165.003 Hz with and without smoothing, and 240 Hz. The only differences removed the earlier optional pose on 0, 527, 554, 554 and 569 intervals respectively. In the unsmoothed 165.003 Hz comparison, 550 changed intervals had a matching original submission in the archived logs. Of these, 110 had an earlier pose submission. The other intervals may already have skipped work. The comparison measures scheduling decisions, with no measured CPU saving implied.

Two hidden 165.003 Hz native runs with the new producer delivered all 2,817 and 2,818 originals in order. In the second run only the native process was restricted to one logical CPU for approximately 1.65 seconds. Both workers resumed after restoring its normal affinity. The final 247 originals sampled between guest ticks 157 and 159 billion ran at 100.00% speed with 184 earlier and 247 later extra renders. Both runs matched the recompiled scheduler on every published plan, had zero ordinary interpreter fallbacks and one code verification failure. Neither triggered the new early reduction.

A private fault test delayed 36 recording callbacks by 31 ms each. It reached the existing hold before the new rule could change a decision. A second test moved the delay earlier and limited it to 13 callbacks starting at original 1697. The native plan matched the updated scheduler on all 2,821 originals. Relative to the previous scheduler, originals 1701 through 1704 excluded the earlier pose while keeping the same slots. Only the original reached presentation in each of those four intervals. The full hold began at 1713 and cleared at 1761. The later worker submitted at 1761 and both submitted at 1762. Two more holds occurred later in the session. All 6,016 present calls succeeded. Both fault runs preserved original order and had zero ordinary interpreter fallbacks and one code verification failure each. These hidden runs verify recovery and leave the CPU benefit unmeasured.

## Continuous 165 Hz pursuit replay

### Visible synchronized fallback

Before the windowed G-SYNC setting changed, a 2560 x 1440 borderless run at 165.003 Hz automatically selected synchronized presentation. Windows Graphics Capture identified 994 of 999 markers at distinct timestamps over 6.176 seconds. The center crop changed 160.79 times/s at 100.05% guest speed. The p95 and maximum intervals were 6.06 and 18.18 ms. All 617 comparable extra crops differed from both neighboring originals and were unique within their gaps. All 2,816 originals arrived in order, and 6,599 presentation calls succeeded. Native shutdown reported zero ordinary interpreter fallbacks and one code verification failure.

The capture checker associates each NVIDIA surface query with the preceding successful present and counts only probes inside the measured capture interval. All 12 in-range queries reported inactive. The entire visible burst had 13 such queries. The NVIDIA Control Panel setting subsequently changed from fullscreen only to both windowed and fullscreen modes. Active scanout under the new setting has not been measured.

The replay also tested skipping joint calculations for withheld images on the earlier worker. For 427 matching command packets after original 999 where only the later worker supplied a midpoint, the median earlier-to-later thread cycle ratio was 0.891. A separate control measured 0.970 across 216 such packets. For packets where both supplied images, the respective ratios were 0.995 and 0.989. Servicing only due timing events in a separate trial gave 0.975 across 465 midpoint packets. The runs had different workloads. These ratios do not establish a whole-game speedup. Keep both trials private pending image comparisons after skipped work.

### Earlier presentation trials

A second visible pursuit run used the 2560 x 1440 primary display at 165.003 Hz with tearing permitted. Windows Graphics Capture identified 1,007 of 1,009 markers over 6.164 seconds. Only 795 timestamps were independent. Keeping the last observation per timestamp gave 128.82 picture changes/s at 99.98% guest speed, a 12.12 ms p95 interval and an 18.18 ms maximum. All 319 comparable extra crops differed from both neighboring originals. These measurements describe Windows capture. They cannot establish physical scanout timing.

All 13 visible NVIDIA surface queries succeeded and reported G-SYNC inactive. The output reported VRR possible and in mode, with requested and enabled both clear. The preview now requires the driver to permit VRR before allowing tearing. The private NVIDIA test passes that check when the driver reports requested or enabled. No desktop settings changed.

The updated preview automatically selected synchronized presentation on the same output. All 6,594 calls succeeded and all 2,823 originals arrived in order. In the same 12.35 guest seconds the synchronized replay averaged 99.74% speed versus 100.00% with tearing allowed. Both runs had zero ordinary interpreter fallbacks and one code verification failure each. Desktop activity kept the synchronized run hidden. The subsequent visible fallback is documented above.

For the earlier 87.97 ms source gap, CPU counters spanning 243 ms showed 97.78% total utilization. Estimated work outside the producer, compositor and two render workers occupied 10.24 logical CPUs. Four comparison runs at the same guest tick took 16.40 to 16.91 ms under lighter CPU load. This suggests scheduling pressure without establishing a specific cause.

A 2560 x 1440 borderless test on the 165.003 Hz primary monitor retained foreground focus in the previous application. Windows Graphics Capture verified 610 of 613 submitted markers over 5.606 seconds in the center crop. The sample included recovery from a speed guard hold. It averaged 108.63 picture changes/s at 95.14% guest speed, with a p95 interval of 18.18 ms. The longest visible gap was 84.85 ms between originals 1131 and 1132. The producer recorded 87.97 ms between those frames for 16.68 ms of guest time. Investigate source delivery before changing presentation timing.

From the first extra render observed after recovery (originals 1217 through 1392), the same capture showed 159.83 changes/s over 2.903 seconds at 100.84% guest speed. The p95 and maximum intervals were 6.06 and 12.12 ms. All 284 extra crops with both neighbors available differed from both. This short window establishes visible high-refresh output on this configuration. Sustained pacing through recovery remains open.

A separate hidden Direct3D 11 test used the primary display capability query and the preview's variable-refresh mode. DXGI accepted all 6,717 presents with tearing permitted. NVIDIA reported VRR possible on the primary display, with requested and enabled both clear in the desktop probe. Desktop input prevented the visible sample. Active G-SYNC on the game surface and variable scanout pacing remain unverified.

A hidden Windows replay used Vulkan originals with shared GPU transfer, two Direct3D 11 geometry workers, the short vertex scan and the guarded framebuffer hash scan. It covered all 1,604 original fields at the same guest timestamps as the earlier pursuit comparisons. Recording stayed active for all 1,603 intervals. The guest clock averaged 100.00% speed and the matched audio window contained 2,675 continuous Windows loopback packets. The replay submitted 2,577 additional renders and averaged 156.22 successful compositor present calls per second over 26.74 seconds. The median, 95th percentile, 99th percentile and maximum intervals between those calls were 6.08, 6.36, 18.18 and 24.50 ms.

The original-only reference covered the same fields and ran at 100.00% guest speed with 59.94 compositor present calls per second and 2,676 continuous audio packets. Background work occupied an estimated 2.44 logical CPUs during the full run and 1.01 in the reference. Both preserved original frame order and reported zero ordinary interpreter fallbacks and one code verification failure. The reference used the same preview configuration with capture disabled in the measured window and omitted the counters added for the full run. The measured rates describe hidden compositor calls. The visible sample above comes from a separate run.

The full run counted 3,203 deferred XFB flushes across the session. Their overlap scans visited 4,706 address candidates. No candidate reached the overlap rehash step, including the self case. The earlier native overlap fixture exercised the new condition. This checkpoint demonstrates continuous rendering but provides no evidence that skipping the duplicate hash improved throughput here. An earlier full trial ended before the matched endpoint and is excluded from this comparison.

## Pursuit pacing under different host CPU loads

Three Windows runs used the same optimized Vulkan producer and hidden 165.003 Hz compositor. Each covered the same 1,604 original fields and delivered every one through GPU transfer. The recording-disabled control stopped optional capture before the measured section. The CPU load column estimates busy logical CPUs outside the game, compositor and workers.

| Run | Other CPU load | Game speed | Extra submissions | Present calls/s | 95th-percentile present gap | Longest present gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recording enabled, heavy load | 9.36 | 81.20% | 33 | 49.67 | 30.33 ms | 90.74 ms |
| Recording disabled, lower load | 3.72 | 97.57% | 0 | 58.48 | 23.97 ms | 30.72 ms |
| Recording enabled, lower load | 3.18 | 99.19% | 2,443 | 149.99 | 12.12 ms | 33.67 ms |

Present rate and gaps use successful compositor calls between the first and last matched submissions. The enabled lower-load run recorded during 1,482 intervals and averaged 98.42% speed during those intervals, compared with 98.89% at the same guest ticks in the control. Both workers resumed after the first pressure stop in the measured section. It still had two capture stops there. Audio timing was continuous for all three measured sections. These runs demonstrate substantially higher throughput on this checkpoint at lower host load. Background load varied, so they cannot isolate the short-scan change or quantify recording overhead independently. The compositor was hidden throughout.

A separate recording-disabled run enabled detailed FIFO and framebuffer tracing. It ended early after the loopback collector exited, so it is excluded from the comparison above. The eight longest sampled original intervals exceeded 84 ms. The longest was 517 ms, with 484 ms of overlapping CPU FIFO wait and video decode and 0.058 ms from framebuffer fetch to original publication. The other seven had 47 to 81 ms of FIFO wait and less than 0.07 ms from fetch to publication. These elapsed scopes include thread scheduling and tracing overhead. They locate the observed delays before framebuffer publication. The frequency of these stalls with tracing disabled remains unknown.

Windows thread-cycle counters confirm that elapsed decode time during these stalls includes substantial waiting or time off CPU. The 517 ms interval above included 485 ms of decode spans and 14.97 million cycles on the video thread. The emulation thread accrued about 32,000 cycles during its overlapping 484 ms wait. A second profile suppressed routine refresh and combat traces and recorded decode slices of at least 2 ms. With capture disabled, its two longest original intervals were 1,019 ms and 517 ms. The contained decode slices spanned 974 ms and 497 ms and accrued 14.13 million and 8.22 million video-thread cycles respectively.

The second profile reached 1,069 of the expected 1,603 matched intervals before the wall-clock limit. Its original frames were in order and loopback timing was continuous through the partial interval. The harness then timed out waiting for the collector configured to record beyond the game run. Both profiles retained FIFO wait timing, so tracing overhead remains possible. The counters establish a large gap between elapsed time and work on the video thread. They cannot identify whether the thread was runnable or blocked, or which wait caused the gap.

### Thread states during original-frame gaps

Two hidden pursuit runs sampled the native CPU and video threads without changing their priorities or enabling detailed FIFO timing. The median sampling period was 5.53 ms. Both runs were cut short by the audio harness after the loopback collector reached its duration. The enabled and disabled runs covered 1,290 and 1,382 of the expected 1,603 original intervals. In the enabled run, the twelve largest observed gaps all occurred while capture was inactive.

Among video-thread samples within intervals of at least 33.4 ms, the enabled run observed 2,273 running, 2,210 waiting, 604 ready and 5 standby states. The disabled run observed 1,688 running, 1,546 waiting, 468 ready and 11 standby states. These are snapshot counts across original-frame intervals. They include times when the video thread had no work, so they cannot identify the state of the video thread specifically during a CPU FIFO flush. Windows distinguishes a ready thread eligible to run from a waiting thread that needs to become ready again. [Windows thread states](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-thread#threadstate)

A third run combined the thread sampler with the narrower decode-cycle trace and a longer audio collection window, with capture disabled. It shut down normally at the harness wall limit after 773 matched original intervals. Loopback reported timing gaps, so this run is diagnostic evidence only.

To isolate delays while the CPU depended on the video thread, the analysis used decode slices of at least 15 ms inside original intervals of at least 33.4 ms. Each slice also had at least 75% overlap with one CPU FIFO flush wait. Across 136 qualifying slices, the video thread was sampled 618 times waiting, 79 times running and 60 times ready. Waiting accounted for 611 samples with kernel wait code 6 and seven with code 37. In the longest slice, 175 of 176 samples were waiting. The slice lasted 1,259 ms and used 2.32 million video-thread CPU cycles. This ties the longest delays in this diagnostic run to a blocked video thread. Snapshot samples and wait codes cannot identify the waited object or its caller. A stack trace taken during the wait would distinguish those cases. [Windows kernel wait reason values](https://learn.microsoft.com/en-us/dotnet/api/microsoft.windows.eventtracing.cpu.kernelwaitreason)

### Vulkan framebuffer copies during long stalls

A recording-disabled run captured twelve video-thread call stacks after consecutive wait samples. Ten stacks, spread across four original-frame gaps of 504 to 1,265 ms, showed the same path. A graphics register write flushed pending EFB copies to guest RAM. Reading the staging texture entered Vulkan's command-buffer fence wait, then waited in the NVIDIA user-mode driver. All ten samples fell inside a CPU FIFO wait. Two remaining stacks showed other conditions. The diagnostic relink used to resolve the game-side symbols produced a byte-identical executable code section.

The probe suspended only the video thread of the isolated test process for each stack walk and resumed it before resolving symbols. Those pauses lasted 0.70 to 2.50 ms. Some samples came from the same wait, so the ten stacks represent four gaps. The run ended at the harness wall limit with 1,109 matched original intervals, all originals submitted in order and continuous loopback timing across the measured overlap. This identifies the synchronous guest-memory copy path involved in these stalls. It does not establish why the GPU work took so long. Correct guest-memory copy contents and ordering remain requirements for a fix.

### Original framebuffer transfer control

Two runs used the same Vulkan binary and disabled optional recording before the measured pursuit interval. The first transferred originals to the compositor using shared GPU textures. The second disabled the Vulkan interop option and used full-size CPU transfers. Compositor records confirmed GPU transfers for all 1,604 originals in the shared run and zero GPU transfers for the same interval in the control. Both submitted all originals in order with continuous Windows loopback timing.

| Original transfer | Game speed | 95th-percentile present gap | Longest present gap | Other CPU load |
| --- | ---: | ---: | ---: | ---: |
| Shared GPU texture | 56.34% | 43.02 ms | 115.32 ms | 8.06 |
| CPU transfer | 85.21% | 36.65 ms | 515.50 ms | 4.77 |

The host loads differed substantially. These runs do not establish which transfer is faster. The longest source interval with CPU transfer was 508.71 ms. It overlapped 501.09 ms of CPU FIFO flush waits. The framebuffer fetch began 0.031 ms before the source timestamp. This confirms that a long FIFO stall can occur without Vulkan-to-Direct3D sharing of the original frame. The timing-only run does not identify the video-thread wait involved in this particular stall.

A second CPU-transfer run enabled the conditional call-stack probe. It preserved the same 1,604 originals in order, used no original GPU transfers and captured 3,952 continuous audio packets in the measured section. It averaged 67.69% game speed with 6.06 logical CPUs busy elsewhere and a 97.89 ms maximum compositor present gap. The longest original-frame interval was 51.17 ms. No video-thread wait met the probe's threshold for capturing a stack. The two CPU-transfer runs differed in tail latency and background load, and neither supports changing the default transfer route. The timing instrumentation and sampling make these diagnostic runs unsuitable for release qualification.

### Immediate and deferred EFB copies to guest RAM

A private build switched between the existing deferred copy path and the existing immediate copy path. Both paths retain the code that encodes the framebuffer and writes it to guest RAM. CPU transfer of originals to the compositor was used in both runs. Supplemental recording was disabled before the measured interval. An earlier relink crashed at startup in both modes. Recompiling the object with the same command and include order as the original runtime restored startup. The failed builds are excluded.

The corrected instrumented pair counted 3,505 deferred copies in the control and 3,358 immediate copies in the trial over their respective sessions. The immediate run hit the wall-clock limit before the endpoint. Over the overlapping guest-clock range, which had 1,354 original fields in common, game speed averaged 69.91% with deferred copies and 45.77% with immediate copies. Estimated background CPU use averaged 7.27 and 10.16 logical CPUs respectively. Both audio traces were continuous over their respective measured sections. Framebuffer digests differed at most shared guest ticks, and separate runs of the existing deferred build also showed widespread differences under this input harness. These digests leave visual parity unresolved.

The reverse-order pair disabled detailed FIFO and framebuffer timing. Both runs ended at the wall-clock limit and both had loopback timing gaps. The immediate run counted 2,978 copies and the deferred run counted 3,002, with every counted copy using its assigned path. Over the 677 common fields, the immediate run averaged 74.36% speed while 6.92 logical CPUs were busy elsewhere. The deferred run averaged 28.39% speed with 10.78 logical CPUs busy elsewhere. The order reversal also reversed the timing result. Heavy and changing background load prevents attributing either difference to copy scheduling. The immediate path remains a private diagnostic and the preview retains deferred copies.

## Short groups of packed vertex indices

A pursuit profile sampled roughly one in 64 grouped index scans. Of 21,812 samples, 19,260 contained four to seven vertices, and only 357 contained more than four index lanes and at least 16 vertices. A two-accumulator SSE2 loop aimed at long groups had little coverage on this route. It also slowed the synthetic 64- and 128-vertex cases by median values of 20% and 34%. That version was discarded. The shape profile ran under heavy background CPU load and is used for call counts only.

The short scan starts the SSE2 reduction with the already loaded last vertex for packed groups of five to seven lanes and two to seven vertices. It clamps maxima at the end so an all-skipped lane still yields a maximum of zero. The exact-width tail access and normal long-group loop still apply. Native tests compare the bounds with the reference and exercise groups ending at an inaccessible page.

Two hidden 165.003 Hz runs alternated the old and new scan on eligible groups, with the assignments inverted in the second run. Average sampled elapsed cycles fell from 113.68 to 108.27 over 21,000 samples and from 111.59 to 107.42 over 3,000 samples. The second run did not record during the matched gameplay interval, so those samples came from earlier in the route. These differences of 4.8% and 3.7% apply only to the affected scan.

The build using the short scan throughout delivered all 1,604 original fields in order during the matched gameplay interval. It averaged 81.20% game speed, submitted 33 extra frames, stopped capture once and recorded 3,295 audio packets with continuous timing. Other work occupied an estimated 9.36 logical CPUs, and the game averaged 81.51% speed during the 1,565 intervals when recording was inactive. This run verifies the optimized path can complete the checkpoint replay and shows no sustained high-refresh result under that load. It had zero ordinary interpreter fallbacks and one code verification failure.

## Per-frame trace cost during pursuit

The same native executable ran with Vulkan originals, two Direct3D 11 workers and the hidden 165.003 Hz compositor. The reduced trace setting suppressed the routine game-side refresh plan and combat eligibility messages. Original frame timestamps, compositor submissions, palette messages and warning events remained available. The first full-trace run pressed and released Start on the same guest tick. It covered just 1,302 of the 1,604 expected fields in the measured section and is excluded. The next pair held Start for at least 300 ms of guest time to avoid a missed press.

| Trial | Native log size | Game speed | Extra submissions | Capture stops | Other CPU load |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reduced trace, first | 0.593 MiB | 91.60% | 893 | 5 | 6.04 |
| Full trace, repeat | 0.852 MiB | 95.58% | 108 | 5 | 6.63 |
| Reduced trace, repeat | 0.618 MiB | 98.45% | 745 | 7 | 5.51 |

The three included runs matched all 1,604 guest timestamps and preserved original submission order. The last pair suppressed 5,626 routine game-side messages. The reduced-trace repeat recorded for 649 intervals at 91.03% speed. The full-trace run reached 100.16% over those same guest intervals, mostly without recording. The reduced-trace first trial had a 10 ms loopback timing gap. Both later trials had continuous loopback audio for 2,799 and 2,717 packets respectively. Supplementary rendering and background CPU load varied, and the results do not establish a repeatable game-speed benefit. Full traces remain available as the reference for this comparison.

### Recorder callback profile

A separate instrumented run kept the direct short-read path active and estimated callback cost from roughly one sample in 256 across four seven-second guest windows. Primitive processing was the largest measured callback, with 9,981 samples across 2,556,702 calls. Scaling sampled elapsed times by call count yielded about 2.55 billion timestamp-counter ticks for primitives, 1.17 billion for vertex memory and 0.74 billion for texture memory. The primitive total includes nested vertex memory calls. Timings include interruptions and instrumentation overhead. They identify where to profile next and cannot be summed to obtain recorder CPU usage.

The profile run averaged 96.82% game speed, with 364 extras, six capture stops and 2,763 continuous audio packets in the matched section. Original submission order was preserved throughout. These observations are from the hidden compositor.

## Pursuit recording with lightweight command readers

The latest recorder ran with two lightweight consumers in place of the two Direct3D 11 workers. The consumers retired the shared command slots without issuing draws. Each drained 910 packets spanning 11 segments and 878,782,947 bytes, with matching counts and sizes for every segment. The Vulkan game process and hidden 165.003 Hz compositor used the same setup as the preceding tests.

| Run | Game speed | Extra submissions | Capture stops | Other CPU load |
| --- | ---: | ---: | ---: | ---: |
| Recording disabled reference | 99.59% | 0 | 0 | 6.21 |
| Two rendering workers | 98.40% | 359 | 6 | 5.69 |
| Two lightweight readers | 94.96% | 0 | 5 | 6.51 |
| One rendering worker | 95.78% | 105 | 7 | 6.31 |

The table covers 1,604 matched original fields. During the 611 intervals with recording active in the lightweight-reader run, game speed averaged 90.95% versus 99.15% at the same guest ticks in the disabled reference. Those intervals used 926 ms more host time. During the 390 active intervals in the rendering-worker run, game speed averaged 86.92% versus 92.51% at the same guest ticks in the lightweight-reader run. The two workers used 0.279 CPU seconds per guest second across the full measured section. The two lightweight consumers used 0.003. Background CPU loads and the timing of capture stops differed. The capture-only comparison confirms that slowdowns can persist without replay and cannot assign an exact share of the cost to replay.

The lightweight and rendering-worker runs preserved original submission order and had continuous audio timing across 2,818 and 2,719 packets respectively in the measured section. Each reported zero ordinary interpreter fallbacks and one code verification failure. These are hidden compositor results.

The completed single-worker trial used a one-worker compositor and midpoint scheduling. It lowered worker CPU use to 0.086 CPU seconds per guest second, but the active recording intervals averaged 78.44% game speed. The run preserved all matched originals in order and had continuous audio timing for 2,793 packets. One earlier single-worker run left the compositor configured for two workers and ended before the measured endpoint. It is excluded. These trials give no performance reason to change the default worker count.

## Pursuit with direct short reads enabled throughout

Four hidden Windows runs used the same native executable, pursuit checkpoint, Vulkan originals, two Direct3D 11 workers and a 165.003 Hz compositor. The optimized recorder ran without per-group timing probes. The controls disabled recording before the measured section, which covered the same 1,604 original fields in all four runs. The order was enabled, disabled, disabled, enabled. CPU load below estimates busy logical CPUs outside the game, workers and compositor.

| Run | Game speed | Extra submissions | Capture stops | Other CPU load |
| --- | ---: | ---: | ---: | ---: |
| Enabled first | 95.75% | 238 | 6 | 6.14 |
| Disabled second | 98.51% | 0 | 0 | 5.53 |
| Disabled third | 99.59% | 0 | 0 | 6.21 |
| Enabled fourth | 98.00% | 350 | 6 | 6.04 |

Matching individual intervals by guest timestamp isolates the same parts of the route. The first enabled run recorded for 292 intervals. Those intervals ran at 79.58% speed with recording and 100.21% in its control, a difference of 1,260 ms in host time. The repeat recorded for 374 intervals at 85.31% versus 101.42%, a difference of 1,162 ms. Between capture attempts the enabled runs averaged 100.29% and 102.64%, including catch-up. The active intervals include both capture and replay. This comparison measures their combined cost.

The enabled runs averaged 65.84 and 71.53 compositor submissions per host second across the section. Both preserved original order, but one worker missed one recovery window in the first run and two in the repeat. The first enabled run recorded a 60 ms loopback timing gap during a 140 ms original-frame interval while recording was paused. The other three had continuous loopback timing in the measured section. All four reported zero ordinary interpreter fallbacks and one code verification failure each. No visible display samples were taken.

## Short vertex reads

The grouped immediate recorder can now compare live and shadow bytes directly for reads below 128 bytes. This avoids entering the full handler for unchanged data. A mismatch still reaches the recorder before the next read. Extended memory, wraparound and ranges outside the supplied buffers also go through the handler. The native test ends every length from 1 through 127 at a guard page and changes each byte in turn. It also exercises overlapping requests after a shadow update.

Two hidden Windows trials used Vulkan originals, two Direct3D 11 workers and a 165.003 Hz compositor. Within each trial a pseudorandom bit selected the existing grouped handler or the same handler with direct short reads. The second trial inverted the assignment. Sampling about one group in 32 yielded these cumulative results at the last reporting boundary. Ticks per request include long interruptions and all sizes in the sampled groups.

| Trial | Groups sampled | Existing ticks/request | Direct ticks/request | Reduction |
| --- | ---: | ---: | ---: | ---: |
| First | 70,000 | 224.1 | 166.3 | 25.8% |
| Inverted | 100,000 | 238.4 | 211.3 | 11.4% |

In the second trial 14 direct samples over 100,000 ticks accounted for 17,823,397 of 58,253,187 ticks. These mixed runs measure local cost only. They cannot establish an overall FPS gain.

Each trial covered all 1,604 original timestamps from guest tick 145002109824 to 157999394124. Game speed averaged 96.35% and 98.77%, with 304 and 500 extra submissions, six and seven pressure stops and 6.67 and 5.45 other logical CPUs busy. Audio timing was continuous for 2,777 and 2,709 packets in those sections. Both full runs preserved original order with zero ordinary interpreter fallback and one code verification failure each. Both workers submitted between successive pressure stops but missed the final 33 and 17 originals after the last stop before exit. Visible pacing remains unverified.

## Severe slowdowns after reducing the pose budget

Four Windows trials used one Vulkan game process, two Direct3D 11 workers and a hidden 165.003 Hz compositor. Reduced polling allowed the video thread to sleep after 125 microseconds of idle time in this private build. The first pair could not be compared. The continuous polling run ended 270 fields short of the requested endpoint while other work occupied about 9.65 logical CPUs. The reduced polling run completed with 7.08 logical CPUs busy elsewhere.

In the opposite order both runs covered the same 1,604 timestamps from 145002109824 through 157999394124. The continuous run averaged 98.68% speed with 272 extras and 1.264 game CPU seconds per guest second. Reduced polling reached 97.86%, 223 extras and 1.279 CPU seconds. Each stopped capture six times. Other work used 5.39 and 5.88 logical CPUs respectively. Both matched sections had continuous loopback timestamps. There is no basis here for changing the default.

The speed guard previously required two full slow windows before suspending extra renders. After the first slow window reduces the pose budget, the new guard can end the second window after 133.333 ms of guest progress and at least four intervals. It requires speed below 75% after discounting the largest interval overrun. A first window explained by one stall does not enable the shortcut. The original game clock and normal recovery tests are unchanged.

Native replay reproduced the previous hold starts in 53 recordings. One recording with different hold starts was excluded. To compare decision points, replay returned to the previous timing anchor after each hold. Of 310 previous holds, 149 were identified earlier, within 150 ms of guest time before the previous decision. The mean difference was 192 ms of recorded host time. Two additional early decisions were too close to the end of their recordings to verify. These are timing comparisons on fixed inputs, not measured savings in live play.

An unforced Windows run averaged 97.19% game speed with 1,735 extra submissions over the matched 1,604 originals. It had three capture stops inside the section and 2,753 continuous audio packets. The full run had a missed worker recovery and an audio timing error 245 ms after the last original. The old and new policies produced identical hold points on this trace. Other CPU use fell to 4.61 logical CPUs. The higher submission count cannot be credited to this change.

Two private stress runs delayed the video thread for 48 original intervals without changing guest timestamps. In the first, capture had already stopped before the pulse. The second began delaying at original 1,269 immediately after capture restarted at 1,268. The average interval during that pulse was 38.14 ms. The live guard held extra draws at 1,289. The previous guard replayed on the same timestamps held at 1,295, six frames or 240.618 ms later. Recording retired at 1,297, restarted at 1,492 and both workers reached the compositor at 1,494, within 3.943 seconds of the hold.

That test preserved all 2,794 originals in order, submitted 2,462 supplemental frames, reported zero ordinary interpreter fallback and recorded one code verification failure. The matched section had 2,857 continuous audio packets. The full check failed. Neither worker reached the compositor between stops at 1,186 and 1,297 or after the final stop at 2,777 before shutdown. An audio packet timing error occurred 249 ms after the last original. The pulse demonstrates an earlier hold and subsequent recovery, without establishing sustained visible pacing.

## Gameplay recording control and retry timing

Two hidden Windows runs used the same native executable, pursuit checkpoint, software Start input, Vulkan originals, Direct3D 11 compositor and two warm pose workers. In the control, recording was already stopped at original 809 and remained disabled from guest tick 143023733424. Both trials measured guest ticks 145002109824 through 157999394124. The second run missed two source fields, so only the endpoints are matched. Other CPU use estimates logical CPUs busy outside the game, compositor and two workers.

| Mode | Originals | Speed | Slowest 32 intervals | Extras | Pressure stops | Other CPU use |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recording off | 1,604 | 98.96% | 78.27% | 0 | 0 | 7.31 |
| Recording enabled | 1,602 | 93.97% | 64.68% | 186 | 8 | 7.13 |

The enabled run averaged 72.80% speed over 336 intervals while recording and 101.85% over 1,265 intervals while stopped, including catch-up. The difference includes the rendering workers and changes in scene and load. It cannot be assigned to the recorder alone. The control had a 10 ms audio packet timing error inside the interval. The enabled run had 2,847 packets with no measured timing error there.

The old retry policy inferred active recording time from the end of the previous delay. In an earlier pursuit trace, capture stopped at original 1,462, restarted at 1,816 and stopped again at 1,854. Only 38 fields of the 392-field gap were active. The retry decision now uses the actual gameplay restart when available. This keeps a short failed retry on the longer delay even when the stream arrived late. Conversely, a successful early retry can leave the repeat window after two seconds of actual recording. Cutscenes and runs without a restart timestamp retain the existing estimate.

The revised Windows run delivered 1,604 originals and 138 extra submissions in that section with seven pressure stops. Speed averaged 95.69%, with a 63.82% low over 32 intervals and 7.06 logical CPUs busy elsewhere. Active recording covered just 213 intervals at 67.77% speed. The higher average accompanied fewer extra submissions, so this does not establish a throughput improvement. All 2,795 loopback packets in the section had continuous timing. The full run failed worker recovery before a subsequent stop and recorded an 11.137 ms audio timing error 328 ms after the last original. All three runs preserved original submission order, reported zero ordinary interpreter fallback and recorded one code verification failure. No visible frames were sampled.

## Immediate vertex reads under load

The private harness printed that vertex page reuse was off, but the inherited page-generation setting enabled it. An initial attempt to bypass the tracker left that setting active and is excluded below. The direct comparison run explicitly removed it and logged zero protected vertex reuses. The small reuse count in the locked tracker does not include hits served by the per-page generation cache.

The following hidden Windows trials targeted 165.003 Hz with Vulkan originals and two Direct3D 11 workers. All reproduced the 1,604 guest timestamps from 145002109824 through 157999394124. Speed, the slowest 32-interval window, extra compositor submissions and pressure stops use that section. Other CPU use is an estimate in logical CPUs from Windows system time minus the game, workers and compositor. Background loads varied. These runs do not establish a winner between deferred and immediate recording.

| Recorder | Game speed | Slowest window | Extras | Stops | Other CPU use |
| --- | ---: | ---: | ---: | ---: | ---: |
| Grouped deferred, no audit | 93.48% | 59.34% | 132 | 7 | 7.05 |
| Immediate, page reuse | 91.94% | 58.54% | 152 | 6 | 7.61 |
| Immediate, direct comparison | 91.37% | 62.18% | 158 | 6 | 7.83 |
| Grouped immediate, byte audit | 92.85% | 61.09% | 142 | 6 | 7.62 |
| Immediate, mixed timing trial | 92.16% | 61.30% | 184 | 8 | 7.48 |

[VisitImmediateRanges](../src/vertex_index_bounds.h) checks each grouped request against the existing live page tracker before entering the full component handler. Unverified, short, extended-memory and wrapping ranges still reach the recorder in order. The private audit compared at least 2,575,174 positive results with live bytes among 3,000,003 eligible requests without a mismatch. This checks the bytes skipped by the optimization, not the final rendered images.

The mixed trial selected either handler per eligible group using a deterministic pseudorandom sequence and sampled roughly one in 32 groups. At 50,000 samples, the existing handler took 40,492,799 timestamp-counter ticks for 137,657 requests (294.2 each) and the grouped handler took 38,841,586 for 136,550 (284.4 each). The 3.3% difference includes interruptions and timing overhead. Just 13 grouped samples above 100,000 ticks accounted for 7,349,332 ticks. This single run cannot establish a repeatable speedup.

All five runs submitted all originals in order and exited with zero ordinary interpreter fallback and one code verification failure. The mixed run had 12 stops over the full session. At least one worker missed recovery before the next stop and loopback showed a 3.986 ms timing error 309 ms after the final original. Keep the grouped route experimental. The next useful comparison is a matched run without supplemental recording under similar CPU contention to quantify how much speed the recorder can recover.

## Grouped deferred vertex reads

A hidden Windows pursuit run sampled the immediate recorder in two four-second guest windows. It counted 1,066,906 and 1,225,920 vertex memory calls over 32 and 37 captured handoffs. Samples wholly inside active recording intervals after tick 145 billion averaged 70.0% game speed over 4.82 host seconds, compared with 97.2% over 23.08 seconds between stops and restarts. The game process used 1.26 and 1.34 CPU seconds per host second respectively. The two workers together used 0.59 and 0.06. These are different gameplay intervals. They do not isolate the cost of a particular function.

The private preview uses immediate reads by default. A trial that only requested grouped deferred reads never entered that path. Two subsequent trials explicitly enabled frame-boundary snapshots. [AppendDeferredRanges](../src/vertex_index_bounds.h) uses a single command position for a group of adjacent indices and appends the ordered requests directly. The caller invalidates indexed-read reuse when any address selects extended memory. Sparse, profiled and immediate reads retain their original paths.

The first snapshot run compared at least 9,000,000 queued requests with the component handler, including address, size, position, snapshot offset, type and dynamic flag. No disagreement occurred. This only checks equivalence within the deferred recorder. At least one worker missed recovery before the next stop.

The second run selected either path per eligible group using a deterministic pseudorandom sequence and sampled roughly one group in 32. At 60,000 samples, the existing handler took 17,922,969 timestamp-counter ticks for 163,555 requests (109.6 per request). Direct queuing took 4,684,743 for 162,904 (28.8 per request), including interruptions. The measurement excludes scanning and subsequent snapshot resolution. The mixed run submitted 2,780 originals and 262 extras with ten game-speed stops and insufficient time to verify recovery after the last one. Both snapshot runs had zero ordinary interpreter fallback, one code verification failure and audio timing errors after the last original. No visible sample was captured. Keep this path private pending end-to-end timing and image comparisons.

## Reducing recording time during severe slowdowns

The previous pursuit run showed a recurring cycle. After capture restarted, gameplay often dropped to about 62% speed in the second 16-field window. The existing game speed guard suspended extra draws. Recording then continued for another 16 fields before stopping.

The recording probe can now retire capture after half its normal guest window (133.333 ms) if the game remains below 80% speed even after discounting the largest single excess delay. It requires four or more intervals. The original draw guard, normal recording deadline and recovery requirements are unchanged.

Native replay compared the old and revised probes on historical Windows clocks. The old probe reproduced the logged decision and frame in 1,575 windows. The revision preserved all 650 decisions to continue and all 925 decisions to stop, ending 213 earlier. In the previous pursuit run eight of nine measured stops moved earlier by 157–198 ms of recorded host time. This measures the decision point, not time saved in a live game. In 310 other windows the old probe did not reproduce the recording. Both versions were still measuring at the logged endpoint in 309 and both chose to continue in one logged retirement. Those windows are excluded from the matched counts.

A new hidden Windows run with smoothing off and no injected pressure delivered 2,844 originals and 272 extras. All nine measured gameplay probes retired after eight fields. Both workers resumed after all 11 pressure stops, but speed averaged 92.923% over 43.125 seconds and failed the final speed check. The 4,314 in-game audio packets had no measured timestamp error. The full recording failed with a 6.027 ms gap 346 ms after the final original. Shutdown reported zero ordinary interpreter fallback and one code verification failure. Visible pacing was not sampled. Investigate the recurring recording cost before enabling high refresh by default.

## Avoiding longer gaps during smoothing

The 18.161 ms gap at original 2,819 in the extended audio run covered a repeated video field. The scheduler deliberately withheld both extra poses. Moving that original earlier affected only one interval in the replay set, so the repeat policy stays unchanged.

A broader replay found a different problem. When consecutive delays occurred, advancing the first image could turn four refreshes then four into three then five. Across 36 Windows recordings at 165.003 Hz, the native scheduler reproduced 109,394 original intervals with smoothing off. There were 2,125 four-refresh gaps. The previous smoothing policy yielded 2,012 but introduced two five-refresh intervals.

An intermediate revision required a more punctual preceding field. It removed both new five-refresh gaps but still extended a six-refresh gap to seven in one recording and again in a new Windows run. That live run had no forced interruptions. It delivered 2,839 originals and 316 extras with 11 pressure stops. At least one worker failed to resume before the next stop. The audio check also flagged a 13.021 ms timing error 403 ms after the last original. Shutdown reported zero ordinary interpreter fallback and one code verification failure. No visible sample was captured. The workload differed from earlier runs and does not establish the cause of the pressure.

The final rule limits smoothing to host delays within the advance allowance (one refresh at this target), keeping the previous speed check and 30 ms reserve floor. Native replay yielded 2,022 four-refresh intervals across the initial 36 recordings and 324 instead of 325 in the new recording. No interval lengthened to five or more refreshes or shrank to a single refresh in these comparisons. This measures scheduling on fixed input only. Keep smoothing disabled by default pending live validation and investigate repeated pressure.

## Recovery with Windows audio

Two private Windows pursuit runs skipped the checkpoint cutscene and then used neutral input. Vulkan supplied originals and two Direct3D 11 workers supplied additional images at a 165.003 Hz target. Both preserved every original in sequence. The desktop was in use, so neither test captured visible frames. Submission rates measure compositor input only.

| Run | Originals | Extra submissions | Pressure events | Final two seconds by original / worker 1 / worker 2 | Largest gap in that interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| First | 2,912 | 3,337 | 4 | 119 / 78 / 118 | 12.408 ms |
| Extended audio | 2,898 | 2,698 | 5 | 121 / 86 / 118 | 18.161 ms |

In the first run both workers reached the compositor within 1.771 seconds of the interruption at original 1,810. Loopback stopped early at 39.98 seconds, so the settled audio check lacked coverage. The next run had different pressure events at 1,048, 1,249, 1,640, 1,849 and 2,153. Both workers reached the compositor within 1.983 seconds of each event. These runs do not form a controlled comparison.

The extended run passed the in-game portion of `check_preview_audio.py --require-settled` with 4,317 packets over 43.164 seconds, no measured packet timing error, 99.218% game speed and 101.05% in the final two seconds. The complete recording failed with a 6.317 ms timing error 251.077 ms after the last original. Packet continuity alone cannot verify audio content or sync.

For the next visible run, `check_display_capture.py` reports each worker's observed marker count, first and last original and time to both capture edges. A missing worker has zero markers. A long trailing gap may indicate missed observations. Check both workers after recovery before drawing conclusions about pacing.

## Recovering after repeated gameplay pressure

In the selected-copy run the final gameplay retirement occurred at original 2,056. The speed guard released at 2,088. A separate 3.2-second retry delay extended past shutdown at 2,174. At one NTSC field per original the next scheduled poll would have been 2,248.

The private recorder now marks the start of each gameplay capture when the stream actually rearms. If it ran for at least one guest second before pressure returned, the [transition controller](../src/pose_capture_transition.h) can retry after 1.6 seconds of continuous, stable original timing. Both clocks must cover that interval. Drift exceeding one NTSC field restarts the measurement. Missing, stale or discontinuous samples preserve the full delay. The existing speed, room, actor, geometry and stream checks still apply. A fast repeat failure retains the full 3.2 seconds. The first recovery window remains 0.8 seconds and cutscene policy is unchanged.

Two hidden Windows runs used the same executable, continuous polling, Vulkan originals, two Direct3D 11 workers and a 165.003 Hz target. The harness forced two retirements in each 42-second pursuit sample, with neutral input after the checkpoint. The control omitted the actual restart notification and therefore retained the previous policy for repeated pressure.

| Policy | First retirement / restart | Second retirement / restart | Original / extra submissions | Speed holds / releases |
| --- | ---: | ---: | ---: | ---: |
| Measured repeat | 1,640 / 1,692 | 1,810 / 1,908 | 2,733 / 3,025 | 1 / 1 |
| Previous | 1,640 / 1,704 | 1,810 / 2,004 | 2,724 / 2,372 | 2 / 2 |

The second restart came 96 original intervals earlier, about 1.60 guest seconds at one NTSC field per original. Both workers published after that restart, including sampled sequences 2,010 and 1,920. Both runs ended with a supplemental submission at the last original. The control had additional pressure during gameplay. The whole-run submission difference cannot be attributed to the new policy alone.

A third run with measured recovery and no forced retirements had zero speed holds, 2,733 original submissions and 3,502 extras. The last supplemental sequence was 2,732. The workers and compositor exited within 511.1 ms of producer exit. All three runs reported zero ordinary interpreter fallback and one code verification failure. These are hidden submissions. Visible pacing and audio continuity were not measured in these samples.

## Restoring selected-copy delivery in the manual preview

A 165.003 Hz Windows run traced the Direct3D 11 workers through the pursuit cutscene and gameplay handoff with Vulkan originals. Of 61 rejected texture offers, 46 repeated an already accepted sequence. The remaining 15 had no free shared slot at sequences 2,260–2,269, beyond the compositor's 2,254 submitted originals. These counts describe this instrumented run. The earlier warnings did not include individual reasons.

Waiting for the last copy in both workers prevented duplicates, but 23 double-copy worker packets had different targets and used CPU fallback. A CPU image without its matching shared texture can be withheld. The earlier [presenter selection work](#using-the-presenters-selected-copy) showed why always picking the last image is unsafe.

The [target matcher](../src/pose_copy_boundary.h) records up to eight targets per packet. Selection requires the recorded count and a unique address with matching width, height and byte stride. The private adapter checks the original tick and writes a tagged history entry for every packet, including zero when no native-size selection is available. Writing only selected entries in the first trial failed because the history requires consecutive tags. Workers verify the original number, copy ordinal and target and retain the selected texture through the packet's last copy. The compact selection record currently supports 512 × 448 with 1,024-byte stride. Ambiguous copies continue through the existing deferred path.

The final hidden preview saw 34 two-copy originals. The presenter selected the first target in each. The workers shared 15 and 19 selected textures respectively, spanning 19 distinct original sequences. All 34 worker records matched their producer selection and observed both copies. No duplicate offer, invalid framebuffer or history write failure was logged. The test did not verify pixel equivalence or whether every shared image reached the monitor.

The compositor submitted 2,174 originals and 1,202 extras. All seven speed holds released, but the last extra corresponded to original 2,039. Shutdown reported zero ordinary fallback and one code verification failure. An earlier working trial shared 30 selected textures and still had seven full-slot rejections after the last submitted original. The handoff remains private pending visible validation and better sustained timing.

## Distinguishing empty packets from failed framebuffer capture

A hidden Windows audit found 25 missing-framebuffer reports. Seventeen were ordinary packets with a zero or unavailable copy count and no pixels. The other eight came from the stream bootstrap path. No packet entered replay with a leftover framebuffer in this audit.

The revised preview reads the packet's tagged copy history before either path. The [copy check](../src/pose_copy_boundary.h) accepts a zero count only if the recorded original matches and the count fits the supported range. After deferred readback the worker skips publication only for a confirmed zero with no pixels, width, height or stride. It still decodes the packet and reports an aggregate at stream close. Unknown metadata, malformed images and missing expected images retain the regular validation path. GPU offer diagnostics remain separate.

Two hidden 34-second runs used neutral input through the pursuit cutscene and gameplay handoff on Windows with Vulkan originals and two Direct3D 11 workers targeting 165.003 Hz.

| Video polling | Confirmed empty worker packets | Invalid framebuffers | GPU copies not queued | Speed holds / releases | Original / extra submissions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reduced | 39 | 0 | 22 | 7 / 6 | 2,065 / 980 |
| Continuous | 49 | 0 | 39 | 5 / 5 | 2,215 / 1,591 |

Both runs reached live input at guest tick 136464280524 and closed with zero ordinary interpreter fallback and one code verification failure. The reduced-polling run ended during a hold. The continuous run rearmed capture at original 2,216 just before shutdown, without proving renewed extra output after that restart. These runs distinguish empty work from failed publication. They do not establish the cause of each GPU rejection, stable frame pacing or a performance advantage for either polling setting.

## Sampling routine diagnostics during manual play

The private manual preview sets the quiet option after filtering profiling flags from the game environment. It suppresses the original checksum after frame publication. Each supplemental worker commits its frame before the [trace sampler](../src/preview_trace.h) decides whether to calculate the diagnostic checksum and write a success line. Each worker samples the first success and every 256th success thereafter, independently of frame numbers. Sampling by original frame number could miss a worker indefinitely when only alternating frames are eligible.

The game samples palette updates at the same interval. An explicit request to trace all palette copies overrides sampling. Warnings, worker restarts, game-speed holds, input handoff and shutdown messages bypass the sampler. Keep full successful-frame traces enabled for audio recovery checks that correlate worker timestamps with originals.

Two 34-second hidden manual runs used the same binaries, neutral input, reduced polling, Vulkan originals and two Direct3D 11 workers at a 165.003 Hz target. File sizes include startup and shutdown for the native session and both worker logs.

| Mode | Total bytes | Palette lines | Original checksum lines | Worker checksum lines | Originals submitted | Extras submitted | Speed holds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Quiet | 65,269 | 9 | 0 | 11 | 2,250 | 2,514 | 1 |
| Full | 798,533 | 2,445 | 2,248 | 2,269 | 2,231 | 2,192 | 2 |

Quiet mode reduced these logs by 91.8%. It retained 52 missing or invalid framebuffer warnings, the pressure retirement at original 1,191, capture restart at 1,230 and speed hold from 1,560 to 1,608. Both runs reported gameplay input ready at tick 136464280524, manual window closure, zero ordinary interpreter fallback and one code verification failure. The runs experienced different slowdowns. The counts establish a logging reduction only. The initial integration sampled worker output but lost the game flag during environment filtering. Its 2,455 palette lines are excluded from the comparison.

## Smoothing isolated four-refresh intervals

At 165.003 Hz a normal NTSC field spans about 2.75 refreshes. Two supplemental workers can cover the time between originals spaced three refreshes apart. A four-refresh interval leaves at least one refresh without a new image. The opt-in [scheduler](../src/pose_frame_schedule.h) can move that original one refresh earlier when at least 30 ms of the 40 ms reserve remains. It leaves the continuous guest-time projection unchanged. A single worker, multi-field intervals, clock resets, repeated frames and active pressure flags retain their existing schedule.

The first trial checked the reserve without considering the previous frame's speed. Across eight Windows pursuit recordings, four-slot intervals fell from 84 to 65, but two pairs of four-slot gaps became three then five in one recording. The revised version requires the preceding interval to meet the speed guard's 93% threshold before starting a correction. An existing correction can continue until the projection catches up.

For each recording the native replay used 1,603 intervals between guest ticks 145002109824 and 157999394124. The baseline reproduced all 12,824 recorded slot numbers. The revision reduced four-slot intervals from 84 to 77. No trace gained a longer maximum interval or additional single-slot intervals. Nine deadlines changed, leaving at least 30.066 ms for rendering. These are scheduled slots. A worker can still miss a deadline.

A separate hidden Windows run of the revision logged 2,758 originals and 3,752 supplemental submissions. The same replay reproduced all 1,603 scheduled slots in the measurement window. Two slots moved, retaining at least 30.608 ms, but both schedules had 14 four-slot intervals. The slowest 32 intervals ran at 93.24% speed with no sustained hold. The 40-second Cubeb loopback had no packet gaps. Shutdown reported zero ordinary interpreter fallback and one code verification failure. The earlier unguarded trial had three holds and a slowest window of 81.24%. The workloads varied, so the difference cannot be attributed to the guard. Keep smoothing off by default pending a repeatable display benefit.

## Direct reads from grouped vertex bounds

The private Windows recorder now passes grouped bounds to [VisitRanges](../src/vertex_index_bounds.h) when narrow reads are enabled and sparse reads are off. The recorder keeps one memory request per component in the original order. It still reads element zero for an all-skip group member. Single indices, display-list caches and profiled reads use the existing component handler.

A separate scalar audit checked starting addresses and byte counts for 57,890,672 grouped components covering 327,285,372 indices. It finished without a mismatch. The native fixture also checks repeated bases, zero stride, different component offsets, an all-skip component and the largest valid index.

The two hidden polling runs used the same 1,604 original timestamps and 32-interval window size as the polling test below. The direct path ran first. Both used paired scans from 16 vertices.

| Path | Sampled decode (s) | CPU wait (s) | Sampled video cycles (billions) | Slowest window | Whole-run extra submissions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | 12.1515 | 12.2521 | 27.3698 | 95.60% | 3,757 |
| Existing component handler | 12.3472 | 12.4617 | 27.7657 | 97.07% | 3,759 |

CPU wait overlaps decoding. The direct path used 1.43% fewer sampled video cycles. Combined CPU usage rose from 2.047 to 2.067 CPU seconds per guest second in nearby process samples. Neither run triggered a speed hold. Both finished with zero ordinary interpreter fallback, one code verification failure and no packet gaps in the 40-second loopback captures. The trial remains private. This pair shows no improvement in overall frame pacing.

## Video polling and short game-speed dips

A 55-second pursuit run produced six speed holds. Across 32-frame groups with active supplemental output, 27 near-normal groups averaged 263.5 ms of CPU wait and 262.1 ms of sampled graphics decoding. Eight groups below 93% speed averaged 315.5 ms and 315.5 ms respectively. These intervals overlap. The result identifies a wait on the video thread without establishing which graphics commands caused it.

Four unforced Windows runs compared continuous polling with allowing the video thread to sleep after 125 microseconds idle. The [FIFO benchmark](PERFORMANCE.md#measuring-cpu-waits-alongside-video-decoding) verified the same 1,604 original timestamps from tick 145002109824 through 157999394124. The slowest window uses 32 consecutive intervals in that range. CPU seconds include the game, two rendering workers and compositor per guest second over nearby one-second process samples. Extra submissions and speed holds cover the whole run.

| Order | Matched speed | Slowest window | CPU seconds | Extra submissions | Holds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Poll | 99.71% | 79.69% | 2.085 | 3,519 | 1 |
| Sleep | 100.00% | 94.43% | 2.000 | 3,767 | 0 |
| Sleep | 100.00% | 90.89% | 1.958 | 3,673 | 1 |
| Poll | 100.00% | 95.90% | 2.025 | 3,778 | 0 |

Reduced polling used 4.1% and 3.3% less CPU in the two pairs. The second pair favored polling for short-window speed and supplemental output. Reduced polling remains optional in the private preview. Each hidden run used software Start followed by neutral input, captured about 40 seconds of Cubeb loopback without packet timing errors and reported zero ordinary fallback steps and one code verification failure. This comparison does not establish visible frame pacing.

A separate silent playtest with reduced polling enabled and neutral input played the cutscene through the return at original 1,480. It submitted 2,253 originals and 2,670 extras without a speed hold. Both workers and the compositor exited within 498.4 ms of producer exit.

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

## OpenGL game renderer

The private pursuit launcher can select OpenGL for the native game renderer. This path keeps the Direct3D 11 feature-level 10.0 pose workers and compositor. The first OpenGL run at 1× internal scale targeted 165 Hz with two pose workers. It submitted 5,416 originals and 6,030 extra poses, reached the same cut, return and live-input ticks as Direct3D 11, and closed cleanly. The guest clock advanced at 90.03% of original speed over 99.66 seconds, so the run failed the original-speed check.

At a 120 Hz target with one pose worker and the same six available i5-11400 cores, the run submitted 5,415 originals and 3,470 extra poses. The title counter averaged 112.6 FPS past the old cutoff. The game clock advanced at 96.40% of original speed overall and at 94.46% from the input handoff to the old cutoff. The slowdown was concentrated in player-controlled gameplay. Both runs used a hidden window, with the original simulation rate configured and audio output disabled.

The single-worker trial with the game-speed guard changed hold state 21 times. The guest clock still advanced at 96.30% overall and 94.59% between input handoff and the old cutoff. The late title counter fell to 106.1 FPS. Skipping those optional renders gave no measurable recovery in game speed. The guard remains optional in the private preview.

A separate 1× OpenGL trial read the cached framebuffer texture through a reusable staging buffer in place of the normal game-memory framebuffer copy. The first 4,800 staged reads averaged 3.23 ms. Game speed fell to 87.54% overall and 84.71% between the input handoff and the old cutoff. The late title counter averaged 96.3 FPS. The native runner still submitted 5,412 originals, acknowledged the stop request and reported zero interpreter fallback. OpenGL uses the game-memory copy by default.

The Direct3D 11 control used the same strengthened clock check with two workers at a 165 Hz target. It submitted 5,420 originals and 5,154 extra poses and stopped cleanly. The late title counter averaged 152.1 FPS while the guest clock ran at 93.86% overall and 91.61% after the input handoff. In the earlier 164.4 FPS run, the game advanced 66.25 guest seconds between room return and shutdown over approximately 66.05 wall seconds measured from the late capture bootstrap to the stop request. The earlier result reached original pacing by that estimate. The latest control did not reproduce it. The check now requires original-speed progression both across the run and during its player-controlled interval.

## Command capture cost after input returns

Three private OpenGL runs used the same 1× pursuit checkpoint, input recording, hidden window and six available i5-11400 cores. Each passed the same cut and input-handoff ticks, submitted every original in order through the selected endpoint and shut down cleanly. The clock sample covered approximately 26 seconds of guest time after input returned.

| Capture configuration | Game speed after handoff | Frames per second in the late sample |
| --- | ---: | ---: |
| Full recording and one pose worker, targeting 120 Hz | 97.34% | 112.9 |
| Late recording stopped at packet 26 | 100.04% | 59.8 |
| Full command recording with no pose workers | 85.94% | 50.2 |

The commands-only run reproduced the slowdown without extra renders. The fault control continued presenting original images at the original pace. With one worker, snapshot resolution and publication averaged 1.32 ms per captured frame after handoff. They averaged 1.39 ms in the commands-only run. The spans cover work on multiple threads. These comparisons identify recording as a contributor and leave the variation in slowdown severity unresolved.

A follow-up commands-only pair used the same producer executable with a trial that certifies an unchanged snapshot page after repeated short reads. The recorder checked 33,993 pages and certified 7,563 of them in its first 1,200 late packets. All 181 shared early command payloads and 1,756 shared late command payloads matched by size and digest. The player-controlled interval held 98.60% of original speed in the control and 98.61% in the trial. The alternate comparison path measured no meaningful game-speed gain and remains a private experiment.

## Checking verified texture pages in batches

A private prototype checks eight page revisions per iteration with SSE2 when verifying a long texture range. It retains the same page revision updates and uses scalar comparisons for short ranges and the remainder of a long range. The checker matched scalar results on two million ordered operations, including reads straddling vector boundaries and at the end of the page table.

In three repeats of an offline synthetic texture-heavy workload, median time fell by 25–35% compared with the scalar version. The short-range, write-heavy workload ranged from 14% faster to 4% slower. An earlier approach that maintained a separate summary for each group of pages was 23% faster on the long ranges and 43% slower on the short workload.

The scalar and SSE2 native producers replayed the same pursuit inputs at below-normal priority on two i5-11400 cores with the Null renderer. Both drained all 4,800 original framebuffer records in order and matched sizes and payload digests for all 181 early packets and 3,344 late packets. The runs matched the guest capture ticks of all 3,155 originals after the cut and 4,076 originals overall. Earlier capture ticks differed by up to 10.30 ms. All 81.608 seconds of overlapping DSP audio matched after aligning the samples. Both producers completed input playback and shut down normally with zero interpreter fallback.

After the cut, the scalar and SSE2 runs advanced at 96.22% and 91.28% of original game speed, respectively. Late dependency resolution took 3.61 seconds in the scalar run and 4.05 seconds in the SSE2 run. These are wall-clock measurements under variable background load. The vector prototype stays private pending a repeatable improvement. The Null runs measured packet output and guest timing without exercising GPU rendering or monitor delivery.

## Comparing repeated texture bytes with AVX2

A separate private producer uses AVX2 to compare the actual texture bytes against the recorder's saved copy. The AVX2 routine is compiled separately and runs on ranges of at least 256 bytes only when Windows reports support. The existing comparison handles shorter ranges and processors without AVX2. The routine matched 18,431 synthetic comparisons, including single-byte changes, and passed 8,193 comparisons against ranges ending immediately before inaccessible memory.

The two-core Null pursuit replay timed both comparisons on the same bytes for every 128th eligible texture check, alternating which ran first. In 18,677 late pairs covering 787.44 MB, the existing `memcmp` took 35.51 ms and AVX2 took 19.27 ms. AVX2 also reduced the first-comparison total from 19.46 to 12.33 ms, before the second comparison could reuse data brought into cache. Every paired result agreed.

Against the prior scalar replay, all 3,525 command payload sizes and digests, all 3,155 original capture ticks after the cut, and 81.624 aligned seconds of DSP audio matched. Both drained all 4,800 originals and completed input playback. Before the cut, some original capture ticks differed by up to 6.55 ms. The run stopped cleanly with zero interpreter fallbacks. Late guest speed was 95.43% against 96.22% in the earlier control. The timed comparisons establish a saving in the texture check itself. The renderer, whole-game speed and older hardware still need validation before the candidate is enabled by default.

A follow-up measured the whole video thread on the same two-core Null replay. The recorder alternated `memcmp` and AVX2 in 16-packet blocks, with two blocks per comparator in each group of four. It reversed the order in each successive group. The comparators each processed about 49.76 GB across 1,536 packets. AVX2 reduced total video-thread cycles from 25.95 billion to 23.66 billion (8.8%). It used fewer cycles in 44 of 48 groups, with median savings of 8.5% in groups that began with `memcmp` and 11.1% in groups that began with AVX2.

The selected blocks advanced at 93.36% of original game speed with `memcmp` and 97.81% with AVX2 under background load. The replay again matched all 3,525 packet payload sizes and digests, all post-cut original capture ticks and 81.737 seconds of aligned DSP audio against the earlier scalar run. There were 726 differing capture ticks before the cut, with a maximum difference of 13.68 ms. It preserved all 4,800 originals, completed input playback and stopped normally with zero interpreter fallback. The mixed run establishes a video-thread CPU saving in the headless recorder. It leaves rendered pacing and sustained full-speed gameplay open.

## Texture comparison on CPUs without AVX2

The existing SSE2 byte comparison also reduced whole video-thread cost in the alternating-block Null replay. Its 1,536 measured packets used 23.50 billion cycles, compared with 24.40 billion for `memcmp`, a 3.7% reduction across about 49.76 GB per mode. SSE2 used fewer cycles in 44 of 48 groups. The selected blocks advanced at 99.77% of the original clock with SSE2 and 98.90% with `memcmp`. These cycle and clock measurements are from the local i5-11400.

The SSE2 replay matched all 3,525 packet sizes and payload digests, all 3,155 original capture ticks after the cut and 81.535 seconds of aligned DSP audio. Earlier capture ticks differed by up to 7.89 ms. It delivered all 4,800 originals, completed input playback and exited normally with zero interpreter fallback. SSE2 also passed 8,193 guarded memory comparisons. The SSE2 recorder object introduced no additional AVX instructions over the baseline object. Performance on physically older processors and rendered high-refresh pacing still need validation.

The combined private trial selects AVX2 when the OS reports support and SSE2 otherwise. Its verifier passed 49,155 comparisons across the standard, forced SSE2 and automatic AVX2 paths. With AVX2 explicitly disabled, the same executable selected SSE2 during the full pursuit replay, preserved all 4,800 originals and matched all 3,525 command payload digests, all post-cut capture ticks and 81.524 seconds of aligned DSP audio. The forced fallback held 99.32% of original game speed after the cut and shut down with zero interpreter fallback. The launcher can test the baseline and SIMD comparators using that same executable. These headless checks leave real renderer pacing and validation on older hardware open.

## Skipping redundant fullscreen clears

The private Direct3D 11 compositor has an option to skip its black clear when the next draw covers every pixel of the target. Draws with pillarboxing or letterboxing still clear the target before drawing. Both modes are available through the same test executable.

An offscreen Windows WARP comparison at Direct3D feature level 10.0 matched all 14 full RGBA readbacks at 2560 × 1440 and 512 × 448. The fixtures exercised packed YUY2, RGBA uploads, a pose texture, scaling and native pixel draws. Alternating full-coverage, 4:3, ultrawide and square views preserved the exact black borders and covered every pixel of each intended viewport. The candidate skipped eight full-target clears in the tested sequence. Physical GPU pacing and monitor delivery still need measurement.

A follow-up drew the picture and its black borders in the same shader pass. All 28 full output readbacks matched the existing clear-and-draw path across the RTX 3060 Ti and WARP at both target sizes. In six matched 1440p timing runs, median GPU time for the shared RGBA path was 36.86–37.68 µs with one pass and 29.70–32.77 µs with the clear. CPU-uploaded RGBA and YUY2 showed no repeatable improvement. The preview keeps the existing clear for bordered frames.

## Recovering when shared framebuffer allocation fails

The private compositor formerly exited if it could not initialize the optional shared pose textures. It now continues through its CPU upload path. The compositor publishes each shared pool only after all textures and handles are ready. If initialization fails, it releases partially allocated resources before the producers check for a pool.

An offscreen Direct3D 11 WARP fixture at feature level 10.0 rejected both the original and pose pools after each exported its first texture handle. Neither incomplete pool remained visible to the feeder. The compositor uploaded and drew all 12 originals and 22 extra frames, matching the CPU-upload control's 34 source image hashes and guest timestamps. In the healthy case, a second device imported all 18 handles and acquired and released their keyed mutexes. All three fixtures exited normally. These checks exercise startup allocation failure and the CPU upload path on Windows. Physical GPU failure recovery and high-refresh pacing still need validation.

## Recovering when a shared texture fails during playback

The private compositor now prevents new shared copies into a lane after a permanent keyed-mutex failure. The writer can finish a copy it already owns. If it returns the slot without a frame, the compositor blocks that slot too. The existing writer falls back to CPU pixels when no shared slot is free. When an original is already published as a shared texture and the texture fails, the compositor retires the unavailable frame, logs it and continues drawing later frames. The other pose lane keeps its shared slots.

A two-device offscreen WARP fixture with feature level 10.0 first drew working shared textures. It then injected an acquisition failure for one original and one extra pose at sequence 2. Both affected lanes resumed through CPU uploads, including after the writer returned slots that were in use when the fault occurred. The healthy run drew 34 frames. The fault run drew 32 and explicitly reported the lost original. All surviving source image hashes and guest timestamps matched, and both runs exited normally. Validation of physical driver failures, sustained display pacing and the full pursuit remains open.

The 165 Hz fixed-grid scheduler also keeps an earlier ready pose eligible when the later pose loses its shared texture. Four offscreen WARP runs used a fixture with one extra display slot before original frame 5. The healthy run drew the later pose. The previous scheduler dropped that slot after the injected failure, and the updated scheduler drew the distinct earlier pose between originals 4 and 5. With the earlier pose also absent, the updated scheduler left the slot empty and advanced to the next original. All four runs matched the 12 original image hashes and guest timestamps, and the recovered run retained the healthy run's original grid slots. These checks cover the scheduler on Windows software rendering. Hardware output and sustained pursuit pacing still need validation.

With continuous preview enabled, the previous compositor retired an unavailable original but still expected its sequence number. The next original then triggered an exit. The sequence check now accounts for both drawn and explicitly retired originals, and the presentation total still counts only draws. The offscreen WARP fixture reproduced the old exit after original 2 was lost. The corrected preview drew all 32 surviving frames in order and matched their source hashes and guest timestamps. The same checks passed when the feeder also stopped for 105.39 ms before submitting original 6. The missing original remained visible in the loss counter and was excluded from the draw count.

## Handling a backward guest clock

The high-refresh compositor skips the pose interval when an original's guest timestamp moves backward. It delivers the restored original in sequence and uses its guest tick as the new origin for the source-clock refresh budget. The fixed refresh grid continues to use the monotonic host clock.

Four offscreen Windows WARP fixtures at a 165 Hz target fed a backward guest timestamp on original 5. The previous source-clock and fixed-grid schedules drew two and one extra poses across the discontinuity, respectively. Both corrected schedules drew zero extra poses across it and resumed extra draws on the subsequent frames. Each comparison matched all 12 original hashes and guest timestamps in order. The fixed grid's original slots kept increasing.

A real checkpoint load in a hidden Direct3D 11 window rewound the game by about 4.2 seconds during the interactive part of the pursuit. The compositor withheld both extra poses at the restored frame and submitted 795 originals from that frame onward, with 3,185 originals in the session. The old command stream continued feeding both pose workers, which had no matching room metadata for the new packets and withheld all subsequent poses. Loading a state also changes graphics state and memory. Resuming high refresh requires a fresh graphics snapshot and a new worker stream.

The private recorder now detects the rewind, drops its in-progress command buffer and drains the packets already queued. In the Direct3D 11 repeat both pose workers completed the same 757-packet late stream and exited. The compositor submitted all 3,199 originals in sequence and withheld both poses at the restored frame. No extra pose was submitted afterward. The game applied a new stick input after the load and shut down normally with zero interpreter fallback steps. After the first 30 restored frames, the game advanced at 97.39% of original speed and the compositor submitted 58.34 originals/s over 13.16 seconds. The early capture overflowed before the cut in this run. The late capture had already resumed extra rendering before the checkpoint load.

The Vulkan game renderer repeated the rewind with Direct3D 11 pose workers. Both workers completed 744 packets and the compositor submitted all 3,192 original frames, including 805 from the restored frame onward. It submitted zero extra poses from the restored frame onward. After the first 30 restored frames, the game advanced at 96.30% of original speed and the compositor submitted 57.71 originals/s over 13.41 seconds. The early and late capture queues stayed within their limits, and the runner shut down normally with zero interpreter fallback steps.

In a second Vulkan run, the test had the input bridge to itself during the hidden replay. The game applied fresh steering after the restore. Both pose workers completed the late stream, the compositor submitted all 3,190 originals in order, and the runner shut down normally with zero interpreter fallback steps. The game clock averaged 92.96% of original speed after the load and missed the 97% timing threshold. These runs verify the original-frame fallback for a backward load during pursuit gameplay.

## Detecting a checkpoint load from graphics state

The private preview now marks a restore before the runtime reads saved graphics state and stops recording commands for the old pose stream. The first restored original carries that marker to the compositor. The scheduler holds both extra poses at the boundary and rebases its timing even when the guest clock stays put or jumps forward.

Six WARP fixtures at a 165 Hz target checked backward, equal and forward guest timestamps with source-clock and fixed-grid scheduling. Each submitted all 12 originals, held both poses across the marked frame, and submitted later poses when the fixture supplied valid new renders. Each fixed-grid run kept increasing original slots.

A real hidden Direct3D 11 pursuit replay loaded a checkpoint about 4.2 guest seconds ahead. Both workers completed the pre-load stream of 246 packets. The compositor preserved all 2,687 originals, including 797 from the restored frame onward, and the game applied fresh steering. The run shut down cleanly with zero interpreter fallback steps. With per-frame compositor diagnostics enabled, guest speed averaged 93.79% after loading and missed the 97% timing threshold. Restarting the live pose workers from a fresh graphics snapshot remains open.

The Direct3D 11 repeat disabled per-frame compositor diagnostics. Both workers drained, the game accepted new steering, and all 2,691 originals were submitted in order. The late 7.79-second sample averaged 92.26% guest speed and the title counter averaged 55.4 FPS. Removing the detailed diagnostics did not resolve the pacing shortfall in this repeat.

An OpenGL backward-load replay used two available i5-11400 cores, one Direct3D 11 pose worker, a 119.88 Hz target and the recorder's forced SSE2 texture comparison. The worker drained 749 packets. The renderer submitted all 3,192 originals, including 799 from the restored frame onward. Steering and native shutdown passed with zero interpreter fallback steps. Post-load guest speed averaged 81.29%, and the late title counter averaged 51.1 FPS. The two-core OpenGL configuration needs further pacing work.

## Resuming extra renders after a checkpoint load

The private pursuit preview can now hand a checkpoint restore to replacement pose workers. They receive a new capture of the restored graphics state and use a separate command stream. Original frames keep flowing during the handoff. The compositor keeps its original frame sequence and reuses the shared GPU textures once the previous workers release them.

In a hidden Direct3D 11 run targeting 165 Hz, the first resumed extra draw followed the restored original by 8.27 wall seconds. The compositor submitted all 3,193 originals and 505 resumed GPU draws within that sequence. After the first 30 recovered originals it averaged 164.54 submissions/s at 99.99% guest speed for 4.39 seconds. All three sampled pairs of extra poses on the rebuilt stream differed. Steering worked after loading, and the runtime shut down with zero interpreter fallback steps.

Preparing the replacement workers before the load reduced the gap from the first restored original to the first extra draw to 0.26 seconds. That Direct3D 11 run kept all 3,186 originals in order and submitted 1,341 resumed GPU draws within the same sequence. After 30 recovered originals it held 164.04 submissions/s at 100.39% of original game speed for 12.48 seconds. All seven sampled pairs of extra poses differed. The game accepted fresh steering and shut down normally with zero interpreter fallback. While both replacement workers waited for the load, their combined private memory commit was about 1.56 GiB. Prewarming is an optional test path.

The next Direct3D 11 trial reused the existing pose workers. Each worker finished its old stream, cleared its replay memory and texture state, and loaded the restored graphics snapshot in the same process. The first extra draw followed the restored original by 91 ms. The compositor preserved all 3,196 originals and drew 1,356 extra GPU poses after the load. After 30 recovered originals it averaged 164.21 submissions/s at 100.22% guest speed over 12.61 seconds. All seven sampled pose pairs differed. Both worker process IDs stayed the same. Their combined private memory commit measured 1,579.3 MiB while they waited for the post-cut capture and 1,588.9 MiB in a post-load sample. Steering and native shutdown passed with zero interpreter fallback steps.

A Vulkan game session loaded the same pursuit checkpoint twice on the same two Direct3D 11 pose workers. Extra draws resumed after 158 ms and 109 ms. After the first 30 resumed originals in each interval, the compositor submitted 164.71 and 164.38 draws/s at 100.53% and 100.41% guest speed, respectively. All 3,651 originals stayed in sequence. The 150 original image hashes at common guest ticks matched across the two loads before the steering tests. Ten sampled pairs of extra poses differed. The workers' combined private memory commit measured 1,555.0 MiB before the first load and 1,592.6 MiB after the second. Each load accepted fresh steering, and shutdown recorded zero interpreter fallback steps.

The OpenGL replay restricted the i5-11400 to two available cores, used one Direct3D 11 pose worker at a 119.88 Hz target, and forced SSE2 for texture comparison in the recorder. The same worker resumed extra draws 209 ms after the first restored original. The run preserved all 3,200 originals and submitted 643 extra GPU draws after the load. After 30 recovered originals it averaged 109.17 submissions/s at 100.19% guest speed over 12.67 seconds. Steering and native shutdown passed with zero interpreter fallback steps. These runs cover a hidden window and one pursuit route. Fullscreen delivery, other scenes and physical older hardware remain open.

## Losing pose workers after a reload

The private preview reports worker exits to the active command stream. The worker reports a normal exit, and the preview supervisor reports an abrupt process exit. When the last reader leaves, the recorder stops capturing commands for extra poses. Original frames and gameplay continue independently.

A hidden Direct3D 11 pursuit replay restored a checkpoint and resumed high refresh. It then stopped the earlier-pose worker through its shutdown command and terminated the later-pose worker 3.37 seconds after the first exit. The surviving worker submitted 196 extra draws in that interval. The compositor kept all 3,384 originals in order. After both exits it submitted 59.92 originals/s at 99.96% guest speed over 8.61 seconds. Steering worked after both exits, and the game shut down normally with zero interpreter fallback steps. The title counter's first one-second sample overlapped the transition. Each of the seven subsequent samples read 60 FPS.

A Vulkan replay reversed the exit order. The earlier-pose worker submitted 138 extra draws during the 3.35 seconds after the later-pose worker stopped. All 3,407 originals stayed in sequence. After the final exit, the compositor submitted 59.95 originals/s at 100.02% guest speed over 9.22 seconds, and eight title counter samples read 60 FPS. Steering and native shutdown passed with zero interpreter fallback steps. Both tests used the Disc 2 pursuit in a hidden window at a 165 Hz target.

## Direct3D 11 hardware pursuit at a 165 Hz target

A matched offscreen pair used the same native producer executable, six i5-11400 cores, two pose workers and Direct3D feature level 10.0 on the RTX 3060 Ti. The game rendered at 1×, and the compositor drew to a 2560 × 1440 target. Both replays used the same Disc 2 checkpoint and recorded inputs. The table covers original frames 1,645–4,799 after control returned.

| Texture comparison | Offscreen draws/s | Guest speed | Native process CPU per guest second | p95 / largest submission gap |
| --- | ---: | ---: | ---: | ---: |
| `memcmp` | 164.11 | 100.05% | 1,116.38 ms | 6.25 / 18.34 ms |
| AVX2 | 163.84 | 100.05% | 1,069.05 ms | 6.25 / 30.29 ms |

The AVX2 replay used 4.2% less native-process CPU in the matched interval and had a longer worst submission gap. Its widest late gap tracked the 30.30 ms interval between the compositor's scheduled original deadlines, with both intervening poses unavailable. Both retained all 4,800 originals and matched their image digests, all 3,155 post-handoff capture timestamps, 1,125 player-state samples and 99.182 seconds of aligned DSP audio. Earlier capture timestamps differed by at most 2.73 ms. The cut and return occurred on the same guest ticks. Both completed the input route and shut down with native dispatch and zero main dispatcher fallback steps. Both still logged about 117.4 million instruction fallback hook calls. These measurements count offscreen submissions.

The AVX2 continuous preview also crossed the cut and input handoff in a hidden Direct3D 11 window. It submitted 5,408 originals in order and 6,805 extra poses. The title counter averaged 163.7 FPS over ten late samples. The guest clock held 100.00% of original speed after input returned, and closing the hidden window stopped the runner normally. The title counter measures accepted presents. Monitor delivery and repeatability across graphics backends remain open.

## OpenGL hardware pursuit and shader-cache reuse

Two further offscreen runs used the OpenGL game renderer, the AVX2 recorder, two Direct3D pose workers and the same 165 Hz pursuit input. The second run used the private shader cache written by the first run. Both OpenGL pipeline cache files matched that seed byte for byte at the end of the repeat.

| OpenGL cache seed | Late offscreen draws/s | Late guest speed | Largest gap, whole replay | Largest gap, after handoff |
| --- | ---: | ---: | ---: | ---: |
| Previous seed | 163.37 | 100.03% | 405.83 ms | 193.93 ms |
| Updated seed from the first replay | 162.87 | 100.07% | 84.86 ms | 41.37 ms |

The source arrivals at original frames 1,642 and 1,785 were 406.61 ms and 201.55 ms apart from their preceding originals in the first run. With the updated seed, those gaps were 82.24 ms and 16.86 ms. Late p95 submission intervals were 6.28 ms and 6.27 ms. Both runs matched all 4,800 original image digests, 1,125 player samples, the cut and return ticks, and 98.708 aligned seconds of DSP audio. The first OpenGL run also matched 1,125 player samples and 98.791 aligned audio seconds against the Direct3D 11 run. Exact image digests agreed on 363 of 4,800 frames across the two APIs. All runs completed input playback and shut down normally with native dispatch and zero main dispatcher fallback steps. The updated seed is available for private repeats. The first-run hitches, monitor delivery and performance on older hardware remain open.

## Vulkan hardware pursuit at a 165 Hz target

The 1× Vulkan game renderer replayed the same Disc 2 inputs on the RTX 3060 Ti with the AVX2 producer, six i5-11400 cores and the same two Direct3D 11 pose workers. The run used a Vulkan shader cache from an earlier Dock session. It submitted all 4,800 originals in order and 5,720 extra poses to the 2560 × 1440 offscreen target. After input returned, it sustained 162.99 draws/s at 99.99% game speed. The late p95 and longest submission gaps were 6.26 ms and 30.33 ms. Native-process CPU time was 1,025.68 ms per late guest second in this run and 1,069.05 ms in the earlier Direct3D 11 AVX2 run.

The two game backends reached the cut and return on the same guest ticks and matched all 1,125 common player-state samples and 99.146 aligned seconds of DSP audio. Exact original image digests agreed on 824 of 4,800 frames across the two APIs. The Vulkan run completed input playback and shut down with native dispatch and zero main dispatcher fallback steps. Its compositor and pose workers still used Direct3D 11. Monitor delivery and physical older-device coverage remain open.

The Vulkan continuous preview also reached the live-input handoff in a hidden window. It submitted 5,418 originals in order and 6,827 extra poses. The title counter averaged 163.3 FPS across ten late samples. The guest clock advanced at 99.92% of original speed during player-controlled gameplay and 99.85% over the full 89.91-second measurement. Closing the window stopped the runner normally. The hidden-window result measures accepted presents.

## SSE2 pursuit on two available cores

The Direct3D 11 feature-level 10.0 replay used one logical processor on each of two physical i5-11400 cores for the game, pose worker and compositor. With AVX2 disabled, the recorder selected SSE2. The 120 Hz profile used one pose worker and scheduled against 119.88 Hz. At 1× internal resolution it delivered 118.55 late offscreen draws/s at 100.06% game speed. Its late p95 submission interval was 8.57 ms and its longest late gap was 28.02 ms.

The run submitted all 4,800 originals and 3,246 additional poses. Against the six-core Direct3D 11 AVX2 run it matched all original image digests, 1,125 common player samples, the cut and return ticks, and 99.182 aligned seconds of DSP audio. Both completed input playback. The reduced-affinity run shut down normally with native dispatch and zero main dispatcher fallback steps. The measurement verifies the fallback on the local processor with restricted cores. Performance on physical older CPUs remains open.

### Vulkan with one pose worker

Two 1× Vulkan replays used the same two-core limit. The first requested 120 Hz and reached 119.18 offscreen draws/s after the handoff. The second requested 165 Hz. The preview automatically chose one worker and a 119.88 Hz schedule, and the runner reported SSE2 for texture comparison. That run reached 117.69 late draws/s. Both sustained 100.06% original game speed after the handoff. The late p95 submission interval was 8.58–8.79 ms. The largest late gaps were 17.69 ms and 49.87 ms, respectively.

Both replays submitted all 4,800 originals in order. Each matched all original image digests, 1,125 common player samples, both transition ticks and at least 97.19 aligned seconds of DSP audio against the six-core Vulkan replay. Both completed input playback and recorded normal native shutdown with zero interpreter fallback. The 165 Hz request measured 97.53% game speed over the full route, including the cutscene and handoff, and had a 151.03 ms early submission gap. The restricted-core tests use the local RTX 3060 Ti and i5-11400.

The slowest early submission spent 146.67 ms inside the offscreen compositor's Direct3D flush. The private trial removes the per-frame flush for CPU-uploaded images and retains it for shared textures. Pixel fixtures on hardware and WARP matched all 14 individual 1440p readbacks and both final images from seven-draw batches with no intermediate readbacks.

With the same two-core Vulkan and SSE2 profile, the trial measured 99.99% guest speed over the full route and 119.42 draws/s at 100.07% game speed after the handoff. The largest full-route and late submission gaps dropped to 83.38 ms and 24.85 ms in the paired run. The compositor's completed pipeline query counted all 8,093 draws. The original images, 38 common sampled pose digests, player samples, transition ticks and 97.19 aligned audio seconds matched the control. These results cover the offscreen benchmark path. Physical display pacing and older hardware remain open.

## Visible pursuit delivery on the primary 165 Hz display

The Direct3D 11 AVX2 preview replayed the same pursuit tape in a 240 × 185 client window on the primary 2560 × 1440, 165 Hz display. The window stayed clear of the foreground application and opened without taking focus. Windows Graphics Capture checked the game region on that display for 44.285 seconds spanning originals 2,145–4,799. It identified 7,253 of the 7,259 submitted frames in that window, averaging 163.76 distinct frame markers and 163.76 sampled picture changes per second. The p95 capture interval was 6.06 ms and the largest gap was 36.36 ms. All 4,598 sampled extra images with both adjacent originals available differed from both originals in the sampled region outside the marker. DXGI also reported 7,098 display timing events for the window.

After the handoff the game ran at 100.06% of original speed and the compositor submitted 163.94 draws/s. The full run delivered all 4,800 original frames in order. The original image digests, 1,125 player samples, cut and return ticks and 99.182 seconds of aligned DSP audio matched the earlier offscreen Direct3D 11 AVX2 run. The visible run completed input playback and shut down normally with native dispatch. This validates windowed pursuit delivery on the local display. Fullscreen, variable refresh, other scenes and older hardware still need validation.

## Visible delivery across the three game renderers

Vulkan and OpenGL repeated the same tape in the same primary-display corner window, using the AVX2 recorder, two Direct3D 11 pose workers and the same compositor. The table uses the common capture interval from original 2,200 through 4,300. The OpenGL run used the updated private shader cache.

| Game renderer | Visible picture changes/s | Guest speed | Largest capture interval | Sampled extra pictures distinct from both neighboring originals |
| --- | ---: | ---: | ---: | ---: |
| Direct3D 11 | 164.26 | 100.00% | 18.18 ms | 3,655 of 3,655 |
| Vulkan | 162.93 | 99.27% | 24.24 ms | 3,649 of 3,649 |
| OpenGL | 164.09 | 100.00% | 18.18 ms | 3,649 of 3,649 |

The p95 capture interval was 6.06 ms for all three renderers. Vulkan completed the visible test normally. The corner became occupied during OpenGL playback, so the guard ended that capture after 36.15 seconds of verified pictures at 164.12 changes/s. OpenGL submitted all 4,800 originals and the native runner logged a normal shutdown. All three preserved the cut and return ticks and matched 1,125 common player samples. Against Direct3D 11, Vulkan matched 98.858 aligned seconds of DSP audio, and OpenGL matched 82.092 seconds up to the end of its recording. OpenGL also matched all 4,800 original image digests from its warm offscreen run. The measurements cover one windowed pursuit route on the RTX 3060 Ti. Fullscreen, variable refresh, a clean full-length OpenGL capture, and physical older hardware still need validation.

## Fullscreen-size pursuit swap chain

The private preview paired the Vulkan game producer with the Direct3D 11 compositor on the primary 2560 × 1440, 165 Hz display. A visible check verified a monitor-sized borderless client and correctly centered pillarboxing. The desktop-input guard stopped the test when input resumed, before the gameplay capture interval.

The follow-up kept the fullscreen-size swap chain hidden while the desktop was active. It completed all 4,800 original submissions in order and added 5,742 extra renders. After the handoff it submitted 163.55 draws/s at 100.05% of original game speed, with a 6.26 ms p95 submission interval and an 18.40 ms maximum interval. It matched all original image digests, 1,125 common player samples, both transition ticks and 98.462 aligned seconds of DSP audio against the prior Vulkan offscreen run. Input playback and native shutdown completed with zero interpreter fallback. The test measured submissions to the hidden swap chain.

### Capturing the primary display at 165 Hz

The guarded Vulkan replay opened a 2560 × 1440 borderless client on the primary 165 Hz display and centered the 1875 × 1440 image. Windows Graphics Capture verified 1,239 of 1,242 submitted draws over 7.515 seconds of gameplay. The sampled crop changed 164.74 times per second. The p95 and longest capture intervals were 6.06 and 18.18 ms. Each of the 787 sampled extra images with both neighboring originals available differed from both in the crop. The game ran at 99.94% of original speed over the sampled sequence range.

The preview kept the foreground application focused and hid itself after eight seconds. All 4,800 original image digests, 1,125 player samples, both transition ticks and 99.048 aligned seconds of DSP audio matched the offscreen 144 Hz control. The native runner completed playback and shut down normally with zero main dispatcher fallback steps. The visible sample covers gameplay with the Vulkan producer and Direct3D 11 compositor.

The same display captured 7.667 seconds of the cutscene after the fade. Windows Graphics Capture identified 1,255 of 1,258 submitted draws and measured 147.00 picture changes/s at 100.04% game speed. The p95 and longest capture intervals were 6.06 and 18.18 ms. The compositor inserted zero extra renders across the three detected camera cuts, and the capture verified both original images at each cut. All 793 sampled extra images with both neighboring originals available differed from both in the capture crop. This sample covers one portion of the pursuit cutscene at 165 Hz. Additional scenes, other fullscreen refresh rates and variable refresh remain open.

### Running the pursuit at 2× internal resolution

The 165 Hz offscreen Vulkan replay used 2× internal resolution for the game and both Direct3D 11 workers. Original and pose images measured 1024 × 896 before the compositor scaled them to the 2560 × 1440 target. All 52 sampled GPU poses matched the compositor's pixel reference, including the borders. The replay submitted all 4,800 originals and 7,413 extra renders. It reached 154.41 draws/s at 99.08% game speed over the 17.3-second cutscene interval after the fade, and 163.82 draws/s at 100.04% game speed after the handoff. The longest late submission interval was 24.29 ms. Player samples, transition ticks and 99.025 aligned audio seconds matched the 1× replay. The native runner completed playback and shut down normally with zero main dispatcher fallback steps.

The first 2× fullscreen repeat transferred every original through CPU readback. It matched all 4,800 original image digests from the 2× offscreen run, but game speed fell to 93.85% during the visible sample. A second fullscreen run enabled Vulkan-to-Direct3D 11 texture sharing and transferred all 4,800 originals on the GPU. Measured transfer call time fell from 4.751 seconds to 0.173 seconds across the route, and shared framebuffer commitment fell from 84.29 MiB to 0.29 MiB. The transfer timing measures time spent in the calls on the host.

Over the matched visible gameplay interval, Windows Graphics Capture measured 157.12 picture changes/s at 93.89% game speed with CPU transfer and 160.57 changes/s at 100.60% with GPU sharing. The maximum capture interval fell from 36.36 to 18.18 ms, and p95 remained 6.06 ms. All 414 common original crops and 648 common pose crops matched by hash. Both replays matched 1,125 player samples, both transition ticks and 98.124 aligned seconds of DSP audio. Both completed native shutdown with zero interpreter fallback. The comparison covers one route on the local RTX 3060 Ti and the 165 Hz primary display.

A third run forced one original through CPU readback during fullscreen gameplay. Its visible crop matched the same frame in the CPU transfer run. All other originals used GPU sharing, and all 4,800 arrived in order. The visible sample averaged 160.23 picture changes/s with a maximum capture interval of 18.18 ms. Game speed over the frame range shared with the CPU capture was 100.11%. Player samples, both transition ticks and 98.808 aligned audio seconds matched the all-GPU run. The native runner exited normally with zero interpreter fallback.

## Fixed 144 Hz pursuit schedule

With six available i5-11400 cores, the Vulkan producer and two Direct3D 11 pose workers replayed the pursuit at a 144 Hz target. The offscreen audit used a 512 × 448 target and the AVX2 recorder. It submitted all 4,800 originals and 4,634 additional renders. After the handoff the preview reached 143.56 draws/s at 100.04% original game speed. The p95 and maximum late submission intervals were 7.19 ms and 28.00 ms.

All 26 sampled late pose images with both neighboring originals available differed from both originals. In eight sampled intervals with both extra poses available, the two poses also differed from each other. The replay matched all original image digests, 1,125 common player samples, both transition ticks and 98.462 aligned audio seconds against the 165 Hz Vulkan replay. Native shutdown completed with zero interpreter fallback. The 144 Hz result covers offscreen draws. Monitor-native delivery at 144 Hz remains open.

## Rendering extra poses during the pursuit cutscene

A private trial kept command capture active for the first four guest seconds of the Disc 2 pursuit cutscene. The room boundary and all five detected camera cuts held the original picture until the next original. The 144 Hz Vulkan replay submitted 314 extra draws during the trial window at 100.17% original game speed. The full run submitted all 4,800 originals, matched the original image digests, 1,125 common player samples, both transition ticks and 98.197 aligned seconds of DSP audio against the earlier 144 Hz replay, and shut down with zero interpreter fallback.

Ten of 27 audited extras differed from both adjacent originals in the center of the picture after allowing for small differences between the YUY2 and RGBA color paths. All ten sampled pairs of extra poses were identical within their respective intervals. The draw count includes repeated and black pictures. The first window covers the fade and opening shots, with little eligible geometry motion in the sampled frames. Late gameplay in this run averaged 141.91 offscreen draws/s at 98.34% original game speed.

The follow-up withheld output from a pose with zero shifted geometry. Workers still decoded those commands and completed the game's framebuffer copies. The repeat submitted 123 extra draws during the opening at 100.07% original game speed. All nine audited extras differed from both adjacent originals in the center crop. The three sampled pairs still matched within each interval. All five detected camera cuts held both lanes. The two runs matched all original image digests, 1,125 player samples, transition ticks and 98.181 aligned audio seconds. The guarded run reached 143.62 offscreen draws/s at 100.05% after the gameplay handoff. The geometry check removes repeated black output during the fade. The opening still needs distinct motion between both subframes.

Moving extra rendering to the next four seconds left the fade at original cadence. The later shots submitted 330 extra draws and averaged 142.51 offscreen draws/s at 99.94% game speed. The submission intervals were 7.28 ms at p95 and 20.78 ms at maximum. The camera guard held both lanes through the detected internal cut. All 38 audited extras differed from both neighboring originals in the center crop, and all 14 sampled pairs differed from each other.

The later trial matched all 4,800 original image digests, 1,125 common player samples, both transition ticks and 98.874 aligned seconds of DSP audio against the prior 144 Hz gameplay replay. Late gameplay averaged 143.58 offscreen draws/s at 100.03% game speed. Some late pose digests differed from earlier runs. In 25 same-sequence gameplay readbacks, at most 47 of 229,376 pixels per image changed by more than four levels in any RGB channel. Native shutdown recorded zero interpreter fallback. This check covers four seconds of a single real-time cutscene. The rest of the scene and monitor delivery still need validation.

### Continuing through the room return

The longer 144 Hz Vulkan trial kept the opening fade at original cadence and captured poses through the remaining 17.3 guest seconds. It submitted 1,354 extra draws and averaged 137.50 offscreen draws/s at 99.45% game speed through that interval. The p95 submission interval was 7.39 ms and the maximum was 23.19 ms. Camera discontinuities near the return held extra poses and reduced the draw rate in the final 1.26 seconds. All 71 sampled extras differed from both neighboring originals, and both poses differed in all 23 sampled pairs.

After the room returned, the producer waited for the player and the new graphics contexts to be ready. Extra rendering resumed after 9.02 seconds. The run matched all 4,800 original images, 1,125 common player samples, both transition ticks and 99.075 aligned DSP audio seconds against the earlier 144 Hz replay. All native processes shut down normally with zero main dispatcher fallback steps from the producer.

The next trial reused both worker processes and loaded a fresh graphics snapshot once the player and workers were ready. It resumed extra rendering 3.24 seconds after the room returned. The workers loaded the new command stream at original 1,645 and presented the first extra at original 1,647. After the gameplay handoff it averaged 143.54 offscreen draws/s at 100.04% game speed. By comparison, starting new workers averaged 134.31 draws/s over that same interval. All 4,800 original images, 53 sampled pose digests common to the two runs, 1,125 player samples, both transitions and 99.048 aligned seconds of audio matched. The same two worker process IDs handled both streams and all processes exited normally. Physical display pacing remains unverified for the cutscene.

A two-core repeat with Vulkan and SSE2 used one midpoint worker on a 119.88 Hz schedule. It averaged 111.19 draws/s through the 17.3-second cutscene interval at 99.56% game speed. All 48 sampled extras differed from both adjacent originals in the center crop. The same worker carried the handoff, resumed on original 1,647 and sustained 118.53 late offscreen draws/s at 100.04% game speed. All 4,800 original images, 1,125 common player samples, both transition ticks and 99.048 aligned seconds of DSP audio matched the six-core reuse trial. The producer and worker shut down normally. This test restricted a modern CPU to two cores on the local PC. Physical older hardware remains unverified.

### Losing a worker during the cutscene

The private preview now carries a confirmed worker exit across the cutscene-to-gameplay command-stream change. It retires that worker's shared textures and releases its place in the command ring. The surviving worker can reuse its graphics context when gameplay resumes.

The Vulkan replay terminated the earlier-pose worker while it held a shared texture mutex at original 536. Its lane submitted no more poses. The surviving worker delivered 3,956 further extra draws and resumed gameplay rendering at original 1,647 in the same process. Late gameplay held 119.57 offscreen draws/s at 100.03% original game speed. Against the two-worker control, all 4,800 original frames, the 52 commonly audited poses from the surviving lane, 1,125 player samples, both transition ticks and 99.048 aligned audio seconds matched. The producer and surviving worker shut down normally with zero main dispatcher fallback steps from the producer.

The two-loss repeat also terminated the later-pose worker while it held a shared texture mutex, at original 780. The game stopped command capture, kept the original cadence through the rest of the scene, and continued into gameplay. From the final exit onward it submitted 59.93 originals/s at 99.99% game speed. It completed all 4,800 originals in order and matched the original image digests, 1,125 player samples, both transition ticks and 99.048 aligned audio seconds against the healthy run. The native game shut down normally with zero main dispatcher fallback steps. The isolated harness now checks the expected early end of command capture in this case. These checks cover failures before the first room return.

### Keeping camera-cut history through long sessions

The preview now retains the most recent 256 camera-cut timestamps in a circular buffer and records the matching cut decision with each original frame. The workers and compositor use that same decision. A query older than the retained history or spanning a reset holds extra renders. The standalone C++ fixture exercised 100,000 events, repeated timestamps, expired intervals, backward, equal and forward resets, and concurrent publication and lookup.

The private 144 Hz Vulkan replay matched the previous cut list throughout the pursuit cutscene and preserved all 4,800 original image digests. The two runs matched 60 common sampled poses, 1,125 player samples, both transition ticks and 98.911 aligned audio seconds. With the new history the cutscene averaged 136.59 offscreen draws/s at 98.62% game speed, and gameplay after the handoff reached 143.35 draws/s at 100.05% game speed. The previous run held 99.61% and 100.04%, respectively. The new run used more producer CPU time in the matched gameplay interval. Repeated timing measurements are still needed. The game and workers exited normally.

A 165 Hz hidden Vulkan run loaded the same checkpoint twice. It reset the camera history on each load, held extra renders at both restored originals and resumed extra rendering 157 and 188 ms later. The two settled intervals reached 164.43 and 164.13 submissions/s at 100.49% and 100.45% game speed, respectively. The run kept all 3,645 originals in order, accepted fresh steering after both loads and completed native shutdown with zero interpreter fallback. The history and its regression test are in the source tree. The full render pipeline remains a private preview.

The matched 144 Hz repeat measured 951 ms of producer CPU time per guest second with per-frame history and 958 ms with the previous camera guard. Both reached about 143.5 late draws/s at original game speed. The cutscene averaged 137.19 and 137.21 draws/s. Both held the same camera-cut guest ticks. Two cuts fell in adjacent frame intervals because the original sample timestamps shifted across those ticks. All 4,800 original images, 59 common sampled poses, player samples, both transition ticks and 98.982 aligned audio seconds matched. The earlier CPU increase did not recur in this pair.

The preview verifier now reports continuous intervals independently when a test loads a checkpoint. Reanalyzing the recorded 165 Hz run across its two backward loads measured 100.03%, 100.08% and 100.05% game speed in the three intervals.

The next private variant stores the camera decision in the same shared entry as the original's guest timestamp. That removes a separate mapping and gives the pose worker both values in one read. With Vulkan, two available i5-11400 cores, and forced SSE2 texture comparison, it held the same 53 cutscene camera ticks as the earlier one-worker run. All 4,800 original images, 49 common sampled poses, 1,125 player samples, transition ticks and 99.013 aligned audio seconds matched. It reached 109.03 offscreen draws/s at 98.81% game speed during the cutscene and 119.37 draws/s at 100.04% after the handoff. The previous run reached 111.19 and 118.53 draws/s over the same intervals. The new run had a 58.11 ms cutscene submission gap at a detected cut, where source publication took 65.33 ms between originals. Native shutdown passed. These measurements establish the two-core path on the local system. They leave the intermittent source gap and physical older hardware unverified.

### Detecting the Dock elevator transition

The shared room observer recognizes gameplay and real-time cutscene stage names from the USA build. The preview uses those events to detect the first room transition and waits for the next playable actor and graphics snapshot before resuming gameplay poses. The standalone fixture covers repeated observations, incomplete stage names, direct room changes, adjacent cutscenes and observer resets. The preview still selects cutscenes for extra rendering individually.

The first complete offscreen Vulkan replay kept all 4,800 originals in order, submitted 753 extra poses before the room return, and reused its one pose worker for the fresh Heliport capture. During the first eight seconds after rearming, the game advanced at 100.01% of its original speed and the compositor submitted 59.94 draws/s. The worker found no changed geometry during the sampled introduction and held every optional draw after the return. The producer completed the recorded inputs and shut down with zero interpreter fallback. This run ended before the post-introduction steering interval.

The longer Direct3D 11 replay used feature level 10.0, two physical i5-11400 cores and forced SSE2 texture comparison. Waiting for consecutive originals with indexed geometry skipped 588 command packets at the first Heliport return. The first extra draw moved by one original frame, from 2,378 to 2,379. The two captures matched all 4,384 common original image hashes, 4,530 player samples and 152.836 aligned seconds of DSP audio. Both producers shut down with zero interpreter fallback. Both variants filled the eight-entry capture queue during the later Heliport cutscene. The native game reached the next room return, and the compositor timed out before finishing its capture.

The next private build retired command capture when that later cutscene began and took a fresh graphics snapshot when indexed geometry returned. The same pose worker handled all three streams. The replay submitted all 6,400 original images in order, added 1,749 independently rendered poses, and completed native shutdown with zero interpreter fallback. Extra draws resumed at original 5,439, 201 originals after the second room return. Once they resumed, the steering interval averaged 118.28 offscreen draws/s at 100.18% of original game speed. Submission intervals reached 8.57 ms at p95 and 16.74 ms at maximum.

Against the earlier arming run on the same two-core, SSE2 and Direct3D 11 profile, the new build matched all 4,479 common original image hashes, 4,539 sampled player states, all four transition ticks and 152.861 aligned seconds of DSP audio. Producer CPU time during the later cutscene fell from 1,090 to 840 ms per guest second in this pair. The longest submission gap was 1.28 seconds during the earlier elevator cutscene. These runs measured offscreen submissions.

The 1.28-second elevator interval spans originals 906 and 907, which have identical image hashes. They were 1,285.67 ms apart in guest time and 1,285.16–1,285.28 ms apart when the Vulkan and Direct3D 11 producers published them. All five game-speed samples inside the interval read 100%. Both compositors held the earlier original until the next arrived. The original-cadence replay also recorded this picture hold. [Original-cadence measurements](PERFORMANCE.md#holding-original-frames-in-the-timed-cutscene-compositor)

### Measuring the second Heliport handoff on a 165 Hz display

The Windows replay ran Direct3D 11 with two pose workers on six available i5-11400 cores and a 240×185 window on the 2560×1440, 165 Hz monitor. Windows Graphics Capture observed 164.36 distinct image changes/s during 9.37 seconds of steering after the second handoff, at 100.07% original game speed. It captured all 1,544 submitted frame IDs in the interval. All 979 sampled extra crops with both adjacent originals differed from both originals. Capture intervals reached 6.06 ms at p95 and 12.12 ms at maximum. Across the longer 16.01-second interval through the final original, capture saw 2,638 of 2,639 submissions and 164.50 distinct image changes/s.

The two workers reused their original processes through both handoffs. The run kept all 6,400 originals and submitted 3,288 extra renders in total. All 6,400 original image hashes, 4,540 common player samples, all four transition ticks and 152.836 aligned seconds of DSP audio matched the two-core offscreen run. All 17,840 controller polls replayed at their recorded guest ticks, and the game shut down with zero interpreter fallback.

### Repeating the handoffs with OpenGL

The private OpenGL producer and one Direct3D 11 pose worker replayed both handoffs on two available i5-11400 cores with forced SSE2. The worker stayed in the same process for all three streams. The replay submitted all 6,400 originals and 1,803 extra renders without filling the capture queue. Settled steering reached 119.88 offscreen draws/s at 100.09% game speed, with submission intervals of 8.57 ms at p95 and 12.97 ms at maximum. Across the steering window that includes the handoff, producer CPU usage measured 830 ms per guest second, compared with 885 ms in the earlier Direct3D 11 run. This was one comparison on the local PC.

All 4,544 shared player samples, all four transition ticks and 152.951 aligned seconds of DSP audio matched Direct3D 11. The full-frame hashes matched on 1,586 of 6,400 originals. In 118 original images sampled through the first Heliport interval, each image had at most 78 of 229,376 pixels differ by more than four levels in any RGB channel. These pixel samples covered originals 115 through 2,146. The OpenGL replay completed all recorded inputs and shut down with zero interpreter fallback.

### Sharing the transition and readiness checks

The Windows preview now uses the source tree's transition and readiness checks. A stage boundary or checkpoint restore clears previous actor and geometry observations. When a new graphics stream needs indexed geometry, the checks require consecutive valid originals. The C++ fixture covers two cutscenes with the same stage name, a direct room change, a skipped original, and a checkpoint restore into a different room.

The two-core Direct3D 11 and SSE2 replay with the shared checks matched all 6,400 original image hashes, the four transition ticks, 4,544 common player samples and 152.950 aligned seconds of DSP audio against the earlier build. It resumed extra renders at original 5,439 and measured 119.78 offscreen draws/s at 100.18% game speed in the settled steering interval. The same worker handled all three streams, all 17,840 controller polls matched their recorded guest ticks, and the producer shut down with zero interpreter fallback.

A separate hidden-window Vulkan run with two available cores and forced SSE2 loaded the same pursuit checkpoint twice. It held extra draws across restored originals 2,393 and 2,850, then resumed them at originals 2,399 and 2,855. Both loads reused the same worker and accepted fresh stick input. All 3,645 originals stayed in order, and the three uninterrupted clock intervals ran at 100.06%, 100.43% and 100.06% game speed. Closing the window stopped the native game normally.

### Crossing directly between Heliport and Tank Hangar

A new private checkpoint starts at the Heliport upper duct. A recorded controller sequence crawls into the Tank Hangar and back out into Heliport. Both room changes occurred during gameplay. The renderer stopped the old command stream at each boundary, loaded a fresh graphics snapshot, and reused its one pose worker.

Two 119.88 Hz offscreen runs on two available i5-11400 cores with forced SSE2 and Direct3D 11 feature level 10.0 each submitted all 2,100 original frames in order. They reached 80.09–81.54 submissions/s at 100.33–100.43% game speed inside the Tank Hangar duct and 111.18–119.88 submissions/s at 100.13% after returning to Heliport. All 11 sampled extra images with both adjacent originals differed from both images in each run. The matched 60 Hz run measured 60.00 submissions/s in both intervals. It matched every original image hash, both room transition ticks, at least 1,976 sampled player states and at least 48.465 aligned seconds of DSP audio against each high-refresh run. All three games shut down with zero interpreter fallback.

The longest interval fell between originals 717 and 718 in all three Direct3D 11 runs. The guest waited 1.557 seconds between newly drawn originals, and the producer published them 1.622–1.632 seconds apart. The compositor gap ranged from 1.517 to 1.627 seconds. The extra host time during the room startup still needs attribution.

OpenGL completed the same round trip on two cores with the same SSE2 recorder and Direct3D 11 pose worker. It kept all 2,100 originals and submitted 1,476 extra poses. The settled return to Heliport reached 119.64 submissions/s at 100.13% game speed. In the duct, OpenGL reached 79.39 submissions/s at 98.68% game speed. Between originals 889 and 890, the game advanced 17.35 ms while the producer took 262.08 ms. The compositor submitted those originals 258.79 ms apart. The Direct3D 11 run completed the same interval without a comparable gap.

With the first OpenGL run's cache copied into the new profile, a repeat reached 81.71 submissions/s at 100.64% game speed in the duct and 119.88 submissions/s at 100.13% on return to Heliport. The longest submission interval in the duct fell to 25.27 ms. Both OpenGL runs matched all 2,100 original image hashes, both room transition ticks, 1,974 player samples and 48.392 aligned seconds of DSP audio. One cache comparison leaves the specific source of the earlier delay open.

### Measuring the Hangar round trip on a 165 Hz display

The Direct3D 11 preview reached both rooms in a 240×185 window on the 165 Hz primary monitor with two pose workers and SSE2 texture comparison. The producer kept all 2,100 originals and reused both workers across the room changes. Against the two-core offscreen replay it matched all original hashes, both room transition ticks, 1,970 player samples and 48.348 aligned seconds of DSP audio. It shut down with zero interpreter fallback.

Windows Graphics Capture observed the first extra render 3.81 seconds after the Hangar room change and 3.35 seconds after the Heliport return. In the duct it measured 99.66 marker arrivals/s and 82.62 sampled image changes/s at 99.82% original game speed. During the settled return interval it observed all 2,088 submissions and measured 164.76 marker arrivals/s and 120.08 sampled image changes/s at 100.10% original game speed. The two extra poses matched each other in all 566 intervals in that return where both lanes arrived. This interval had no sustained horizontal player movement. During a separate original-frame hold in the duct, the guest clock advanced by 1.557 seconds and the display capture waited 1.618 seconds between new images. The preview submitted no optional pose across that hold.

A second display replay added steering after returning to Heliport. Across the 12.67-second return interval, Windows Graphics Capture measured 164.05 marker arrivals/s and 152.45 sampled image changes/s at 100.08% original game speed. Two uninterrupted steering intervals of 1.70 and 2.24 seconds each reached 165.00 distinct image changes/s. Game speed measured 99.29% and 99.68%, respectively. All 178 complete intermediate pairs in those intervals differed from each other, and all 412 intermediate images differed from both adjacent originals. The replay held the original picture across the same duct load.

The matching 60 Hz offscreen run used the same steering inputs and submitted 60.00 frames/s in the duct and Heliport return measurement windows. There were 22 optional submissions earlier in the replay. The 60 Hz and display runs matched all 2,100 original image hashes, both transition ticks, 1,976 common player samples and 48.455 aligned seconds of DSP audio. Both shut down with zero interpreter fallback.

A separate offscreen trial required both a ready actor and consecutive frames with indexed geometry in both rooms. This postponed each stream capture by four originals. All 2,100 original hashes, both room transitions, 1,976 player samples and 48.465 aligned seconds of DSP audio matched the earlier two-core replay. The generalized check sustained 81.18 submissions/s in the duct at 100.23% game speed and 109.92 after the return at 100.13%. The earlier run reached 119.88 after returning. The broader readiness rule remains under evaluation.

### Rounding to the nearest refresh slot

The earlier 119.88 Hz readiness replay lost an optional slot 123 times over 720 originals in the settled Heliport interval. The previous scheduler rounded the latest permitted slot down. When the original arrived just before its expected slot, this could schedule it a refresh early and displace a midpoint pose. The preview now shares one nearest-slot calculation between the producer and compositor. The calculation still gives every original its own slot in order. It can place a projected deadline up to half a refresh later through rounding.

A fresh two-core Direct3D 11 pair used the same wider readiness checks and forced SSE2. Over 721 originals in the settled return, the scheduler skipped 14 poses in the control and one with nearest-slot rounding. The return measured 116.92 and 119.88 offscreen submissions/s at 98.80% and 100.20% game speed, respectively. Median time from source publication to submission rose from 36.86 to 38.77 ms in that interval. Both runs matched all 2,100 original hashes, both transitions, 1,973 player samples and 48.459 aligned seconds of DSP audio. Native shutdown passed.

In a 165 Hz Windows display replay, the producer and compositor selected identical slots for all 2,100 originals. Windows Graphics Capture measured 165 distinct changes/s through both short steering intervals, with all 178 complete intermediate pairs differing from each other. Across the full Heliport return, the game ran at 98.52% of original speed with 148.99 sampled image changes/s. The run matched the earlier 60 Hz replay's original hashes, transitions, 1,907 player samples and 47.305 aligned seconds of DSP audio. The longest captured return interval was 42.42 ms. Sustained pacing still needs validation.

The two-core OpenGL run used the broader readiness checks, forced SSE2 texture comparison, both OpenGL stability patches and a warm shader cache. It reached 81.39 offscreen submissions/s at 100.33% game speed in the duct and 119.80 at 100.20% in Heliport. All 2,100 original hashes, both transitions, 1,977 player samples and 48.492 aligned seconds of DSP audio matched the earlier warm OpenGL replay. Both runners shut down normally with zero interpreter fallback. Earlier runs already reached 119.88 offscreen submissions/s after returning on this warm OpenGL route.

### Resetting refresh timing after a save-state load

A hidden-window pursuit replay paused before loading a nearby forward checkpoint. The guest jumped 383.65 ms. The producer carried its earlier clock projection across the load and assigned different slots from the compositor for the first two original frames. Both now use the current original's publication time to start a fresh projection on an explicit restore. The producer also declines both optional poses on the restored original.

With the change, the 450.16 ms forward-load replay agreed on all 2,914 original slots. Extra draws resumed seven original frames and 115.23 ms after the load. After a 30-frame settling period the Vulkan producer and Direct3D 11 compositor delivered 164.45 submissions/s at 100.31% original game speed.

The patched backward-load trial jumped 4.25 and 7.64 guest seconds backward and agreed on all 3,655 original slots. The same two workers resumed rendering after eight and five originals, with submission delays of 127.24 and 90.66 ms. The settled intervals reached 164.71 and 164.69 submissions/s at 100.51% and 100.31% game speed, respectively. Each load accepted new steering. Both Windows trials completed native shutdown with zero interpreter fallback. The hidden swap chain measured submissions.

A separate forward-load pair enabled silent DSP capture. Both runs submitted 2,912 originals and applied the same fresh stick input after the load. The control disagreed on one refresh slot and the patched run agreed on all slots. All 800 common post-load originals matched by guest tick. Audio from 37.00 through 49.75 seconds of the control capture matched the patched capture sample for sample after alignment. The patched run resumed extra draws 133.30 ms after loading and sustained 163.50 submissions/s at 100.25% game speed in the settled interval.

### Pausing optional capture during CPU pressure

These 119.88 Hz Windows replays used one logical processor on each of two i5-11400 cores, forced SSE2 texture comparison and the same Heliport steering inputs. After the Hangar round trip, a bounded workload competed on one of the two processors for about six seconds. All measurements are offscreen submissions.

The output-only guard withheld intermediate pictures once the guest clock slowed. The pose worker still replayed their graphics commands. In the first Direct3D 11 pair the game ran at 97.51% speed without protection and 97.08% with the guard. The slowest 30-original intervals were 77.11% and 75.91%, respectively. A separate trial skipped the unused matrix calculations while retaining geometry history. It reduced measured pose-worker CPU time from 1.156 to 1.016 seconds in the loaded interval, and the slowest game-speed interval remained about 76%. All 14 shared sampled pose images matched.

The capture-pause trial retired the optional command stream at original 1,488 and continued publishing every original. It reused the same worker after a fresh graphics snapshot at original 1,537, with the first extra at 1,539. The loaded interval reached 98.49% game speed and 89.74 submissions/s. The output-only guard reached 97.08% and 83.69 in its comparison run. The longest submission gap fell from 58.57 to 40.70 ms. The two runs matched all 2,100 original hashes, both room changes, 1,970 player samples and 48.332 aligned seconds of DSP audio.

The reverse-order pair used the game-speed guard from the source tree. During the workload, pausing capture raised game speed from 96.30% to 97.77% and the slowest 30-original interval from 71.72% to 79.12%. The longest submission gap fell from 66.90 to 50.05 ms. The same worker handled both pauses, which lasted 0.76 and 0.74 seconds before recording resumed. All 2,100 original hashes, both room changes, 14 sampled extra hashes, 1,969 player samples and 48.365 aligned seconds of DSP audio matched. After the workload, the game returned to original speed. The fixed grid still omitted 37 midpoint slots over a 246-original settled window and delivered 110.83 submissions/s in that run.

With OpenGL and a warm shader cache, pausing capture raised loaded game speed from 94.30% to 95.43% and shortened the longest submission gap from 82.23 to 58.50 ms. The pose worker used 0.50 CPU seconds during the workload compared with 1.16 in the output-only comparison, and extra submissions during the load fell from 67 to 36. The same worker resumed after all four pauses. All 2,100 original hashes, both room changes, 13 sampled extra hashes, 1,965 player samples and 48.298 aligned seconds of DSP audio matched. Both runs returned to original game speed. The pause trial reached 112.55 submissions/s in the settled window. Rapid recovery cycles and the remaining midpoint omissions need further work. Physical older CPUs remain unverified.

### Keeping midpoint slots after CPU pressure

After game speed recovered, the nearest-slot rule could alternate one-refresh and three-refresh intervals between originals. The one-refresh intervals left no room for a midpoint even when the guest clock was advancing at its usual pace. The trial uses the same rule in the producer and compositor to prefer two slots when the guest interval is within 0.05 refreshes of two. The preferred slot must fit within the existing publication lead and half-refresh rounding bounds. Save restores, other guest intervals and two-worker profiles use normal slot rounding.

Feeding the recorded source timestamps back through both rules reproduced every original slot in the earlier replays. In their 246-interval settled windows, the new rule reduced one-refresh gaps from 37 to one on Direct3D 11 and from 29 to zero on OpenGL. The longest planned source-to-submit times stayed within the earlier maxima. These comparisons used the same timestamps for both rules.

The two-core Direct3D 11 comparison used the capture-pause guard in both runs. Both reached 119.88 offscreen submissions/s after the workload with every midpoint in the measured settled windows. The longest gap in those windows was 10.09 ms with the trial and 8.83 ms with the previous rule. During the workload, the trial submitted 88.98/s at 99.40% guest speed and the comparison submitted 93.33/s at 99.85%. Both completed the room round trip and matched all 2,100 originals, both room-change ticks, 11 sampled extra images, 1,963 player samples and 48.298 seconds of aligned DSP audio.

The OpenGL comparison reached 108.14 submissions/s with 48 missing midpoints in the 245-interval settled window. The trial reached 119.88 with every midpoint and reduced the longest gap from 16.99 to 14.01 ms. Both settled windows ran at 99.96–99.97% game speed. On the comparison's exact timestamps, the new rule scheduled all 246 midpoints in the replayed window with a 0.30 ms increase in median target age and the same 44.15 ms maximum. All 2,100 originals, both room-change ticks, 13 sampled extra images, 1,964 player samples and 48.283 seconds of aligned DSP audio matched between native runs. The producer and compositor agreed on all 2,100 slots in each of the four runs.

In the hidden-window Vulkan pursuit replay on two cores, a short forward save-state load held extras at the restore and resumed them six originals later. The producer and compositor agreed on all 2,922 original slots. The restored game applied fresh stick input, submitted 804 originals and 772 extras after the load, and recorded 118.9 FPS across seven late samples before clean shutdown.

### Using the producer's refresh plan

The preview producer now computes the slot and worker budget together in the shared source scheduler. It publishes both before the original becomes available. The compositor takes the slot from that record in the fixed-grid profile with a worker budget. It can also hold extra draws immediately when the producer reports slow guest timing. If the record is unavailable, the compositor schedules the original locally and withholds the extra draw for that interval.

The two-core Direct3D 11 replay used the producer plan for all 2,100 originals and returned to 119.88 offscreen submissions/s at 99.97% game speed after the workload. It held 89 extra intervals on the producer's game-speed signal. Against the earlier preview with a separate compositor schedule, all original image hashes, both room-change ticks, 12 sampled extra hashes, 1,963 player samples and 48.282 seconds of aligned DSP audio matched. Both runs reported native dispatch and zero interpreter fallback.

The OpenGL replay ignored the producer's plan for original 1,900 to exercise the local fallback. It submitted that original in order, withheld its midpoint, and used the producer plan and rendered the next midpoint at original 1,901. All other originals used the producer's slot. The settled window delivered 119.63 offscreen submissions/s at 99.98% game speed with exactly one omitted midpoint. All 2,100 original image hashes, both transition ticks, 12 sampled extra hashes, 1,960 player samples and 48.215 seconds of aligned DSP audio matched the earlier run using a separate schedule.

The 165 Hz hidden-window Vulkan pursuit replay used the producer plan for all 2,913 originals with two pose workers. It resumed extra draws seven originals after a short forward save-state load, accepted fresh controller input and reported 164.3 FPS across seven late samples. The runner shut down normally.

A 138.25 ms OpenGL submission gap in the missing-plan replay occurred immediately after a 133.96 ms submission call on a frame selected for raw pixel capture. The producer supplied the next original only 12.11 ms later. With raw pixel capture disabled and frame hashes still collected, a separate repeat had a 50.07 ms longest gap under load and an 8.93 ms longest gap after load. It recovered to 119.88 submissions/s and matched all 2,100 originals and 48.215 seconds of aligned DSP audio against the missing-plan replay. The two-core guest clock still dipped under load.

The repeat with raw capture enabled recorded 157.02 ms of GPU readback and 0.54 ms of file output for one original. A separate pose pixel check took most of a 176.11 ms submission call. These readbacks run in the offscreen verifier. The pair matched all 2,100 original images, both transition ticks, 13 sampled extra hashes, 1,975 player samples and 48.465 aligned seconds of audio. Measure submission pacing without raw captures or pose readback audits, and use the audited replays to check image correctness.

### Capturing the display image from power-on

The preview launched Disc 1 through the ordinary setup and player entry point with a fresh profile and no save-state load. The old capture path counted 527 XFB copies in a run where the game presenter selected 383 images. Some startup copies target buffers the presenter never displays. The runtime now makes the presenter's selected texture and crop rectangle available together on the video thread. The preview uses this view when the selected image changes, and the frame dumper uses the same view for screenshots.

With the game at its standard 486 MHz guest clock, the Direct3D 11 Disc 1 run submitted all 391 selected images. The Vulkan Disc 2 and OpenGL Disc 1 runs each submitted all 385. Every original matched the presenter's guest tick in order. All three produced a screenshot, recorded native dispatch with zero interpreter fallback, and stopped the game and compositor normally. The compositor drained the originals already queued when the game exited. These power-on tests used the existing launcher validation with a privately staged preview runner, a fresh profile and an offscreen compositor. Pose workers were inactive during the startup checks.

A separate Disc 1 repeat forced the Direct3D 11 game producer to feature level 10.0 on the RTX 3060 Ti. It matched all 388 selected images by guest tick, saved a screenshot and drained the queue before clean shutdown. This exercises the lower feature-level path on the available GPU. Physical older adapters remain unverified.

### Starting the pose worker after an in-game save load

The private Windows trial followed the normal launcher from power-on through the Disc 1 menus and into the Heliport from a local memory-card save. The game used its original 486 MHz clock and no emulator save state. The preview kept its original stream through the menus, started one pose worker after the room reported playable geometry, and captured a fresh graphics snapshot once the worker was ready. The runtime's presentation event now identifies a newly selected framebuffer. Only freshly selected framebuffers advance the trial's command sequence, including in immediate presentation mode.

With the high-resolution wait timer active, the Direct3D 11 run submitted all 3,316 selected originals and 514 extra scene renders. Every original matched the presenter's guest tick, and the worker reported changed geometry on every extra submission. The steady window reached 119.88 offscreen submissions/s at 100.00% guest speed, with a longest submission interval of 9.18 ms. The pose worker used Direct3D feature level 10.0 on the RTX 3060 Ti. The copied card stayed byte-identical. A follow-up steering command arrived before the game finished resuming and was rejected. The earlier recorded input still loaded the card successfully.

The repeat waited for the game to acknowledge resume and then applied two 120-frame steering inputs. It submitted all 3,122 originals and 336 extra scene renders with changed geometry. Player sampling recorded 332 distinct positions during the extra submissions. The steady gameplay window reached 119.88 offscreen submissions/s at 100.01% guest speed, with a longest interval of 9.21 ms. The card again matched byte for byte. The producer and compositor exited after draining the originals. In that build, the worker stopped after its next-packet wait expired.

### Shutting down the preview and handling timer fallback

The compositor and pose worker now observe the same completion event. The launcher test signals it after the game process returns. Both consumers recheck their queues after observing the signal and drain any published frames before closing. The pose worker can also stop while waiting for its initial snapshot. A high-resolution waitable timer is preferred. The fallback requests a 1 ms Windows timer period for the life of the compositor, waits in short steps and releases the request on exit.

The two Direct3D 11 replays started from the title menu, loaded the same local Heliport card and applied the same steering commands. With the fallback forced, the compositor kept all 3,139 originals and the worker consumed all 338 command packets. The high-resolution run kept all 3,138 originals and consumed all 341 packets. The processes stopped 519 ms and 448 ms after the respective producer exits. The copied cards matched byte for byte.

Both steady gameplay windows delivered 119.88 offscreen submissions/s at original game speed. The fallback's longest steady interval was 8.48 ms, compared with 8.79 ms in the high-resolution run. The first extra appeared 23 originals after the snapshot with the fallback and five with the high-resolution timer. Across the full session, the compositor used 5.36 CPU seconds with the fallback and 1.20 seconds with the high-resolution timer. The fallback result uses an explicitly requested Windows timer period on the same PC.

The fallback repeat limited the game, compositor and worker to one logical processor on each of two i5-11400 cores. It kept all 3,212 originals, consumed all 347 command packets and submitted 328 extra renders with changed geometry. The settled window reached 119.12 offscreen submissions/s at 100.50% guest speed, with an 8.73 ms 95th percentile and a 25.91 ms maximum interval. The worker and compositor stopped 502 ms after the game exited. This test covers reduced CPU availability on the lab PC. Physical older hardware and drivers remain open.

### Launching the preview from a fresh Windows package

The local Windows archive used the current launcher and pinned runtime. Its checksum and all 11,585 indexed file hashes matched. An isolated profile on the existing Windows account used the manifest's Easy Setup and Play commands, the bundled tools, and a system-only `PATH`. Setup accepted RVZ input paths with non-ASCII characters and wrote both extraction records and the shared native module into an empty data directory. Both standard Vulkan launches advanced at least 80 presentations with zero interpreter fallback. After cache repair, the second disc passed the same test again.

The packaged `TwinSnakes.exe` and its bundled Python then started the separate private Direct3D 11 preview runner using that module. It loaded the Disc 1 Heliport memory-card save through the menus. The pose worker initialized Direct3D feature level 10.0 on the RTX 3060 Ti using a temporary graphics log with an empty frame and zeroed graphics memory. It took its first usable state from the live shared snapshot. This removes the test's dependency on a prerecorded graphics capture. The copied card stayed byte-identical.

All 3,110 original submissions matched the presenter's guest ticks in order. The worker consumed all 345 packets and supplied 339 extra renders with changed geometry. The settled steering window reached 119.88 offscreen submissions/s at 100.00% original game speed. The 95th percentile submission interval was 8.56 ms and the maximum was 9.07 ms. The compositor and worker exited 475 ms after the producer. The preview test used offscreen output, a warm shader cache and the private runtime override. Clean-account installation and RecompLauncher UI validation for this build remain open.

### Starting the graphics worker without a recording file

The private worker now accepts a live graphics boot request containing the GameCube game ID. It builds the empty startup state in memory, keeps the game's graphics settings, and waits for the producer to supply the first scene. The packaged launcher reached playable Heliport through the same menu and memory-card route. The test produced no `.dff` file.

With the warm shader cache, the compositor kept all 3,119 originals in order and the worker consumed all 346 packets. The first of 312 extra renders arrived 34 originals after capture. All 312 used changed geometry. The settled steering window reached 119.88 offscreen submissions/s at 100.02% game speed, with an 8.63 ms 95th percentile and an 8.96 ms maximum interval. The compositor and worker drained and exited 283 ms after producer shutdown.

A separate run used the updated Windows launcher, the native module from the cancelled-and-retried Easy Setup test, and a fresh profile with only the package's generic Direct3D 11 shaders available. The first attempt reached gameplay but exceeded the harness's 18-second wait for a live snapshot. With a longer observation window, the worker reported graphics readiness after 24.81 seconds. The compositor kept all 4,063 originals and the worker consumed all 342 packets. It supplied 332 additional renders with changed geometry. Settled steering reached 119.88 offscreen submissions/s at 99.99% game speed, with an 8.58 ms 95th percentile and an 8.90 ms maximum interval. The worker and compositor exited 590 ms after the producer. The cold graphics preparation delay remains open.

### Warming the graphics worker before gameplay

Isolated Direct3D 11 feature-level 10.0 probes with the package's generic shaders traced 18.07 seconds to waiting for fallback pipeline compilation. Loading cached shader binaries took 14 ms. Compiling fallback pipelines on demand cut the worker's report of graphics readiness from 23.81 to 5.66 seconds. During the packaged-launch Heliport replay, that trial kept all 3,111 originals but delivered zero extra frames. First-scene rendering fell over six seconds behind while the worker compiled pipelines it needed for that scene.

The next trial kept pipeline warmup and moved it into the opening sequence. The worker started below normal priority and returned to normal priority when its graphics context was ready. It waited for the first playable scene under a supervisor. The worker can detect either producer completion or supervisor exit while waiting. On two available i5-11400 cores, warmup took 40.78 seconds and the guest clock ran at 99.06% of its original speed during startup seconds 5–30. Capturing as soon as the room reported playable geometry still hurt pacing. The first 43 originals after capture ran at 66.41% game speed. Once the room settled, originals 2,650–2,998 reached 118.15 offscreen submissions/s at 100.00% game speed.

The repeat waited for the game-speed guard's 48-frame recovery window before starting capture. The worker finished warming in 36.92 seconds while the guest clock held 99.92% over startup seconds 5–30. The first captured frame arrived 0.72 seconds after the game reported playable geometry. Game speed over the first 43 originals after capture improved to 91.05%. During the four seconds of scripted steering, submissions rose from 117.37 to 119.39/s at 100.01% game speed, and the longest submission gap fell from 29.29 to 16.66 ms. The largest gap in the broader post-capture window coincided with the scripted pause. The compositor kept all 3,063 originals and submitted 567 additional offscreen renders with changed geometry. The worker drained all 602 packets. Native execution recorded zero interpreter fallback. Both consumers stopped within 420 ms of producer shutdown. These runs used the RTX 3060 Ti with forced Direct3D feature level 10.0 and reduced CPU availability. Physical older hardware and fullscreen variable refresh remain open.

### Delivering the packaged preview at monitor-native resolution

The packaged launcher followed the Disc 1 menu and card route with two private Direct3D 11 workers. Waiting for a DXGI frame-latency signal while the preview window was hidden stalled original-frame delivery before the title screen. The timer-paced trial used a 2560 × 1440 borderless client, with a centered 1875 × 1440 game image. The desktop input guard kept the window hidden until the steering sample, kept the foreground application focused, and hid it after 6.5 seconds.

Windows Graphics Capture verified 1,016 of 1,016 submissions over 6.15 seconds at 100.00% game speed. It saw 164.99 frame markers and 150.84 distinct sampled pictures per second across the full capture. A 2.07-second steering interval reached 164.50 picture changes/s. Capture intervals reached 6.06 ms at p95 and at maximum. All 645 sampled extra pictures with both neighboring originals available differed from both. The full run kept 3,181 originals, and each worker consumed all 720 command packets.

The source refresh query reads the configured rate for the selected Windows display path, preserves fractional rates in the preview schedule, and can fall back to the integer desktop mode. The configured refresh is distinct from the intervals actually delivered by a variable-refresh display. [Windows display configuration query](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-querydisplayconfig)

The repeat used the queried 165.003 Hz rate in both the producer's frame plan and the compositor. The compositor kept timer pacing even with the frame-latency wait requested, because the preview started hidden and needed to keep every original. The updated Windows launcher ran through the same card and steering sequence. Windows Graphics Capture verified 1,029 of 1,029 submissions over 6.23 seconds at 99.98% game speed, with 151.02 distinct sampled pictures/s and 164.99 markers/s. The best 2.01-second steering interval reached 164.49 picture changes/s. The longest capture interval was 6.06 ms, and all 653 sampled extra images with both neighbors available differed from both originals. The compositor kept all 3,174 original frames and both workers drained their 713 packets. Native execution recorded zero interpreter fallback. This covers a fixed-rate borderless sample on the RTX 3060 Ti. Variable refresh and other physical displays remain open.

### Presenting the packaged preview with Vulkan

The first Vulkan run reached the title screen. The scripted menu inputs followed elapsed host time and arrived before the corresponding guest phase, so the run stayed at the title screen. The repeat checked the guest clock at that point before continuing. It reached the expected phase without an additional wait in that run, loaded the same Heliport memory card and completed the scripted steering.

The Vulkan producer at 1× internal resolution used CPU readback for originals and the two Direct3D 11 workers provided the extra renders. At 2560 × 1440 borderless output, Windows Graphics Capture verified 1,023 of 1,024 submissions over 6.20 seconds at 100.03% game speed. The sampled picture changed 151.28 times/s over the full interval and 164.50 times/s during 2.07 seconds of steering. The longest capture interval was 12.12 ms. All 648 sampled extra images with both neighbors differed from both originals. The compositor kept all 3,156 originals and the workers drained 687 packets each. The game recorded native dispatch and zero interpreter fallback. The borderless window in this test belongs to the separate compositor.

The 2× replay exposed a transfer regression. The presented-frame capture path read every original back through the CPU even when Vulkan interop was enabled. The private fix routes the chosen display texture through the shared transfer path when the selected rectangle covers the entire texture. Cropped textures and failures of GPU sharing can use CPU readback.

The revised 2× run transferred 3,179 originals on the GPU and intentionally routed one original through CPU readback. Windows Graphics Capture saw that original and its neighbors, and the next original returned to GPU transfer. The full run kept all 3,180 originals, with 1,024 of 1,024 submissions verified in the visible capture. The sampled picture changed 146.12 times/s over the 6.20-second capture and 164.50 times/s during the best steering interval. Game speed was 100.03%. Compositor CPU time over the full replay was 4.48 seconds, down from 6.83 seconds in the 2× CPU-transfer run.

An offscreen repeat checked the source bytes and the scaled result for 44 originals. All 44 matched exactly and their pillarboxes were black. The repeat kept all 3,177 originals and used CPU readback for the one deliberately selected frame. These runs used the local RTX 3060 Ti. The CPU-readback path was exercised here, and compatibility with physical older adapters and variable refresh remains open.

### OpenGL program lifetime and first-visit timing

An OpenGL cache lookup could acquire a program after its last owner began deleting it. The source patch removes the entry while holding the lookup mutex, then calls the driver to delete the program after releasing the mutex. A test compiled the pinned lookup and release methods with an OpenGL test double that held deletion open during a second thread's lookup. The original code returned the program being deleted. The patched code returned a new program in all 200 attempts and preserved the shared program when another owner still held a reference.

The patched native preview replayed both room changes on two available i5-11400 cores with forced SSE2 and the same starting cache as the first-visit control. All 2,100 original image hashes, both transition ticks, 1,972 shared player samples and 48.350 aligned seconds of DSP audio matched. Native shutdown recorded zero interpreter fallback. The patched run reached 79.84 offscreen submissions/s at 99.09% game speed in the duct and 117.95 at 99.80% back in Heliport. Its longest duct interval was 283.63 ms.

Two instrumented runs reproduced the stall between originals 889 and 890. The source intervals were 253.68 and 287.18 ms, and pipeline creation on the shared OpenGL worker overlapped both. In the more detailed run, the driver spent 241.90 ms inside `glCreateProgram` and 24.45 ms querying link status. That run matched all 2,100 original image hashes, 1,974 player samples and 48.392 aligned seconds of DSP audio.

Preallocating the first worker program at startup left a 262.46 ms source interval at the same point. The allocation completed in under a microsecond there, and the link-status query took 248.80 ms. Separate Hybrid runs sometimes completed the same interval in 20–23 ms with the same starting game-side cache. This experiment leaves the source of the intermittent driver delay open.

The existing experimental Exclusive ubershaders setting avoided background pipeline creation in the duct. A later matched pair reached 81.63–81.71 offscreen submissions/s at 100.54–100.64% original speed there, with longest submission intervals of 25.27 ms in Exclusive and 33.44 ms in Hybrid. All 2,100 original digests, both transition ticks, 1,961 shared player samples and 48.353 aligned seconds of DSP audio matched. Exclusive spent 197.10 ms in one foreground shader compile before capture. Both had normal native shutdown.

### OpenGL cache contention in the packaged preview

Two contexts can finish linking the same OpenGL program. The losing context now takes a reference to the cached program under the lookup lock, releases the lock, and then deletes its duplicate. A native test used the actual insertion code and held driver deletion open. The original code blocked another context in all three control attempts. The patched code let that context finish its lookup and release its reference before deletion completed in all 200 attempts.

The standard runtime compiled from the pinned sources with the new patch. Through the packaged Windows launcher it booted Disc 1 using OpenGL, presented 84 frames, and shut down normally with zero interpreter fallback.

The OpenGL producer passed the packaged Heliport route with an empty shader cache. It delivered all 3,179 originals. In 2560 × 1440 borderless output, Windows Graphics Capture verified all 1,023 sampled submissions. It measured 151.26 picture changes/s across 6.19 seconds at 99.93% game speed, with 164.02 picture changes/s during the best steering interval.

The repeat started with the shader cache from that run and used the patched program cache. The first original arrived 4.42 seconds after the launcher session started, compared with 15.60 seconds in the cold run. This compares different cache conditions and includes any driver cache reuse. Both tests used OpenGL for the game and Direct3D 11 for the two pose workers and the compositor. All 3,180 originals in the repeat used CPU readback. The monitor capture verified all 1,024 sampled submissions, reaching 150.96 picture changes/s at 100.03% game speed over 6.20 seconds and 164.49 picture changes/s during the best steering interval. Its longest sampled capture interval was 6.06 ms. All 650 sampled extra pictures differed from both neighboring originals. The repeat used native dispatch with zero interpreter fallback and exited normally. The intermittent first-visit driver stall and physical older OpenGL hardware remain open.

### Restoring shader bindings on older OpenGL paths

OpenGL drivers without shader binding layouts need the runtime to bind a program temporarily to set up its uniform blocks and samplers. The worker's context previously restored the renderer's program ID at the end of that setup. The worker now reads and restores its own binding. A two-context test of the pinned method reproduced the incorrect restore and verified the fix with both an empty binding and an already bound program.

The Windows preview disabled binding layout support on the local RTX 3060 Ti to exercise the older path. The control restored the wrong program in 14 of 112 instrumented calls. The patched run restored all 112 correctly. Both finished the round trip with 2,100 originals and zero interpreter fallback. Both transition ticks, 1,915 shared player samples and 47.553 aligned seconds of DSP audio matched. Seven original hashes differed in the initial Heliport interval before either room change.

The two patched runs reached 80.72–81.38 offscreen submissions/s at 100.54–100.96% game speed in the duct and 118.11–119.88 at 100.13–100.27% on return to Heliport. The repeat restored all 112 worker bindings and matched 1,973 player samples and 48.534 aligned audio seconds. Sixteen original hashes differed between the two patched runs, including the same seven startup frames that differed from the control. Physical testing on GPUs without binding layout support remains open.

### Variable refresh capability and synchronized fallback

The Direct3D 11 preview replayed the Disc 1 Heliport card load and steering at a 119.88 Hz target in a 2560 × 1440 borderless window. The primary desktop stayed at 165.003 Hz. DXGI accepted the flip swap-chain tearing flag and the corresponding zero-interval Present call. NVIDIA's display query reported that VRR was unavailable on the output, and its per-surface query reported G-SYNC inactive in all seven visible samples. [DXGI presentation requirements](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/variable-refresh-rate-displays), [NVIDIA display query](https://docs.nvidia.com/nvapi/group__dispcontrol.html), [NVIDIA per-surface query](https://docs.nvidia.com/nvapi/group__dx.html)

The native compositor probe now requires both DXGI support and a positive capability report for the selected display before using the tearing flags. The probe selected synchronized presentation on this machine, including when the variable-refresh path was requested. The NVIDIA SDK is used only in the private probe.

| Presentation at a 119.88 Hz target | Captured submissions | Picture changes/s | Longest capture gap | Game speed |
| --- | ---: | ---: | ---: | ---: |
| Tearing flags enabled for the diagnostic | 742 of 742 over 6.18 s | 119.86 | 12.12 ms | 100.00% |
| Forced synchronized fallback | 746 of 746 over 6.21 s | 119.92 | 12.12 ms | 100.01% |
| Automatically selected synchronized fallback | 680 of 680 over 5.67 s | 119.81 | 12.12 ms | 100.00% |

The runs kept all 3,189, 3,184 and 3,182 original images, respectively. Every measured extra image with both neighboring originals available differed from both, with 370, 372 and 339 samples across the three runs. Native execution recorded zero interpreter fallback and the workers drained cleanly. The capture intervals reflect the 165 Hz desktop. Testing active variable refresh still requires a display path that reports VRR support.

### Ocelot combat and the victory cut

The private Direct3D 11 runner replayed the Disc 1 victory checkpoint at 1× internal resolution with one pose worker and offscreen output. The updated harness applies the same capture length to the game, worker and compositor. The combat guard checks the room and actor state, and the worker can withhold a pose when its geometry is unchanged.

| Replay target | Combat submissions/s | Combat p95 gap | Longest combat gap | Combat game speed |
| --- | ---: | ---: | ---: | ---: |
| 60 Hz control | 60.33 | 17.68 ms | 48.66 ms | 100.66% |
| 119.88 Hz guarded | 117.51 | 9.07 ms | 47.69 ms | 100.39% |
| 119.88 Hz guarded repeat | 116.46 | 9.40 ms | 48.22 ms | 101.22% |

Both high-refresh runs matched the control's 960 original image digests, all 499 common player samples and the victory cut's exact guest tick. Each replay consumed all 4,274 recorded controller polls with zero port mismatches. The first high-refresh run matched 35.92 aligned seconds of DSP audio byte for byte. The repeat had localized differences from 2.46 to 3.57 seconds in the aligned recording and matched the final 32.54 seconds. The recorded guest timestamps for individual images differed on some originals. The largest offset in the first comparison was 14.08 ms.

The two runs produced 445 of 447 and 431 of 433 extra pictures that differed from both neighboring originals during the combat sample. An earlier diagnostic run without the room guard submitted 415 extra pictures after the cut began. The guard withheld all supplemental submissions from the first victory cut image onward in both repeats. The longest combat gap occurred after original 356 at both target rates. The native source images spanned 56.72 ms of guest time there, so the preview held the last image until the next original. Native execution and shutdown passed. These runs cover offscreen combat and the transition guard. Extra rendering inside the victory cut and fullscreen delivery for this fight remain open.

#### Filling the long interval in combat

The Direct3D 11 comparison used the existing 119.88 Hz target and one pose worker. The 50 ms guard held the last image through the 56.72 ms guest interval, leaving 48.56 ms between submissions. Camera history showed uninterrupted motion across that interval. With a 60 ms limit for eligible combat and confirmed camera continuity, the worker rendered a picture that differed from both originals. The initial diagnostic split the submission interval into 24.30 and 23.71 ms. The replay with the shared source policy measured 24.35 and 24.05 ms.

The worker and compositor use the same gap rule. Missing camera history and cuts retain the 50 ms limit and the existing camera checks still withhold poses at those boundaries. Both repeats held their two detected camera cuts and submitted zero extra pictures after the first victory image. Both matched all 960 original image digests against the control. The repeat matched all 499 common player samples, and the two 60 ms runs matched 36.04 aligned seconds of DSP audio byte for byte. The 50 ms control's audio differed in parts of the replay. The sampled victory-stage timestamp in the shared-policy replay was 9.53 ms later than the control at the same original image index.

A run limited to two i5-11400 cores used the producer's schedule for all 960 originals. It submitted a distinct pose in the long interval and split it into 25.01 and 26.64 ms. The early combat sample also contained a separate 101.36 ms gap after a late timer wake, while the source published those two originals 8.51 ms apart. Two other restricted runs lost their optional worker during initial graphics loading. The game and all 960 original submissions completed. These are offscreen measurements on the RTX 3060 Ti.

The next two-core pair used the packaged preview's shared-memory startup path, a scene shader cache and Windows multimedia scheduling. The worker loaded the initial state in 32.04–68.46 ms and completed both replays. The detached run with a scene cache, multimedia scheduling and file-based startup took 96.66 ms to load the initial state. The new pair kept all 960 originals, matched all 499 common player samples and 36.05 aligned seconds of DSP audio, and reached the victory cut on the same guest tick.

The 50 ms control's combat hitch lasted 49.73 ms. The 60 ms trial split it into 24.96 and 25.12 ms by drawing one distinct pose. The average combat submission rate was 118.98/s in the control and 112.59/s in the trial. The trial missed 27 pose frames before the combat hitch, while the control missed none in that part of the comparison. Both paths kept the room and camera guards. Cold startup and repeatable steady pacing under CPU limits remain open.

#### Buffering the first scene while the worker loads

The private preview keeps the command ring at 16 slots. A separate queue holds snapshots waiting to enter that ring. The source policy lets a worker loading its first scene use up to 32 pending snapshots for the first 64 packets, with the existing committed-page check. The queue uses the ordinary eight-entry limit from packet 64 onward. The worker can retire expired draws while applying their graphics commands in order.

Two Direct3D 11 Ocelot runs used one worker, two available i5-11400 cores and the same injected 275 ms delay after the first snapshot became available. With an eight-entry queue, the writer stopped optional capture at packet 26 and the worker detached at packet 18. The game submitted all 960 originals at original cadence. With startup buffering, the pending queue peaked at 19 and the worker drained all 960 packets. It retired 61 expired draws. The first supplemental image arrived at original 74, 1.13 seconds after the first original submission, and the run submitted 383 extras. It matched a successful earlier replay's 960 original image digests, 499 common player samples, victory cut tick and 36.00 aligned seconds of DSP audio.

An empty on-disk shader cache with the worker below normal priority exhausted the 16 MiB snapshot budget and returned to original cadence. A repeat used normal worker priority once gameplay started, consistent with the packaged preview's handoff after warmup. With the same budget and no injected delay, the worker drained all 960 packets and supplied 402 extra renders, starting 0.51 seconds after the first original submission. The pending queue peaked at one and snapshot backing peaked at 0.60 MiB. The harness waited for the entire recorded input sequence. The run matched the earlier warmed control's 960 original image digests, 499 common player samples and victory cut tick. It matched the final 32.68 seconds of aligned audio, with earlier differences localized between 2.44 and 3.55 seconds.

The cold repeat averaged 109.55 offscreen submissions/s at 98.83% game speed in combat. Its longest combat gap was 133.22 ms at startup, with 130.93 ms between the original source images and 0.25 ms of presenter wake overrun. The startup queue addresses optional worker loss. The original-frame stall remains open.

A second restricted-core check forced Direct3D 11 feature level 10.0 for the game and worker and supplied only the package's generic Shader Model 4.0 seed. With the injected delay and the 16 MiB budget, the worker drained all 960 packets and supplied 327 extra renders. Snapshot backing peaked at 2.10 MiB. The game recorded native shutdown. That check used the earlier wall-clock cutoff and replayed 4,121 of 4,274 input polls. These checks use an RTX 3060 Ti with two available cores. Physical older GPUs and fullscreen delivery remain open.

#### Two-core source-frame pacing during capture startup

The startup trace measured source publication independently of compositor submission. The longest early source gaps were 83.34 ms with empty shader caches and 97.13 ms in a separate replay with the package's generic Direct3D shader seed. During the latter gap the game advanced 17.34 ms, demand JIT compilation accounted for 6.47 ms, and the framebuffer readback took 1.06 ms. The two busiest sampled threads were ready to run in four of six Windows snapshots. The trace did not record those threads' roles.

With the same seed, CPU limit and capture producer, an originals-only control ran the first 96 images at 98.34% game speed with a 35.49 ms maximum source gap. The replay with the pose worker active measured 78.25% and 97.13 ms over the same frame range. Both matched all 960 original image digests, 499 common player samples and 36.68 aligned seconds of DSP audio. Limiting the worker to one of the two available cores reached the snapshot memory limit and lost optional capture. Native gameplay completed, and the compositor failed its startup check in that trial.

Two more tests launched the checkpoint through the Windows package's Play entry point using an isolated profile and the private preview runtime. Both waited for the graphics worker to report readiness before restoring the same Ocelot checkpoint. One also waited for the original guest clock to recover before taking the first pose snapshot.

| Snapshot start | First capture after restore | Game speed over first 97 originals | Longest early source gap | Settled combat submissions/s |
| --- | ---: | ---: | ---: | ---: |
| As soon as the room was ready | 0.17 s | 80.01% | 117.29 ms | 117.58 |
| After guest clock recovery | 0.84 s | 82.15% | 92.85 ms | 117.58 |

The checkpoint replays submitted every selected original from power-on, 2,878 and 2,880 frames. They replayed all 4,274 controller polls and reached the victory cut at the same guest tick. They withheld supplemental output after that cut. Their combat captures shared 491 original image digests in order. The gated trial ran at 102.86% game speed across the first 50 original images and 67.89% over the following 47. Waiting for clock recovery reduced the worst early gap in this pair. The slowdown recurred after optional capture began, leaving the cost of taking and processing the first scene snapshot open.

#### Direct3D 11 texture sharing at native scale

The selected-framebuffer path can hand a full-size Direct3D 11 texture to the preview compositor at 1× internal resolution. The CPU route handles transfers when a shared texture is unavailable. Two Ocelot checkpoint runs used the Windows package's Play entry point, two available i5-11400 cores, one pose worker and a 119.88 Hz target. One ran all original transfers through CPU readback. The shared run exercised one forced CPU fallback at original 1,500 and returned to GPU transfer on the following original.

| Handoff | Original frames | Host time in transfer calls | Settled combat submissions/s | Longest early source gap |
| --- | ---: | ---: | ---: | ---: |
| CPU readback | 2,874 | 2.625 s | 111.42 | 90.77 ms |
| Shared GPU textures with one CPU fallback | 2,874 | 0.434 s | 117.42 | 94.75 ms |

Both runs submitted every frame selected by their source presenter, replayed all 4,274 input polls and reached the victory cut on the same guest tick. The optional output guard held through the cut. The GPU run recovered from the early speed guard after 48 frames. The CPU run took 96 frames. These are offscreen results with pixel readback for auditing disabled. The early source-frame stall remains.

A separate offscreen audit used Direct3D feature level 10.0 for the game and pose worker. It shared 2,870 originals on the GPU and submitted the forced CPU fallback in sequence. All 40 sampled original texture digests matched between the game and compositor. Their scaled pixels and black bars passed exact checks. Both Direct3D paths were tested on the local RTX 3060 Ti.

The packaged Heliport test used Direct3D sharing at 1× with two pose workers and the 165 Hz primary monitor. It delivered all 3,142 originals in order, including one through CPU readback, and reached the Heliport with zero interpreter fallback. The 6.127-second fullscreen capture recorded 165.00 displays of new submission markers per second, 151.29 picture changes per second and 100.02% game speed. During the three steering intervals, the picture-change rates were 159.62, 163.55 and 131.90 per second. All 643 sampled supplemental renders differed from both neighboring originals.

#### Replaying the first Direct3D scene packet from the command ring

The Direct3D preview worker normally copies the first shared packet into a replay frame, then analyzes its commands before issuing them. An experimental path loads the graphics registers from the same shared bootstrap and applies packet zero through the direct reader used for subsequent packets. The reader retires packet zero after applying it. Both paths used the same GPU-transfer producer, 1× resolution, one feature-level 10.0 pose worker, two available CPU cores and a 119.88 Hz offscreen target.

| Worker startup | Scene load time | Capture to first extra | Largest gap in first 25 captured originals | Settled submissions/s |
| --- | ---: | ---: | ---: | ---: |
| Expanded frame | 37.39 ms | 429.08 ms | 98.12 ms | 117.06 |
| Direct ring replay, first run | 8.39 ms | 370.98 ms | 110.51 ms | 92.65 |
| Direct ring replay, repeat | 0.95 ms | 430.26 ms | 107.80 ms | 117.57 |

The first direct trial reached the capture boundary 101 originals after the checkpoint restore, compared with 53 for the expanded frame. Its longest gap was 129.60 ms while the worker was still waiting for the initial scene. The repeat and the expanded run both started capture 53 originals after restore, drained 440 packets and submitted 359 extra renders. They matched 313 of 341 extra image digests at shared original guest ticks. Separate runs of the expanded path matched 197 of 351 extra digests by the same comparison. The timing and selected pose images can vary between runs.

All three runs replayed all 4,274 input polls, reached the victory cut at the same guest tick, delivered every selected original in order and stopped extra output at the cut. The direct path removed the separate command analysis. In the repeat, the first ring packet still finished 210.54 ms after source publication, and the first extra submission arrived within 1.2 ms of the expanded run's delay. The startup hitch persists. Direct bootstrap remains an opt-in for preview testing.

#### Finding the original-frame stalls after the Ocelot checkpoint restore

Two private Windows package replays at 1× Direct3D 11 traced the timing of original framebuffer publication and demand JIT compilation. They used two available i5-11400 cores, GPU transfer for originals and one graphics worker. The first two intervals after the first restored image took 171.44 and 180.10 ms altogether, with 33.37 ms advancing in the game in each run. The same 4,468 demand compilations occupied 91.70 and 96.68 ms of those windows. The optional graphics worker was still waiting for the first scene packet.

The second trace attributed 77.42 ms of the burst to host code generation, 10.71 ms to PowerPC analysis, 6.86 ms to finalization and 1.47 ms to allocation and preparation. Those timings include any time off the CPU within the measured calls. The trace identified the emulation thread by recording its ID in the JIT, since Windows did not return thread descriptions in these runs. In a separate 88.10 ms source gap after capture started, the emulation thread was ready to run in five of six samples and JIT spans covered less than 0.5 ms. The later gap needs separate investigation.

Both replays delivered every selected original in order, replayed all 4,274 controller polls and reached the victory cut at the same guest tick. Both shut down normally with zero interpreter fallback.

A third preview build incorporated the standard runtime's register-location and pending-transaction changes across all affected x64 JIT objects. It compiled the same 4,468 blocks in the same order and at the same guest ticks. Code generation took 75.99 ms, and total JIT time was 96.16 ms compared with 96.68 ms in the phase-traced control. The first two source intervals took 177.95 ms. The speed guard held twice during combat, and settled offscreen delivery measured 93.31 submissions/s compared with 109.55 in the control. The trial kept all 3,017 originals and 4,274 input polls, reached the same victory tick and exited without interpreter fallback. The preview trial remains opt-in because the compile-time difference was small and settled pacing varied.

#### Pausing and restarting optional capture in the Windows package

The private package preview now exercises the existing capture-pause policy through the normal Play entry point. The game retires its optional command stream when the guest clock slows. The supervisor reserves the next shared stream and lets the same worker signal readiness before capture resumes. The game keeps publishing originals during the pause. Both the game and compositor still withhold supplemental pictures across the victory cut.

The initial replay retired capture under pressure and resumed extra renders from a fresh snapshot on the same worker. It delivered all 2,975 originals and the compositor drained after the game exited. The worker stalled during shutdown while waiting for a scene after the victory cut. It called the CPU manager's synchronous stop from its own active CPU run loop. The updated worker returns an unsuccessful scene load to that loop, which exits through its ordinary shutdown path.

Both follow-up runs used the updated worker, 1× Direct3D 11, two available i5-11400 cores and the same twelve CPU load pulses over about three seconds. The load ran on one of the two cores. The output-only guard withheld extras while graphics recording continued. The capture-pause trial stopped recording and restarted on the existing worker during recovery.

| Policy | Load process CPU time | Game speed under load | Largest source gap under load | First extra submission after load | Settled offscreen submissions/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hold extra output | 1.469 s | 88.79% | 47.76 ms | 698.80 ms | 119.89 |
| Pause capture and reuse worker | 0.906 s | 87.56% | 101.79 ms | 148.91 ms | 119.24 |

The pause trial entered the workload with capture already retired after an earlier game-speed hold. The workload received different CPU time in the two runs. This comparison verifies that capture can recover and drain under pressure. Original-frame pacing improvements are still unverified in the packaged Ocelot path.

The two runs preserved all 2,873 and 3,039 selected originals in order, replayed all 4,274 controller polls and reached the same victory tick. The capture-pause worker completed its restarted stream, then returned from its wait for a new scene at shutdown. The worker and compositor exited 387.1 ms after the producer. Both runs exited with zero interpreter fallback. Capture pausing remains an opt-in preview test.

### Replaying the Disc 2 pursuit through the Windows package

The private preview booted Disc 2 through the package's Play entry point, loaded a local pursuit checkpoint and replayed 6,071 recorded controller polls. The game used a 486 MHz guest clock and 1× internal resolution. The producer delivered originals through the cutscene, withheld extra poses through the room return and then restarted the command stream on the same graphics workers. Both graphics backends reached the cut and return at exactly the same guest ticks and shut down with zero interpreter fallback.

| Game backend and preview configuration | Selected originals in order | Extra renders | First extra after room return | Game speed in matched interval | Compositor submissions/s in matched interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct3D 11, two workers, 165.003 Hz target | 4,454 | 2,038 | 78.81 ms | 98.35% | 124.03 |
| Vulkan, two workers, 165.003 Hz target | 4,336 | 2,557 | 84.97 ms | 99.90% | 146.08 |
| Direct3D 11, two cores, one worker, 119.88 Hz target | 4,247 | 1,135 | 108.47 ms | 98.76% | 95.46 |
| Same two-core profile with shared pose textures | 4,235 | 288 | 100.02 ms | 87.30% | 56.13 |
| Same two-core profile with pose sharing disabled at the worker | 4,157 | 940 | 83.38 ms | 95.55% | 85.72 |

The matched interval starts one guest second after the return and runs for about 24.5 guest seconds. Both unrestricted producers transferred every selected original on the GPU. The pose workers used Direct3D 11 feature level 10.0 on the local RTX 3060 Ti. The Vulkan compositor opened its 2560×1440 borderless client without taking focus. Occlusion and the desktop activity guard prevented verification of fullscreen display cadence.

The two-core control uploaded supplemental pictures from CPU memory even after the worker had offered a shared texture. Switching delivery to shared textures covered all 288 extra renders in that trial, while the game-speed guard held across much of the run. Disabling the duplicate offers at the worker shortened the first recovery but also produced lower sustained game speed in its trial. The private preview keeps the control's transfer policy pending a repeatable pacing improvement.

Pausing optional capture on the same two cores raised matched-interval game speed from 98.76% to 99.14% in one run and delivered 94.92 compositor submissions/s. It retired capture 11 times and reused the same worker for 11 captured streams. All 4,689 originals and all 6,071 input polls reached their consumers. The cut and return occurred two video fields later than in the other trials. The game and compositor drained, and the worker missed its shutdown deadline while waiting for a twelfth stream. This wait precedes the first scene load and has its own timeout.

The worker now observes the producer's exit signal while it waits for a replacement command stream. A separate test withheld that stream at the pursuit cutscene and stopped the game while the worker was waiting. The compositor drained all 2,087 selected originals. The worker confirmed that it observed the exit before receiving a replacement stream. Both consumers exited within 622.8 ms of the game.

The full replay with the fix kept all 4,760 originals in order and all 6,071 recorded controller polls. The same worker handled eight captured streams through seven pressure retirements and the cutscene handoff. It resumed extra draws 133.35 ms after the room returned. The matched interval delivered 97.68 compositor submissions/s at 98.75% game speed, with a maximum submission gap of 41.92 ms. The worker and compositor exited within 415.6 ms of the game. The cut and return occurred five video fields later than in the control. Capture pausing remains opt-in because the two trials gave different pacing results.

#### Avoiding unused Direct3D 11 pose transfers

The Windows package replay used two available i5-11400 cores and measured worker and compositor CPU time for about 15 guest seconds starting three guest seconds after the pursuit room return. All runs used one Direct3D 11 feature-level 10.0 worker on the local RTX 3060 Ti, 1× resolution, a 119.88 Hz target and a hidden compositor. Audio output was disabled. The producer shared original frames on the GPU. The worker offered shared extra frames in the control, and the compositor used the CPU copy for all of those frames. The CPU-only runs omitted the worker's GPU offers.

| Extra-frame transfer | Worker CPU time | Compositor CPU time | Game speed | Compositor submissions/s | Longest source gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU transfer with duplicate GPU offers | 5.17 s | 0.94 s | 80.68% | 53.73 | 100.14 ms |
| CPU transfer only | 4.05 s | 1.05 s | 98.54% | 96.18 | 40.26 ms |
| CPU transfer only with unused pose pool omitted | 4.36 s | 1.14 s | 100.39% | 102.97 | 46.78 ms |

All three runs kept every selected original in order, replayed all 6,071 controller polls and shut down with zero interpreter fallback steps. The control and the pool-skip run matched both transition ticks. The other CPU-only run differed by one video field at the cut and 34 at the return. Over the longer interval ending at 162.5 billion guest ticks, the two CPU-only runs delivered 98.57 and 92.62 submissions/s at 98.77% and 97.04% game speed. The earlier CPU-only trial had lower sustained game speed than its control. The pacing benefit varies across trials, so CPU-only transfer remains a preview option.

The private compositor skips the unused shared pose pool in CPU-only mode while keeping the original-frame pool. At 1× this omits twelve 512×448 RGBA textures, or 10.5 MiB of texture payload. A Direct3D 11 feature-level 10.0 fixture imported all six original textures with the pose pool disabled. All 12 originals and 22 supplemental submissions matched the control's image digests and guest ticks. The pool-skip gameplay replay submitted all 4,818 originals through the GPU transfer path.

#### Measuring game speed across different original frame cadences

The optional render guard now measures elapsed game time over each speed sample. At normal speed it requires about 0.8 guest seconds to recover, whether the original frames arrive at 60, 30 or 15 FPS. Two slow samples still trigger the hold, with host time limiting how long a sample can wait for a slow game clock. A checkpoint load or a large jump between adjacent timestamps starts a fresh sample.

Both implementations started in the held state and processed the same recorded pursuit timestamps. The replay then repeated with every other original and every fourth original retained. With every other original, the updated guard recovered after 817 ms of guest time compared with 1,718 ms for the frame-count guard. With every fourth original it recovered after 851 ms. The frame-count guard stayed held through the seven-second sample. These tests change the observations seen by the guard and preserve the recorded game clock.

The rebuilt Disc 2 producer and compositor completed the private Windows package replay on two available i5-11400 cores with Direct3D 11 and one pose worker. The cut and return matched the earlier CPU-only pool-skip run's guest ticks. All 4,365 originals arrived in order, all 6,071 controller polls replayed, and the game shut down with zero interpreter fallback steps. The 119.88 Hz preview delivered 109.24 submissions/s at 100.09% game speed over the 23.95-second post-return interval. This hidden-window run verified the updated guard in the game. Pacing has varied across live trials.

#### Pausing pursuit capture under a bounded CPU load

Two private Windows package runs used the elapsed-time speed guard, two available i5-11400 cores and one Direct3D 11 feature-level 10.0 worker. The 1× preview used CPU transfer for supplemental frames and GPU transfer for originals. After the pursuit room returned, a process pinned to one of those cores delivered twelve CPU load pulses over about three seconds.

| Pressure policy | Workload CPU time | Game speed during load | Longest original gap under load | Held originals during load |
| --- | ---: | ---: | ---: | ---: |
| Hold extra output while recording continues | 0.875 s | 81.46% | 51.69 ms | 128 of 128 |
| Hold extra output and pause recording | 0.906 s | 99.22% | 46.09 ms | 9 of 166 |

Both runs entered the load with the guard already holding extra output. In the output-hold run it cleared 986 ms after the load ended and the next extra frame arrived at 1,032 ms. In the capture-pause run it cleared during the load and extra rendering continued before the load ended. The cut and return occurred at different guest ticks across the trials. The load CPU times were close, and the different starting conditions limit what the comparison can establish about the two policies.

The runs delivered every original in order, 4,556 and 5,320 respectively, and submitted zero extra frames while the speed guard held. Both replayed all 6,071 controller polls and shut down with zero interpreter fallback. The capture-pause run retired seven streams for pressure outside the load window and reused the same worker for eight total replacements. Three pressure-retired streams drained fewer than 48 packets each. Capture pausing stays opt-in while frequent restarts remain possible.

#### Confirming sustained pressure before retiring capture

One trial waited for an additional healthy speed window before replacing streams that retired within their first guest second. In twelve same-room restarts the additional wait measured 801–851 ms. Most replacement captures still retired about half a guest second after starting. The run retired thirteen streams, delivered all 5,546 originals and reached 70.55 hidden-window submissions/s at 97.77% game speed in the post-return interval. The longer wait left the repeated retirements unresolved and was dropped.

A second trial continued capture after the speed guard held extra output, then retired the stream if two further speed samples confirmed a slowdown. All six pressure holds in the post-return interval persisted through this check. Retirement followed the initial hold by 534–1,068 guest ms. In five intervals after the bounded CPU load ended, game speed ranged from 56.37% to 91.07% while the compositor withheld extra output and capture and worker replay remained active.

This trial delivered all 4,693 originals, replayed all 6,071 controller polls, and shut down with zero interpreter fallback. Over the post-return interval it reached 60.68 hidden-window submissions/s at 82.49% game speed. The two timing trials did not resolve the slowdown during sustained capture. The preview keeps its existing capture policy. The runs reached the room return at different guest ticks and received different amounts of scheduled CPU load.

#### Reusing command buffers in packaged pursuit capture

The private package compared the existing command buffer handoff with returning a buffer to the recorder after its packet was published. Both hidden-window Direct3D 11 replays used two available i5-11400 cores, CPU transfer for extra images and GPU transfer for originals. They matched both pursuit transition ticks, retained all 5,531 and 5,533 selected originals respectively, replayed all 6,071 controller polls and shut down with zero interpreter fallback.

Over the matched post-return range, the control reached 44.35 submissions/s at 74.96% game speed. The buffer reuse run reached 85.49 submissions/s at 94.08%. In a shorter 15-guest-second sample, worker CPU time stayed near 5.1 s in both runs. Framebuffer copy spans recorded above 100 μs totaled 351 ms in the control and 348 ms with reuse. Enqueue spans totaled 56 ms and 52 ms, and packet resolution and publication totaled 60 ms and 43 ms. These probes record elapsed time and can overlap across threads. The measured spans alone cannot account for the difference in sustained pacing. The fixed-order pair leaves the gain and normal-speed recovery unverified.

#### Skipping extra-frame waits that would delay an original

The private compositor now checks whether its earliest scheduled time to draw a pose leaves enough space before the next original. It skips the wait when the pose cannot fit. The same comparison still runs just before submission to catch a pose that became late during preparation.

A Direct3D 11 feature-level 10.0 WARP fixture supplied twelve originals as well as optional poses at 119.88 and 179.82 Hz targets. It shifted the scheduled time for poses ahead of original four to 12 ms after that original's deadline. Both versions omitted the delayed poses. The control began submitting the affected original 12.019–12.022 ms after its target. The updated compositor began within 0.014–0.017 ms. All twelve original image digests and guest ticks matched at each target. The test used synthetic frames and measured submission start time in the compositor.

The 119.88 Hz repeat with both pose lanes enabled began the affected original 12.016 ms late in the control and 0.017 ms late with the new check. A separate fixture then withheld the later pose before original six while leaving one refresh slot for an extra draw. The compositor used the earlier pose in that slot and still skipped the unrelated late pose before original four. All twelve original image digests, guest ticks and grid slots matched the run with the later pose available. Both checks ran offscreen with WARP.

The private 119.88 Hz Disc 2 package replay on two available cores kept all 5,321 originals, reused the graphics worker after the cutscene, replayed all 6,071 controller polls and shut down with zero interpreter fallback. The first attempt timed out during startup before any presents. The repeat allowed more time for startup and used the same executables. It reached 83.16% game speed in the measured post-return interval and the existing speed guard often held extra output. The new early deadline check did not trigger naturally during this replay. The synthetic runs cover the conflicting deadlines, and the gameplay run covers integration and original-frame continuity.

#### Measuring pose-worker packet logging

Three hidden Direct3D 11 pursuit runs used the same private worker binary with two available i5-11400 cores, a 119.88 Hz target and one pose worker. The control wrote 2,433 per-packet timing and hold records. Both trial runs suppressed those two records and retained diagnostics for errors, stream restarts and shutdown. All three kept their selected originals in order, reused the worker after the transition, replayed all 6,071 controller polls and shut down with zero interpreter fallback.

| Run | Game speed over 14.56 shared guest seconds | Submissions per second | Extra submissions | Worker CPU over approximately 15 guest seconds |
| --- | ---: | ---: | ---: | ---: |
| Packet logging enabled | 93.00% | 91.11 | 581 | 4.81 s |
| Packet logging suppressed | 50.93% | 29.87 | 0 | 6.19 s |
| Packet logging suppressed, repeat | 81.09% | 46.65 | 0 | 5.16 s |

The first quiet run overlapped a separate static audit. The repeat ran after that audit and started its graphics capture at a different original frame. The speed guard held the extra poses in both quiet runs over the shared interval. With one control and these differences in startup and pacing, the comparison leaves the logging cost unverified. The preview retains packet logging.

#### Changing pose-worker priority during pursuit

One hidden 119.88 Hz Direct3D 11 replay on two available i5-11400 cores alternated the optional worker between Normal, Below normal, Below normal and Normal priority. Each change used the same running worker and preserved the producer's priority. After the first 0.5 guest seconds of each interval, the sample covered approximately 3.5 guest seconds. Game speed measured 62.05% and 66.12% at Normal and 53.47% and 62.67% at Below normal. Worker CPU time per guest second ranged from 369 to 386 ms at Normal and 332 to 398 ms at Below normal.

All 6,001 originals and 6,071 controller polls arrived in order. Native shutdown reported zero interpreter fallbacks. The speed guard held during almost every original in the sampled intervals, and the replay produced no extra draws after the room returned. The original integration check expected at least one such draw and therefore reported a failure despite the complete native replay. The reverse-order attempt stopped after two samples when the harness read an incomplete status record. The completed pass did not establish a pacing benefit from reducing worker priority.

#### Delaying repeated capture restarts under load

The private producer now has an experimental retry delay. If pressure retires a capture less than one guest second after it starts, the next attempt waits for 0.8 healthy guest seconds after the usual speed gate clears. Consecutive short captures increase that delay to 1.6 and 3.2 seconds. A longer capture, a room change or a state restore clears the sequence. The policy check exercised the delay cap, an interrupted recovery and a backward guest clock. The first live trial timed out during shader warmup. The follow-up pair used two different physical i5-11400 cores with the same binaries, 119.88 Hz Direct3D 11 hidden output, one pose worker and the same twelve CPU load pulses.

| Capture restart policy | Pressure retirements in 14.33 shared guest seconds | Game speed | Submissions/s | Longest original publication gap |
| --- | ---: | ---: | ---: | ---: |
| Resume after the usual speed gate | 7 | 95.70% | 79.45 | 52.20 ms |
| Add the retry delay after short captures | 4 | 96.35% | 85.37 | 100.62 ms |

Both runs preserved every selected original, replayed all 6,071 controller polls and shut down with zero interpreter fallback. The delayed build used the 0.8-second tier twice during the whole route. Its capture restarts followed those retirements by roughly 1.62 guest seconds. The workload received 1.25 CPU seconds in the control and 1.33 with the delay. The delayed run took 1.43 seconds to submit an extra draw after the load ended, compared with 0.45 seconds in the control. The pair reached the room return at different guest ticks. The lower restart count and higher submission rate accompanied a longer worst original-frame gap, so the retry delay remains experimental.

#### Skipping matrix calculations for withheld pursuit poses

The private worker skipped supplemental joint matrix calculations when a frame was already marked for no extra output. It still replayed the graphics commands and kept the ordinary joint history for the next eligible frame. The paired 119.88 Hz hidden-window Direct3D 11 runs used the same worker binary, two physical i5-11400 cores, GPU transfer for originals and CPU transfer for extra images. The trial ran first.

| Measure | Control | Skipped calculations |
| --- | ---: | ---: |
| Worker CPU time per guest second | 342 ms | 297 ms |
| Game speed over 14.56 shared guest seconds | 68.32% | 83.23% |
| Submissions per second over the same interval | 42.16 | 55.94 |
| Longest original gap under load | 117.99 ms | 56.27 ms |
| Workload CPU time | 1.36 s | 1.19 s |

Both runs submitted every selected original at its recorded guest tick in order, replayed all 6,071 controller polls, reused the same worker after the cutscene and shut down with zero interpreter fallback steps. Both withheld extra output throughout the load and took about eight seconds after the load to submit another extra. The return occurred 534 guest ms earlier in the trial. Eleven extra image hashes at shared guest ticks shortly after the return differed, and the runs had no common extra image samples in the 14.56-second comparison window. The different return timing and load prevent attributing the pacing difference to the optimization. Image equivalence under identical replay inputs and original-speed recovery remain open.

The follow-up gave two Direct3D 11 feature-level 10.0 workers the same live graphics packets, the same midpoint fraction and two forced 64-packet holds after the cutscene. Both workers drained the same 161 initial packets and 1,538 post-return packets. During the forced holds, the control reported 146,916 changed joint matrices and the trial reported zero. Each worker published 1,398 post-return images. Every image checksum, worker tick and extent matched, including the first extra after each hold. The compositor kept all 5,331 selected original frames at their original guest ticks. The native game replayed all 6,071 controller polls and shut down with zero interpreter fallback.

Within that matched run, packet processing during the holds took 690 ms in the control and 627 ms with the calculations skipped. The trial completed 97 of the 128 measured spans sooner. These elapsed spans include graphics work and scheduling on both workers. The experiment covers image equivalence and worker cost in this pursuit stream. A repeatable gain in game speed and display pacing remains open.

#### Sampling the pose halfway through a two-refresh interval

At 144 and 165 Hz, consecutive originals can be separated by either two or three refresh slots. In the two-worker preview, the compositor schedules the single extra draw in a two-refresh interval halfway between its originals. The worker for that slot had been drawing the two-thirds pose. The shared plan now marks when the worker should render the midpoint. Three-refresh intervals continue to use the two lane fractions. A state load or speed hold blocks both optional lanes. The Windows C++ schedule tests exercise these conditions at both target rates.

In a private 165.003 Hz Direct3D 11 pursuit replay, both workers decoded the same graphics stream and normally drew the two-thirds pose. One worker used the midpoint when the producer marked that slot. All 16 paired images at marked slots changed checksum. Of 1,547 other paired images, 1,539 matched and eight differed on the first frame after a midpoint. The compositor submitted two of the trial midpoint images and one of those eight following images. The original stream retained all 4,743 selected frames at their source guest ticks. The game replayed all 6,071 controller polls and shut down with zero interpreter fallback. The cause and visual impact of the following-frame differences still need validation.

A second private replay restored the regular one-third and two-thirds worker assignments, enabled the midpoint plan on both workers, and shared the pose textures with the hidden Direct3D 11 compositor. All 4,663 originals used the planned 144 Hz grid and kept their source guest ticks. The second worker rendered 151 marked midpoints, of which 13 reached submission alongside 157 other extra renders. Every submitted one-slot pose had the matching midpoint marker. The game replayed all 6,071 controller polls and shut down with zero interpreter fallback. This replay validates the plan through submission. Sustained 144 Hz delivery and monitor scanout remain open.

#### Keeping cached transforms tied to the pose fraction

In a paired offscreen Direct3D 11 replay, two workers consumed the same live pursuit packets. The trial worker sampled the midpoint on five isolated packets. Every immediately following packet had different joint or normal matrix values from its control, and between 14 and 752 encoded pixels differed. The largest YUYV component difference was four values on the 8-bit scale.

The private worker now keys its cached joints by the sampled fraction and checks the fraction before applying a pending normal. In a second paired replay, it recomputed 102 joints before copying the five midpoint images and 62 before copying the five following images. The joint and normal writes through the display copy matched the control in all five following images. Those images still differed at 7–539 of 229,376 pixels, with a largest encoded component difference of three. The other 13 paired images outside the midpoint and following-frame samples matched byte for byte. The replay used a separately timed capture of the pursuit. The remaining pixel differences need tracing through the replay's retained rendering state.

The first and second runs each replayed all 6,071 controller polls at the original guest clock. They submitted all 4,688 and 4,693 selected originals at their source guest ticks respectively and shut down with zero interpreter fallback. These runs measure pose and image agreement.

#### Switching pose fractions at the display copy

In the private two-worker Windows preview, a two-slot interval needs the second worker at one half instead of its normal two thirds. The first worker sits out that interval. The adapter uses `PreparedPosePhase` in `src/pose_frame_schedule.h` as follows.

1. Count completed display copies with the video frame callback while recording. Reset the count at capture start and exchange it for zero at each packet handoff. Publish it with the original sequence in the stream's packet history before releasing the packet. Counting individual BP writes missed most boundaries.
2. Worker two verifies the packet tag and original sequence. An unknown count disables early handoff. At the last counted copy, offer the completed image before waiting for the next plan.
3. Check for producer exit while waiting up to 20 ms for the successor plan. Call `Prepare` with the successor sequence and midpoint flag. Apply that fraction to any transforms after the last copy. On timeout use the regular fraction.
4. Before decoding the next packet, call `Consume` with its original sequence, stream-start flag and current plan. An empty result withholds only the extra image. Continue decoding commands to preserve graphics state. A value of `false` selects the regular fraction and `true` selects the midpoint.

Compare successful calls against original slot differences and prepared fractions. Verify retained matrices and visible pixels separately across camera cuts, stream restarts and multi-copy packets.

##### Earlier trials

The command packets can contain setup for the next draw after the display copy that ends the current draw. Using the current fraction across the entire packet left some of that setup in the wrong phase. In a paired offscreen Direct3D 11 replay, the trial worker applied the known next fraction immediately after the display copy. The 25 captured pairs included five isolated midpoints, two consecutive midpoints, and six returns to the normal fraction. All 18 normal images matched their controls byte for byte, including all six returns. The retained position and normal matrix checksums also matched in those 18 frames. Each of the seven intended midpoint images changed. All 4,785 originals kept their source guest ticks, all 6,071 controller polls replayed, and the game shut down with zero interpreter fallback.

The controlled replay supplied the next fraction in advance. In the earlier 165.003 Hz run, the next original's source timestamp had arrived by the second worker's image publication on only 12 of 1,562 samples. The median gap from worker publication to the next source timestamp was 9.19 ms. At 144 Hz, the corresponding counts were 17 of 387 with a 9.75 ms median gap. These counts are upper bounds on how often the next plan could already be available. Plan publication follows source capture. The worker needs to hand off the completed image before waiting for the next plan.

The next private Direct3D 11 replay published each sampled image at its display copy, then checked the live successor plan before decoding the remaining graphics commands. All 25 lookups succeeded after 9.49–14.58 ms, with a median of 11.59 ms. The paired workers matched images and retained transforms on all 19 normal samples, including all six after midpoints. The six live-planned midpoint draws differed. All 4,864 original submissions kept their source guest ticks, the game replayed all 6,071 controller polls, and native shutdown reported zero interpreter fallback.

At the 165.003 Hz target, the compositor skipped all six sampled midpoint images. They were published 24.84–26.24 ms before their scheduled slots. The preceding original submissions finished 11.91–12.53 ms after those slots. The measured wait for the next pose plan happened after publication, and the frame timing trace locates the missed slots in the compositor's submission pace.

With the normal worker fractions and shared GPU textures, a hidden 144 Hz replay exercised the live handoff in 24 packets per worker. Both workers received every successor plan. The second worker published 12 midpoint images, and the compositor submitted two of them from shared textures. It skipped the remaining ten because the midpoint could miss the next original's deadline. The game kept all 4,764 originals in order at their source guest ticks, replayed all 6,071 controller polls and shut down with zero interpreter fallback. The live handoff has coverage for the sampled single-copy packets. Multiple display copies, sustained delivery, and visible output remain open.

#### Timing synchronized presentation at 165.003 Hz

Two private Direct3D 11 replays used the same pursuit input recording, shared textures, a 2560 × 1440 swap chain, and the same synchronized presentation interval. The compositor timed each call to `Present` separately from drawing and texture transfer. The window stayed hidden in both runs.

| Swap-chain buffers | Original submissions | Midpoint submissions in the audited packets | Original `Present` median / p95 | Original submission lateness p95 |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 4,662 | 6 of 6 | 0.074 / 0.239 ms | 0.250 ms |
| 3 | 4,608 | 7 of 7 | 0.076 / 0.242 ms | 0.250 ms |

Both runs delivered every selected original in order at its source guest tick, replayed all 6,071 controller polls with zero mismatches, and shut down with zero interpreter fallback. The two-buffer run submitted 688 extra images and the three-buffer run submitted 1,384. The runs had different recovery timing and pose eligibility, and the extra-image counts vary without a corresponding change in original submission timing. The two-buffer control submitted every audited midpoint, so the third buffer stays experimental.

A third replay requested a guarded 6.5-second window on the primary monitor. The compositor submitted four of five audited shared midpoint textures during this interval. The capture returned four desktop frames and recovered zero verified window markers, leaving monitor delivery unverified. The call to `Present` took 0.104 ms at p95 across 206 originals during the interval. After the window hid, it took 10.146 ms at p95 and exceeded one 165.003 Hz refresh interval on 320 of 2,379 originals. This isolates the long submission stalls to the presentation call in that part of the replay. All 4,635 originals reached the compositor in source order, all input polls replayed with zero mismatches, and native shutdown reported zero interpreter fallback.

In both two-buffer runs, each worker reported consuming one fewer optional packet than the number of selected originals after the room return. The worker and compositor processes exited successfully and the final original reached the compositor in both runs. The harness raised a count assertion because it compared the optional command stream against the original presentation stream. The next shutdown audit needs the terminal publication count from the optional stream itself.

#### Keeping optional presentation waits off the original frame path

The private Windows trial uses synchronized, nonblocking DXGI presentation for extra poses. A busy result retires the pose texture and advances the optional slot. The original frames still use synchronized presentation at their scheduled guest ticks. The trial records accepted submissions separately from poses discarded when the swap chain is busy. [DXGI presentation flags](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/dxgi-present)

In the first native Direct3D 11 run, all 4,797 originals kept their source guest ticks and the compositor submitted 460 extra poses. No presentation returned a busy result. The display guard skipped the primary-monitor sample while the desktop was active. The shutdown verifier checked the command ring after producer exit and found that both workers had retired all 1,524 published packets. It validated the end of the ring independently of the original frame count. All 6,071 controller polls replayed without mismatches and native shutdown reported zero interpreter fallback.

A follow-up injected 11 busy results at the presentation call after drawing real shared-texture poses. Each pose was retired exactly once and left no queued present ID. The run submitted 497 other poses and all 6,398 selected originals in order at their source guest ticks. The workers retired all 1,505 published packets, all 6,071 controller polls matched, and the native processes stopped normally with zero interpreter fallback. This verifies recovery from a refused optional submission. Timing under real swap-chain backpressure and monitor delivery still need coverage.

#### Holding a repeated original at its expected update

The preview estimates the current original cadence from two matching guest intervals. When the presenter repeats a field at or beyond the expected next update, the producer excludes both extra draws before the next original. The original keeps its scheduled refresh slot. Regular 30 and 15 FPS scenes can still schedule extra draws across their ordinary repeated fields, which occur before the next original is due. Loading a state clears the cadence estimate.

The native scheduler fixture reprocessed the four Tower A framebuffer-selection traces from the deferred-readback audit. It held each of the seven intervals with a repeated field and kept the same refresh slots for all 2,410 originals as the previous scheduler. The grid fixture also checked ordinary repeated fields at 30 and 15 FPS, a missed update at each cadence, and the first original after a state load.

The compositor now checks the repeated-field marker before waiting for an extra texture. A Direct3D 11 WARP fixture supplied both extra textures during a marked interval. The control drew both. The guarded compositor drew zero extras in the interval, kept all 12 original hashes and slots identical, and drew an extra image again in the next interval.

Two hidden 165.003 Hz launcher attempts logged 75 and 45 repeated-field holds from the live producer. All 7,318 original submissions across the two attempts preserved their source guest ticks and order. The cold attempt timed out during shader warmup. With matching shader caches, both workers finished warmup and the game restored the pursuit checkpoint. The first command stream remained unopened through the cutscene transition and the harness timed out waiting for it.

#### Starting capture after the pursuit cutscene

The earlier replay required an optional command stream before the cutscene, even though the original game could proceed without one. During that first gameplay window, the game sustained 84.8–90.1% of original speed across four 48-frame samples. These samples were below the preview's 98% recovery threshold. The follow-up replay waits for room return even if the first capture does not start.

The hidden Direct3D 11 run targeted 165.003 Hz at feature level 10.0. It used warmed caches and withheld the two workers' capture readiness signals until the cutscene began. The workers stayed running, accepted their first graphics scene after gameplay returned and drained all 1,426 published packets. Both workers and the compositor exited within 984 ms of producer shutdown. The original game replayed all 6,071 controller polls without mismatches and shut down with zero interpreter fallback. The native summary recorded one code-verification mismatch.

The compositor submitted all 2,959 selected originals at their source guest ticks and 1,260 extra renders after capture started. The producer marked 52 repeated-field intervals, including 43 while capture was active. No extra render was submitted in any of the marked intervals. The compositor logged a skip for both optional slots in 37 of them, and an extra render reached the next interval in 22 of the 43 active holds. This verifies startup after a missed capture window and protection of the original stream during the replay. Visible display delivery and sustained high-refresh pacing remain open.

#### Preserving cadence through several missed updates

One missed update previously cleared the cadence estimate. The next miss could then admit extra draws, even after one interval had returned to normal. The scheduler now retains the established cadence through those misses. Two matching new intervals still establish a new cadence. The compiled fixture verified that a switch from 60 to 30 FPS resumes optional draws once the new cadence is established, and that a later miss at 30 FPS holds them again.

A Direct3D 11 WARP fixture published both optional textures for every tested interval. The previous scheduler held both at the first miss and submitted them at the next two. The updated scheduler held both textures at all three misses and resumed extra draws in the normal intervals. All 12 original image hashes, timestamps and refresh slots matched between the two runs.

A hidden 165.003 Hz Direct3D 11 launcher replay recorded 89 repeated fields. Replaying those timestamps through both schedulers added three holds, from 45 to 48, and kept every original slot. The three new holds occurred before optional capture. During active capture the compositor logged holds for 32 intervals and submitted 1,666 extra renders outside all marked intervals. All 3,006 originals matched the producer's guest ticks and slots. Both workers retired all 1,473 packets, all 6,071 controller polls matched, and native shutdown recorded zero interpreter fallback and one code-verification mismatch. This run verifies live scheduling through submission. The WARP fixture exercised ready textures in the new holds.

#### Applying the midpoint throughout the pursuit

The earlier worker read the producer's midpoint plan during a diagnostic sample of the command stream. In the full-stream trial, the second worker read the current plan for every packet and published at the confirmed display copy before checking the next plan. The recorder counted display-copy commands before publishing each optional packet. The worker withheld output if a packet contained more than one copy.

In the hidden 165.003 Hz Direct3D 11 replay, the recorder and worker agreed on all 1,421 single-copy packets and all 33 double-copy packets checked after bootstrap. The compositor submitted 218 marked midpoint images with the planned sample fraction. The worker received 1,414 of 1,421 successor plans within its bounded wait, with a median wait of 9.15 ms among the successful lookups. It used the planned successor fraction on every successful lookup. The compositor submitted 1,959 extra renders and kept all 2,988 originals at their source ticks and slots. During active capture it averaged 136.04 submissions/s at 99.52% game speed. Both workers retired all 1,455 packets, all 6,071 controller polls matched, and native shutdown recorded zero interpreter fallback and one code-verification mismatch.

#### Waiting for the completed display copy

The shared GPU transfer previously accepted the first texture offered for each original. The copy-boundary check lets the worker finish all copies and makes the last copy eligible when the address, dimensions and stride agree throughout the packet. A native fixture verifies single copies, repeated writes to one target, different addresses, and a change in copy height. For packets that write different targets, the pose is withheld until the capture can identify the copy actually selected by the game.

In the follow-up hidden Direct3D 11 replay, both workers observed exactly the recorder's copy count in all 1,432 checked packets. All 34 double-copy packets wrote to two different targets. Both lanes withheld output for those packets and still ran the copy commands. The compositor submitted 201 correctly planned midpoints within 1,552 extra renders. Its 2,966 originals matched the game presenter at every tick and scheduled slot. Both workers drained all 1,433 published packets, all 6,071 controller polls matched, and native shutdown reported zero interpreter fallback and one code-verification mismatch. The paired image audit produced no samples, so visible output and pixel equivalence across multi-copy packets remain unverified.

A further replay traced the game's selected framebuffer for all 2,984 originals. In each of the 43 double-copy packets, the game selected the first copy. Its address, dimensions, byte stride and source rectangle matched that copy exactly, and the selected texture had no assembled framebuffer regions. Choosing the final copy in those packets would present the wrong framebuffer. The preview held both lanes for all 43 intervals, submitted 245 marked midpoints among 2,162 extra renders, and preserved all original ticks and slots. All 6,071 controller polls matched, and native shutdown reported zero interpreter fallback and one code-verification mismatch. To render through these intervals, the worker needs the presenter's selected-copy identity and a separate boundary for changing phase after the final copy.

#### Using the presenter's selected copy

The preview recorder now pairs the presented framebuffer with its copy ordinal in the replay packet when the target address identifies a unique copy. The worker verifies that ordinal, address, dimensions and byte stride before allowing the pose to publish. It changes its sampling phase only after the last copy. The native fixture checks selection at either end of a packet and rejects wrong order and incompatible dimensions.

In a hidden 165.003 Hz Direct3D 11 pursuit replay, both workers matched the presenter's first copy in all 46 double-copy packets. The scene eligibility check withheld optional output from every one of those packets. The compositor still submitted 2,185 extras, including 282 marked midpoints, and preserved all 2,978 original ticks and refresh slots. The second worker read 1,436 of 1,444 successor plans, with a median successful wait of 9.42 ms. All 6,071 recorded controller polls matched, both workers retired all 1,445 packets, and native shutdown recorded zero interpreter fallback and one code-verification mismatch.

A diagnostic replay checked 45 double-copy packets. The player was ready in all 45, while the indexed-geometry check rejected the presented interval and took another original to recover. The two workers drew 10 of those intervals offscreen for comparison, and the compositor withheld all 10. Seven pairs matched byte for byte. The three differing pairs had 55–2,379 changed bytes, and in each case the trial worker's previous packet had already prepared the planned midpoint before the audit requested the two-thirds pose. The forced audit did not establish pixel equivalence for those three pairs.

The preview now records indexed-geometry readiness at each display copy and uses the record for the direct, full-size framebuffer selected by the game. The checks for the player, room, camera, and recent geometry still run. Restoring a state clears the copy history.

In the follow-up replay with the ordinary scene guard active, geometry was ready in all 46 double-copy intervals. The compositor submitted 79 extra renders from those intervals, including 13 marked midpoints. All 14 paired samples using the same two-thirds pose matched byte for byte. Across the active capture it submitted 152.94 frames/s at 100.07% original game speed. The hidden Direct3D 11 run preserved all 2,950 original ticks and slots, submitted 2,321 extra renders, and matched all 6,071 controller polls. Both workers retired all 1,417 packets. Native shutdown reported zero interpreter fallback and one code-verification mismatch. Monitor delivery, other scenes, and pixel comparisons of independently sampled fractions remain open.

#### Checking selected-copy output on the primary display

The preview replayed the pursuit with the normal lane fractions on the primary 2,560 × 1,440, 165 Hz display. The idle guard opened the borderless window without taking input focus and hid it 6.50 seconds later. Windows Graphics Capture identified 929 of 931 submitted markers over 6.49 seconds, including 10 extra renders from double-copy intervals. The sampled crop changed 142.97 times/s at 100.08% original game speed. The 95th-percentile interval was 18.18 ms and the largest was 36.36 ms. The complete intervals contained 553 of 661 possible extra submissions. The trace recorded 84 speed holds, 26 repeated-field holds and one skipped optional wait in that range.

Each of the 551 sampled extra crops with both neighboring originals available differed from both. In all 241 sampled intervals with two extra crops, those crops differed from each other. The full replay preserved all 2,984 original ticks and slots, submitted 2,061 extra renders, and matched all 6,071 controller polls. Both workers retired all 1,455 packets. Native shutdown reported zero interpreter fallback and one code-verification mismatch. This is a short fullscreen sample on the local display. Stable delivery across additional scenes, variable refresh, and older hardware still needs validation.

#### Notifying the worker when the next plan is ready

The private Direct3D 11 preview can notify the second pose worker through a named Windows event after publishing the next plan. The worker still checks that the record belongs to the requested original because Windows can coalesce notifications. The event and the producer's shutdown handles share one wait. The source fixture checks that separately opened handles share the signal, that the signal resets after a wait, and that simultaneous shutdown takes precedence.

At 165.003 Hz with hidden output, the timer run made 10,405 waits across 1,448 lookups. The event trial made 1,459 waits across 1,462 lookups, an 86.1% reduction per lookup. Median time to a ready plan was 10.12 ms with the timer and 9.77 ms with the event. Both runs matched all 6,071 controller polls, preserved every original timestamp and shut down with zero interpreter fallback. The timer run reached 152.04 submissions/s at 100.10% game speed. The event trial reached 147.19 submissions/s at 99.99%, with 180 optional slot holds for guest speed. The timer run recorded zero speed holds during active capture. This pair establishes the reduction in wait calls. Sustained delivery varied across the runs.

The follow-up signaled the event after publishing the original framebuffer. It made 1,464 waits across 1,467 lookups, and the median time to a ready plan was 7.63 ms. Active capture reached 154.48 submissions/s at 99.77% game speed, with 84 optional slot holds for guest speed. All 3,001 originals kept their timestamps, both workers retired all 1,468 packets, and all 6,071 input polls matched. Native shutdown reported zero interpreter fallback and one code-verification mismatch. The event path remains a preview option pending repeated pacing and CPU measurements on more hardware.

#### Shortening the original-frame presentation reserve

The hidden Direct3D 11 preview at 165.003 Hz compared 40 ms and 30 ms reserves with two pose workers and a notification after the original was published. The compositor used Direct3D feature level 10.0 on a GeForce RTX 3060 Ti. The producer and compositor used the same reserve in each measured run. The schedule fixture feeds both reserves the same jittered timestamps and one backward state restore. Both schedules pick the same relative slots and hold flags, and every deadline moves 10 ms earlier with the shorter reserve.

The native comparison covers 24.06 shared guest seconds after all four runs had started capturing poses. Frame age measures the time from the original framebuffer's source timestamp to the compositor starting submission.

| Run order | Reserve | Game speed | Submissions/s | Original frame age p95 | Original submission gap p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| First | 40 ms | 96.55% | 105.43 | 38.90 ms | 18.42 ms |
| Second | 30 ms | 96.84% | 109.65 | 32.05 ms | 24.25 ms |
| Third | 30 ms | 100.04% | 152.90 | 32.15 ms | 18.45 ms |
| Fourth | 40 ms | 100.31% | 152.15 | 42.32 ms | 18.43 ms |

The shorter reserve reduced 95th-percentile frame age by 6.85–10.17 ms. The slower pair showed longer gaps between original submissions at 30 ms, while the faster pair reached essentially the same submission rate and 95th-percentile original gap. All 11,914 original framebuffers kept their source guest ticks and matched the producer's slots. Both workers drained their packets, all 6,071 controller polls matched in each run, and native shutdown reported zero interpreter fallback. Two earlier trial passes used 30 ms in the producer and 40 ms in the compositor. The comparison uses the four matched configurations above. The preview retains its 40 ms default pending more checks under load, across renderers, and on the display. Input-to-display latency still needs measurement.

#### Retiring one pose worker under sustained pressure

The private preview tested asking the earlier pose worker to exit when the game stayed below 95% speed for a further 500 ms while the original speed guard held extras. The worker finished its current packet, relinquished its reader slot and let the compositor detach its textures. The later worker kept the same scene and command stream. The fixture covered a transient slowdown, a gap in observations, a state restore, and the single retirement request. With the preview limited to three physical i5-11400 cores, the unloaded pair held 100.04–100.17% game speed over 24.14 shared guest seconds and the policy kept both workers.

The loaded pair used the same three cores, a 165.003 Hz hidden Direct3D 11 window and 3.21 seconds of contention spanning two of those cores. The load received 4.03 CPU seconds with the existing output hold and 4.11 with worker retirement. The scripted room return occurred at different guest ticks across the pair.

| Policy | Game speed during load | Longest original gap during load | Game speed over 24.61 common guest seconds | Submissions/s over the same interval |
| --- | ---: | ---: | ---: | ---: |
| Hold extra output | 83.68% | 54.49 ms | 98.25% | 144.62 |
| Retire the earlier worker | 75.84% | 54.54 ms | 96.90% | 102.18 |

The game requested retirement at original 1,704. The earlier worker gave up its slot after processing 192 packets. The later worker drained all 1,463 packets and continued submitting extra frames after the load. Across both runs, all 5,979 originals kept their guest timestamps and matched the producer's slots. Both completed all 6,071 input polls and shut down with zero interpreter fallback. The retirement policy reduced replay work for the rest of the session and left fewer extra images after game speed recovered. The loaded pair favors the existing output-hold policy. A fallback that can resume the second lane still needs testing.

#### Reducing the high-resolution timer spin margin

The Windows preview timer now accepts a shorter spin margin when the high-resolution timer is available. Two opposite-order pursuit pairs compared 300 and 100 μs with the same Direct3D 11 compositor at feature level 10.0, two pose workers, a 165.003 Hz refresh grid, and a 40 ms presentation reserve. The compositor was hidden and reported CPU time between submissions spanning 20.57 guest seconds in each run.

| Run order | Margin | Game speed | Submissions/s | Compositor CPU ms per wall second | 95th-percentile submission gap | 95th-percentile original deadline lateness |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First | 300 μs | 100.00% | 156.30 | 129.14 | 6.31 ms | 264 μs |
| Second | 100 μs | 99.95% | 155.53 | 116.19 | 6.41 ms | 461 μs |
| Third | 100 μs | 100.00% | 150.91 | 116.23 | 6.45 ms | 462 μs |
| Fourth | 300 μs | 100.00% | 150.56 | 131.42 | 6.33 ms | 265 μs |

The 100 μs margin used 10.0–11.6% less compositor CPU. At the 95th percentile, original submissions started 197 μs later relative to their software deadlines, and the gap between consecutive submissions grew by 0.11–0.12 ms. All 11,898 original framebuffers matched their source guest ticks and producer slots. Each run matched all 6,071 controller polls, drained both workers, and shut down with zero interpreter fallback.

A standalone 165 Hz Windows fixture also exercised the timed wait with high-resolution creation disabled. In that path, shortening the margin can replace a spin with repeated scheduler yields, so the existing 300 μs fallback margin remains in effect when early wakeup is enabled. The shorter high-resolution margin is available to the preview. Variable refresh and physical older hardware remain open.

#### Checking the shorter timer margin on the primary display

The Direct3D 11 pursuit preview repeated the two margins on the primary 2,560 × 1,440 monitor at 165 Hz. The preview used a 40 ms reserve and software deadline timing. Each run opened a borderless window for 6.50 seconds after the desktop met the idle guard. Both runs retained the foreground window. Windows Graphics Capture decoded the display markers and hashed the same picture crop in each sample.

| High-resolution timer margin | Verified display markers | Picture changes/s | 95th-percentile interval | Game speed through the displayed originals |
| --- | ---: | ---: | ---: | ---: |
| 100 μs | 903 of 905 | 138.97 | 18.18 ms | 97.93% |
| 300 μs | 1,065 of 1,066 | 163.77 | 6.06 ms | 95.45% |

One initial pair of markers in the 100 μs capture shared a timestamp. The timing analysis used the later marker. The 533 sampled extra pictures at 100 μs and all 691 at 300 μs with both adjacent originals available differed from both originals. The two extra poses also differed in every interval that showed both. The complete 100 μs display intervals included 88 guest-speed holds and 24 repeated-field holds. The complete 300 μs intervals had neither hold. Over the overlapping guest-tick range the monitor showed 140.29 and 163.90 changes/s respectively, with guest speeds of 98.99% and 95.51%.

All 6,016 original frames matched their source timestamps and producer slots over the full replays. The runs completed all 6,071 controller polls, drained both workers and shut down with zero interpreter fallback. The shorter margin can deliver distinct additional pictures in fullscreen. The two runs differed in original pacing and the number of withheld poses, so the display results leave the default margin at 300 μs. A comparison at matched game speed and variable-refresh testing remain open.

#### Testing shorter sleeps with the Windows timer fallback

The Direct3D 11 pursuit preview forced the Windows timer fallback while keeping a 165.003 Hz grid, a 40 ms presentation reserve, and the 300 μs spin margin. The existing policy only calls `Sleep(1)` with over 2 ms left. One trial adjusted that cutoff between 1.5 and 2 ms according to measured wake times. A second trial used 1.5 ms after eight prompt sleeps and returned to 2 ms after a sleep took 2 ms or longer. The second policy used its shorter cutoff for about 56% of measured sleeps in each run. Windows can vary the granted timer resolution for hidden windows, so these results describe the local Windows 11 fallback. [Windows timer resolution](https://learn.microsoft.com/en-us/windows/win32/api/timeapi/nf-timeapi-timebeginperiod)

| Policy | Game speed | Submissions/s | Compositor CPU ms per wall second | Compositor CPU ms per submission | 95th-percentile submission gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Existing 2 ms cutoff | 99.96–100.00% | 149.99–154.70 | 294.74–308.99 | 1.91–2.06 | 6.07–6.09 ms |
| Cutoff adjusted after each sleep | 99.36–100.33% | 146.98–157.69 | 290.66–308.65 | 1.96–1.98 | 6.07–12.12 ms |
| Shorter cutoff after eight prompt sleeps | 99.52–100.01% | 136.27–145.61 | 268.32–301.57 | 1.97–2.07 | 12.12–18.18 ms |

Each run covered the same 20.57 guest-second interval for the comparison. Original submissions remained within 9 μs of their deadlines at the 95th percentile. All 17,858 original timestamps across the six replays matched their source frames, and all 6,071 controller polls matched in each replay. Both workers drained and all sessions shut down with zero interpreter fallback. The shorter cutoff ran with more guest-speed holds and delivered fewer extra frames in both replays. Compositor CPU cost per submission overlapped the existing policy for both trials. The preview retains the existing fallback wait. Older Windows and physical older-hardware coverage remain open.

#### Analyzing traces across a checkpoint restore

The frame-readiness benchmark accepts `--restore-sequences PATH`. Give it the original frame sequence from each `video_restore_frame` record as a decimal integer. The model holds the last original across the measured host interval for the restore, then resumes scheduling from the new guest clock. It omits restore intervals from the ordinary source-gap and pose coverage measurements.

Both captured 165.003 Hz fullscreen replays had a 272.956-second guest clock jump at sequence 249. The corresponding host publication gaps were 97 and 296 ms. Feeding the recorded restore marker into the original-only model reduced the modeled timelines from 55,219 to 10,196 refreshes and from 55,191 to 10,202. The live compositor used 10,208 and 10,379 slots, including the initial slot. The offline estimates use original publication timestamps. The live preview also accounts for deadline projection and display delays.

#### Reducing pose work before a full speed hold

The preview scheduler now withholds the earlier supplemental pose when a single guest-speed window falls below 93% and the interval could use both pose workers. The later pose keeps its existing slot. Two consecutive slow windows still trigger the full hold. The single-worker path and intervals with room for only a midpoint keep their existing behavior.

A native comparison replayed 43 recorded pursuit traces containing 208,557 original publications at both 144 Hz and 165.003 Hz. The schedulers agreed on every original slot, full speed hold, repeated-field hold and later-pose decision. The new policy removed 6,045 earlier-pose requests at 144 Hz and 7,715 at 165.003 Hz. This measures the planned work on identical inputs.

An offscreen Direct3D 11 WARP replay supplied both pose images even when the new plan withheld one. The updated compositor retired the earlier pose in all 16 marked intervals, kept the later pose eligible, and resumed the earlier pose when the guest recovered. The two consumers submitted 82 and 66 supplemental images respectively and matched all 42 original image hashes, guest timestamps and refresh slots. The updated producer translation unit compiled. Its archived link recipe still needs six temporary objects and one library that are no longer available.

#### Replaying the pressure policy in the live compositor

Four hidden 165.003 Hz Direct3D 11 pursuit replays used the same archived producer and geometry workers on three i5-11400 cores. The trial compositor evaluated the pressure guard from the original frame timestamps. It retired 32 and 49 earlier-pose slots in the two trial runs. The older producer still gave the workers their original budget. All 11,941 original submissions kept their source guest timestamps in order. Every run replayed all 6,071 input polls without mismatches and ended with zero interpreter fallback.

The first CPU load pair received 2.625 and 1.968 CPU seconds in the control and trial. The reverse-order pair targeted fixed CPU time and received 2.625 CPU seconds per run. In that pair the game advanced at 93.76% and 99.05% during the load. The trial compositor retired none of its earlier poses during that window and nine during the next two seconds. The 95th-percentile gap between original submissions during load was 24.51 and 24.68 ms. The replay verifies the compositor behavior with a live game. It leaves producer-side savings and any pacing gain from the policy unmeasured.

#### Restoring a pursuit checkpoint before the cutscene

An additional replay enabled the archived cutscene capture option and restored the same Disc 2 checkpoint. The producer retired the first graphics stream at original 462 when the game entered the cutscene. Its cutscene pose window opened at original 553, but the producer did not rearm the stream until original 1,484, after gameplay resumed. The rearm path requires the gameplay readiness checks, which exclude the cutscene. The compositor submitted zero extra poses in the eligible cutscene window. It kept all 2,999 original submissions in source order, and the game replayed all 6,071 input polls and shut down with zero interpreter fallback. This route needs a fresh graphics snapshot and a cutscene-specific rearm condition before it can retain the earlier verified cutscene rendering through checkpoint restores.

#### Starting a fresh graphics stream inside the pursuit cutscene

The private producer now waits for two consecutive selected originals with usable indexed geometry after the scripted cutscene window opens. It starts a fresh graphics stream from the current scene, holds optional draws at detected camera cuts, and returns to the normal player-and-geometry checks when gameplay resumes. A native fixture covers checkpoint restores, missing geometry, skipped originals, and stage changes.

The hidden Windows runs launched through the staged package on an i5-11400 and an RTX 3060 Ti using Direct3D 11 feature level 10.0. The reconstructed control and candidate shared the same archived runtime sources and the same pinned base timer, pixel-engine and memory-map objects. The two-core candidate used one pose worker at 119.88 Hz. Both three-core runs used two pose workers at 165.003 Hz. All used the SSE2 texture comparison path.

| Run | Original frames kept across the route | Extra cutscene renders | Cutscene submissions/s | Cutscene game speed | Cutscene submission gap p95 | Time to first extra after room return |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Three-core control | 2,976 | 0 | 47.70 | 87.12% | 48.64 ms | 109.11 ms |
| Three-core candidate | 2,981 | 1,365 | 125.59 | 94.85% | 18.00 ms | 224.15 ms |
| Two-core candidate | 2,937 | 703 | 87.45 | 92.33% | 24.85 ms | 200.06 ms |

The three-core candidate armed cutscene capture at original 520 and rearmed gameplay capture at original 1,492. The two-core candidate armed at 508 and 1,476. Neither candidate submitted extra poses on originals flagged by the camera-cut guard. All runs kept every original in source order, matched all 6,071 input polls against the recorded route, and shut down with zero interpreter fallback. Both candidates ran below original game speed across the measured cutscene. The runs establish recovery of extra rendering in this route. Display delivery, audible sync, other cutscenes and sustained game speed remain open. The preview stays out of the baseline package.

#### Isolating the pursuit slowdown on two cores

The two-core Direct3D 11 preview used the same 119.88 Hz schedule, one pose worker and the SSE2 texture comparison path. The source presenter measured guest ticks against host timestamps in bands from the first eligible cutscene original. The lowest speeds consistently fell within the 10–14 guest-second band.

| Trial | First 10 guest seconds | Guest seconds 10–14 | Guest seconds 14–17 | Extra cutscene renders |
| --- | ---: | ---: | ---: | ---: |
| Earlier normal worker priority | 100.00% | 73.13% | 100.00% | 703 |
| Below-normal worker priority | 99.68% | 77.68% | 100.01% | 619 |
| Normal worker priority repeat | 100.00% | 77.66% | 99.94% | 748 |
| Contiguous command copying and inline spans | 98.92% | 78.37% | 100.00% | 699 |
| Detailed per-frame tracing disabled | 99.05% | 77.55% | 100.00% | Unverified |

These single trials show that the slowdown persisted with each change. The traced runs kept all original submissions in source order and suppressed extra renders at flagged camera cuts. With tracing disabled, the compositor omitted per-frame submission records, so only the source timings are comparable. All five runs matched the 6,071 input polls and the game closed with zero interpreter fallback.

The below-normal worker eventually filled the eight-packet writer queue after gameplay resumed. The old preview ended optional capture for the rest of that run. All 2,987 original frames still reached the compositor in order. The preview retains normal worker priority during play.

#### Recovering when the optional graphics queue fills

The private Direct3D 11 producer treats a full writer queue as a stream boundary when the supervisor can prepare a replacement stream. It drains the accepted packet prefix and leaves the next packet to a fresh graphics snapshot. Capture waits for at least 800 ms of guest time at 98% speed or better before rearming. Restoring a state resets that measurement. Failures unrelated to a full queue still close the affected stream.

A native two-core replay held the writer for 250 ms during post-cutscene gameplay. The eight-packet queue filled at original 1,610. The writer completed its 129 accepted packets, and the same worker loaded the next snapshot at original 1,661, 835.49 ms later. The compositor submitted the first new extra render at original 1,663, 916.61 ms after the queue filled, and another 1,035 afterward. No extra renders appeared between the old stream's last eligible original and the new snapshot. The game preserved all 2,976 originals and 6,071 input polls, and native shutdown reported zero interpreter fallback. This checks a forced full queue with hidden output. Sustained pressure, other renderers and monitor delivery still need validation.

The same binary repeated the 250 ms stall with recovery disabled. The queue filled at the same packet and capture stopped for the rest of the route. The compositor still kept all 2,958 originals in order, the game matched all 6,071 input polls, and native shutdown reported zero interpreter fallback. The timing slowdown during the cutscene is a separate open issue.

#### Pausing optional capture during the pursuit cutscene

The two-core Direct3D 11 preview replayed the same hidden 119.88 Hz route with only original-frame capture and the compositor active. The same producer binary ran the full optional capture and pose-rendering workload in a follow-up. Both used the original 486 MHz clock and the same source guest ticks for comparison. Original-frame capture held 100.02% game speed in the four-second slowdown window. The full pipeline reached 80.14% there. The difference isolates the extra pipeline's cost as a group. It leaves the relative cost of command recording, packet publishing and pose rendering open.

An opt-in build also retired the cutscene's graphics stream when the existing game-speed guard held extra output. It drained the accepted packets, waited for the guard to recover, and rearmed only with an eligible scene and valid indexed geometry. The comparison covers a matched 17 guest seconds beginning four seconds after cutscene entry. All runs kept every original in order, matched all 6,071 input polls, and shut down with zero interpreter fallback.

| Trial | Game speed over 17 guest seconds | Game speed during seconds 10–14 | Extra renders over 17 guest seconds |
| --- | ---: | ---: | ---: |
| Original-frame capture only | 100.00% | 100.02% | 0 |
| Full pipeline | 93.21% | 80.14% | 717 |
| Pause capture under pressure | 96.70% | 92.01% | 675 |
| Full pipeline repeat on the pause-capable build | 84.14% | 72.70% | 395 |
| Pause with longer retry delays under repeated pressure | 97.19% | 92.64% | 730 |
| Pause without longer retry delays on the same build | 97.53% | 90.27% | 740 |

The first pause trial retired three streams inside the cutscene. One resumed at original 1,180 and fell under pressure again nine originals later. The follow-up doubles the minimum wait after a quick recurrence, from 0.8 guest seconds up to 3.2, and resets it on a stage change or restore. The two successive restarts with the longer delays waited 0.93 and 1.62 guest seconds. The native fixture covers the delay cap and the reset after an extended stable interval. The additional delay changed retry timing, and the paired replay had similar overall speed with either policy. Normal speed through the full cutscene, audible sync, and validation across more hardware remain open. The Windows release candidate keeps its original timing and renderer path.

#### Restoring the cutscene capture retry delay

The combined preview retired the optional capture stream when the game-speed guard reported pressure. Its restart path had dropped the existing cutscene retry delay. Across five archived OpenGL replays, three of ten observed pressure-to-rearm intervals ended earlier than the configured backoff would have allowed for those retirements. All three waited about 0.817 guest seconds, while the repeated-pressure policy required 1.6 or 3.2 seconds. The restored path records cutscene pressure in the existing transition state and checks that delay before opening a fresh capture. The sustained-speed and indexed-geometry guards still apply.

Two opposite-order native Windows pairs used the same private binary, two i5-11400 cores, Direct3D 11, one pose worker and hidden output scheduled at 119.88 Hz. Each comparison covers 17 matching guest seconds after cutscene entry. The four-second sample is the slow section from seconds 10 through 14 in that interval.

| Pair and policy | Game speed over 17 seconds | Game speed in slow four seconds | Submissions per host second over 17 seconds | Extra renders in slow four seconds |
| --- | ---: | ---: | ---: | ---: |
| First pair, retry delay off | 97.44% | 94.12% | 94.69 | 50 |
| First pair, retry delay on | 99.30% | 98.82% | 95.74 | 33 |
| Reverse pair, retry delay on | 98.82% | 95.18% | 97.19 | 44 |
| Reverse pair, retry delay off | 97.03% | 89.67% | 87.73 | 40 |

The delayed runs retired capture once and twice inside the cutscene. The run with two retirements waited 0.984 and 1.668 guest seconds, meeting the 0.8- and 1.6-second minimums. All 1,889 shared cutscene pictures matched across the pairs. In the full replays, 5,761 of 5,764 paired original pictures matched. Every run preserved its original submission order and all 6,071 controller polls, captured 4,400 Windows loopback audio packets with zero discontinuities and zero valid timestamp gaps over 2 ms, and shut down with zero ordinary interpreter fallback.

The observed restart times in both controls also exceeded the corresponding calculated minimums. This limits attribution of the speed difference to the retry delay.

A separate native replay used the OpenGL producer, all 12 logical processors, and two pose workers at 165.003 Hz. The second cutscene restart waited 1.618 guest seconds after pressure at original 1,221. The earlier OpenGL draw probe had recorded 0.817 seconds after the same retirement. All 3,029 shared original pictures, including the 1,018 cutscene pictures, matched the previous OpenGL replay.

During the 6.50-second visible window after the return to gameplay, the compositor submitted 386 original pictures and 678 supplemental renders, for 163.64 submissions per host second at 98.93% original game speed. The earlier four-second cutscene slowdown sample ran at 94.02% speed. The replay preserved all 3,031 source originals and 6,071 controller polls, and recorded zero ordinary interpreter fallback, zero Windows audio discontinuities, and zero valid timestamp gaps over 2 ms. Longer visible tests, Vulkan, and representative older hardware remain open.

#### Transferring the live stream's first graphics packet

The current pursuit replay uses direct live recording. At each new stream, the producer cloned the first recorded frame and graphics state into a separate file object for the writer. The private preview now transfers ownership after the writer accepts an eligible live stream. The existing copy path supplies a local recording when a completion callback needs one.

An audit on two i5-11400 cores used Direct3D 11, one pose worker and hidden output at 119.88 Hz. The writer compared the six transferred bootstraps against full clones. The register state, texture memory, command bytes and ordered memory updates matched in all six. Those files contained 38.10 MiB of graphics data. Creating the reference copies took 3.02 ms at the median and reached 4.86 ms for the largest sampled copy.

With the reference copies disabled, five eligible streams handed off 20.53 MiB without cloning. One stream used the file-copy path. The replay matched all 997 shared cutscene images against the earlier copy-path run and 2,916 of 2,917 original pictures overall. The single difference came during startup. The audit and the normal transfer run each preserved their original submission order, matched all 6,071 controller polls, and shut down with zero ordinary interpreter fallback and zero Windows loopback audio discontinuities. These results measure the work removed at stream startup. Steady-state performance and a visible high-refresh replay still need separate comparisons.

#### Moving the first live command packet into the shared ring

The producer still copied the first frame's FIFO commands and memory updates into the bootstrap file before transferring it. For live shared-memory streams without a local recording callback, the private preview keeps only the first frame's FIFO addresses in the bootstrap. The writer takes ownership of the command payload when it accepts the stream and writes it to the existing shared ring. Local recordings and disk-backed streams keep the complete first frame in their bootstrap file.

On two i5-11400 cores, the Direct3D 11 preview matched all six transferred packets against reference copies. The comparison covered 19.53 MiB of command and update data. The reference copies took 0.50 ms at the median and 4.03 ms for the largest sample. The audit run delivered all 3,013 original frames in order. Its final graphics worker consumed one fewer packet than the wrapper expected at shutdown, so the wrapper reported a failure.

With the reference copies disabled, the repeat passed the worker's shutdown check. It moved 25.07 MiB across five starts without copying the frame payload and used the existing local-recording path once. It submitted all 2,988 original frames in order and matched all 997 shared cutscene pictures against the preceding ownership-transfer preview. Of 2,913 original pictures at matched guest timestamps, one startup picture differed. Both runs matched all 6,071 controller polls and completed native execution with zero ordinary interpreter fallback and no Windows loopback audio discontinuities. The tests used hidden 119.88 Hz output and measure startup work removed. The audit shutdown discrepancy and visible pacing at 165 Hz remain open.

#### Verifying the final shared command packets

The shutdown test now reads the shared ring after the producer and workers exit. It compares the highest published packet tag and each worker's retirement cursor with the writer's accepted and published totals. The original-image trace retains its own exact sequence check. This gives each worker an expected count from the stream it actually reads.

The two-core Direct3D 11 audit published all 1,475 accepted packets in the final stream. Its worker retired all 1,475 packets. With the audit copies disabled, the OpenGL producer replay used all six i5-11400 cores, two Direct3D 11 pose workers and hidden output scheduled at 165.003 Hz. It published all 1,517 accepted packets, and both workers retired all 1,517. The earlier one-packet difference did not recur. The archived run had no independent publication count, so its cause remains unverified.

Direct3D 11 submitted all 2,960 originals in order. OpenGL submitted all 3,006 originals. Six guest seconds of post-cutscene gameplay in the OpenGL run produced 156.35 submissions per host second, with 585 supplemental scene renders at 100.00% original game speed. Both runs matched all 6,071 controller polls, had zero ordinary interpreter fallback and recorded no Windows loopback audio discontinuities or valid timestamp gaps over 2 ms. These runs measured compositor submissions with hidden output.

#### Checking fullscreen pacing with the direct first-packet handoff

The OpenGL producer and two Direct3D 11 pose workers replayed the pursuit at 1× on the primary 2,560 × 1,440 display at 165.003 Hz. The guard opened the fullscreen test window without taking focus and hid it after 6.50 seconds. Windows Graphics Capture recovered 821 of 828 submission markers over a 6.17-second interval. The central crop changed 132.91 times/s. All 453 captured supplemental crops with both neighboring originals available differed from both. The compositor submitted 132.90 frames/s during the full visible window, with 487 supplemental renders and 99.33% original game speed.

A repeat with the window visible and Windows Graphics Capture disabled submitted 153.50 frames/s over 6.50 seconds. It submitted 616 new supplemental renders at 100.01% original game speed. Over the same guest tick range, the capture run held 76 supplemental slots for guest speed and reduced the optional budget for 27 slots. Neither hold occurred in the repeat. The respective 95th-percentile original present calls took 1.59 and 1.44 ms. The runs had different stream restart timing before the sample and do not establish the capture tool's exact performance cost. Picture-change counts apply to the captured run.

The captured replay preserved all 2,998 original submissions, and the repeat preserved all 3,005. Both workers retired every published packet in the final stream, 1,505 in the captured run and 1,512 in the repeat. Each replay matched all 6,071 controller polls, recorded no Windows audio discontinuities or valid timestamp gaps over 2 ms, and shut down with zero ordinary interpreter fallback. Both used the original game clock. These checks cover post-cutscene gameplay on the local monitor. Longer visible gameplay, real-time cutscene pacing and representative older hardware remain open.

#### Measuring fullscreen motion inside the pursuit cutscene

The buffer-reuse preview opened two guarded 6.50-second fullscreen windows during the real-time pursuit cutscene on the primary 2,560 × 1,440, 165.003 Hz display. Both runs used the OpenGL producer and two Direct3D 11 pose workers. Windows Graphics Capture recovered 521 of 528 markers over 6.20 seconds. The central crop changed 75.65 times/s, with a 54.24 ms p95 interval and a 90.91 ms maximum. Of 239 captured supplemental renders with both neighboring originals available, 216 had a different crop from both. That window submitted 88.15 images/s, with 280 supplemental renders at 98.80% original speed. The repeat without the capture tool submitted 83.53 images/s, with 259 supplemental renders at 96.39% original speed. The lower output persisted without the capture tool.

Across the same 6.24 guest seconds, both runs produced 283 original images. Three archival original-only Direct3D 11 runs produced 283–284 images over those ticks. They contained 38–43 original-image gaps of at least 50 ms. The 165 Hz preview encountered comparable gaps even though its original-image present call was under 1.17 ms at p95 in each run. The compositor withheld supplemental output at every flagged camera cut. The replays kept all 3,015 and 3,016 original images in order, matched all 6,071 input polls per run and drained both pose workers. Native shutdown reported zero ordinary interpreter fallback, and Windows audio had no discontinuities or valid timestamp gaps over 2 ms.

The preview's 50.00 ms guest-gap cutoff excludes three normal NTSC fields, which take exactly 24,324,300 guest ticks or 50.05 ms. Within the matched visible window, 28 of the 30 gap holds in the captured run and all 36 in the uncaptured repeat were at that three-field boundary. The shared timing rule has a camera-guarded NTSC option that admits exactly three fields. A native fixture verified the exact boundary, the next guest tick, four-field rejection and the existing combat limit.

Two follow-up Windows replays used the same rebuilt worker and compositor, OpenGL producer, two Direct3D 11 pose workers and 165.003 Hz display. They differed in which gap limit they requested. In the shared 6.34 guest seconds, the 50.00 ms run logged 30 optional slot holds at the three-field boundary. The three-field run logged zero at that boundary. Combat-state checks, repeated originals, reduced pose budgets and retired GPU slots still held back optional output. Neither replay submitted an extra render across a three-field or longer interval or across a camera cut flagged in that run.

Across the two fullscreen windows, submissions rose from 88.07 to 104.61 images/s, while captured crop changes moved from 76.29 to 76.61/s and game speed from 98.70% to 97.92%. The replays matched 123 of 284 original picture checksums at shared guest ticks. The three-field run matched 274 of 282 originals against the earlier captured run in the same window. Its eight mismatches clustered around a flagged camera cut. The different original pictures and the lack of any new three-field submissions leave the effect of the cutoff on visible motion unverified. Each new replay preserved its own original submissions in order, matched all 6,071 controller polls, drained both workers and shut down with zero ordinary interpreter fallback. Windows audio recorded no discontinuities or valid timestamp gaps over 2 ms.

##### Recovering a missed render before the next original

In the archived three-field replay, the workers published eight eligible later poses after their planned slot and before the last free refresh. The Windows preview now has an opt-in retry for the later pose after a missed slot in a camera-guarded, three-field interval. It waits at most until the preceding refresh, keeps the original's target, and uses a nonblocking supplemental present. The pre-submit guard drops the pose if the remaining time is too short. The native refresh-grid fixture checks the available slot, a missed retry deadline and the minimum spacing before the next original.

Two new fullscreen replays used the same compositor build with the retry enabled or disabled. Cutscene entry occurred three guest fields apart. Aligning to that recorded event matched 274 of 277 original picture checksums over 6.24 guest seconds and all three flagged camera cuts. Only the enabled replay drew across eligible three-field intervals. It tried 16 times and submitted two supplemental renders. Windows Graphics Capture saw both, and each central crop differed from both of its neighboring original crops. Both neighbors also matched their corresponding pictures in the control. The next originals began 64 µs and 268 µs after their scheduled targets. The smallest lead from supplemental submission to the original target was 3.55 ms. Capture timestamps placed each supplemental picture 6.061 ms before its next original, one refresh at the measured display rate.

The enabled window recorded 73.48 crop changes/s and 84.75 submissions/s at 96.83% original game speed. The control recorded 72.59 crop changes/s and 83.99 submissions/s at 96.55% speed. These windows establish that the retry can produce a visible new frame and preserve the original's display slot in this cutscene. Wider performance coverage remains open. Each replay preserved its own original submissions, matched all 6,071 controller polls, drained both workers and shut down with zero ordinary interpreter fallback. Windows audio recorded zero discontinuities or valid timestamp gaps over 2 ms.

##### Restoring the deadline timer for a retry

In the archived retry replay, fifteen of the sixteen later poses were published by the retry deadline. Thirteen reached the final submission check after the guard could safely accept them. An instrumented repeat measured up to 20 µs per DXGI statistics poll during retries. The compositor retained the missed-slot state from the first attempt and used its frame event wait even after it had scheduled a new slot. The private preview now keeps that state for the miss counter and uses the high-resolution timer for the retry's own deadline.

Two Windows replays used the same compositor binary and renderer setup with the wait strategy switched. Each retried the same 14 intervals with matching original picture checksums at those ticks. The frame-event wait showed three supplemental renders. The deadline timer showed twelve, and all twelve captured crops differed from both adjacent originals. The median retry wait ended 10.24 ms after the scheduled slot with the frame event and 8 µs after it with the deadline timer. The two remaining timer attempts had no pose ready in time.

The next original submission began 49–341 µs after its scheduled target in the twelve successful timer retries. The monitor capture saw the next original one refresh later ten times and two refreshes later twice. Over the full matched cutscene window, the pair agreed on 133 of 273 original picture checksums and all three shared camera cuts. The timer window averaged 77.43 crop changes/s at 98.71% original speed. The frame-event control averaged 70.60 at 93.58%. An earlier instrumented frame-event run reached 82.50 at 99.59%. These differences leave the whole-cutscene speed and smoothness gain unverified. Both paired runs submitted their originals in order, matched all 6,071 controller polls, drained both workers and shut down with zero ordinary interpreter fallback or Windows audio discontinuities.

##### Testing the single-worker retry and transition guards

The private compositor now gives the last supplemental lane the retry opportunity. On the single-worker path, that lane holds the midpoint pose. The compositor checks once more for the pose at its assigned slot before scheduling a retry. The native refresh-grid fixture verifies the extra opportunity in a three-field interval at 119.88 Hz and the lack of a spare slot after the midpoint in a two-refresh interval.

An offscreen Direct3D 11 feature-level 10.0 WARP fixture published synthetic originals and withheld one supplemental pose until the compositor scheduled its retry. With the retry enabled, 119.88 Hz recovered the midpoint, and 143.856 and 165.003 Hz recovered the later pose. At 59.94 Hz the assigned pose already occupied the final available slot, so the retry stayed idle. Each rate was paired with its control for backward, equal-tick and forward state restores. All 240 paired original images, guest ticks and refresh slots matched. Camera cuts, room changes, explicit restores and four-field gaps suppressed the extra renders.

Six more 119.88 Hz pairs repeated the three restore directions. Three used the RTX 3060 Ti at feature level 10.0 with the high-resolution timer. Three used WARP with the Windows one-millisecond timer fallback. Each retry run recovered one midpoint and matched all twenty original checksums, guest ticks and refresh slots with its control. These checks exercised the native compositor on synthetic inputs. A live 119.88 Hz gameplay replay, monitor delivery at that rate and older physical hardware remain open.

##### Replaying gameplay with one worker at 119.88 Hz

A native Windows pursuit pair used the 119.88 Hz offscreen timer, an OpenGL producer and one Direct3D 11 pose worker. The lab i5-11400 was limited to two logical processors on separate physical cores. The enabled run recovered two of six attempted midpoints during the cutscene. The recovered frames began 8.00 and 8.27 ms before the scheduled originals. Their next originals began 104 and 49 µs after their targets. The same-binary control submitted no supplemental frames in those two three-field intervals, and both original pictures bracketing each interval matched.

Over 6.97 guest seconds of the cutscene, the retry run submitted 328 originals and 223 supplemental frames at 96.39% original game speed. The control submitted 327 originals and 147 supplemental frames at 84.77%. Only 125 of 317 originals matched at aligned ticks across that wider window, so the speed difference cannot be attributed to the retry. In the six-second sample after returning to gameplay, the two runs submitted 111.22 and 108.56 frames/s at roughly 100% game speed. These are offscreen submissions.

Three other attempts missed the final slot because the worker published the pose 1.61–5.65 ms late. The worker withheld the remaining pose under the published refresh budget after a 93.28 ms source interval spanning 50.05 ms of guest time. The compositor still attempted that pose. It now honors the published late-interval hold before waiting for the worker. In offscreen fixture pairs at 119.88 and 165.003 Hz, the control drew one and two deliberately supplied poses during an interval the producer had marked to hold. The updated compositor withheld them, resumed optional output on the next original, and matched all twenty original hashes, ticks and slots in each pair.

The Windows game replays preserved all 2,993 and 2,995 selected originals in source order, held optional draws at flagged camera cuts, room changes and the state restore, and matched all 6,071 recorded controller polls. Each worker drained its final command stream. Windows loopback showed zero discontinuities and zero valid timestamp gaps over 2 ms. Both runtimes shut down with zero ordinary interpreter fallback. Visible delivery at 119.88 Hz and testing on representative older hardware remain open.

##### Retaining the copy-time texture through packet completion

A Direct3D 11 worker probe traced 18 rejected duplicate texture offers in nine three-copy packets during a 119.88 Hz offscreen pursuit replay. The first shared offer for each packet succeeded. The two subsequent offers were rejected because they reused its sequence, and CPU readback supplied the published image in all nine cases. The compositor drew three of those images.

Looking up the XFB again at packet completion produced zero shared publications out of 2,119. The next private build retained the direct texture at the copy itself and published it after packet completion when all copies agreed on address, dimensions and stride. A compiled fixture checked that the handoff used the last retained texture after the cache value changed, kept the CPU fallback when targets differed or sharing failed, and cleared pending state at the next packet.

In the retained-texture replay, all eight same-target three-copy packets published shared textures. One reached the offscreen compositor before its deadline. All 27 mixed-target packets used CPU fallback. Across the run, 1,977 of 2,004 worker publications shared a texture. All 2,968 original submissions retained their source order and guest timestamps, the worker drained its final 1,483 packets, and all 6,071 input polls matched. Windows loopback recorded zero discontinuities or valid timestamp gaps over 2 ms. Native shutdown reported zero ordinary interpreter fallback.

The six-second post-cutscene sample submitted 89.80 frames/s at 98.42% original game speed with retained textures. The earlier diagnostic submitted 109.93 at 99.88%. These runs had different capture restarts and original frame counts. The test demonstrates a GPU path for the matching copies. Its whole-route performance and image parity still need a controlled comparison before adopting the transfer policy.

##### Limiting deferred copies to matching multi-copy packets

The private Windows preview records the number of XFB copy commands for each stream packet. It defers offers only for packets with more than one copy and matching stream sequence metadata. Single-copy packets continue through the existing Direct3D 11 handoff. A same-binary control records the same counts and uses the previous transfer path. Both runs used the 119.88 Hz offscreen schedule, an OpenGL producer and one Direct3D 11 worker, with two logical processors on separate i5-11400 cores and an RTX 3060 Ti.

The selective run shared a GPU texture for all seven same-target triple copies and used CPU readback for all ten mixed-target packets. The control published through CPU readback at the seven matched cutscene intervals and had the same original picture at each. Five control poses and two selective poses reached the offscreen compositor before their deadlines. Median time from original submission to worker publication at those seven intervals was 25.47 ms for the control and 28.70 ms for the selective run.

The six-second post-cutscene sample delivered 109.39 offscreen submissions/s in the control and 112.04 in the selective run, both at about 100% original game speed. The wider cutscene comparison matched 851 of 1,007 original picture checksums. Capture restarts differed between the runs. Both preserved their originals in order, matched all 6,071 controller polls, drained their worker command streams and shut down with zero ordinary interpreter fallback or Windows audio discontinuity flags. Windows loopback reported one timestamp gap above 2 ms in the control and two in the selective run. The selective path remains experimental because fewer matching cutscene poses met their deadlines.

The next private worker build looks up the texture only when it processes the packet's expected final copy and all targets have matched. A compiled fixture exercised the worker methods and verified one lookup for a matching triple, zero for mixed or incomplete packets, and CPU fallback when an extra copy or a failed offer prevents sharing. Reset also clears a pending packet.

The follow-up replay shared all six same-target packets and used CPU fallback for all 36 mixed-target packets. Two of the six GPU poses met their offscreen deadlines. The earlier control had CPU publications and matching original pictures at two of those six intervals. Each run drew one pose over those two intervals. Median publication time across the two fell from 30.30 to 26.46 ms in the follow-up. The six-second post-cutscene sample reached 116.06 offscreen submissions/s at 100.00% original game speed. The replay preserved all 3,003 originals, drained the final 1,514 packets and matched all 6,071 input polls. It recorded zero ordinary interpreter fallback, audio discontinuities or valid loopback timestamp gaps above 2 ms. The sample of two matched intervals and the different capture restarts leave the deadline benefit unverified.

##### Measuring command replay before the final copy

The private worker records when it starts the packet, reaches each copy, completes the texture lookup and offers the texture. It emits the report after handing off the display marker. The 119.88 Hz offscreen pursuit replay reached 47 multi-copy packets. All four packets with matching targets shared textures, and three met their pose deadlines. The remaining 43 took the CPU path.

For the four shared packets, a median 13.73 ms elapsed between starting command replay and reaching the final copy, with a range of 12.68–14.35 ms. The median final texture lookup took 19 µs, the remaining commands took 745 µs and the shared texture offer took 316 µs. The worker registered the one omitted texture 16.59 ms before its original. That interval had no late-slot retry. In the earlier replay, three omitted poses in eligible intervals registered their images 1.10–6.03 ms after their final slot, and each registered before its original. These timings place most of the elapsed time before the final texture lookup and show that the slot rules also affect delivery.

The instrumented replay preserved all 2,936 originals and 6,071 controller polls, drained all 1,451 packets in its final stream and used zero ordinary interpreter fallback. Windows audio recorded no discontinuity flags and one valid timestamp gap above 2 ms. The six-second post-cutscene sample submitted 100.95 offscreen frames/s at 100.21% original game speed. This diagnostic run started different capture segments than the earlier replay and does not establish a throughput change.

Across four archived 119.88 Hz traces, all 30 packets that reached a final texture lookup began replay at least 4.81 ms before the refresh preceding their original's target. Thirteen had prepared their texture or CPU fallback after that refresh time. This uses the scheduled original target and one refresh interval as a common reference. It places those misses after replay begins, where a guard that checks only for expiry when the worker starts the packet would leave the late work in place.

##### Reusing rotation and scale for matching joint bases

The private pose worker can retain two matrix decompositions per joint. The key matches all nine rotation and scale words bit for bit. The worker reads each transform's translation from its current matrix and keeps the existing finite-value, history-age and discontinuity checks. Changing a model's asset or joint count or clearing its pose history also clears the cached decompositions.

A compiled Windows fixture compared 20,007 cached and uncached results bit for bit, including translated matrices, mirrored scales and a rejected singular basis. Four optimized runs over the same synthetic joint track produced matching checksums. The decomposition loop took 6.24–7.07 ms with the previous path and 3.63–3.86 ms with the cache.

A same-binary native pair used the 119.88 Hz offscreen pursuit schedule, an OpenGL producer and one Direct3D 11 pose worker on two i5-11400 cores. The cache reused 1,058,827 of 2,016,606 decompositions, including 187,477 of 383,562 during the cutscene. The replays matched 956 of 1,010 cutscene original pictures at aligned guest ticks. The control encountered 13 cutscene packets with a final texture lookup, and the cache encountered seven. Their median times from starting replay to reaching the final copy were 11.84 and 15.55 ms, respectively. The two runs had no matched final-copy samples at shared guest ticks with identical original pictures.

The control and cache submitted 114.09 and 104.94 offscreen frames/s during the six-second post-cutscene sample at 100.03% and 99.57% original game speed. Each replay preserved all of its originals in order, matched all 6,071 controller polls, drained its final command stream and shut down with zero ordinary interpreter fallback. Windows audio recorded zero discontinuity flags and zero valid timestamp gaps above 2 ms in both. The cache saves decomposition work. A repeatable gain in gameplay or cutscene delivery remains unverified.

##### Sharing one decomposition within a pose solve

A second private worker skips the second decomposition when the two matrices have bit-identical rotation and scale words. It retains no cached matrix across poses. Translation still comes from the two original transforms. An optimized Windows fixture compared 196,608 complete solves across four pose modes and three fractions. Every output and diagnostic counter matched the previous implementation, and the shortcut avoided 126,045 decompositions. The fixture included mirrored and singular bases, nonfinite values, and large translation jumps.

In a same-binary 119.88 Hz offscreen pursuit pair, the shortcut avoided 51,674 of 1,966,636 decompositions. It found zero eligible pairs in the measured cutscene. The capture streams rearmed at different boundaries, and only one of 926 cutscene originals matched at the same absolute guest tick. Aligning the room-entry markers matched two of 932. The comparisons confirm that the two runs cannot establish cutscene picture parity or a cutscene speed gain. Testing the workers with the same captured packets would give them identical scene input.

The six-second post-cutscene samples submitted 111.23 frames/s with the shortcut disabled and 111.22 with it enabled. Both held approximately 100% original game speed, preserved all original submissions in order, matched all 6,071 controller polls, drained their final command streams and shut down with zero ordinary interpreter fallback. Windows audio recorded zero discontinuity flags in both, with zero valid timestamp gaps above 2 ms in the control and one with the shortcut enabled. The shortcut remains experimental.

##### Applying the shortcut to shared command packets

Two offscreen Windows pursuit runs sent one OpenGL producer's captured commands to two Direct3D 11 workers at the same fixed half-frame pose. The workers used CPU pose readback, shared three i5-11400 cores with the producer, and targeted 119.88 Hz. Packet positions and input hashes matched for all 2,489 packets in the first run and all 2,410 in the repeat. The workers produced identical output hashes for all 2,292 and 2,223 common pose images, including all 736 and 654 common cutscene images.

The shortcut skipped 52,487 and 51,945 decompositions during the two runs. Neither run found an eligible cutscene pair. With the shortcut on the second worker, median command replay time was 4.42 ms for that worker and 5.10 ms for the first worker across the 736 matched cutscene images. Switching the shortcut to the first worker yielded 4.48 ms for that worker and 4.19 ms for the second across the 654 matched images. The timing advantage remained with the second worker. These comparisons verify picture parity on identical inputs and leave a repeatable timing gain unverified.

Both runs preserved all original submissions in order, matched all 6,071 controller polls, drained both command streams and shut down with zero ordinary interpreter fallback. Windows audio recorded zero discontinuity flags or valid timestamp gaps above 2 ms in either run.

##### Comparing the basis cache on identical packets

Two more runs used the same shared-packet setup with the multi-frame basis cache enabled on one worker. Both workers received matching packet positions and input hashes for all 2,468 packets in the first run and all 2,477 in the second. All 2,243 and 2,263 common pose images matched. The workers switched cache assignments between runs. Each worker measured its own CPU cycles during command replay as well as elapsed time. [Windows thread cycle counter](https://learn.microsoft.com/en-us/windows/win32/api/realtimeapiset/nf-realtimeapiset-querythreadcycletime)

| Cache worker | Avoided cutscene decompositions | Matched cutscene packets with a rendered result | Median paired change in replay time | Median paired change in CPU cycles |
| --- | ---: | ---: | ---: | ---: |
| Second | 175,656 of 358,778 | 740 | −782 µs | −0.68% |
| First | 163,342 of 334,146 | 699 | +897 µs | +23.00% |

Outside the cutscene, the median paired changes in replay time were −1,186 µs and +140.5 µs. The corresponding cycle changes were −2.82% and +0.96%. The cache avoided nearly half of the cutscene decompositions in both runs. The quicker elapsed replay remained with the second worker, and a repeatable reduction in CPU cycles remains unverified.

The runs kept all 2,950 and 2,995 original submissions in order, matched all 6,071 controller polls, drained both workers and shut down with zero ordinary interpreter fallback. Both Windows loopback streams had zero discontinuity flags or valid timestamp gaps above 2 ms. The cache remains experimental.

##### Skipping the offscreen Direct3D worker's immediate present

The Direct3D 11 pose worker already prepares its framebuffer for a separate compositor. A private trial skipped the worker's own immediate present on eligible offscreen replay copies while keeping framebuffer writes and the compositor handoff. The trial moved between workers in two 119.88 Hz pairs. Both workers read identical command payloads on all 2,361 and 2,312 shared packets. All 2,185 and 2,104 common pose images matched.

The trial skipped 663 and 596 immediate-present calls during the cutscene. The paired median cycle counts fell by 0.41% and 0.93%, while elapsed replay increased by 163 and 58 µs. Outside the cutscene, cycle counts were within 0.07% and elapsed replay changed by +718 and −149 µs. The preview retains the current present path.

Both replays kept every original in order, matched all 6,071 controller polls, drained their final command streams and shut down with zero ordinary interpreter fallback. Windows loopback reported zero discontinuity flags. The second run recorded one valid timestamp gap above 2 ms.

##### Timing framebuffer copies and readback in the pose worker

The standard Direct3D 11 path timed EFB copies to textures, framebuffer copies, CPU readback flushes and immediate presents inside replay. Both workers read identical data on all 2,485 shared packets and matched all 2,258 common pose images. They used the same fixed midpoint and 119.88 Hz offscreen schedule.

| Matched cutscene packets | Packets | Median replay time | Median framebuffer copy time | Median CPU readback flush time | Median immediate present time |
| --- | ---: | ---: | ---: | ---: | ---: |
| One framebuffer copy | 710 | 4.23 ms | 0.34 ms | 0.86 ms | 23 µs |
| Multiple framebuffer copies | 33 | 3.45 ms | 0.58 ms | 1.22 ms | 49 µs |
| Slowest tenth | 75 | 7.84 ms | 0.86 ms | 1.62 ms | 28 µs |

Each row reports the median of each phase across matched packet measurements. The phases leave other command processing unassigned. CPU readback took considerably more time than the worker presenter in all three groups. The replay kept all 2,982 originals in order, matched all 6,071 controller polls and shut down with zero ordinary interpreter fallback.

##### Batching CPU readbacks across cutscene copies

The private offscreen Direct3D 11 worker tried deferring CPU readback on packets that reported multiple framebuffer copies. It flushed pending writes before applying a recorded RAM update and again before publishing the pose. Two opposite worker assignments matched all 4,829 shared command packets and all 4,499 common pose images.

| Worker with batching | Matched cutscene packets that deferred a readback | Deferred readbacks | Median paired change in measured flush time | Median paired change in total replay time |
| --- | ---: | ---: | ---: | ---: |
| Second | 37 | 83 | −1.40 ms | +67 µs |
| First | 17 | 34 | −1.26 ms | −100 µs |

Median paired CPU cycles fell by 0.95% and 1.77%. The second replay began capturing later and another graphics test overlapped its warmup. The collector initially selected a return marker from before the measured cutscene in that run. Selecting the return after the cut recovered the 17 matched samples from the retained logs. Both runs kept their 3,005 and 6,057 originals in source order, matched all 6,071 controller polls and shut down with zero ordinary interpreter fallback. The first reported one valid audio timestamp gap over 2 ms and the second reported zero. The readback-only savings did not produce a repeatable reduction in total replay time, so the preview keeps the existing path.

##### Timing draw and state commands in matched packets

A private 119.88 Hz offscreen replay timed draws, indexed transforms, framebuffer-copy commands and other raster-register writes in one of every eight packets. Both Direct3D 11 workers used a fixed half-frame pose and received the same data in all 2,497 shared command packets. All 2,307 common pose images matched.

| Sample | Packets | Median replay | Draws | Indexed transforms | Framebuffer-copy commands | Other raster-register writes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cutscene | 98 | 4.81 ms | 0.39 ms | 0.90 ms | 1.53 ms | 0.78 ms |
| Slowest cutscene tenth | 10 | 8.43 ms | 0.71 ms | 2.17 ms | 2.80 ms | 1.29 ms |
| Outside the cutscene | 190 | 6.05 ms | 0.61 ms | 1.25 ms | 1.47 ms | 1.08 ms |

Each column reports its own median. The framebuffer-copy interval includes the CPU readbacks measured above, and the indexed transform interval includes any draw flushes it triggers. The timers add overhead to this single replay and leave part of the command processing unassigned. Both worker streams drained, all 6,071 controller polls matched, and the game shut down with zero ordinary interpreter fallback.

##### Clearing cached poses on first use

The private worker tried invalidating all cached poses at a display copy with a generation change. A joint initializes its cached pose and normals on its next use. A compiled Windows fixture passed the dense and generation-based paths, including same-fraction reuse, conflicting input, a new pose fraction, a copy boundary and generation rollover.

Two 119.88 Hz offscreen replays assigned the trial to opposite Direct3D 11 workers. Both workers received the same input in all 4,941 shared packets and matched all 4,558 common pose images. The workers used the same half-frame pose and CPU readback. This test disabled the command timers from the preceding section.

| Trial worker | Matched cutscene packets with a rendered result | Joint slots invalidated at copy boundaries | Median paired change in CPU cycles | Median paired change in replay time |
| --- | ---: | ---: | ---: | ---: |
| Second | 675 | 750,280 | −1.02% | +57 µs |
| First | 753 | 852,595 | −0.24% | +453 µs |

The trial replaced the corresponding full resets of those slots. In the slowest tenth, selected by the sum of the two workers' replay times, the median paired elapsed change was −777 µs and +1,993 µs, respectively. The preview keeps its existing reset path because the trial increased median elapsed replay in both comparisons. Both replays preserved their 3,000 and 3,003 original submissions in order, matched all 6,071 controller polls, drained both command streams and shut down with zero ordinary interpreter fallback. Windows loopback flagged zero discontinuities and recorded one valid timestamp gap over 2 ms across the two replays.

##### Dropping the payload after its display slot closes

The shared display mapping records the last slot the compositor released for each pose worker. A compiled Windows fixture opened the mapping through separate producer and consumer handles. It verified that the release includes the named slot, leaves the next slot eligible, never goes backward and applies only to the requested lane.

An initial worker trial used that cursor before command replay to omit the pose solve for a retired slot. Both Direct3D 11 workers consumed identical input in all 4,553 shared command packets across two offscreen pursuit runs. The trial suppressed 73 retired poses, and 73 other shared pose images differed after the change. Both runs kept their originals in source order, matched all 6,071 controller polls and shut down normally with zero ordinary interpreter fallback. The preview keeps solving poses while replaying graphics commands so later images retain the original replay state.

The follow-up finishes the regular graphics replay, copy resolution and readback. It checks the same cursor immediately before copying the resulting CPU image into the display mapping. If that slot has already been released, it clears its local capture record and leaves the shared payload unpublished.

Two native 119.88 Hz offscreen pursuit runs switched the trial between the two Direct3D 11 workers. The workers used identical command packets, the same half-frame pose and CPU transfer. The OpenGL producer and both workers shared three physical i5-11400 cores.

| Trial worker | Matched packets | Matching pose pictures | Skipped payloads | Skipped CPU copies | Median paired change in replay cycles |
| --- | ---: | ---: | ---: | ---: | ---: |
| Second | 2,439 | 2,188 | 55 | 24.1 MiB | −0.29% |
| First | 2,455 | 2,153 | 116 | 50.8 MiB | +0.71% |

Every picture published by both workers matched. That includes 96 matching pictures immediately after a skipped payload. The compositor selected none of the 171 skipped images. Thirty-three skips occurred in the cutscene. Median paired elapsed replay changed by −395 µs and +774 µs, respectively, for packets whose trial payload was skipped and whose control payload was published. A repeatable throughput gain remains unverified.

The full replays kept all 2,984 and 2,999 original submissions in order, preserved all 6,071 scripted controller polls per run and drained both command rings. Native shutdown reported zero ordinary interpreter fallback. Both Windows loopback captures recorded zero discontinuities, invalid timestamps or gaps over 2 ms. Visible delivery and a single-worker run remain open for this change.

##### Skipping the staging map for an expired pose

The private Direct3D 11 worker checks the compositor's release cursor before mapping a pending pose capture into CPU memory. Graphics commands, game-visible framebuffer writes and the queued copy to the staging texture still run. A released slot drops only its pending CPU readback. The next eligible slot uses the regular map and publication path. On Direct3D 11, mapping a staging resource can wait for the GPU to finish the copy. [Direct3D 11 resource mapping](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11devicecontext-map)

The 1× Direct3D 11 path already publishes from guest memory. Two native control runs with the staging check assigned to opposite workers skipped zero staging maps and matched all 4,237 common pose images. Both kept all 5,925 original submissions in order, preserved all scripted input polls and ended with zero ordinary interpreter fallback.

Two 2× runs used an OpenGL game producer, two Direct3D 11 pose workers at feature level 10.0, and hidden 119.88 Hz output on the RTX 3060 Ti. Both workers used the same half-frame pose and read the same command packets. The trial switched workers between replays.

| Trial worker | Matching command packets | Matching common pose images | Staging maps skipped | Matching images immediately after a skip |
| --- | ---: | ---: | ---: | ---: |
| Second | 2,203 | 1,209 | 686 | 90 |
| First | 2,201 | 1,314 | 652 | 146 |

The 1,338 skipped maps covered 4.57 GiB of staging image data. Forty skips occurred in the cutscene. The compositor used none of the discarded images. Both runs kept all 5,944 original submissions in order at their source guest ticks, matched all 6,071 controller polls per run and drained both command rings. Windows loopback reported zero discontinuities, zero invalid timestamps and one valid timestamp gap above 2 ms across the two runs.

Among matched packets with a discarded readback, median replay time fell by 358 µs with the trial on the second worker and rose by 817 µs with the trial on the first. In the six-second source window starting three guest seconds after gameplay resumed, the producer sustained 82.60% and 87.07% of original speed, and neither replay submitted an extra pose. The change removes redundant maps in this replay. A repeatable throughput gain and stable 2× high-refresh output remain open.

A third 2× replay used one midpoint worker on the same three available CPU cores. The post-return window sustained 92.18% of original speed and submitted 104 extra poses, equivalent to 69.88 submissions per source wall second. The full replay skipped 236 staging maps, submitted all 2,998 originals and 1,303 extra poses, and drained its final 1,505 command packets. It matched all 6,071 input polls and shut down with zero ordinary interpreter fallback. Windows loopback recorded zero discontinuities, invalid timestamps or valid gaps over 2 ms. The one-worker result is a single hidden replay and still falls short of original speed at 2×.

##### Skipping the staging copy for an expired pose

The next private worker checks the same release cursor after looking up the rendered framebuffer and before allocating or copying into the CPU staging texture. It keeps the game-visible framebuffer writes and the texture-cache lookup. If the slot expires after the copy has queued, the existing map check still handles it. The trial only runs for offscreen Direct3D 11 pose output.

Two 2× runs on the RTX 3060 Ti kept the hidden 119.88 Hz schedule, OpenGL game producer and two Direct3D 11 workers using the same midpoint. Both workers kept the staging-map guard. The staging-copy guard switched workers between runs.

| Trial worker | Matching command packets | Matching common pose images | Staging copies skipped | Matching images immediately after a skip |
| --- | ---: | ---: | ---: | ---: |
| Second | 2,307 | 1,847 | 65 | 31 |
| First | 2,322 | 1,959 | 79 | 32 |

The guard skipped 504 MiB of staging copies across both runs. The compositor submitted none of the expired images. All 5,931 originals kept their source guest ticks and order, and each replay matched all 6,071 controller polls. Both workers drained their command packets, and Windows loopback reported zero discontinuities, invalid timestamps or valid gaps over 2 ms.

For matched packets in which the trial skipped a copy, median replay time fell by 235 µs with the guard on the second worker and rose by 922 µs with the guard on the first. In the six-second window starting three guest seconds after the cutscene, the two runs reached 98.76% and 96.79% of original speed with 87.06 and 99.83 offscreen submissions per source wall second.

Three further replays used one Direct3D 11 feature-level 10.0 worker and the same schedule. Each preserved its source originals and all 6,071 input polls, drained the command stream and shut down without ordinary interpreter fallback. Windows loopback recorded zero discontinuities, invalid timestamps or valid gaps over 2 ms in all three.

| One-worker run | Late original speed | Late submissions per source wall second | Staging copies skipped |
| --- | ---: | ---: | ---: |
| Map guard control | 100.00% | 103.35 | 0 |
| Map and copy guards | 98.14% | 90.78 | 37 |
| Map guard control repeat | 96.81% | 102.64 | 0 |

The trial skipped 129.5 MiB in the one-worker run. The two separate control replays produced different source image hashes at all 1,415 common post-return guest ticks. The paired workers within each run provide the picture comparison. The recorded throughput gives no basis for enabling the copy guard by default.

An initial one-worker run stalled after the cutscene when a restart marker reached a 261-character path. Moving this test to a shorter private directory let all three repetitions finish. This failure can block measurement independently of rendering performance.

#### Clearing only the written pages of the recorder shadow

The direct live recorder reset its retained 32 MiB RAM shadow at each stream start. The private preview now tracks which shadow pages its two write paths modify. It clears those pages when the next eligible stream reuses the buffer. The first capture, a changed allocation, and a local recording callback still use the full clear.

Two Windows replays used Direct3D 11, one pose worker, two i5-11400 cores and a hidden 119.88 Hz compositor. Each used two full clears and three sparse clears. Each sparse sequence zeroed 16.58 MiB across the three starts, compared with 96 MiB for three full clears. In the audit run, all bytes in each 32 MiB shadow were zero before the next capture. With the audit disabled, the three sparse clears took 0.147–0.223 ms. The two full clears in that run took 0.879 and 1.216 ms at different stream starts.

The audit preserved all 2,995 original submissions and matched all 2,834 original picture checksums at shared guest ticks against the earlier full-clear Direct3D 11 replay. The repeat preserved all 2,994 originals and matched all 2,823 shared picture checksums. Each comparison included 930 matching cutscene pictures. Both runs matched all 6,071 inputs, drained the final command stream and shut down with no ordinary interpreter fallback or Windows loopback audio discontinuities. The repeat reached 97.59% original game speed in the four-second cutscene slowdown and submitted eight supplemental renders there. This series measures restart work and leaves sustained cutscene rendering performance open.

#### Reusing buffers for changed graphics memory

The live direct recorder creates a byte buffer for each changed memory range. The private preview returns one recent batch of buffers after the shared command writer publishes them. It reuses a buffer when its capacity holds the next update and always copies the current payload bytes. A retained batch can hold up to 4 MiB of payload capacity. The writer serializes each payload using the existing shared-ring packet format.

Two opposite-order pairs used the same Windows binary, Direct3D 11, one pose worker, two i5-11400 cores and hidden 119.88 Hz output. The reuse runs pooled capacity for 2.41 million and 2.36 million nonempty payloads in accepted packets, or 61.89% and 60.14% of their requests. The reused buffers held 111.25 and 106.82 MiB of payload data. The four-second slowdown is measured at the same guest ticks in all four runs.

| Pair and mode | Game speed over 17 guest seconds | Game speed in slow four seconds | Supplemental renders in slow four seconds |
| --- | ---: | ---: | ---: |
| First pair, control | 98.40% | 93.71% | 22 |
| First pair, reuse | 99.15% | 97.50% | 54 |
| Reverse pair, control | 98.22% | 92.92% | 46 |
| Reverse pair, reuse | 97.81% | 94.57% | 53 |

Reuse improved the slow section in both pairs. Game speed over the full 17 seconds rose in one pair and fell in the other. All 5,699 original picture checksums at shared guest ticks matched within the pairs, including 1,856 cutscene pictures. Each run matched all 6,071 controller polls, drained its published command packets and shut down with zero ordinary interpreter fallback and no Windows loopback audio discontinuities or valid timestamp gaps over 2 ms. The change remains in the private preview. Visible output and older hardware remain open for this change.

#### Measuring pursuit graphics recording without pose rendering

The two-core Direct3D 11 test kept the normal recorder, 16-slot command ring, original framebuffer capture and hidden 119.88 Hz compositor. A lightweight reader checked each packet header and retired its slot without replaying graphics commands or creating a renderer. Both capture-only runs checked all three stream lifetimes. The first restored the checkpoint as soon as the reader was ready. The repeat waited for at least 240 presents before restoring, matching the warmup condition used for the full-pipeline run. The original-frame-only reference used the same producer with publication timing disabled.

| Trial | Game speed over 17 guest seconds | Game speed during seconds 10–14 | Extra renders over 17 guest seconds |
| --- | ---: | ---: | ---: |
| Original-frame capture only | 100.00% | 100.02% | 0 |
| Command recording and ring reader | 96.45% | 87.26% | 0 |
| Full command capture and pose rendering | 93.96% | 78.54% | 701 |
| Command recording and ring reader, warmup matched | 94.75% | 83.85% | 0 |
| Full pipeline with command buffer reuse | 94.61% | 80.50% | 731 |
| Full pipeline with deferred sparse snapshots and direct packet writing | 92.53% | 83.01% | 586 |

The recording path alone reproduced the slowdown. The two ring readers retired every packet and each received roughly 0.73 GB of command and memory-update data during the cutscene stream. In the four-second slowdown window, the instrumented publication scopes recorded 5.53–7.25 ms of resolve time per guest second across the capture-only runs. These measurements cover enqueue and publication calls of at least 100 μs. The recorder callbacks still need separate timing.

Command buffer reuse gained 0.65 percentage points of game speed over the 17-second interval in this pair. Deferring reads through sparse snapshots increased resolved-packet time in the four-second slowdown window from 6.81 to 72.56 ms per guest second. Game speed across all 17 guest seconds fell by 1.43 percentage points and extra submissions fell from 701 to 586. These are single runs with elapsed-time probes. The preview keeps its existing recording settings, and callback profiling remains the next step for reducing capture cost.

All runs kept every original in source order at its recorded guest tick and replayed all 6,071 input polls with zero interpreter fallback. The full-pipeline worker consumed 1,453 packets after returning to gameplay. The harness expected 1,454 from the original-frame count and reported a shutdown assertion. That run preserved all 2,943 originals. The timing comparison covers the earlier cutscene window.

#### Sampling the recorder's memory checks

The private two-core Direct3D 11 test sampled roughly one in every 256 recorder callbacks in two four-second guest windows. The command-ring reader retired the packets without rendering poses. During the slow window, requests covered 13.10 GB of vertex ranges and 10.68 GB of texture ranges. The totals count repeated requests, including ranges the recorder can already skip. The recorder copied 32.63 MB into changed memory-update payloads during that window. Sampled texture reads averaged about 2,993 elapsed counter ticks, and vertex reads averaged about 147. Callback scopes overlap, and the counter includes interruptions. The profiling run itself slowed to 81.61% in the measured window.

A separate comparison with profiling disabled assigned changed payload bytes directly to their vectors. The same four guest seconds ran at 87.79% speed with direct assignment and 88.04% with the existing copy. Across 17 shared guest seconds they reached 96.84% and 96.76%. Both kept every original and replayed all 6,071 input polls with zero interpreter fallback. The existing copy remains the baseline.

#### Checking protected texture ranges against exact reads

The private recorder trial applies the existing protected-page range checks to live main-memory texture reads. Dynamic updates, already captured bytes and other memory domains use the existing path. A plan compares data on writable pages and falls back to the full byte comparison when its mapping or write information becomes invalid. The audit also ran the full byte comparison on every classified range and used that answer for recording.

The native pursuit audit classified 2,249,243 texture reads, including 2,248,681 equal reads, across 84.73 GB of repeated ranges. Every classification matched the full comparison. The replay kept all 2,964 original images in source order, replayed all 6,071 controller polls, and shut down with zero interpreter fallback. This covers the memory mappings and texture use exercised by the saved Disc 2 route.

The same producer ran paired command-reader replays with the shortcut disabled and enabled. With the shortcut active, game speed during the four-second slowdown rose from 85.16% to 89.20%. Over 17 shared guest seconds it rose from 96.06% to 97.23%. Both replays preserved the original frames and input polls. The packet digest check differed on all 63 matching guest ticks in the shortcut pair. It also differed on all 64 matching ticks between the control and the audit that used exact comparisons. Complete packet equivalence remains unverified across these separate runs.

A second pair used the same producer with a live Direct3D 11 pose worker and the hidden 119.88 Hz compositor on two i5-11400 cores. Game speed during the slowdown rose from 76.32% to 87.55%. Over the matched 17 guest seconds it rose from 90.80% to 96.10%, with 685 and 683 extra renders respectively. The pair preserved all 6,009 original frames, held extra output at marked camera cuts and replayed all 6,071 controller polls per run. Both completed native shutdown with zero interpreter fallback. The change remains an opt-in preview pending repeat timing, audio and rendering checks.

#### Combining texture reuse and capture pauses with DSP recording

The private two-core Direct3D 11 preview combined protected texture range reuse with cutscene capture pauses under sustained pressure. The comparison used the same producer binary and the original 486 MHz guest clock. The Windows launcher ran the hidden 119.88 Hz compositor and recorded guest DSP and DTK output with the No Audio Output backend. The shared interval covers 17 guest seconds starting four seconds after cutscene entry.

| Trial | Game speed over 17 guest seconds | Game speed during seconds 10–14 | Extra renders over 17 guest seconds | Submissions per wall second | Cutscene pressure retirements |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original-frame capture only | 100.00% | 100.00% | 0 | 54.41 | 0 |
| Original-frame capture only, repeat | 100.00% | 99.99% | 0 | 54.41 | 0 |
| Capture pauses | 96.23% | 88.45% | 549 | 83.55 | 6 |
| Texture reuse and capture pauses | 99.02% | 98.02% | 754 | 97.91 | 2 |
| Texture reuse and capture pauses, reverse order | 98.55% | 98.08% | 682 | 93.16 | 1 |
| Capture pauses, reverse order | 97.82% | 94.51% | 699 | 93.45 | 3 |

All six native replays preserved every original's source guest tick and matched all 6,071 controller polls with zero interpreter fallback. Exact DSP comparisons aligned by unique PCM blocks after the startup prefix. The original-frame reference and the capture-pause run matched for 5.039 contiguous seconds. The same reference and the combined runs matched for 3.216 and 31.122 contiguous seconds. Two original-frame-only runs also differed after 5.011 contiguous matching seconds, while both held 100% game speed through the measured cutscene. The original-frame control therefore has its own PCM variation. The DTK recordings were silent. Host audio playback and audio-to-display latency need their own measurements.

#### Repeating pursuit audio with deterministic graphics scheduling

Two original-frame controls and the combined high-refresh preview repeated the same Direct3D 11 route using the runtime's deterministic FIFO mode (`GPUDeterminismMode=fake-completion`). All three ran on the same two i5-11400 cores with the hidden 119.88 Hz compositor. The producer binary, guest clock and input tape matched the earlier comparisons, and the audio backend remained No Audio Output.

The original-frame controls matched all 55.34 aligned seconds of DSP audio after discarding the startup prefix. The preview matched each control's entire aligned overlap, 55.46 and 55.36 seconds. Both controls also matched the full overlap of one of the earlier default-FIFO controls.

The deterministic preview preserved all 3,035 originals at their source guest ticks, replayed all 6,071 input polls and completed with zero interpreter fallback steps. It held 95.28% game speed and submitted 89.12 images/s in the matched 17 guest seconds with 665 extra renders. The four-second slowdown window reached 90.56% game speed. The earlier runs with default FIFO scheduling reached 98.02–98.08% in that window.

A second pair added a bounded in-memory trace of guest audio DMA ticks and ran the high-refresh preview first. Starting at the checkpoint restore, all 216,167 DMA blocks arrived at the same guest ticks across 53.99 guest seconds. The corresponding 1,729,336 stereo PCM frames matched byte for byte. Both replays preserved every original and all controller polls with zero interpreter fallback. The instrumented preview reached 94.77% game speed in the slow window and averaged 92.09 hidden submissions/s over the 17-second interval.

Deterministic FIFO provides a repeatable audio reference for this route. The preview still needs repeatable audio at normal game speed, host playback and measurements of sound against visible motion.

#### Checking Windows audio output through the pursuit

Two opposite-order pairs repeated the same Direct3D 11 route on two physical i5-11400 cores at the hidden 119.88 Hz target. The private producer used Cubeb at 1% volume and ordinary graphics FIFO scheduling. Windows per-process loopback recorded about 44 seconds per run, beginning after the checkpoint restore and continuing through the pursuit cutscene and its return to gameplay.

| Trial | Game speed over 17 guest seconds | Game speed during seconds 10–14 | Extra renders over 17 guest seconds | Submissions per wall second |
| --- | ---: | ---: | ---: | ---: |
| Original frames | 99.39% | 97.52% | 0 | 54.20 |
| Texture reuse and capture pauses | 99.35% | 98.54% | 707 | 95.49 |
| Texture reuse and capture pauses, reverse order | 97.30% | 89.47% | 752 | 96.10 |
| Original frames, reverse order | 99.66% | 98.59% | 0 | 54.17 |

All 17,599 Windows audio packets contained signal. The loopback capture reported zero packet discontinuities, timestamp errors or gaps above 2 ms. All runs kept every original submission at its source guest tick, replayed all 6,071 controller polls and shut down with zero interpreter fallback. The controls' DSP recordings matched 4.96 contiguous seconds. The corresponding control and preview runs matched 4.97 and 3.08 seconds. The return from the cutscene varied by up to 0.57 guest seconds across the four runs, including variation between the original-frame controls. Windows audio delivery stayed continuous through that variation. Repeated full-speed playback, audio-to-display sync and other hardware remain open.

#### Testing capture restarts in late pursuit gameplay

The private Direct3D 11 producer kept Cubeb output, the 119.88 Hz hidden compositor, texture-range reuse and the cutscene capture pause. Two opposite-order comparisons changed whether the recorder also retired its capture when the game-speed guard held extra output during gameplay. All runs used two i5-11400 cores. A fixed workload used 1.31 seconds of measured CPU time on one of those cores, delivered in 12 bursts about 14 guest seconds after the return to gameplay.

| Trial | Game speed in first four guest seconds of load | Game speed over seven guest seconds of load and recovery | Submissions per wall second over seven guest seconds | Longest original-frame interval over seven guest seconds |
| --- | ---: | ---: | ---: | ---: |
| Keep recording during gameplay pressure | 93.41% | 96.12% | 88.98 | 70.33 ms |
| Retire capture during gameplay pressure | 89.75% | 93.89% | 88.26 | 261.46 ms |
| Retire capture during gameplay pressure, reverse order | 43.97% | 57.94% | 47.84 | 581.67 ms |
| Keep recording during gameplay pressure, reverse order | 94.62% | 96.90% | 94.83 | 75.22 ms |

The retirement runs restarted the optional stream repeatedly. The longest gap in the first run ended at a second retirement, and the longest gap in the repeat followed a restart by two originals. The repeat also missed cutscene pose capture entirely and failed that harness check. It still completed gameplay and the late-load measurements. All four runs preserved every original's source guest tick and replayed all 6,071 controller polls with zero interpreter fallback. All 20,797 Windows audio packets contained signal and had zero reported discontinuities, timestamp errors or gaps above 2 ms.

The pursuit preview keeps recording when the gameplay guard holds extra output. These measurements identify a pacing regression in the retirement policy and leave the work inside the long original-frame gaps unattributed.

#### Delaying capture restarts after gameplay pressure

A private Direct3D 11 preview tested a longer delay for gameplay capture that had already retired. The first retry waits at least 1.6 guest seconds. A quick recurrence can extend the delay to 3.2 seconds. Normal-speed, scene and worker readiness checks still apply before capture resumes. The native fixture exercises the delay cap and resets after a room change or save-state restore.

Two opposite-order pairs used the same private runner, a hidden Direct3D feature-level 10.0 compositor at 119.88 Hz, Cubeb and the same 1.31-second CPU workload from the earlier test. Both policies retired optional capture only after the cutscene returned to gameplay.

| Trial | Game speed over seven guest seconds of load and recovery | Submissions per wall second over seven guest seconds | Longest original-frame interval over seven guest seconds | Gameplay capture retirements |
| --- | ---: | ---: | ---: | ---: |
| Existing retry | 94.38% | 77.66 | 63.30 ms | 11 |
| Bounded retry delay | 100.00% | 93.85 | 66.28 ms | 1 |
| Bounded retry delay, reverse order | 99.91% | 95.34 | 75.23 ms | 1 |
| Existing retry, reverse order | 98.43% | 97.45 | 67.95 ms | 1 |

The delayed captures resumed after 1.60–1.62 guest seconds. The existing policy resumed after 0.80–0.85 seconds. All four replays rendered poses in the cutscene, retained every original's source guest tick, reproduced all 6,071 controller polls and shut down with zero interpreter fallback. All 20,799 Windows audio packets contained signal with zero reported discontinuities, timestamp errors or valid timestamp gaps above 2 ms. The delayed policy protected game speed in both pairs. The longest original-frame gap grew in both pairs, and the reverse-order trial submitted fewer images with the delay. It remains an opt-in preview pending visible pacing tests and wider backend coverage.

#### Repeating the retry test with an OpenGL game renderer

The private Windows runner repeated the two-core pursuit route with OpenGL producing the original images, CPU readback transferring them and one Direct3D 11 worker rendering extra poses. Both runs started from the shader caches produced by a separate warm-up replay. The two OpenGL cache files each matched across all three profiles after shutdown. The warm pair used Cubeb, the hidden 119.88 Hz target and the same 1.31 seconds of measured CPU contention as the Direct3D 11 pair.

| Trial | Game speed over seven guest seconds of load and recovery | Submissions per wall second | 95th-percentile original-frame interval | Longest original-frame interval |
| --- | ---: | ---: | ---: | ---: |
| Bounded retry delay | 100.00% | 73.86 | 21.74 ms | 78.28 ms |
| Existing retry | 99.76% | 89.64 | 28.62 ms | 126.36 ms |

The delayed policy held the restarted streams for 1.60, 1.63 and 3.20 guest seconds, exercising the retry cap in gameplay. Its longest original-frame gap fell by 48.08 ms in this pair. It submitted 15.78 fewer images per wall second during the same interval. The delayed and existing policies returned to 99.99% and 99.82% game speed in the following three-guest-second sample. Both maximum gaps fell between stream transitions. Their cause remains open.

The two warm runs kept all 5,953 originals at their source guest ticks and matched all 6,071 controller polls per run. Both rendered extra cutscene poses and shut down with zero interpreter fallback. All 10,399 Windows audio packets contained signal, with zero reported discontinuities, timestamp errors or valid timestamp gaps above 2 ms. This covers one warm-cache pair with an OpenGL producer. Physical older GPU testing and visible pacing remain open.

#### Tracing the original-frame gaps on OpenGL

Three warm-cache replays used the same two-core load with a bounded trace in the OpenGL producer. The trace followed each selected original through framebuffer lookup, staging copy, flush, map and publication. Guest ticks and original sequence numbers matched all 2,718 traced records to the source-frame CSV. The source CSV marks the original before the readback. The comparison therefore includes work finishing the previous original and the time before the next lookup.

| Trial | Longest original-frame gap in the seven-guest-second window | Time before the next framebuffer lookup | Previous staging copy and flush | Guest interval |
| --- | ---: | ---: | ---: | ---: |
| Existing retry | 57.34 ms | 56.73 ms | 0.28 ms | 16.68 ms |
| Bounded retry delay | 102.42 ms | 32.65 ms | 69.56 ms | 83.42 ms |
| Existing retry with additional producer spans | 62.72 ms | 62.24 ms | 0.21 ms | 16.68 ms |

Median staging copy time was 0.25–0.32 ms, and median flush time was 0.17–0.21 ms. The longest gap in the delayed run included an unusually long readback and several guest fields without a new original. The two existing-retry maxima accumulated before the next lookup. The additional producer trace covered 31.04 ms of a separate 57.10 ms gap inside an XFB copy from the game's graphics commands. Its measured spans covered 0.57 ms of the 62.72 ms gap. The probes establish several timing patterns and leave the longest pre-lookup waits unattributed.

All three runs preserved all 9,076 originals at their source guest ticks and matched the 6,071 controller polls per run. Windows loopback reported zero discontinuities, timestamp errors or valid gaps above 2 ms across 15,599 audio packets. Every producer shut down normally with zero interpreter fallback. The comparison uses hidden output and timing probes on the local PC.

The follow-up replay used the bounded retry policy and the same two-core OpenGL producer. It matched 912 selected originals and measured 420 consecutive intervals in the late gameplay window. It added video-thread CPU accounting and queue-drain spans on the emulation thread. A relink with identical executable code mapped the observed drain call site to `CoreTimingManager::Idle`.

| Original-frame gap | Time before next lookup | Emulation thread waiting in idle synchronization | Video thread in FIFO drain loop |
| ---: | ---: | ---: | ---: |
| 58.64 ms | 52.31 ms | 49.20 ms | 49.16 ms |
| 47.70 ms | 41.89 ms | 38.68 ms | 38.67 ms |
| 42.67 ms | 41.99 ms | 5.18 ms | 5.15 ms |

The thread spans overlap. The two longest original gaps in the table included extended idle synchronization. The FIFO drain scope includes command decoding and graphics work issued by the commands. The third gap remains largely unattributed. The replay preserved all 3,036 originals at their source ticks and submitted 992 extra renders. Windows loopback reported zero discontinuities in 5,200 packets. The runner shut down normally with zero ordinary interpreter fallback. These are hidden-output measurements on the local PC.

#### Reducing FIFO status writes under OpenGL load

Two opposite-order pairs compared the existing **Reduced writes (experimental)** setting with standard writes. They used the same private Windows runner, warm OpenGL shader caches, two cores, one Direct3D 11 pose worker and hidden 119.88 Hz output. In each run the load process received 1.31 CPU seconds. Both pairs matched all 420 original guest ticks in the seven-second load and recovery window.

| Measurement | Standard first, standard → reduced | Reduced first, standard → reduced |
| --- | ---: | ---: |
| Game speed | 96.61% → 100.10% | 94.40% → 98.00% |
| Submissions per wall second | 64.87 → 67.92 | 64.46 → 70.84 |
| 95th-percentile original-frame gap | 24.39 → 22.60 ms | 26.13 → 23.99 ms |
| Longest original-frame gap | 58.64 → 54.07 ms | 140.26 → 84.96 ms |
| Median video-thread cycles before the next lookup | 19.28 → 17.24 million | 19.56 → 18.57 million |

Median idle wait changed from 4.580 to 4.096 ms in the first pair and from 4.330 to 4.492 ms in reverse order. Original counts varied elsewhere in playback. Every run delivered its selected originals in order at their source ticks, shut down normally with zero ordinary interpreter fallback and produced Windows audio without discontinuities, timestamp errors or valid gaps above 2 ms across 20,797 packets. Visible pacing and performance on physical older hardware remain open.

#### Testing Tower A at original cadence

The dev.510 runner replayed the Tower A alarm checkpoint using the module compiled by its bundled setup tools. Four 1× offscreen OpenGL runs used warm shader caches, one logical processor on each of two i5-11400 cores and the original 486 MHz guest clock. Over 17.935 matched guest seconds, process CPU time per guest second fell from 1,370 to 1,226 ms in the first pair and from 1,361 to 1,178 ms in reverse order. All four held 99.31–100.13% sustained game speed and drew 59.77–59.83 new framebuffers per guest second. The maximum VBlank interval moved from 50.67 to 46.99 ms in the first pair and from 40.51 to 235.41 ms in reverse order. All runs used native execution with zero ordinary interpreter fallback and shut down normally.

The archived replay had a 252.6 ms status-sampling interval with stationary guest and framebuffer counts. The process accumulated 62.5 ms of CPU time during that interval and the machine averaged 90.6% CPU use. The interval log stores durations, so exact alignment between that status sample and the 235.41 ms VBlank interval is unavailable.

The same dev.510 build ran four more replays with Windows thread states sampled about every 2.55 ms. In the 17.584 matched guest seconds, reduced writes lowered process CPU time by 11.8–11.9% in the two run orders. The four replays reached 97.44–100.00% sustained game speed and 56.81–92.39 ms maximum VBlank intervals. The earlier 235.41 ms interval did not recur. These results leave its cause and performance on older physical hardware open.

#### Holding extra poses after a host stall

The shared preview scheduler now holds extra poses for an interval when elapsed host time exceeds expected guest time by more than the presentation reserve. An isolated late original still occupies its original slot. The separate speed guard controls whether sustained pressure retires the optional capture stream. Tests cover one- and two-pose scheduling, recovery on the following original, and a lower source cadence.

Compiled replays of four archived OpenGL timestamp streams preserved every original slot at 119.88 and 165.003 Hz. Across 3,738 consecutive intervals at each target, the new rule marked seven intervals and removed 12 additional optional slots.

A hidden native replay used the updated OpenGL producer and Direct3D 11 compositor on two available i5-11400 cores at 119.88 Hz. A single injected host delay produced a 197.50 ms source interval over 16.68 ms of guest time. The compositor held the optional pose for that interval and submitted an extra pose with the next original. The run submitted all 3,037 originals in order at their source ticks, rendered 1,940 extras overall, and shut down normally with zero ordinary interpreter fallback. All 5,199 loopback audio packets had valid timestamps and zero reported discontinuities. Monitor delivery and behavior on older physical hardware remain open.

#### Restoring optional work after an isolated stall

A host stall can explain the first slow timing window even after the original frames return to normal cadence. For the early two-pose reduction, the scheduler now tests that window again with its largest already-held delay removed. The sustained hold still uses the full elapsed host time, and the interval with the stall still holds both optional poses.

Compiled comparisons used five earlier OpenGL pursuit traces, including the one with the injected gap. Each refresh profile kept all 15,160 original slots and every full-hold decision. The 143.856 Hz plan recovered 39 earlier-pose opportunities and the 165.003 Hz plan recovered 67. The 119.88 Hz one-pose plan matched the control exactly. The fixture also verifies that repeated slow windows trigger a full hold and that ongoing slowdown after a late frame still reduces the two-pose budget. These comparisons measure scheduling opportunities.

Two hidden 165.003 Hz Windows pursuit runs used an OpenGL producer, a Direct3D 11 compositor and two pose workers on three i5-11400 cores. Both withheld optional renders during the injected 196.34–197.37 ms source gap and rendered extra poses with the following original. After a separate 210.27 ms source gap in the trial, the compositor submitted three earlier poses that the control schedule would have held on those same timestamps. The control and trial replays kept all 3,037 and 3,032 of their respective originals in source order, matched all 6,071 scripted controller polls per run, and shut down with zero ordinary interpreter fallback. The control workers each had one optional packet pending at shutdown. Windows loopback reported zero discontinuities, invalid timestamps or gaps over 2 ms in 5,200 audio packets per replay.

#### Measuring recovery on the 165 Hz monitor

The same preview ran guarded Windows Graphics Capture bursts in a 2,560 × 1,440 borderless window on the primary 165 Hz monitor. Each used two pose workers and kept the existing foreground window. Two runs used the injected stall and a bounded competing CPU workload. A separate game validation replay and other host activity continued during the measurements.

| Profile | Captured submissions | Distinct picture changes/s | Original game speed | p95 capture gap | Longest gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Three cores with test load | 370 of 370 | 60.76 | 91.76% | 24.24 ms | 193.94 ms |
| Six cores with test load | 314 of 314 | 51.29 | 85.56% | 30.30 ms | 200.00 ms |
| Six cores without test load | 389 of 390 | 63.96 | 85.25% | 24.24 ms | 78.79 ms |

Windows Graphics Capture saw both originals around the injected stall in both stress runs. In the three-core run, all 35 sampled extras differed from both adjacent original crops. The first extra after the stall reached the monitor 122 originals later. The sustained-speed guard held extras for 130 of the 335 sampled originals. It held extras throughout the six-core stress sample. Both complete replays preserved every original in source order, matched all 6,071 controller polls and shut down with zero ordinary interpreter fallback. The three-core Windows audio run had two timestamp gaps above 2 ms. Both runs recorded zero audio discontinuities.

In the six-core run with no injected stall or competing test load, all 78 sampled extras with both neighbors differed from both original crops. The guest ran at 101.62% of original speed in the two seconds before the burst, 84.76% while the window was visible, and 104.09% in the two seconds after it was hidden. The replay preserved all 3,030 originals and 6,071 controller polls, shut down with zero ordinary interpreter fallback, and recorded no Windows audio discontinuities or valid timestamp gaps over 2 ms.

In 281 matched intervals outside the injected stall, the section before the next framebuffer fetch reached 27.03 ms at p95 in the three-core visible run and 25.96 ms in the six-core run. The earlier hidden replay measured 18.84 ms in that section. The two visible compositor runs measured 0.93 and 1.30 ms at p95 inside the original-frame `Present` call. The source delays remain a blocker for stable high-refresh gameplay under load. The measurements also need repeats with controlled background activity before drawing a conclusion about core count.

The desktop activity guard kept the first capture-disabled replay hidden. Across the same 4.72 guest seconds, the hidden run sustained 100.28% of original game speed and measured a 22.13 ms p95 source interval. The visible run with Windows Graphics Capture reached 83.61% and 28.05 ms over that interval.

A repeat on six available cores opened the same borderless window for 6.50 seconds with Windows Graphics Capture, the injected stall and the CPU test load disabled. The compositor submitted 356 originals and 41 optional renders, and Direct3D reported 395 display timing events. Guest speed measured 88.36% before the burst, 91.80% during it and 93.97% afterward. Of 357 originals published during the burst, 180 were in a sustained-speed hold. Across a matched section of the two capture and capture-disabled traces, p95 time before the framebuffer fetch was 26.43 and 25.19 ms, respectively. In the capture-disabled run's longest interval in that section, 82.01 of 82.66 ms elapsed before the fetch. The replay preserved all 3,033 originals and 6,071 controller polls, with zero ordinary interpreter fallback and zero Windows audio discontinuities or valid timestamp gaps over 2 ms. Slowdown still occurred with capture disabled. Variation before the window opened limits the comparison of the two visible runs.

A second capture-disabled replay made all 12 logical processors available and recorded the graphics FIFO timings. The 6.51-second burst held 96.69% of original game speed. The compositor submitted 376 originals and 38 extra renders, and Direct3D reported 410 display timing events. In 284 matched source intervals, p95 time before the next framebuffer fetch was 23.95 ms. In the worst 59.23 ms interval, 57.37 ms elapsed before the fetch. The video thread spent 45.49 ms decoding graphics commands while the emulation thread spent 45.49 ms waiting for the FIFO to drain. These spans overlapped. All 3,031 originals and 6,071 controller polls matched, and the replay shut down with zero ordinary interpreter fallback and zero Windows audio discontinuities or valid timestamp gaps over 2 ms.

#### Measuring graphics command cost inside the FIFO

A private command-level probe replayed the same visible 165.003 Hz pursuit on OpenGL with two pose workers and all 12 logical processors. Across 284 matched original intervals after the cutscene, it recorded 8.93 million command callbacks, including 4.47 million ordinary BP register writes and 1.02 million indexed transform loads. Median costs per original were 1.11 ms for ordinary BP writes, 1.19 ms for indexed transforms, 0.76 ms for loading vertices and 0.02 ms for copies from the embedded framebuffer to textures. Display lists took 4.24 ms at the median, including their nested commands. The trace preserved all 3,038 originals and 6,071 controller polls, and reported zero ordinary interpreter fallback and zero Windows audio discontinuities or valid timestamp gaps over 2 ms. The added command timers contribute to these timings.

The runtime now performs the existing unchanged-write check before acquiring the rendering managers needed for a BP update. It still resets the consumed register mask and preserves all 11 side-effect exceptions, including framebuffer copies and interrupt tokens. With the same native probe and visible OpenGL profile, one paired comparison matched the BP command count in all 284 sampled intervals. The median BP cost fell from 1.107 to 0.941 ms per original, and the p95 fell from 1.628 to 1.532 ms. The updated run spent less time in BP writes in 203 intervals. All 3,029 common original picture checksums and the 6,071 scripted controller polls matched. Both replays shut down normally with zero ordinary interpreter fallback. These timings cover the instrumented register-write scope. Repeatability across graphics backends and the effect on sustained high-refresh output remain open.

#### Finding the draw work behind indexed transforms

Three private probes sampled the same post-cutscene OpenGL pursuit at 165.003 Hz. Across 4.73 guest seconds, each recorded 1,013,574 transform loads. The transfers contained nine or twelve words, 915,252 changed transform memory, and none entered the indexed snapshot callback during the trace window.

The split probe sampled one load per 127. Flushing pending graphics draws accounted for 60.7% of sampled time, and marking transform state dirty accounted for 10.0%. The follow-up found 6,365 empty flushes and 867 with pending work in the sampled loads that changed memory. In the 867 pending draws, looking up textures and preparing their sampler state took 1.144 ms in total. Draw submission took 0.344 ms, and the pipeline step took 0.226 ms. The texture interval includes checking and retrieving the bound textures as well as calculating sampler state.

Each probe matched all 3,029 shared original picture checksums against the previous replay and preserved all 6,071 controller polls. All three shut down normally with zero ordinary interpreter fallback, zero Windows audio discontinuities, and zero valid timestamp gaps over 2 ms. The trace timings include diagnostic overhead and apply to this checkpoint. Texture reuse and memory validation in pending draws are the next paths to measure.

#### Separating texture data checks from sampler preparation

The follow-up 165.003 Hz OpenGL replay sampled 3,468 texture loads across the same 867 pending draws. The cache reused 921 resident TMEM entries, verified 1,858 bound entries by rehashing them and made 689 full lookups. No entries required linked-asset reloads. Texture loading took 1.224 ms across the sample, including 0.602 ms for rehashing and 0.437 ms for full lookups. Preparing the 3,468 samplers took 0.122 ms.

All 284 original images in the measured window matched the earlier replay. Outside it, one of the 3,028 shared original picture checksums differed during startup. The run preserved all 4,535 source originals in order and matched all 6,071 controller polls. It shut down normally with zero ordinary interpreter fallback, zero Windows audio discontinuities and zero valid timestamp gaps over 2 ms.

Two alternate sample-stride calculations and an indexed CRC loop matched 156,842 hash outputs each in native Windows comparisons. The two stride changes increased median CRC time with the default 128 samples. The indexed loop took about the same time at 128 samples and increased the cost of full CRC hashing. These trials establish the cost of checking unchanged texture data and the limits of arithmetic changes. The private timings include diagnostic overhead.

#### Copying indexed transforms of known sizes

A private build gives the compiler fixed-length copies for the nine- and twelve-word transfers seen in the pursuit trace. It keeps the first-difference check, flushes pending draws and invalidates the same range before copying from guest memory. Other transfer sizes still use the runtime-length loop.

The compiled Windows fixture checked 2,097,152 copies per implementation with transfer sizes from one to sixteen words, varied source and destination alignment, and guard words around the destination. The fixed-length and explicit SSE2 trial both matched the previous result in every case. Each timed batch copied 8,388,608 matrices. The fixed-length version took a median of 30.01 ms against 50.98 ms at the normal compiler dispatch tier. With the fixture's compiler dispatch limited to SSE2, it took 57.53 ms against 75.17 ms. The runtime disassembly showed the compiler selecting a guarded byte shuffle for twelve words and retaining the scalar instructions on the lower tier.

Two opposite-order pairs each replayed the Ocelot introduction at 1× Direct3D 11 and the Tower A alarm at 3× OpenGL with two physical i5-11400 cores available. Ocelot process CPU time per common guest second fell by 4.59% and 2.47%. The longest vertical blank interval grew in both orders, and the guest ran slower with the trial in the reverse order. Tower A CPU cost changed by +0.98% and −20.95%. The trial reached 99.80–101.27% original speed in the common Tower A interval. Concurrent graphics QA limits attribution of the pacing changes.

All eight runs used the 486 MHz guest clock, selected approximately 59.8 new framebuffers per guest second and shut down with zero ordinary interpreter fallback. The aligned guest audio matched byte for byte in both Ocelot pairs over 9.14–11.10 seconds and both Tower A pairs over 11.53–14.05 seconds. Windows loopback reported zero discontinuity flags or invalid timestamps. It recorded 21 valid gaps over 2 ms across the OpenGL runs and zero in the Direct3D 11 runs.

Two 2× pursuit replays sent identical command packets and the same midpoint to two Direct3D 11 feature-level 10.0 workers. The OpenGL producer and hidden 119.88 Hz schedule stayed the same. The trial changed only the copy loop in one worker, with the assignment reversed between replays.

| Trial worker | Matching command packets | Matching common pose images | Median replay time change on matched pictures | Median replay thread cycle change on matched pictures |
| --- | ---: | ---: | ---: | ---: |
| Second | 2,457 | 2,049 | −430 µs | +1.12% |
| First | 2,502 | 1,759 | +75 µs | −0.71% |

Both replays preserved every original image's source tick and submission order, matched all 6,071 input polls, drained both final command streams and shut down with zero ordinary interpreter fallback. They submitted 1,876 and 1,219 extra scene renders overall. Windows loopback recorded no discontinuities, invalid timestamps or valid gaps over 2 ms across 8,798 packets. Whole-packet replay time and cycles varied by worker assignment. The fixed-length path remains private pending a repeatable pacing gain. Physical older hardware and visible display delivery remain open.

#### Reserving CPU cores for the game at 165 Hz

Two opposite-order Windows pairs used the same OpenGL game producer, two Direct3D 11 pose workers and hidden 165.003 Hz compositor. The shared layout let every process use one logical processor on each of the six physical i5-11400 cores. The reserved layout gave three of those processors to the game, one to each pose worker and one to the compositor and audio collector. Windows reported the assigned affinity for the launcher, native runner, both workers, compositor and loopback process. The replays used the same priorities and ran without an injected stall or a scheduled test workload. Separate local graphics QA ran concurrently.

| Layout and run order | Cutscene game speed | Cutscene submissions per source wall second | Post-cutscene game speed | Post-cutscene submissions per source wall second |
| --- | ---: | ---: | ---: | ---: |
| Shared, first | 97.93% | 122.19 | 97.75% | 108.48 |
| Reserved, second | 98.26% | 127.12 | 99.51% | 71.69 |
| Reserved, first | 98.39% | 128.56 | 98.72% | 78.73 |
| Shared, second | 92.88% | 112.87 | 92.11% | 62.31 |

The samples covered 16.97 common guest seconds in the cutscene and 9.99 after the return to gameplay. Reserving cores improved cutscene throughput in both orders. After the cutscene, source intervals at p95 were 19.77–20.00 ms with reserved cores and 19.77–24.37 ms with shared cores. Post-cutscene throughput varied in both layouts. The reserved runs repeatedly retired and reopened the capture stream after the return. Windows affinity remains a private benchmark setting.

All 6,056 common original pictures in the two comparisons matched byte for byte at shared guest ticks. Every replay preserved its original submissions and matched all 6,071 input polls. All four shut down with zero ordinary interpreter fallback. Windows loopback recorded 20,797 signal packets with zero discontinuities, invalid timestamps or valid gaps over 2 ms. These counts measure hidden compositor submissions on the local hardware.

#### Keeping capture active during the gameplay speed guard

Two follow-up runs kept recording when the speed guard held optional output after the cutscene. Both used the reserved-core layout. The cutscene behavior, restore rules and compositor speed guard stayed active. An intervening control used the existing policy that retires and reopens the recorder after gameplay pressure.

| Recorder policy | Original speed after the cutscene | Extra renders in 9.99 guest seconds | Originals under a sustained hold |
| --- | ---: | ---: | ---: |
| Keep recording, first | 71.72% | 0 | 600 of 600 |
| Retire and reopen | 99.81% | 80 | 140 of 600 |
| Keep recording, repeat | 89.27% | 94 | 535 of 599 |

The first run completed native execution and then failed the harness's optional-render checkpoint because it produced no extra scene renders after the return. All three kept the original clock and source submission order, matched all 6,071 input polls and shut down with zero ordinary interpreter fallback. The first run matched all 3,026 common original pictures against the control, and the repeat matched 2,989 of 3,029. Windows loopback recorded no discontinuities, invalid timestamps or valid gaps over 2 ms. Continuous recording left the game substantially below its original speed even while the compositor held extras. The preview keeps the recorder retirement policy in this profile.

#### Measuring the reserved layout on the primary display

The existing recorder policy and reserved layout ran one guarded borderless burst on the 2,560 × 1,440 primary 165 Hz display. Windows Graphics Capture saw all 423 submissions over 6.21 seconds, including 76 extra scene renders. Every extra image differed from both adjacent originals. It measured 67.93 distinct picture changes per second at 92.92% original game speed. The p95 display interval was 24.24 ms and the longest was 60.61 ms. The test window preserved the prior foreground window.

Across 363 matched original-frame intervals during the burst, time before the next framebuffer fetch was 24.80 ms at p95. In the longest sampled source interval, 60.60 of 61.43 ms elapsed between the previous capture finishing and the next framebuffer fetch, while the guest advanced one 16.68 ms field. This timing places most of that delay upstream of the new framebuffer fetch. The complete replay preserved all 3,035 originals at their source ticks, matched all 6,071 input polls and shut down with zero ordinary interpreter fallback. Windows loopback recorded zero discontinuities, invalid timestamps or valid gaps over 2 ms. Repeatable full-speed 165 Hz delivery and physical older hardware coverage remain open.

#### Isolating the cost of recording graphics commands

Five hidden Windows pursuit replays used the same OpenGL producer, 486 MHz game clock, reserved CPU layout and 165.003 Hz Direct3D 11 compositor. The full preview used two pose workers. The command-only preview used two readers on the same cores that validated packet headers and drained the shared ring without creating a renderer. An original-frame control disabled recording and both workers. All three configurations used the same input replay and original-frame path. Both recording configurations kept the recorder active during sustained gameplay pressure while leaving the cutscene retry policy and compositor speed guard active.

| Run order | Game speed in 16.97 cutscene guest seconds | Game speed in 9.99 post-cutscene guest seconds | Post-cutscene original-frame gap at p95 | Post-cutscene extra renders |
| --- | ---: | ---: | ---: | ---: |
| Command-only preview | 99.17% | 93.57% | 21.84 ms | 0 |
| Full preview | 98.23% | 90.51% | 23.95 ms | 0 |
| Original-frame control | 100.00% | 100.00% | 17.76 ms | 0 |
| Full preview repeat | 97.05% | 58.36% | 76.62 ms | 12 |
| Command-only preview repeat | 98.98% | 97.37% | 20.35 ms | 0 |

In the two command-only runs, each reader received the same 2,550–2,551 packets and about 2,035 MiB of shared payload per replay. The stream that opened after the cutscene accounted for about 1,357 MiB of that payload. Original game speed fell in both orders even with supplemental rendering disabled. The full preview slowed further and varied more between runs. These comparisons isolate the retained recording and ring-traffic path as a contributor. They leave the relative costs of recording, memory traffic and reader scheduling unresolved.

In a later 15.20 guest seconds with 909 shared framebuffer intervals, the time before the next fetch was 17.24 ms at p95 in the original-frame control, 19.18–19.53 ms in the command-only runs and 19.52–19.62 ms in the full preview. The time from fetch to publication stayed at or below 2.22 ms at p95 in all five. This trace covers the later part of gameplay and misses much of the slowest post-cutscene interval in the full preview repeat.

All replays preserved their 15,164 original submissions in source order and matched all 6,071 controller polls per run. Against the original-frame control, 12,112 of 12,115 original pictures matched at shared guest ticks. Windows loopback recorded zero discontinuities, invalid timestamps or valid gaps over 2 ms across 25,997 packets. All five shut down with zero ordinary interpreter fallback. The preview retains the gameplay pressure retirement policy. Visible high-refresh delivery and older hardware coverage still require separate validation.

#### Sampling recorder callbacks after the pursuit cutscene

A sixth replay kept both command readers and sampled about one in 256 recorder callbacks during guest seconds 3–7 and 10–14 after gameplay resumed. It also timed all 240 frame handoffs in each window, from the video thread's final command-buffer flush through its queue handoff and frame cleanup. Each window saw about 1.42 million primitive callbacks and 7.72–7.75 million vertex-memory requests. Those requests covered about 10,300 MiB per window, including repeated requests. Scaling the sample mean by call count put the inclusive primitive callbacks at about 2.0 billion elapsed counter ticks per window and their vertex-memory path at about 1.5–1.6 billion. The fully measured video-thread handoffs took 15.3–16.1 million ticks per window. The primitive and vertex scopes overlap, and the worker's asynchronous packet resolution and publication are outside the handoff scope. These timings point to checking the vertex-range reuse path before changing the frame queue.

The instrumented replay ran at 80.07% and 81.64% original game speed in the two windows. The counter includes probe overhead and thread interruptions. The replay preserved all 3,038 originals in source order and matched 3,020 of 3,030 original pictures at shared guest ticks against the original-frame control. Both readers drained 2,503 packets. All 6,071 controller polls matched, and shutdown recorded zero ordinary interpreter fallback. Windows loopback recorded 5,199 signal packets with zero discontinuities, invalid timestamps or gaps over 2 ms.

#### Comparing cached vertex checks at 165 Hz

Two opposite-order pairs compared the original protected-page check with the existing cache of writable parts of a vertex range. They used the same archived OpenGL producer, original 486 MHz guest clock, reserved cores and hidden 165.003 Hz Direct3D 11 compositor. Both command readers stayed active without pose rendering. The trial enabled the existing range-plan option specifically for vertex memory.

| Run order | Cutscene game speed | Longest cutscene source gap | Post-cutscene game speed | Post-cutscene source gap at p95 |
| --- | ---: | ---: | ---: | ---: |
| Protected-page check, first | 98.85% | 69.15 ms | 96.06% | 19.69 ms |
| Cached range plan, second | 98.33% | 97.34 ms | 97.69% | 19.27 ms |
| Cached range plan, first | 97.57% | 128.16 ms | 96.60% | 19.89 ms |
| Protected-page check, second | 96.84% | 88.24 ms | 96.17% | 19.84 ms |

The trial improved game speed by 0.43–1.63 percentage points over 9.99 post-cutscene guest seconds. The longest original-frame gap grew in both comparisons over the 16.97 cutscene guest seconds. The original picture checksums matched for all 1,200 frames in the measured post-cutscene windows and 6,019 of 6,054 pictures overall at shared guest ticks. Thirty-four differences occurred after the measured gameplay window in the first pair. Every run preserved original submission order and matched all 6,071 controller polls with zero ordinary interpreter fallback or Windows loopback discontinuities. The range-plan option stays experimental pending a pacing improvement that also preserves cutscene delivery.

#### Reusing only confirmed protected vertex ranges

A separate private build cached successful results from the existing protected-page check. It reused a result only for the same memory range, shadow buffer and write-tracking epoch. Writes to tracked pages, changes to their shadow data and mapping changes invalidate the epoch before protected memory becomes writable. A cache miss still uses the original page check and exact byte comparison when needed. The same build ran with reuse off and on in opposite orders. In the second pair, one of the two command readers also hashed the serialized command and memory-update bytes in both runs.

| Run order | Cutscene game speed | Longest cutscene source gap | Post-cutscene game speed | Post-cutscene source gap at p95 |
| --- | ---: | ---: | ---: | ---: |
| Reuse off, first | 98.24% | 77.86 ms | 94.11% | 20.95 ms |
| Reuse on, second | 97.77% | 72.85 ms | 92.39% | 20.82 ms |
| Reuse on with packet hashing, first | 98.10% | 80.54 ms | 89.57% | 21.54 ms |
| Reuse off with packet hashing, second | 97.93% | 96.71 ms | 95.05% | 20.32 ms |

All 1,541 command packets at shared gameplay ticks after the cutscene matched by SHA-256, excluding the stream bootstrap and packet host timestamps. The hashed pair also matched all 1,555 shared post-cutscene original pictures. Its cutscene matched 762 of 1,015 original pictures at shared guest ticks. In the pair without hashing, the picture comparisons matched 585 of 599 inside the measured gameplay window. These runs leave the cause of the original picture differences unresolved. Both comparisons showed slower gameplay speed with this cache. The private preview keeps the existing protected-page check.

A separate audit forced a same-value write through a protected fastmem alias and confirmed that the tracker recorded the resulting write fault. It rechecked at least 5,242,880 cache hits against the original page check in the same epoch with zero mismatches. Across the four comparative runs and the audit, the compositor preserved every original in order, the game matched all 6,071 controller polls per replay, and shutdown recorded zero ordinary interpreter fallback. Windows process loopback recorded zero discontinuities, invalid timestamps or valid gaps over 2 ms. These were hidden command-capture replays on the i5-11400 and RTX 3060 Ti.

#### Batching immediate vertex reads by primitive

A private recorder build reads the current graphics registers once per primitive and walks the cached indexed-component layout directly. Each component still scans its own indices and calls the existing recorder with the same range and update order. This uses the same loop as the preview's batched reads from frame-boundary snapshots. The trial applies to immediate vertex reads with narrow ranges and a cached layout. Sparse ranges, display-list bounds reuse and the full capture profiler use the existing component path.

Two opposite-order pairs used the same OpenGL executable, clocks and reserved CPU layout at a hidden 165.003 Hz target. Both command-ring readers drained the recording without drawing extra scenes. In the second pair, one reader also hashed each serialized packet. A separate game instance overlapped part of the test series, so small timing differences include changes in host load.

| Run order | Cutscene game speed | Longest cutscene source gap | Post-cutscene game speed | Longest post-cutscene source gap |
| --- | ---: | ---: | ---: | ---: |
| Per component, first | 98.58% | 68.48 ms | 95.76% | 27.64 ms |
| Per primitive, second | 99.09% | 66.72 ms | 96.70% | 42.94 ms |
| Per primitive with packet hashing, first | 98.09% | 81.35 ms | 92.97% | 52.34 ms |
| Per component with packet hashing, second | 95.12% | 117.34 ms | 94.48% | 26.11 ms |

A compiled fixture ran the recorder's trial loop against an independent scalar range generator. All 451,070 emitted ranges matched across 100,064 layouts, including both index widths, empty and all-sentinel inputs, unaligned buffers, and 65,535-vertex primitives. The live comparisons matched all 2,034 cutscene and 3,100 post-cutscene original picture checksums at shared ticks. One earlier picture differed in the first pair. The hashed pair matched 1,534 of 1,536 shared post-cutscene packets after excluding packet timestamps and the stream bootstrap. Both differences fell within 0.41 guest seconds of gameplay resuming. The streams reopened seven fields apart, so the replay leaves the cause of these differences unresolved.

The cutscene sample lasted 16.97 guest seconds, and the gameplay sample lasted 9.99 guest seconds. The trial improved cutscene speed and shortened the worst cutscene frame gap in both orders. Gameplay speed changed in opposite directions, and the longest gameplay gap increased in both. The four replays each matched all 6,071 controller polls, submitted their originals in source order and shut down with zero ordinary interpreter fallback. Windows loopback recorded zero discontinuities, invalid timestamps or valid gaps over 2 ms. The private preview keeps per-component recording for immediate reads while the frame-gap regressions remain open.

#### Checking protected vertex ranges before recording

A private build moved the existing protected-page check ahead of the larger memory-recording routine. This reused the same page tracker for eligible live main-memory vertex ranges. After a failed check, the recorder continued with the existing exact comparison and update logic. Deferred reads, snapshots, dynamic updates and alternate range checks used the existing path.

Two opposite-order pairs ran the same OpenGL executable with reserved cores, a hidden 165.003 Hz Direct3D 11 compositor, and two command readers. The second pair hashed the serialized packets in one reader. A separate native game process overlapped both pairs and limits attribution of timing differences.

| Run order | Cutscene game speed | Cutscene source gap at p95 | Post-cutscene game speed | Post-cutscene source gap at p95 |
| --- | ---: | ---: | ---: | ---: |
| Standard check, first | 93.72% | 42.91 ms | 75.93% | 26.50 ms |
| Early check, second | 93.45% | 32.54 ms | 75.22% | 26.26 ms |
| Early check with packet hashing, first | 97.31% | 33.11 ms | 76.10% | 26.05 ms |
| Standard check with packet hashing, second | 93.46% | 38.94 ms | 80.02% | 25.03 ms |

The sample covers 16.97 cutscene guest seconds and 9.99 guest seconds after gameplay resumed. The early check shortened the p95 cutscene source gap in both orders and lowered post-cutscene game speed by 0.72 and 3.92 percentage points. Both pairs matched all 3,085 shared gameplay pictures after the return and 1,968 of 2,032 shared cutscene pictures. The hashed pair matched 1,528 of 1,530 shared post-cutscene command packets, excluding stream bootstraps and packet host timestamps. The two differences occurred within 0.41 guest seconds of the return. The effect of the staggered stream restarts on those packets remains unresolved.

A fifth replay used the unmodified archived recorder executable. It reached 83.13% of original speed after the return under overlapping host load. It matched all 1,017 shared cutscene pictures against the hashed early-check run and matched 970 of 1,016 against the hashed standard-check run. The cutscene picture differences also occurred between the controls.

All five replays used the original 486 MHz guest clock, preserved submission order, replayed all 6,071 controller polls and shut down with zero ordinary interpreter fallback. Windows loopback recorded zero discontinuities, invalid timestamps or valid gaps over 2 ms. The preview keeps the existing vertex check. The recorder's synchronization and shared-memory publication costs still need separate measurements.

#### Timing shared packet publication and vertex locking

The private OpenGL producer recorded two hidden pursuit replays at 165.003 Hz with the original 486 MHz guest clock and reserved cores. One replay used readers that drain commands. The other used two Direct3D 11 pose renderers. The profiler recorded the elapsed writer stages for immediate packets and sampled about one in 2,048 calls to the protected-page lock. These timings include profiling overhead and thread interruptions.

| Readers | Post-return packets, excluding bootstraps | Payload | Packet copy and encoding at p95 | Total writer time waiting for a free slot |
| --- | ---: | ---: | ---: | ---: |
| Drain commands | 1,543 | 1,348.2 MiB | 164.9 µs | 0.60 ms |
| Render poses | 1,541 | 1,346.5 MiB | 156.0 µs | 0.60 ms |

The longest slot wait was 9 µs with command readers and 1 µs with pose renderers. After the cutscene, game speed reached 82.29% and 82.55% in the earlier 9.99-guest-second comparison window. Both replays kept the recorder active throughout gameplay pressure. The pose renderers submitted 1,295 extra renders over the full replay and held extras after the return.

The video thread reached the vertex lock 2,702,538 and 2,726,676 times in the two four-guest-second windows after the return, with identical call counts in both runs. Across the four windows, sampled acquisition averaged 119–140 elapsed TSC ticks. The code inside the lock and its release averaged 112–180. The writer's free-slot checks accounted for little elapsed time in this profile. The repeated vertex checks are on the video thread's path to the next original frame.

The first profiling attempt exceeded the command-only readers' 12-second progress timeout while they were waiting for a replacement stream to receive its first packet. Both readers exited, and the writer subsequently stopped on a full ring. The readers now wait for that first packet while watching for producer exit or a terminal stream. Packet arrivals still start the progress deadline. A compiled Windows fixture gave the old and updated readers the same first packet after 12.8 seconds. The old reader exited at its timeout and the updated reader drained the packet. The corrected pursuit run drained 2,466 packets in both readers. The supervised pose renderers already wait for the first scene through the producer lifecycle.

#### Comparing small vertex ranges directly

One exploratory pair raised the minimum range for protected-page tracking from 128 to 512 bytes. Ranges below the new minimum used the existing exact byte comparison. Both runs used the same instrumented producer and one packet-hashing reader under the hidden 165.003 Hz command-only schedule.

| Minimum protected range | Calls to the vertex lock in each four-second gameplay window | Post-return game speed | Cutscene source gap at p95 |
| --- | ---: | ---: | ---: |
| 128 bytes | 2,702,538 and 2,726,676 | 95.80% | 26.46 ms |
| 512 bytes | 1,817,249 in both | 96.78% | 35.02 ms |

The trial removed 32.8–33.4% of the lock acquisitions. Both runs matched all 1,017 shared cutscene original pictures and all 600 originals in the 9.99-second gameplay sample. Later gameplay matched 730 of 766 originals. Only 1,273 of 1,532 shared post-cutscene command packets matched by SHA-256 after excluding packet host timestamps and stream bootstraps. Staggered stream openings and later picture differences limit attribution. The preview keeps the 128-byte minimum. Packet equivalence and cutscene pacing need to hold before adopting a higher threshold.

The two profiling runs and the two small-range replays kept original submission order, the 486 MHz guest clock, and all 6,071 controller polls. All four exited with zero ordinary interpreter fallback and no Windows loopback discontinuities, invalid timestamps, or valid gaps over 2 ms.

#### Reusing verified pages across vertex ranges

The private recorder now tests a thread-local bitset of protected pages. A successful check under the write-tracker lock records every page covered by the request. Other vertex ranges can reuse the check if all their pages are marked and the write-tracker epoch and shadow buffer still match. A write fault, shadow invalidation or mapping transition clears the proof on the next lookup. Unverified ranges use the existing locked check and exact comparison.

A compiled Windows fixture compared 268,355 range checks with a scalar reference, including unaligned endpoints, spans crossing a bitset word, and reset and full-memory checks. A native audit then forced writes through a protected fastmem alias and verified at least 18,874,368 positive lookups through the reference check. It observed the write probe on 5 capture stops and recorded no same-epoch mismatches.

In the first hidden 165.003 Hz pair, two readers drained and hashed command packets without drawing poses. Post-cutscene game speed rose from 74.42% to 91.73% across the same 9.99 guest seconds. The p95 original-frame gap fell from 26.65 to 21.46 ms. The pair matched all 1,553 shared post-cutscene original images and 1,545 of 1,546 shared command packets. The single packet difference occurred about 0.10 guest seconds after the return, near the replacement stream opening. Additional game processes were active during the comparison.

In reverse order, post-cutscene game speed rose from 92.97% to 94.09%. Game-process CPU time fell from 1.480 to 1.443 CPU seconds per guest second. Other measured game processes used at least 9.42–9.53 CPU seconds during those windows. The p95 original gap moved from 20.69 to 20.84 ms and the worst gap grew from 27.45 to 31.93 ms. That pair matched 1,282 of 1,538 shared post-cutscene command packets. The two standard replays matched 701 of 1,545 shared packets, and the two reuse replays matched 923 of 1,539. The original image differences also occurred in the same-mode comparisons. These runs show the CPU cost change and leave cross-run packet determinism open.

A full hidden pair then rendered poses with two Direct3D 11 workers. It used the same 165.003 Hz target and enabled the existing capture retirement and recovery rules.

| Page check | Cutscene submissions per wall second | Post-cutscene game speed | Post-cutscene extra renders | Post-cutscene submissions per wall second |
| --- | ---: | ---: | ---: | ---: |
| Reuse | 126.06 | 78.16% | 75 | 52.72 |
| Standard | 123.16 | 98.00% | 92 | 67.76 |

The full pair matched all 3,033 shared original pictures. Across 455 shared post-cutscene intervals when both capture streams were inactive, the reuse run measured 81.33% game speed and the standard run measured 103.61%. Slower game progress persisted outside the recorder's active windows. The page reuse path stays experimental pending a repeatable gain with pose rendering active.

All seven pursuit replays kept the 486 MHz guest clock and the original submission order, matched all 6,071 input polls per replay, and shut down with zero ordinary interpreter fallback. Windows process loopback recorded zero discontinuities, invalid timestamps or valid timestamp gaps over 2 ms. The compositor ran hidden on the local i5-11400 and RTX 3060 Ti.

#### Measuring pose-worker activity after retirement

The hidden 165.003 Hz preview sampled process CPU time and Windows GPU Engine running time about four times per second. In the post-cutscene window, the two pose workers together used 0.636 CPU seconds and 0.064 3D engine seconds per wall second while recording was active. In samples outside recording and the first 750 ms after retirement, the same workers used 0.030 CPU seconds per wall second and recorded zero 3D engine time. An original-frame-only replay reached 100.01% game speed in that window, and the full preview reached 99.65% with 167 extra scene renders. The measurements put most worker activity inside the active stream. [Windows GPU counter collection](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetrawcounterarrayw)

One midpoint worker on the same core layout and 165.003 Hz schedule reached 99.80% game speed after the return. It supplied 65.42 compositor submissions per wall second, compared with 76.38 for two workers. In the cutscene, one worker supplied 95.46 submissions per wall second and two supplied 127.15. Total pose-worker CPU time after the return was 0.062 CPU seconds per wall second with one worker and 0.182 with two. The preview rearmed at different times, so the CPU comparison includes the number of frames sent to each worker.

#### Resuming poses after a delayed stream replacement

The worker used an eight-second deadline to wait for a replacement stream. The test supervisor delayed the first eligible replacement during post-cutscene gameplay by 10.25 wall seconds. Both reference workers exited waiting for their replacement. The game still submitted all 3,032 original frames in order and finished the replay.

The trial supervisor publishes the ready marker after reserving the new stream, then signals a manual-reset event for that stream. Both workers can wait on the same event and still respond to producer or supervisor exit. An unsupervised worker retains its bounded wait. In the delayed native replay, the replacement was published after 10.285 seconds. Both workers resumed with their original process IDs and submitted 157 more poses at or after the replacement stream opened. Both replays matched all shared original picture checksums. [Windows manual-reset events](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createeventa)

Over about 5.8 sampled wall seconds within the deliberate wait, the reference workers used 0.484 combined CPU seconds and the trial used 0.281. Neither recorded any 3D engine time during that interval. The delay occurred at different post-cutscene stream boundaries in the two runs. All runs used the 486 MHz guest clock, replayed all 6,071 input polls and shut down with native dispatch and zero ordinary interpreter fallback.

The Windows readiness fixture checked that the replacement event wakes both readers, stays scoped to its stream, and yields to shutdown when both events are signaled. A worker rebuilt against that checked-in helper recovered a second delayed replacement after 10.268 seconds and submitted 161 more poses after the stream opened. It preserved all 3,038 originals in order, matched all 3,032 original picture checksums shared with the reference, and replayed all 6,071 input polls. It reached 85.15% original game speed in the post-cutscene sample. Sustained post-cutscene pacing remains open.

#### Checking why pursuit capture retires under pressure

Replaying the original frame timestamps from four hidden 165.003 Hz OpenGL pursuit runs reproduced all 67 logged speed-guard transitions. Each of the 33 pressure retirements followed two slow windows. Removing the excess time from the largest interval that exceeded the 40 ms presentation reserve still left all 66 triggering windows below 93% original speed. The guard stays in place for these sustained slowdowns.

#### Scanning indexed vertex bounds without a per-index sentinel check

A private recorder trial found the minimum and maximum in one scan for primitives of at least eight vertices. It returned the existing empty bounds for all-sentinel inputs and used the existing scan when valid indices and skip sentinels occurred together. A compiled fixture matched the existing bounds for 20,000 layouts with 8-bit and big-endian 16-bit indices, including unaligned data, zero vertices, mixed and all-sentinel inputs, and 65,535-vertex draws. A live audit compared at least 2,097,152 16-bit ranges against the existing implementation without a mismatch.

The Windows trial used the same OpenGL producer executable, reserved cores, two Direct3D 11 feature-level 10.0 workers, and hidden 165.003 Hz compositor. The comparison spans 16.97 guest seconds in the cutscene and 9.99 guest seconds after the return.

| Scan mode | Cutscene game speed | Cutscene submissions per wall second | Post-return game speed | Post-return extra renders |
| --- | ---: | ---: | ---: | ---: |
| Existing scan | 93.27% | 99.06 | 93.00% | 88 |
| Trial scan | 89.88% | 99.43 | 90.08% | 0 |
| Trial with bounds audit | 91.71% | 101.34 | 100.33% | 69 |
| Existing scan repeat | 84.52% | 46.13 | 89.20% | 0 |

The repeat missed the harness's cutscene extra-render target because its first capture opened after the return. All four runs retained their original frames at source ticks, completed all 6,071 input polls, and shut down with zero ordinary interpreter fallback. Windows loopback had no discontinuities, invalid timestamps or valid gaps over 2 ms. All 1,017 shared cutscene original picture checksums matched. The first control diverged later in gameplay. The candidate, audit and repeat control matched at all 600 sampled gameplay ticks and 773 later ticks. The two controls varied in performance and image checksums. The scan stays private while a repeatable pacing improvement remains unverified.

#### Measuring original-only pacing with the native Windows power policy

Two hidden OpenGL pursuit replays delivered only original frames to the 165.003 Hz compositor. Command recording and pose workers were disabled. Windows reported that the runner had already opted out of execution-speed throttling and timer-resolution throttling. Reasserting the execution-speed policy in the second replay left both reported settings unchanged. The pinned runtime requests both opt-outs when it increases timer resolution. [Windows process power policy](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessinformation)

The replays held 95.69% and 97.44% original game speed during the matched 16.97-guest-second cutscene, with longest source gaps of 110.17 and 84.83 ms. After the return, they held 99.74% and 100.00% over 9.99 guest seconds, with longest source gaps of 24.54 and 20.68 ms. Both preserved their original submissions in order, matched all 6,071 input polls, and shut down with native dispatch and zero ordinary interpreter fallback. Windows audio reported no discontinuities, invalid timestamps or valid gaps above 2 ms. All 1,017 shared cutscene images and all 600 images in the measured gameplay interval matched. The cutscene tail gaps still occur with the recorder off. Repeatable high-refresh gameplay after the return remains a separate measurement.

#### Tracing the slow cutscene intervals on both backends

The private 165.003 Hz pursuit runner moved the framebuffer and FIFO timing scopes to the cutscene. Each hidden run measured 927 consecutive intervals at shared guest ticks. The game used three reserved i5-11400 cores and the original 486 MHz clock. The first two runs delivered originals only. The third used the same Direct3D 11 producer with recording and two pose workers.

| Mode | Cutscene game speed | Longest source interval | Framebuffer fetch through publication at p95 | Median FIFO wait over 41 three-field intervals |
| --- | ---: | ---: | ---: | ---: |
| OpenGL, originals only | 98.39% | 75.00 ms | 1.49 ms | 13.99 ms |
| Direct3D 11, originals only | 97.05% | 77.44 ms | 0.67 ms | 16.66 ms |
| Direct3D 11, two pose workers | 83.23% | 248.98 ms | 0.67 ms | 19.53 ms |

Both original-only runs had 41 source intervals spanning three NTSC fields, or 50.05 ms in guest time. Their median wall intervals were 55.54 ms on OpenGL and 60.92 ms on Direct3D 11. Most elapsed time was before the next framebuffer fetch. The longest OpenGL interval spanned four fields in guest time and added 8.27 ms of host time. The longest Direct3D 11 original-only interval spanned three fields and added 27.39 ms. The FIFO processing and emulation-thread wait measurements overlap.

The Direct3D 11 pose run submitted 151.29 images per wall second at 97.92% original speed over the first 7.82 guest seconds of the matched cutscene sample. Two other game processes started before its later sample. The later interval fell to 74.50% original speed, and the longest source gap included 161.19 ms of emulation-thread FIFO wait overlapping 159.59 ms of video-thread FIFO processing. It submitted 120 extra renders at 94.89% game speed in the 9.99-guest-second post-return sample. Separate host activity limits how much of that slowdown can be attributed to the preview workload. Both original-only runs reached at least 99.81% after the return.

Across all three runs, original frames arrived in order at their selected guest ticks, all 6,071 input polls matched, and native shutdown reported zero ordinary interpreter fallback. The Direct3D 11 runs matched all 3,031 common original picture checksums. Windows loopback recorded no discontinuities, invalid timestamps or valid timestamp gaps above 2 ms. These runs measured hidden submissions. The recurring cutscene waits precede the framebuffer readback on both backends, and sustained visible delivery remains unverified for this test.

#### Applying the current register and transform fixes to the preview

The private pursuit producer was still using earlier graphics register and transform-state code. The rebuilt producer applies the checked-in BP optimization before it obtains rendering managers and the current XF dirty-range logic for writes that touch transform tables. Both versions used Direct3D 11 for the game, two pose workers, the 486 MHz guest clock, the same input replay, and the same hidden 165.003 Hz schedule.

| Measurement | Reference first, reference → rebuilt | Rebuilt first, reference → rebuilt |
| --- | ---: | ---: |
| Cutscene game speed | 89.24% → 92.93% | 93.91% → 95.37% |
| Cutscene submissions per wall second | 98.14 → 103.46 | 107.93 → 114.83 |
| Cutscene original-frame gap at p95 | 58.44 → 39.85 ms | 38.79 → 36.60 ms |
| Longest cutscene original-frame gap | 271.97 → 89.36 ms | 79.81 → 100.27 ms |
| Post-return game speed | 92.30% → 94.96% | 95.11% → 97.56% |
| Post-return submissions per wall second | 62.53 → 64.43 | 68.43 → 70.09 |

The comparison covers about 17 guest seconds of cutscene and 9.99 guest seconds after the return. In reverse order, where the sampler found no other native game processes, the rebuilt producer used 3.9% less CPU per guest second in the cutscene and 7.6% less after the return. Separate game processes used 15.68 and 13.45 CPU seconds during the first pair's cutscene samples. The runs compare both fixes together.

The pairs matched all 3,027 and 2,908 common original picture checksums, respectively. The second rebuilt run recorded the room return 34 guest video fields later than its reference. All four runs delivered all original frames in order and replayed all 6,071 input polls. Windows audio reported no discontinuities, invalid timestamps or valid gaps over 2 ms. Native shutdown recorded zero ordinary interpreter fallback steps. The private comparison harness now defaults to the rebuilt producer. Worst-case cutscene gaps, repeatable transition timing and sustained visible high refresh remain open.

#### Locating the variation in pursuit room-return timing

The rebuilt producer and its reference detected the cut and return on the same original sequence numbers. The rebuilt replay was one guest field later at the cut. Two original intervals into the cutscene, the selected framebuffer hold lasted 3.003 guest seconds in the rebuilt replay and 2.436 guest seconds in the reference. After that hold the original timestamps stayed 35 fields apart until the return narrowed the difference to 34 fields. All 2,701 original picture checksums from the first capture through the shared playback endpoint matched by sequence.

Two earlier original-frame controls with pose capture disabled recorded the same two variants. The holds were 3.003 and 2.419 guest seconds, and the reported return ticks matched the long and short variants of the rebuilt-producer comparison. The timing difference arises at cutscene entry, before the preview's room-return detection.

#### Measuring the rebuilt preview on the primary display

The rebuilt Direct3D 11 producer ran the same Disc 2 pursuit at the original guest clock. A guarded fullscreen window opened on the 2,560 × 1,440 primary display at 165.003 Hz after gameplay returned. The first replay used two pose workers and the second disabled both recording and the workers. Windows Graphics Capture matched every submission marker in the observed spans of 6.19 and 6.21 seconds, respectively. It measured 53.82 and 53.17 distinct picture changes/s, all from original frames. The speed guard had already retired recording when the first window opened and held extra renders throughout the sample.

The third replay kept recording and the workers disabled and opened the same guarded window without Windows Graphics Capture. The following speeds come from the original guest and host timestamps. The adjacent samples cover two wall seconds on either side of each 6.50-second fullscreen interval.

| Mode | Game speed before fullscreen | Game speed in fullscreen | Game speed after fullscreen | Fullscreen original `Present` call at p95 |
| --- | ---: | ---: | ---: | ---: |
| Two pose workers with display capture | 90.06% | 89.74% | 86.80% | 0.089 ms |
| Originals only with display capture | 100.29% | 88.44% | 100.47% | 0.096 ms |
| Originals only with display capture disabled | 101.13% | 93.84% | 105.02% | 0.127 ms |

With display capture disabled, the compositor submitted 56.25 originals/s while fullscreen. These are submission timestamps. The comparison reproduced a visible-window slowdown even with recording, pose rendering and the display sampler disabled. Short `Present` calls put the remaining delay outside the measured call itself. All three runs submitted their original frames in order and replayed all 6,071 controller polls. Both original-only runs matched all 3,026 common original picture checksums. Windows audio reported no discontinuities or invalid timestamps and the native runners shut down with zero ordinary interpreter fallback.

#### Checking the cost of a smaller fullscreen backbuffer

A timed-out diagnostic had left a native child running during the earlier original-only display tests. The child shut down through its own automation directory before the new comparisons. The replay wrapper now requests native shutdown when a timing check fails. Other local game probes overlapped parts of the following runs.

The private Direct3D 11 compositor kept its 2,560 × 1,440 window on the primary 165.003 Hz display. One replay used a matching backbuffer and the other requested a 1,280 × 720 backbuffer with DXGI scaling. Both replays disabled recording, pose workers and Windows Graphics Capture. The smaller backbuffer reduced the compositor's measured 3D engine time from about 1.5 to 1.2 ms per wall second during fullscreen. Game speed was 87.01% at the full size and 87.73% at half width and height, compared with 99.83% and 99.39% before the windows opened. The slowdown remained after the diagnostic child was closed. The preview keeps the full-size backbuffer. [DXGI scaling behavior](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/ne-dxgi1_2-dxgi_scaling)

#### Running the fullscreen preview with normal desktop scheduling

Another replay used the full 2,560 × 1,440 backbuffer and let Windows schedule the game, compositor and audio collector across all 12 logical CPUs. The reserved layout had assigned three physical cores to the game and another core to the compositor and audio collector. Recording, pose workers and Windows Graphics Capture stayed disabled for this comparison. With the full CPU mask, the game ran at 100.02% before the fullscreen window opened, 99.98% while it was visible, and 100.07% after it hid. The compositor submitted 59.99 original frames/s during the 6.50-second interval. It matched the checksums of all 3,029 original pictures shared with the reserved full-size run. This run measures source speed and submissions on the full CPU mask.

With both pose workers and Windows Graphics Capture active, the same CPU mask sustained 99.54% original game speed over the 6.22-second observed fullscreen interval. The image changed 66.26 times/s. Windows Graphics Capture recovered 413 of 414 markers, including 42 newly rendered poses. All 38 supplementary crops with both neighboring originals available differed from both. The original-only and pose runs matched all 3,032 shared original picture checksums. Both preserved the original submission order, matched all 6,071 input polls and shut down with native dispatch and zero ordinary interpreter fallback. The speed guard held extra rendering over 121 originals in the observed interval. The private full-CPU replay now uses the normal scheduler mask by default. Sustained 165 Hz output and physical older hardware remain open.

#### Checking work during post-cutscene capture

Two more guarded fullscreen runs used the same Direct3D 11 producer, primary display and full Windows CPU mask. One used a single midpoint worker. The other kept both workers and enabled the existing option to skip interpolating transforms when the worker already knows it will omit a pose image.

| Worker profile | Game speed during the observed fullscreen interval | Distinct picture changes/s | Captured supplemental images | Longest observed picture interval |
| --- | ---: | ---: | ---: | ---: |
| Two workers | 99.54% | 66.26 | 42 | 36.36 ms |
| One midpoint worker | 97.74% | 67.57 | 56 | 54.55 ms |
| Two workers with held-pose calculations skipped | 97.57% | 64.91 | 41 | 66.67 ms |

The skip trial reported 46,139 changed matrices across 488 omitted packets, compared with 375,756 across 507 in the two-worker reference. All 56 single-worker and all 37 skip-trial supplemental crops with both neighboring originals available differed from both. With one worker, active recording occupied 4.44 of the 9.99 guest seconds after the return, compared with 1.23 with two workers. During those active intervals the game ran at 91.41% and 88.06%, respectively, and it ran above 100% across the remaining intervals. Both worker variants remain opt-in for testing.

A hidden replay kept command capture running and replaced both pose renderers with readers that only drained packets. Post-cutscene game speed still measured 93.59% across the same 9.99 guest seconds, compared with 99.99% in the original-frame control with recording disabled. Each reader drained 2,515 packets across four streams, with about 1,357 MiB per reader from the post-cutscene stream. The replay measures recording and shared-ring traffic together. Its checksums matched all 3,026 common original pictures from the originals-only control. Every run delivered all original frames at their guest timestamps and replayed all 6,071 input polls. Windows audio reported zero discontinuities, invalid timestamps or valid gaps over 2 ms, and native shutdown recorded zero ordinary interpreter fallback.

#### Retaining vertex-page checks across unrelated writes

The private recorder remembers pages that the locked check proved equal to the capture buffer and protected through every mapped alias. A write or snapshot change expires the affected pages before they become writable. A mapping change or an unclassified invalidation expires the entire cache. Ranges without a current proof still use the existing comparison. The Windows fixture exercised three views of the same memory, a write on the second page of a two-page range, capture-buffer changes, and a mapping reset.

The native audit forced a write through a guest alias and checked at least 18,874,368 cached hits against the locked reference. At least 18,837,213 of those hits reused a proof after the global epoch had changed. The audit completed with every shared original image checksum matching the locked reference.

The timed tests used the same Direct3D 11 producer in both modes, the 486 MHz guest clock and the full 12-logical-CPU Windows mask. The compositor stayed hidden at 165.003 Hz. Both consumers drained the recorded commands without rendering extra poses. Timing covers 16.97 guest seconds of cutscene and 9.99 guest seconds of post-return gameplay.

| Measurement | Reference first, reference → reuse | Reuse first with command hashing, reference → reuse |
| --- | ---: | ---: |
| Cutscene game speed | 96.02% → 98.63% | 96.54% → 98.68% |
| Cutscene original-frame gap at p95 | 43.58 → 23.61 ms | 33.31 → 27.42 ms |
| Post-return game speed | 84.69% → 94.67% | 85.76% → 95.22% |
| Post-return original-frame gap at p95 | 23.85 → 20.08 ms | 23.88 → 20.58 ms |
| Post-return game-process CPU seconds per guest second | 1.624 → 1.463 | 1.589 → 1.452 |

The pairs matched all 3,029 and 3,026 common original picture checksums, respectively. The hashed comparison matched 1,536 of 1,538 common post-return packets. The reference and trial reopened recording a tenth of a guest second apart. Both differences occurred in the first half guest second after the return. The two consumers still drained approximately 1,360 MiB each after the return with reuse enabled.

In a separate pair, both recorders opened their only stream at the same guest tick after the return. All 1,459 shared post-bootstrap packet hashes and all 3,029 common original picture checksums matched. This configuration reached 92.84% post-return game speed with reuse and 93.19% with the locked check. Across the audit and timed replays, every original submitted in order, all 6,071 input polls matched, native shutdown reported zero ordinary interpreter fallback, and Windows loopback recorded no discontinuities, invalid timestamps or valid gaps over 2 ms.

With both renderers enabled and the speed guard active, the cutscene reached 123.78 hidden submissions/s with reuse and 122.51 with the locked check. The sampled gameplay reached 71.12 and 71.71 submissions/s at 99.27% and 99.54% game speed. Recording stayed active for 1.50 guest seconds in both gameplay samples. During those active periods, reuse reached 85.11% game speed, compared with 82.50% for the locked check. The longest post-return source gap grew from 47.21 to 61.49 ms. In both runs, that gap began at the same stream restart, 6.69 guest seconds after the return. All 3,032 common original picture checksums matched. These are compositor submissions, with no physical display measurement for this trial.

#### Removing first-packet copies at stream restarts

At the previously measured restart 6.69 guest seconds after gameplay resumed, the next original took 47.21 and 61.49 ms with two pose workers. The originals-only replay took 16.75 ms at the same guest tick, and a replay keeping an established recorder active with command-only readers took 15.96 ms. In the two-worker runs the writer published the first packet about 19 ms into the gap. Both workers loaded it about 25–41 ms into the gap.

The current private producer still copied its first frame into the recording file and cloned that file for the writer. A relink carries forward the earlier ownership-transfer changes onto the current Direct3D 11 producer. It moves the first packet and the graphics bootstrap into the writer together. Eligible live shared streams put the command bytes and ordered memory updates in packet zero and keep the FIFO addresses in the bootstrap. Local recordings use the full file with its first frame. A native audit matched four transferred graphics bootstraps and all four corresponding first command packets against their copies, including 25.09 MB of command and update data.

Two opposite-order comparisons used the same producer, two Direct3D 11 feature-level 10.0 workers, the original 486 MHz guest clock and hidden output at 165.003 Hz. The producer timing starts before adding the first frame and ends once the asynchronous writer accepts it. The restart medians cover six to eight post-return starts per run. The 9.99-guest-second gameplay sample is aligned across runs.

| Measurement | Copy first, copy → move | Move first, copy → move |
| --- | ---: | ---: |
| Median producer handoff at a post-return start | 7.98 → 0.92 ms | 7.84 → 0.98 ms |
| Median gap after the first original in a post-return stream | 50.19 → 40.50 ms | 48.21 → 43.84 ms |
| Post-return game speed | 100.56% → 99.65% | 97.99% → 99.77% |
| Post-return offscreen submissions/s | 68.63 → 71.99 | 96.00 → 67.79 |

The reverse pair opened its first post-return stream at the same guest tick. The producer handoff fell from 7.34 to 0.88 ms, and the gap before the next original fell from 40.96 to 38.44 ms. The two pairs matched all 3,027 and 3,034 common original picture checksums, respectively. Continuous capture and supplemental draw counts varied across the replays.

Another pair kept producer ownership transfer on and enabled the existing option to move the decoded first packet into each Direct3D 11 worker's recording. Median storage time across 22 bootstraps per mode fell from 4.86 to 1.65 ms, including the work to load the graphics registers. Both modes opened the first post-return stream at the same guest tick. The next original arrived after 41.50 ms with the copy and 35.42 ms with the move. All 3,034 common original picture checksums matched.

During sampled gameplay, the move reached 99.65% game speed and 81.17 offscreen submissions/s. The copy reached 96.59% and 104.77 submissions/s. Recording stayed active for 2.62 and 5.16 guest seconds, respectively, out of the same 9.99-second interval. Both ownership options remain available in the private preview. The comparisons establish lower first-packet costs and leave a repeatable increase in sustained output unverified.

One OpenGL producer replay with both moves enabled reached 125.99 offscreen submissions/s at 98.29% game speed after the cutscene, with 682 additional scene renders in the 9.99-guest-second sample. The largest original-frame gap in that interval was 38.44 ms. This checks the OpenGL producer with the same Direct3D 11 workers on the local RTX 3060 Ti. All replays preserved the original submission order and all 6,071 controller inputs. Native shutdown reported zero ordinary interpreter fallback. Windows audio reported no discontinuities, invalid timestamps or valid gaps over 2 ms.

#### Checking the longer OpenGL replay on the primary display

The same OpenGL producer and two Direct3D 11 workers ran for 45.93 guest seconds after the return. Both first-packet moves were enabled. After the recorded input ended, the private replay submitted neutral input to port 1 and continued running. An initial attempt ended before the guarded fullscreen window because its 12-second wait expired during slow gameplay. The successful test harness waits longer for the required guest tick and keeps the desktop activity guard in place.

Windows Graphics Capture recovered 677 of 686 submission markers during 6.21 sampled seconds on the 2,560 × 1,440 primary display at 165.003 Hz. Two pairs shared a capture timestamp. The checker counted one observation for each tied timestamp and measured 108.60 distinct picture changes/s at 95.43% game speed. It independently observed 324 supplemental markers. All 305 supplemental crops with both neighboring originals sampled differed from both. The p95 and longest observed picture intervals were 18.18 and 24.24 ms. [Capture checker](../scripts/check_display_capture.py)

| Source interval | Guest seconds | Game speed | Compositor submissions/s | Longest interval without a supplemental submission |
| --- | ---: | ---: | ---: | ---: |
| Recorded gameplay after the return | 24.44 | 97.42% | 118.62 | 3.20 s |
| Neutral input after the recorded route | 14.98 | 97.58% | 149.61 | 1.60 s |
| Recorded gameplay with originals only and hidden output | 24.44 | 100.00% | 59.94 | — |
| Neutral input with originals only and hidden output | 14.98 | 100.00% | 59.94 | — |

Both runs kept every original submission in order and matched all 6,071 recorded inputs. The 3,766 common original checksums from cutscene entry through the extended replay matched. One common earlier image differed. Both completed native shutdown with zero ordinary interpreter fallback. Windows loopback recorded no discontinuities, invalid timestamps or valid gaps over 2 ms.

A separate hidden pair combined the vertex-page trial with both first-packet moves. It used the same OpenGL producer binary, both Direct3D 11 workers and the same extended route. During the 24.44-guest-second recorded section, page reuse raised game speed from 97.86% to 98.53% while offscreen submissions moved from 148.10 to 147.30 per second. During the neutral section, game speed rose from 97.72% to 98.74% and submissions rose from 143.44 to 150.53 per second. The longest original-frame gap in the recorded section shortened from 39.21 to 37.12 ms. Both runs went about 1.6 seconds without a supplemental draw. All 4,237 shared original picture checksums and all 6,071 recorded input polls matched. Native shutdown and Windows loopback checks passed. The combined configuration remains experimental pending repeatable visible results.

#### Retrying gameplay capture after the speed guard recovers

Across the longer fullscreen replay and the hidden vertex-page pair, the speed guard ended its hold 0.801 guest seconds after each of nine gameplay retirements during the recorded route. The recorder still waited until 1.602 seconds to rearm in eight cases and 3.203 seconds in one. The first supplemental draw followed at 1.635 or 3.237 seconds. The guard and recorder both contribute to the pause.

The adaptive gameplay policy allows a first retry after 0.8 guest seconds. The speed, scene, geometry and worker readiness checks still apply. If pressure returns within two guest seconds of the actual rearm, the next delay doubles up to 3.2 seconds. The native transition fixture verified the delay boundaries, a rearm delayed by worker readiness, the cap and reset after a restore. The private player can select either retry policy.

Two opposite-order comparisons used the same instrumented OpenGL producer, both Direct3D 11 workers, both first-packet moves and vertex-page reuse. The compositor stayed hidden and targeted 165.003 Hz. The table covers the matched 24.44 guest seconds of recorded gameplay after the return. The retry delay is measured from retirement to the original paired with the first submitted supplemental render.

| Measurement | Existing policy first, existing → adaptive | Adaptive first, existing → adaptive |
| --- | ---: | ---: |
| Capture retirements during recorded gameplay | 2 → 6 | 6 → 8 |
| Median delay until the first supplemental render | 2.44 → 1.23 guest s | 3.24 → 1.64 guest s |
| Game speed | 98.08% → 98.88% | 98.99% → 98.43% |
| Offscreen submissions/s | 139.78 → 126.67 | 83.56 → 104.02 |
| Longest interval without a supplemental submission | 3.18 → 3.20 s | 3.21 → 3.21 s |

The fastest adaptive restart submitted an extra render 0.834 guest seconds after retirement. Both pairs matched all 4,231 shared original picture checksums, and each run preserved the 6,071 recorded inputs. Native shutdown and Windows loopback checks passed. Earlier retries increased the number of retirements and left the longest gaps near 3.2 seconds. The preview keeps the existing retry policy and retains the adaptive variant in the private test build.

One additional native replay kept the existing retry policy and used a single Direct3D 11 feature-level 10.0 pose worker. Windows confined the game, worker, compositor and audio collector to one logical processor on each of two physical i5-11400 cores. The same OpenGL producer reached 68.01 hidden submissions/s at 100.01% original game speed during the recorded gameplay sample. It reached 69.00 submissions/s at 98.83% game speed during the neutral extension. Both intervals had gaps of about 3.22 seconds without extra renders.

The constrained replay submitted all 4,236 originals in order, matched all recorded inputs and shut down with zero ordinary interpreter fallback or Windows loopback discontinuities. Against the full-CPU replay with the existing policy, all 2,754 common post-return pictures matched at their guest ticks. The cutscene matched all 1,017 pictures in sequence. A stretch of 47 cutscene pictures arrived one guest video field later on the two-core allocation, producing 46 differences when compared by guest tick. This run verifies the profile on the local PC under a two-core limit. Older physical CPUs and GPUs still need direct validation.

#### Scanning adjacent vertex indices together

The private OpenGL producer now has a trial that scans groups of consecutive big-endian 16-bit fields in one pass over a primitive. SSE2 integer operations compute each field's minimum and maximum. The skip index is excluded from each maximum and retains the original all-skip result. Loads stay within the vertex stride, and the recorder applies the resulting guest-memory reads in the same component order. Other layouts and the existing display-list bounds path use their regular scans.

The compiled fixture matched 124,884 index ranges against a scalar reference, including narrow and unaligned strides, input against a protected page boundary, mixed skip indices and the 65,535-vertex limit. The native command-reader audit compared 91,730,572 grouped ranges out of 92,412,661 eligible cached-layout components. All bounds matched the original scan across 515,160,322 indices. Both readers drained 3,749 packets and the game submitted all 4,234 original images in order.

In a same-binary capture-only comparison with command hashing active, the 24.44-guest-second recorded gameplay sample rose from 95.13% to 100.10% game speed. Game-process CPU time in the matched 9.99-guest-second window fell from 1.570 to 1.434 CPU seconds per guest second. The original-frame gap at p95 in the longer sample fell from 21.60 to 18.03 ms. The separate neutral interval ran at 98.93% speed in the reference and 97.14% in the trial. All 2,455 shared packet hashes from half a second after the return through the controlled neutral interval matched. One packet differed close to the staggered stream openings, and 126 differed after the controlled interval before exit.

| Two active pose workers | Scalar scan | Grouped scan |
| --- | ---: | ---: |
| Recorded gameplay speed | 97.28% | 97.94% |
| Recorded gameplay offscreen submissions/s | 130.87 | 131.68 |
| Neutral interval speed | 98.50% | 97.90% |
| Neutral interval offscreen submissions/s | 72.58 | 162.97 |
| Longest interval without an extra render during neutral input | 3.25 s | 48.30 ms |

The first 9.99 guest seconds of sampled gameplay had fewer submissions with the grouped scan, falling from 155.03 to 141.82 per second. Eleven original images in that window matched by sequence with a one-field timing shift. Both runs replayed all 6,071 recorded controller polls, submitted every original in order and shut down with zero ordinary interpreter fallback. Windows loopback reported no discontinuities, invalid timestamps or valid gaps over 2 ms. The trial stays opt-in pending repeatable gains during active gameplay and a visible check.

The checked-in scanner and its CMake fixture reproduce the 124,884 scalar comparisons. The preview relink using that header reproduced all 743 machine-code sections of the recorder object used in the timing runs. [SSE2 bounds scan](../src/vertex_index_bounds.h)

#### Retaining protected texture checks across unrelated writes

The existing private OpenGL producer uses a texture range plan that expires when the write tracker's global epoch changes. The trial keeps a plan across a classified write if none of its previously protected pages changed. It rechecks affected pages and still compares every uncovered span byte for byte. A mapping or shadow change invalidates the affected proof before reuse. The existing texture comparison handles unavailable plans.

The Windows fixture used three aliases of the same mapped memory. It verified partial coverage, unrelated writes, writes to protected texture pages, changes to the recorder shadow, promotion of an exposed range on a later epoch, unclassified invalidations and remapping. It also verified 64-page masks and the fallback for wider ranges or a different live mapping. All fixture classifications matched the byte comparison.

The native OpenGL command-reader audit matched the byte comparison for all 1,835,190 classified texture reads. It retained 313,729 of those plans across intervening write epochs. Protected pages accounted for 104.92 GB out of 106.84 GB of requested bytes in the classified ranges, including repeated requests. Both command readers drained 3,702 packets, and the game submitted all 4,237 originals in source order.

In the capture-only pair, both readers hashed the packets with the same producer binary and the original 486 MHz guest clock. Game-process CPU time in the matched 9.99-guest-second sample fell from 1.454 to 1.403 CPU seconds per guest second, a 3.5% reduction. The full 24.44-guest-second recorded portion ran at 100.00% and 99.93% original speed, respectively. Original video intervals at p95 were 18.25 and 18.76 ms. From half a guest second after the return through the controlled neutral interval, all 2,455 packet hashes at shared guest ticks matched. Two packet hashes differed within the first half second, and the original pictures matched at all shared ticks after the return.

The rendered comparisons used the same producer binary, two Direct3D 11 feature-level 10.0 workers and hidden output at a 165.003 Hz target. The game clock stayed at 486 MHz. Each pair replayed the same 24.44 guest seconds of recorded gameplay. The CPU sample covers 9.99 guest seconds within that interval.

| Existing plans → per-page plans | Trial first | Reference first |
| --- | ---: | ---: |
| Game-process CPU seconds per guest second | 1.389 → 1.435 | 1.445 → 1.419 |
| Recorded gameplay speed | 97.27% → 96.32% | 97.88% → 84.57% |
| Recorded gameplay offscreen submissions/s | 137.43 → 113.35 | 113.93 → 100.87 |
| Original interval p95 | 19.62 → 23.54 ms | 20.41 → 35.73 ms |
| Longest recorded interval without a supplemental render | 1.61 → 3.27 s | 3.22 → 7.94 s |

The first reference cutscene ran at 69.08% game speed. In the repeat it reached 98.98%. Command recording was retired for 7.88 seconds of the second trial's 7.94-second supplemental render gap. These variations limit attribution of the slowdowns to the texture checks. Both comparisons showed lower recorded-gameplay throughput with the per-page plans, so the preview keeps the existing texture path.

The first rendered pair matched 4,183 of 4,230 original picture checksums at shared guest ticks. All 47 differences occurred in the 9.99-second CPU sample. A one-field alignment accounted for 46 of them. The two reference runs also differed at 39 shared ticks in that sample. The reverse-order pair matched all 4,229 shared original picture checksums. All four rendered runs kept their original submissions in source order, replayed all 6,071 controller polls, and shut down with zero ordinary interpreter fallback. The final run left one supplemental packet per worker pending at shutdown. Windows loopback reported one timestamp gap over 2 ms in the first reference and no gaps over 2 ms in the other three runs. All four reported zero discontinuities and invalid timestamps.

#### Timing the original frames around stream restarts

The native OpenGL replay extended framebuffer and FIFO timing through the recorded gameplay and neutral extension. Both runs used the same producer and the original 486 MHz guest clock. Output stayed hidden at the 165.003 Hz target. The reference disabled command recording and both pose workers. Windows thread snapshots observed the emulation and video threads about every 4.5 ms.

The replay with two Direct3D 11 feature-level 10.0 workers reached 77.63 submissions/s at 99.33% original game speed during the 24.44-guest-second recorded section. The original-only reference held 100.00% game speed with a maximum original-frame gap of 21.56 ms. The largest three gameplay gaps with the workers active were 51.70, 50.61 and 43.89 ms. Each was the interval after the first packet of a new stream, and 43.05–51.01 ms elapsed before the next framebuffer lookup. The emulation thread spent 34.48–38.04 ms waiting for the graphics FIFO in those intervals. Both runs matched all 4,239 original pictures at shared guest ticks and replayed all 6,071 controller polls. Native shutdown and Windows audio continuity checks passed.

Across 12 post-return restarts, the frame interval leading into the first packet took a median 28.49 ms. The following interval took 43.13 ms. Resetting the recorder's RAM shadow took a median 4.38 ms on the video thread before the first packet. This cost is distinct from the later frame's FIFO wait.

The current preview relink carries forward the earlier sparse reset for the live recorder. The native command-reader audit verified that all 32 MiB were zero after each of three sparse resets. These resets cleared 16.58 MiB in total, with two other starts using full clears. Both readers drained 3,779 packets. Against the earlier full-clear command-reader replay, 2,736 of 2,737 serialized packets matched at shared post-return guest ticks. The difference occurred 0.20 guest seconds after the room return. All 2,759 shared original pictures after the return matched the original-frame reference.

With two pose workers, the same binary ran once with full clears and once with sparse clears. The median RAM clear fell from 1.42 to 0.25 ms over six and five post-return restarts, respectively. The sparse replay cleared 25.00 MiB across those five starts. Two starts shared guest ticks across the runs. At those starts, the combined duration of the original intervals on both sides of the first packet moved from 56.95 to 58.31 ms and from 71.78 to 61.50 ms.

| Recorded gameplay with two pose workers | Full clear | Sparse clear |
| --- | ---: | ---: |
| Game speed | 96.85% | 98.12% |
| Offscreen submissions/s | 146.11 | 147.37 |
| Original frame interval p95 | 19.84 ms | 19.37 ms |
| Longest interval without a supplemental render | 1.60 s | 1.59 s |

All 4,230 shared original picture checksums and all 6,071 controller polls matched. Both workers drained their final packets in both runs. Native shutdown reported zero ordinary interpreter fallback. Windows loopback reported zero discontinuities, invalid timestamps, and valid timestamp gaps over 2 ms. The sparse reset is available in the private preview. The pair verifies a shorter RAM clear and leaves sustained full-speed monitor output open.

The recorder also used the configured Wii EXRAM size when the GameCube memory map contained no EXRAM. The RecompCore build now sizes that shadow from the active mapping and skips reads from an unmapped EXRAM bank. The patched pinned recorder compiled on Windows. A small fixture exercised the patched allocation and read logic with mapped and unmapped memory, capture restart, and ordinary main RAM reads.

The corresponding OpenGL preview reported zero bytes of EXRAM shadow in all five capture starts. Compared with the earlier sparse-reset audit, it matched all 2,743 serialized packets and 4,230 original pictures at shared ticks. It replayed all 6,071 controller polls. Both readers drained 3,773 packets, and the game and audio checks passed.

With both pose workers active and both shadow changes applied, the median combined shadow setup took 0.22 ms across 13 post-return restarts. The earlier sparse-clear run took 3.06 ms across five restarts. The restarts occurred at different guest ticks. In the 24.44-guest-second recorded sample, the combined preview reached 99.81% game speed and 75.06 offscreen submissions/s. Across guest seconds 1–25 after the return, recording stayed active for 4.44 guest seconds, compared with 20.76 in the earlier sparse-clear run. All 4,230 shared original pictures matched. The rendered trial still left a 3.22-second gap without an extra render.

#### Reading the first packet directly in the current Direct3D workers

The current private Direct3D 11 feature-level 10.0 worker can use the earlier direct bootstrap option. It loads the same graphics registers and texture state, then applies packet zero through the same shared-ring reader it uses for later packets. The reader releases that slot after replaying it. The reference expands the packet into a separate frame before replay. Both modes used the same worker executable, OpenGL producer with both shadow changes, original 486 MHz guest clock, and hidden 165.003 Hz output.

| Post-return measurements | Expanded packet | Direct replay |
| --- | ---: | ---: |
| Worker scene setup median | 13.56 ms | 5.12 ms |
| Worker scene setups measured across both workers | 22 | 24 |
| Recorded gameplay speed | 98.57% | 99.20% |
| Recorded gameplay offscreen submissions/s | 93.17 | 88.36 |
| Longest recorded interval without a supplemental render | 3.22 s | 3.23 s |

Scene setup time ends after register and texture initialization. It excludes executing the first packet. The two modes reopened capture at different guest ticks. Across guest seconds 1–25 after the return, the expanded path recorded for 9.33 guest seconds and direct replay recorded for 7.98. Each run retired three streams after 32 packets in that window. The shorter setup left the repeated retirements and gaps in supplemental output unresolved.

Both runs matched all 2,757 post-return original pictures at shared guest ticks and all 1,017 cutscene pictures when compared in sequence. A one-field shift affected 47 cutscene pictures. Each replay kept all 6,071 controller polls and every original submission in order. Native shutdown reported zero ordinary interpreter fallback, and Windows loopback reported zero discontinuities, invalid timestamps or valid gaps over 2 ms.

A separate replay gave both workers the same midpoint fraction and collected full CPU-readback image checksums. One worker expanded packet zero while the other replayed it directly. They matched serialized bytes and digests at 1,429 common packet positions after packet zero. All 217 common post-return poses matched. Of 651 common images before the return, 432 differed, all in the first captured cutscene stream. A control with both workers expanding packet zero matched all 1,421 common pictures, including 682 before the return, across 2,116 common command packets. The faster setup needs to preserve the first packet's rendering state as well as its commands.

The corrected Direct3D worker keeps the expanded path's output state for packet zero. It uses the normal initial framebuffer copy and publication while reading the commands and memory updates directly from the ring. The normal per-packet pose-output rules resume with packet one. In the next midpoint comparison the worker used this path at all nine stream starts. Both readers matched all 3,378 common packet positions and all 2,508 common 512 × 448 supplemental images. These included 701 images through the cutscene and 1,807 after gameplay returned. The replay submitted all 4,240 originals in order and matched all recorded inputs. Native shutdown and Windows loopback checks passed. Each worker left one terminal optional packet pending when the game stopped.

With both corrected workers replaying directly and sharing textures normally, median scene setup was 5.73 ms across eight post-return starts. The replay reached 152.16 offscreen submissions/s at 96.93% game speed during the 24.44-guest-second recorded section. The longest gap without a supplemental render shortened to 1.60 seconds. Across guest seconds 1–25 after the return, recording was active for 22.38 guest seconds, compared with 9.33 in the expanded reference. The different stream lifetimes affect the comparison. All 2,751 shared post-return original pictures and all 1,017 cutscene pictures in sequence matched the expanded reference. This keeps the corrected direct path available in the private preview while original-speed delivery at monitor refresh remains open.

#### Checking recorder buffer reuse with the current worker

The current private OpenGL producer tested the earlier buffer reuse scheme with a limit of one recent batch per writer and one on the recording thread. Reuse applies after publication of a live packet. Each reused buffer receives the current payload bytes before the next publication. The trials used the original 486 MHz guest clock and a hidden 165.003 Hz compositor. The same producer binary ran with allocation counting in both modes.

In the command-only comparison, reuse supplied 3,927,649 of 5,912,355 nonempty payload buffers. It matched all 2,455 shared packet hashes after the first half guest second through the controlled neutral interval. One of 16 shared hashes differed in the first half second. Game-process CPU time rose from 1.371 to 1.406 CPU seconds per guest second in the matched 9.99-guest-second sample. Both runs completed the recorded gameplay interval at approximately original speed.

The rendered pair used both corrected Direct3D 11 workers and ran the reuse mode first. Reuse supplied 66.40% of nonempty payload buffers. Over the 24.44-guest-second recorded section, game speed moved from 96.80% to 97.83% and offscreen submissions fell from 160.52 to 145.30 per second. The longest gap without an extra render increased from 48.49 ms to 1.59 seconds. Recording stayed active for the entire recorded interval in the reference and 21.22 guest seconds with reuse. All 4,232 shared original pictures matched in the rendered pair. All four replays matched 6,071 input polls, preserved original submission order, and reported zero ordinary interpreter fallback and zero Windows loopback discontinuities. The preview keeps the existing allocation path.

#### Checking contiguous command copies in the current preview

The next native replays used the existing recorder batching and inline span handling on the same OpenGL producer. Memory updates retained their positions in the serialized command stream, and the decoder flushed spans at buffer and display-list boundaries. Buffer reuse stayed disabled. The command-only replay matched 2,719 shared packet hashes from half a guest second after the return through shutdown. One of 17 shared packets in the first half second differed. Over the 9.99-guest-second gameplay sample, game-process CPU time was 1.423 CPU seconds per guest second with batching and 1.371 with individual command copies.

With both corrected Direct3D 11 workers active, the batched run held 100.09% game speed and averaged 153.56 offscreen submissions/s across 24.44 guest seconds of recorded gameplay. The individual-copy reference produced 160.52 submissions/s at 96.80% game speed. Game-process CPU time in the 9.99-guest-second sample fell from 1.449 to 1.385 CPU seconds per guest second. The batched run had an early 1.61-second gap without an extra render. In the final six guest seconds of recorded input it submitted 164.54 images/s at 100.56% game speed, with a longest gap without an extra render of 42.33 ms. The two rendered runs matched all 4,232 shared original pictures.

The guarded fullscreen repeat opened on the 2,560 × 1,440 primary monitor at 165.003 Hz. Windows Graphics Capture verified 624 of 633 submission markers over 6.22 seconds, with 100.09 distinct picture changes/s at 98.93% game speed. All 238 supplemental crops with both neighboring originals observed differed from both. Over the full recorded section the repeat reached 122.04 submissions/s at 97.22% game speed, and the longest gap without a supplemental render was 3.22 seconds. It matched all 4,231 original pictures shared with the hidden batched run. Both runs kept all 6,071 recorded inputs and original submission order, and reported zero ordinary interpreter fallback and zero Windows audio discontinuities, invalid timestamps or gaps over 2 ms. The fullscreen result verifies visible supplemental renders for this route. Batching remains a private preview option while near-native monitor pacing at the original game speed is unverified.

#### Comparing batched playback with and without fullscreen

Two more replays used the same batched OpenGL producer, two Direct3D 11 feature-level 10.0 workers, and the original 486 MHz guest clock. One opened fullscreen for 6.50 wall seconds with Windows Graphics Capture disabled. The other stayed hidden. All replay processes could use all twelve logical processors on the test PC. The comparison uses the same guest interval across runs, 10.894–17.267 seconds after gameplay resumed.

| Replay in the matched interval | Original game speed | Submissions/s | Guest seconds recording | Present call p95 |
| --- | ---: | ---: | ---: | ---: |
| Earlier hidden replay | 98.98% | 160.12 | 6.373 | 0.337 ms |
| Earlier fullscreen with screen capture | 98.56% | 102.68 | 3.136 | 0.461 ms |
| Fullscreen with screen capture disabled | 96.60% | 130.05 | 4.755 | 0.621 ms |
| Hidden repeat | 98.11% | 129.32 | 4.755 | 0.298 ms |

The first retirement under pressure followed the room return by 2.94 and 2.67 guest seconds in the two fullscreen replays. Both events preceded fullscreen opening by over seven guest seconds. The two hidden runs also retired recording, and the repeated hidden run lost the same amount of recording time as fullscreen with capture disabled in the matched interval. Every Present call in the table succeeded. The difference between hidden runs makes a single comparison insufficient to assign the throughput loss to fullscreen or screen capture. The fullscreen replay without screen capture measured host submissions only. The earlier screen capture measured distinct changes on the display.

The two new replays matched all 4,230 and 4,233 original pictures shared with the earlier hidden replay, respectively. Cutscene pictures were compared in sequence, and gameplay pictures were compared at shared guest ticks. Both new runs replayed all 6,071 input polls in order and shut down with zero ordinary interpreter fallback. Windows loopback reported zero discontinuities, invalid timestamps or valid timestamp gaps over 2 ms. Over the full 24.44 guest seconds of recorded gameplay, the hidden repeat reached 132.67 submissions/s at 98.05% original game speed. Its longest interval without a supplemental render was 3.19 seconds.

One hidden trial assigned three physical cores to the game and one core to each worker, with the compositor and audio collector sharing the sixth core. Each assigned core kept both hardware threads. The trial reached 81.65 submissions/s at 98.21% original game speed across recorded gameplay. In the matched 6.373 guest seconds it recorded for only 1.835 guest seconds. It matched all 4,228 original pictures shared with the earlier hidden replay, replayed all 6,071 controller polls, and passed the native shutdown and Windows loopback checks. Source tests ran during part of this trial, so it leaves the isolated effect of the CPU assignments open. The preview uses ordinary Windows scheduling.

#### Skipping repeated protection checks for writable vertex pages

The private OpenGL recorder now has an option to remember which pages failed its protection check in the current frame. If a later vertex read spans a failed page, it takes the existing live byte comparison path without locking the page tracker again. The check applies to requests spanning up to four pages. The next frame and capture restart expire these hints. The existing proof for protected pages still controls when the recorder can omit a byte comparison.

In a replay with two command readers, the new path avoided 6,223,782 lock acquisitions across 6,410,817 eligible lookups. Both readers drained 3,785 packets. The trial matched all 2,719 shared packet hashes from half a guest second after gameplay resumed through the end of the overlap. The replays matched all shared cutscene and gameplay pictures. One shared picture differed before the cutscene. They preserved original submission order, replayed all 6,071 inputs, and passed native shutdown and Windows audio checks.

Across 9.99 matched guest seconds, native-process CPU use moved from 1.423 to 1.384 CPU seconds per guest second, and both runs held about 100% original game speed. The trial slowed later in the route and reached 96.89% game speed over the full 24.44-guest-second recorded section, compared with 100.00% in the earlier reference. The command-only comparison used different builds, with command batching on in both.

The rendered comparison used the same Windows executable, original 486 MHz clock, and two Direct3D 11 feature-level 10.0 workers with hidden output at a 165.003 Hz target.

| Recorded gameplay over 24.44 guest seconds | Existing check | Writable page hints |
| --- | ---: | ---: |
| Original game speed | 100.00% | 100.04% |
| Offscreen submissions/s | 163.41 | 156.80 |
| Original frame interval p95 | 18.60 ms | 18.81 ms |
| Longest interval without a supplemental render | 48.61 ms | 1,617.97 ms |

The hints avoided 5,467,804 lock acquisitions in the rendered run. Native-process CPU use rose from 1.436 to 1.460 CPU seconds per guest second across 21.94 guest seconds when both runs were actively recording. The hints replay had a late pressure retirement. All 4,236 shared original pictures matched, and both runs preserved all inputs and passed native shutdown and Windows audio checks. The private preview keeps the existing check while the effect on rendered pacing remains unresolved.

#### Keeping recorded memory updates consistent with the shadow

The RecompCore recorder now fills each changed-memory payload from the bytes it just copied into its shadow. The earlier path read live memory again when constructing the payload. A write between those copies could leave the replay with bytes that differed from the shadow used to decide whether the next read needed an update.

The patched pinned recorder compiled on Windows. A fixture using the original and patched copy blocks changed live memory immediately after the shadow copy at four payload widths. The reference wrote different bytes to its shadow and payload in every case. The patched payload matched its shadow in all four and passed checks for an intervening write that reverted before the next observation, a write observed on the next read, and a dynamic update.

The equivalent private OpenGL producer replayed the pursuit with the original 486 MHz clock and two command readers. It matched all 2,719 shared packet hashes after the first half guest second of gameplay and all 4,226 original picture checksums shared with the reference. Two of 17 shared packet hashes differed during the first half second. The recording streams opened four original frames apart after the return. Both readers drained 3,785 packets. The patched run held 99.99% original game speed across 24.44 guest seconds of recorded gameplay, replayed all 6,071 controller polls, and passed native shutdown and Windows loopback checks.

With both Direct3D 11 feature-level 10.0 render workers active, the patched preview matched all 4,236 shared original pictures against the preceding rendered reference. It submitted every original in order and replayed all 6,071 controller polls. Windows loopback reported zero discontinuities, invalid timestamps or valid gaps over 2 ms. Native shutdown reported zero ordinary interpreter fallback and both workers drained their terminal packets. The run averaged 141.40 offscreen submissions/s at 99.92% game speed across recorded gameplay. Recording retired under pressure and left a 3.21-second gap without a supplemental render. The fixture verifies the consistency fix. Rendered pacing near monitor refresh remains open.

#### Keeping capture through a brief gameplay slowdown

The private preview can keep recording while the existing game-speed guard holds supplemental output after a room transition. The recorder checks the next 266.7 ms of guest time, with an earlier decision on the first original at or after 400 ms of wall time. If game speed is below 98% when it checks, the recorder retires the stream. If game speed has recovered, it checks another window while the output hold continues. The timing fixture covers 60 Hz and 30 Hz originals, sustained pressure, the recovery threshold and a discontinuous clock.

The native comparison used the same OpenGL producer, two Direct3D 11 feature-level 10.0 workers, a hidden 165.003 Hz compositor and the original 486 MHz guest clock. Both runs delayed the video thread in the same two parts of recorded gameplay. The first delay ended when the speed guard began holding supplemental output. The second continued across the hold.

| Measurement | Immediate retirement | Recovery check |
| --- | ---: | ---: |
| Gap between extra submissions around the brief slowdown | 1.683 s | 0.799 s |
| Stream reopened after the brief slowdown | Yes | No |
| Wall time from sustained hold to retirement | Immediate | 0.402 s |
| Gap between extra submissions around the sustained slowdown | 3.292 s | 3.335 s |
| Original game speed over 24.44 guest seconds with both delays | 93.57% | 93.54% |
| Offscreen submissions/s over the same interval | 133.38 | 137.29 |

The short hold began and ended on the same original indices in both runs. The recovery check kept the existing stream and submitted an extra render with the first eligible original after recovery. Both runs still retired the stream during the longer hold. All 179 shared picture differences against the immediate-retirement control occurred late in the neutral section. Each matched the preceding NTSC field in the replay without injected delays. The recovery-check run matched all 4,237 of its original pictures shared with that replay at their guest ticks. Both stressed runs preserved original submission order, replayed all 6,071 inputs and passed native shutdown and Windows loopback checks.

A follow-up enabled the recovery check and removed the injected delays. The guarded fullscreen window ran on the 2,560 × 1,440 primary display at 165.003 Hz. Over 6.20 observed wall seconds, Windows Graphics Capture verified 980 of 1,006 submission markers and measured 157.90 distinct picture changes/s at 100.20% original game speed. The 95th-percentile picture interval was 6.06 ms and the longest was 18.18 ms. All 593 supplemental crops with both neighboring originals available differed from both. The speed guard remained clear throughout the observed window, so this run verifies display delivery with the recovery policy enabled under normal load.

Across the 24.44 guest seconds of recorded gameplay, including hidden playback on both sides of fullscreen, the run reached 163.95 host submissions/s at 100.00% game speed. Command recording stayed active throughout that interval. A late sustained slowdown after recorded input ended retired the stream. The full replay matched all 4,235 shared original pictures and all 6,071 controller polls. It shut down with zero ordinary interpreter fallback and passed Windows loopback checks. Longer visible sessions, additional scenes and physical older hardware remain open.

#### Single-worker pacing on two available CPU cores

The same private pressure-recovery build replayed the pursuit at 1× with one pose worker and one logical processor on each of two physical i5-11400 cores. The game, compositor, worker and audio collector shared those two processors. The preview used the original 486 MHz guest clock, SSE2 texture checks, and a Direct3D 11 feature-level 10.0 compositor and worker. The Direct3D producer also ran at feature level 10.0. The refresh targets are hidden compositor schedules on the local RTX 3060 Ti.

| Recorded gameplay over 24.44 guest seconds | OpenGL, 119.880 Hz | OpenGL, 165.003 Hz | Direct3D 11, 119.880 Hz | Direct3D 11, 119.880 Hz, warm cache |
| --- | ---: | ---: | ---: | ---: |
| Original game speed | 99.38% | 97.55% | 98.25% | 98.48% |
| Offscreen submissions/s | 118.04 | 106.96 | 95.79 | 107.94 |
| Original frame interval p95 | 18.68 ms | 19.80 ms | 20.17 ms | 19.14 ms |
| Longest interval without a supplemental render | 58.56 ms | 2,145.47 ms | 3,478.46 ms | 2,143.82 ms |

The two OpenGL replays used the same shader seed and matched all 4,235 shared original pictures at their guest ticks. The 119.880 Hz target kept recording across guest seconds 1–25 after the room return. The 165.003 Hz target retired recording twice in that interval. The first Direct3D run retired it three times in the same interval. Its three largest recorded-gameplay original gaps spent 27–31 ms in graphics FIFO decoding while the CPU thread waited, with less than 1 ms spent publishing the new image. The CPU and graphics spans overlap.

The warm Direct3D replay used the feature-level 10.0 producer's cache from the first run. All five Shader Model 4.0 files matched their seed bytes after shutdown. It retired capture twice in recorded gameplay. The warm replay still spent about 30 ms in one graphics FIFO drain while the CPU thread waited. The Direct3D runs matched all shared gameplay pictures. Two shared pictures differed before cutscene entry.

All four runs preserved original submission order, matched all 6,071 controller polls and shut down with zero ordinary interpreter fallback. Windows loopback reported zero discontinuities and invalid timestamps. It recorded a 10 ms timestamp gap in the warm Direct3D replay. The two OpenGL runs and the first Direct3D replay recorded zero gaps above 2 ms. Physical older hardware remains open.

The two-core OpenGL profile at 119.880 Hz also ran a guarded fullscreen burst on the 2,560 × 1,440 primary monitor at 165.003 Hz. Windows Graphics Capture verified 610 of 613 markers across 6.145 observed seconds and measured 99.10 distinct picture changes/s at 99.09% original game speed. All 242 supplemental crops with both neighboring originals observed differed from both. The longest observed picture interval was 24.24 ms. The speed guard held output across 48 originals in the visible sample. Over the full recorded gameplay interval, the run reached 106.57 host submissions/s at 98.14% original game speed.

The fullscreen replay matched all 2,757 shared gameplay pictures at their guest ticks against the hidden 119.880 Hz replay. The 1,017 cutscene pictures matched in sequence. A one-field offset accounted for all 46 differences at shared cutscene ticks. One shared picture differed before the cutscene. The game replayed all 6,071 inputs, preserved original submission order and passed native shutdown and Windows loopback checks. This verifies above-original display delivery with limited CPU resources. Continuous near-120 Hz display delivery remains open.

#### Checking redundant draw flushes during transform updates

A private trial checked whether the vertex manager had already flushed before calling the draw-flush routine on an XF memory change. Transform invalidation still followed the flush check. A Windows fixture ran 1,024 updates with ordinary draws and again with culled draws. In each group, both paths processed the same 32 pending draws and made the same transform invalidations. The trial called the flush routine only on those 32 updates.

The two native replays used the same executable, feature-level 10.0 Direct3D 11 producer and worker, warm producer shader cache, two available CPU cores and hidden 119.880 Hz output. The trial skipped 11,460,316 calls where the draw list was already flushed. Across 17.37 guest seconds with recording active in both runs, native-process CPU use was 1.275 CPU seconds per guest second in the control and 1.277 with the shortcut.

| Recorded gameplay over 24.44 guest seconds | Existing flush | Check before calling flush |
| --- | ---: | ---: |
| Original game speed | 96.90% | 97.24% |
| Offscreen submissions/s | 112.20 | 103.44 |
| Longest original frame interval | 26.15 ms | 49.11 ms |
| Longest interval without a supplemental render | 0.83 s | 3.49 s |

Both runs matched all shared cutscene and gameplay pictures, and one shared earlier picture differed. Both preserved original submission order, replayed all 6,071 inputs and passed native shutdown and Windows loopback checks. The trial retired recording twice during gameplay while the control kept the stream active. The runtime keeps the existing flush path.

#### Reducing diagnostic overhead on the two-core Direct3D preview

Another native replay used the same executable, existing flush path, warm Direct3D feature-level 10.0 cache, two available CPU cores and 119.880 Hz target. It disabled detailed FIFO timing, thread-state sampling, actor tracing and raw audio dumps, and reduced per-packet worker logging. The run retained original picture checksums, controller replay verification, presentation markers and Windows loopback capture.

| Recorded gameplay over 24.44 guest seconds | Full diagnostics | Lighter diagnostics |
| --- | ---: | ---: |
| Original game speed | 96.90% | 98.75% |
| Offscreen submissions/s | 112.20 | 117.53 |
| Longest interval without a supplemental render | 825.93 ms | 58.17 ms |

The lighter run kept recording through the measured gameplay interval and showed no sustained speed holds there. Across 23.49 guest seconds while both runs were recording, native-process CPU use moved from 1.278 to 1.260 CPU seconds per guest second. A separate native process overlapped part of the lighter run, and several diagnostics changed together. This pair measures the observed profile behavior. It leaves the cost of each individual diagnostic open.

The lighter run matched all shared cutscene and gameplay pictures. One shared startup picture differed. It preserved original submission order, replayed all 6,071 inputs and passed native shutdown and Windows audio checks.

The lighter profile also ran a 6.51-second guarded fullscreen burst on the 2,560 × 1,440 primary display at 165.003 Hz. Windows Graphics Capture verified 598 of 604 markers across 6.10 observed seconds. It measured 97.92 distinct picture changes/s at 96.05% original game speed. All 244 supplemental crops with both neighboring originals available differed from both. The 95th-percentile picture interval was 18.18 ms and the longest was 24.24 ms. The speed guard held output across 96 originals in the visible sample. Capture stayed active through recorded gameplay, and the full recorded interval reached 111.87 host submissions/s at 96.95% game speed.

A separate native process ran on a different CPU core during part of the fullscreen replay. The replay matched all 4,232 original pictures shared with the hidden lighter run, verified all 6,071 controller polls and passed native shutdown and Windows loopback checks. This establishes above-original display delivery for the constrained Direct3D profile. Stable delivery near the 119.880 Hz target at original game speed remains open.

#### Testing simultaneous multithreading on the same two cores

Two opposite-order Windows replay pairs used the lighter Direct3D 11 feature-level 10.0 profile, one pose worker, the 119.880 Hz schedule and the same two i5-11400 physical cores. One layout gave the game, compositor, worker and audio collector one logical processor on each core. The other let those processes use both logical processors on each core. Both used the same warmed shader cache and opened a 6.5-second 2,560 × 1,440 fullscreen burst on the primary 165.003 Hz monitor.

| Measurement | One logical processor per core | Both logical processors per core |
| --- | ---: | ---: |
| Distinct picture changes/s during fullscreen | 96.51–107.28 | 66.91–67.17 |
| Original game speed during the observed fullscreen sample | 97.86–97.92% | 100.03–100.42% |
| Submissions/s across 23.99 guest seconds after the return | 103.85–111.62 | 79.78–90.62 |
| Longest original publication gap in the same post-return interval | 66.07–210.14 ms | 42.19–64.64 ms |

With both logical processors available, the speed guard held supplemental output across 96 originals in each visible sample. It held across 48 in each of the other runs. Both runs with both logical processors retired the capture stream twice during fullscreen. Across those bursts, the compositor classified 292 and 296 originals as ineligible for a supplemental pose while waiting for room coverage and capture to resume. Windows Graphics Capture verified 2,075 markers across the four runs. All 605 supplemental crops with both adjacent originals present differed from both.

All four replays matched each other's cutscene and post-return original images at the shared guest ticks. One earlier image differed across three comparisons. Each replay preserved the original sequence, matched all 6,071 controller polls and shut down with zero ordinary interpreter fallback. Windows loopback recorded zero discontinuities, invalid timestamps and valid gaps over 2 ms. The test identifies a trade-off between the smoothness of supplemental output and the cost of the longest original-frame stalls on this CPU. Physical older hardware and a sustained near-120 Hz fullscreen run remain open.

#### Reducing the cost of polling shared textures

The private compositor tried acquire loads when it only needed to check whether a shared original or pose texture was ready. Ownership changes continued to use interlocked operations and keyed mutexes. The instrumented repeat performed 536,998 checks with interlocked reads and 539,295 with acquire loads. Both opposite-order pairs used one logical processor on each of the same two physical cores and the same 119.880 Hz Direct3D 11 feature-level 10.0 profile. [Windows synchronization and memory ordering](https://learn.microsoft.com/en-us/windows/win32/sync/synchronization-and-multiprocessor-issues)

| Measurement | Interlocked first, interlocked → acquire | Acquire first, interlocked → acquire |
| --- | ---: | ---: |
| Compositor CPU time for the full replay | 5.00 → 4.77 s | 5.52 → 5.27 s |
| Distinct picture changes/s during fullscreen | 69.45 → 89.75 | 113.42 → 92.78 |
| Original game speed in the observed fullscreen sample | 98.73 → 98.64% | 95.93 → 95.15% |
| Longest original publication gap over the 23.99-guest-second post-return sample | 47.10 → 98.36 ms | 50.88 → 43.37 ms |

The direction of the CPU change reversed when measured only during the fullscreen intervals shared within each pair. Compositor CPU time per wall second fell from 56.83 to 51.81 ms in the first pair and rose from 60.78 to 72.52 ms in the reverse pair. The four replays matched every shared original picture, preserved all original submissions and 6,071 controller polls, and shut down with zero ordinary interpreter fallback. All 800 visible supplemental crops with both neighbors available differed from both. Windows loopback registered no discontinuities and one valid timestamp gap above 2 ms in three replays. The preview keeps its existing polling because the lower total CPU time accompanied inconsistent visible pacing and original-frame stalls.

#### Checking for released slots before pose decoding

The private Direct3D 11 worker can now read the compositor's release cursor before solving a supplemental pose. A released slot uses the existing held-pose path. The worker still decodes all graphics commands and applies all recorded memory updates before retiring the packet. A Windows mapping fixture verified that releasing one lane did not release the other lane or the following slot, including after the 24-slot ring wrapped.

At 1×, the paired Windows tests used one feature-level 10.0 worker and one logical processor on each of two i5-11400 cores. Both used the same 119.880 Hz schedule and skipped joint calculations for poses they already knew were held. The new check identified at least eight more released slots before decoding. Across the matched 23.99 guest seconds after the return, the control sustained 98.35% game speed and 113.35 submissions/s. The trial sustained 97.42% and 96.56 submissions/s. Its longest original publication gap grew from 38.93 to 62.49 ms.

On the primary 165.003 Hz monitor, the control reached 105.91 distinct pictures/s at 95.50% original game speed, and the trial reached 85.75 at 98.62%. All 144 supplemental image crops observed in both runs at the same adjacent original ticks matched, as did all 4,237 shared original pictures. Both replays preserved their original frame sequence, matched all 6,071 input polls and shut down with zero ordinary interpreter fallback. Windows loopback registered one valid timestamp gap above 2 ms in the trial and zero discontinuities in both. The check remains experimental.

#### Moving texture readbacks out of the timing profile

The worker's diagnostic texture check copied selected supplemental images to a Direct3D 11 staging texture and mapped the copy before offering the shared GPU image. Two opposite-order pairs isolated that check with a warm 1× producer, one feature-level 10.0 worker, two available i5-11400 cores and a 119.880 Hz schedule. Windows Graphics Capture still observed the same 2,560 × 1,440 fullscreen burst on the 165.003 Hz display. [Direct3D 11 staging maps](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11devicecontext-map)

| Measurement | Audit first, on → off | Audit second, on → off |
| --- | ---: | ---: |
| Median paired change in readiness for poses selected for audit | 2.10 ms earlier, 13 poses | 2.35 ms earlier, 5 poses |
| Median paired change in readiness for other poses | 0.02 ms later, 1,076 poses | 0.28 ms earlier, 394 poses |
| Distinct fullscreen picture changes/s | 95.85 → 111.19 | 74.93 → 73.88 |
| Longest observed fullscreen picture interval | 54.55 → 30.30 ms | 66.67 → 24.24 ms |
| Game speed across the matched 23.99 guest seconds after the return | 97.47 → 97.46% | 98.03 → 98.49% |

The first pair matched all 210 common visible supplemental crops at the same adjacent source ticks. The second pair presented its supplemental pictures at different guest ticks, so it had no comparable visible supplemental crops. All four matched their common cutscene and post-return originals, preserved their original submission order and all 6,071 input polls, and shut down with zero ordinary interpreter fallback. One earlier original differed in the second pair. Windows loopback reported zero discontinuities, invalid timestamps or valid timestamp gaps over 2 ms. A separate native game process used a different CPU core during the second control.

The lighter private timing profile now leaves the worker's texture audit off by default. The audit can still be enabled for transfer-integrity checks. A separate hidden replay used that default, kept all 4,231 originals in order and replayed all 6,071 inputs. It reached 91.00 offscreen submissions/s at 98.42% original speed over 9.99 guest seconds starting three seconds after the return and shut down with zero ordinary interpreter fallback. The change removes a sampled publication delay. Sustained near-120 Hz fullscreen pacing at original game speed remains open.

#### Compiling out recorder callback profiling

A private producer build removed the callback sampler, detailed capture profiling, and the texture-record timing scope from the recorder. The controls used the same capture path with profiling disabled at runtime. Two opposite-order pairs used a warm 1× Direct3D 11 producer, one feature-level 10.0 pose worker, two available physical i5-11400 cores, a hidden 119.880 Hz schedule and the 486 MHz guest clock.

| Over 23.99 matched guest seconds after the return | Profiling-free build second, control → trial | Profiling-free build first, control → trial |
| --- | ---: | ---: |
| Game speed | 98.36 → 81.89% | 98.21 → 97.86% |
| Offscreen submissions/s | 93.73 → 74.07 | 102.75 → 103.53 |
| Native process CPU ms per guest second | 1,264.52 → 1,312.70 | 1,264.08 → 1,246.31 |
| Longest original publication interval | 46.86 → 313.89 ms | 40.23 → 41.99 ms |

The three longest original gaps in the slower trial each spanned one NTSC field in guest time. The recorder had already retired its stream, and the speed guard was holding extra output. The 304 ms gap occurred 12.46 wall seconds after retirement. A separate game process ran on another CPU core during part of the comparison. The observations place these largest stalls outside active capture and leave their cause unresolved.

All four replays preserved their original submission order, matched 1,439 post-return original pictures per pair and replayed all 6,071 controller polls with zero ordinary interpreter fallback. One original outside the matched gameplay sample differed in the reverse pair. Windows loopback reported zero discontinuities and one valid timestamp gap over 2 ms in each profiling-free run. The preview keeps its existing recorder build.

#### Reducing one-worker pose load before a full hold

The private one-worker planner can omit every other eligible extra render after its first slow speed sample. It preserves all original refresh slots and keeps the existing full hold after a second slow sample. An isolated long stall can explain a slow sample and already suppresses early reduction in the existing speed guard. The worker still applies recordings for omitted poses. The native scheduling fixture checked the early reduction, recovery, a sustained hold and a guest clock restore.

A hidden same-binary Windows comparison used a 119.880 Hz schedule with one Direct3D 11 feature-level 10.0 worker and two available i5-11400 cores. In 23.99 shared guest seconds after the return, the trial omitted 35 extras through the early reduction and recorded 48 originals under a full hold compared with 144 in the control. The trial reached 109.84 submissions/s at 97.38% original speed. The control reached 103.56 submissions/s at 98.90%. The longest original interval grew from 54.58 to 144.68 ms. The runs matched all 4,231 shared original images and all 6,071 controller polls. Both shut down with zero ordinary interpreter fallback, and Windows loopback recorded zero discontinuities, invalid timestamps or valid timestamp gaps over 2 ms. The one-worker reduction remains experimental.

A separate native replay added a brief delay and a sustained delay on the video thread. The planner omitted eight extra renders before each full hold. It submitted zero extras across the ensuing 48- and 144-original holds, and the sustained slowdown still retired capture 0.418 seconds after its full hold began. The replay presented all 4,246 originals at their recorded guest ticks, matched all 6,071 input polls, shut down with zero ordinary interpreter fallback and passed the Windows loopback checks. This verifies the protection under injected load.

#### Tracing original-frame waits through the Direct3D render path

A private Windows Direct3D 11 producer buffered calls lasting at least 20 ms on the same host clock as the original-frame timestamps. It wrote the report at shutdown. The probe covered CPU waits for the video FIFO, video-thread passes and Direct3D submission, shader creation, staging maps, copies, query reads and buffer updates. All runs used feature level 10.0, a warm 1× profile, the 486 MHz guest clock and one logical processor on each of two physical i5-11400 cores.

| Matched post-return gameplay | Originals only | One pose worker, first run | One pose worker, second run |
| --- | ---: | ---: | ---: |
| Original game speed | 100.00% | 97.33% | 96.58% |
| Original interval at p95 | 17.52 ms | 19.73 ms | 20.89 ms |
| Longest original interval | 26.64 ms | 38.98 ms | 41.01 ms |

The two longest intervals with a pose worker included 29.81 and 30.43 ms of emulation-thread FIFO wait. Each wait overlapped a pass of almost the same duration on the video thread. No measured Direct3D call reached 20 ms in these intervals. The three native replays matched all shared post-return original pictures, kept their full original-frame sequence and all 6,071 controller polls, and passed Windows loopback and native shutdown checks. Other native processes used different cores during the measurements. The earlier gaps above 300 ms did not recur in these runs.

A finer trace split command decoding from vertex flushing, framebuffer-cache refresh and original publication. In the five longest gaps of that replay, the original interval was 36.61–44.26 ms while the guest advanced one 16.68 ms field. Each contained 28.72–35.50 ms inside the FIFO decode loop, almost all of it overlapping the emulation thread's FIFO wait. Windows sampled the video thread running in 22 of 25 observations inside those gaps and sampled the emulation thread waiting in 19 of 25. The decode scope includes recorder callbacks, command-processor status updates and time spent off CPU. The run kept all 4,234 originals in order and matched every original image shared with the original-only replay, all 6,071 inputs and the native shutdown and Windows loopback checks.

#### Retaining vertex loaders across unchanged layout writes

A private decoder avoided invalidating cached vertex loaders when a valid vertex descriptor or attribute-table write repeated its existing value. It still performed the write and charged the normal guest cycles. Invalid-command handling, array-base updates, and CP/XF consistency checks kept their existing paths. In the control's pursuit replay, 368,248 of 488,549 layout writes repeated the same value. With one pose worker active, both runs matched all 2,757 shared post-return pictures and 6,071 input polls. The control reached 98.05% original speed with a 70.02 ms maximum original gap. The trial reached 97.04% with a 50.63 ms maximum gap and a longer 95th-percentile interval. Both completed native shutdown with zero ordinary interpreter fallback and passed the Windows loopback checks.

The same change was also compiled against the full pinned runtime patch stack and tested on the Tower A checkpoint through packaged Play, at 1× on two available i5-11400 cores. Both Direct3D 11 control runs paused at the same guest tick for 4.01 and 2.76 wall seconds. The drawn-frame counter advanced at every sample in both trial runs. In the intervals shared by both versions, Direct3D process CPU time rose from 1,046 to 1,470 and from 1,115 to 1,412 ms per guest second across opposite-order pairs. OpenGL went from 1,034 to 1,024 and from 995 to 1,070 ms. All eight Tower A runs completed with native dispatch, zero ordinary interpreter fallback and at least 6.34 seconds of byte-identical aligned DSP audio per pair. The vertex-loader change stays private until the Direct3D pause and CPU-cost differences are understood.

#### Tracing the Tower A pause inside Direct3D

Two opposite-order pairs used the same executable and path with a runtime switch for vertex loader reuse. They ran through packaged Play at 1× on the RTX 3060 Ti with Direct3D 11, a warm shader cache and below-normal priority on two i5-11400 cores. The trace buffered long calls in memory. All four runs used the 486 MHz guest clock and exited normally with zero ordinary interpreter fallback.

| Tower A measurement | Reuse second, standard / reuse | Reuse first, standard / reuse |
| --- | ---: | ---: |
| Original game speed | 80.73 / 99.53% | 74.71 / 99.41% |
| Longest sampled new-frame hold | 2.76 / 0 s | 3.51 / 0 s |
| Longest Direct3D flush overlapping sampling | 5.64 s / below 8 ms | 6.48 s / below 8 ms |
| CPU time per matched guest second after the hold | 1,087 / 1,439 ms | 1,057 / 1,692 ms |

The emulation thread waited for the FIFO for 5.70 and 6.54 seconds in the two controls, overlapping almost the entire Direct3D flush. The calls began during the benchmark warm-up, so the sampled holds captured their tails. A relink that allowed separate tests of vertex descriptors and attribute tables saw no multi-second flush in either control. Both controls and both single-change runs advanced their new-frame counters at every sample. The split therefore leaves the individual effects unresolved, and the combined change remains experimental given its CPU cost.

Using the first executable with standard vertex loader behavior, another below-normal replay spent 6.08 seconds in a Direct3D flush and registered a 3.01-second hold in sampled gameplay. A repeat of the same setting had a longest flush of 179 ms and no sampled hold. The normal-priority run had an 882 ms flush before sampling and reached 99.29% game speed in the sample. Limiting Direct3D driver threads reached 99.41% game speed and increased time to first running frame from about 5 to 12 seconds. The results show substantial run-to-run variation under the two-core restriction.

With `--warmup-seconds 0`, all three follow-up replays started measuring at the acknowledged checkpoint. Standard driver threading reached 98.31% guest speed at normal priority and 98.08% below normal, with longest sampled holds of 0.25 and 0.27 seconds. Limited driver threading reached 100.10% below normal and advanced at every sample. Time to the first running frame was 5.02–5.30 seconds with standard threading and 12.05 seconds with limited threading. All three passed the one-second pause check and completed native shutdown with zero ordinary interpreter fallback.

A narrower trial passed the vertex loader from command sizing directly to drawing. This reused the result of the lookup for that command and retained the usual invalidation on later CP writes. Two opposite-order pairs selected the path in the same Direct3D 11 executable with standard driver threading and normal priority. Zero-warmup sampling caught 1.27 and 1.25 seconds without a new framebuffer in the controls, failing the one-second pause check. Their Direct3D flushes took 1.17 and 1.27 seconds. Both trial runs passed with 0.26-second sampled holds and 175–181 ms flushes. Process CPU time per guest second after the hold rose from 1,140 to 1,347 ms in one pair and from 1,146 to 1,393 ms in the other. Both pairs matched at least 15.99 seconds of aligned DSP audio byte for byte, and all four runs shut down at 486 MHz with zero ordinary interpreter fallback. The handoff remains experimental given the CPU cost.

A repeat collected per-thread CPU time without suspending the runner. The control held its frame for 1.53 seconds and the handoff trial for 1.01 seconds, both failing the pause check. In the covered portions of the holds, threads started by the NVIDIA user-mode driver consumed 2.78 of 2.88 tracked CPU seconds over 1.45 wall seconds and 1.79 of 1.87 over 0.95 wall seconds, respectively. Both the video and emulation threads used little CPU during those windows. After the holds, process CPU time was 1,333 and 1,355 ms per guest second across 13.40 matched guest seconds. The two runs shared 15.69 seconds of byte-identical aligned DSP output and shut down normally with zero ordinary interpreter fallback.

#### Measuring the full pursuit transition

A private native test extended the guarded fullscreen interval to 44 seconds and scheduled it before cutscene entry. The input guard kept the compositor hidden while the desktop was active. The replay used the 165.003 Hz schedule, an OpenGL producer at 1×, and two Direct3D 11 pose workers. The original-only control used the same producer executable and input route. Both could use all twelve logical processors on the i5-11400.

| Shared pursuit interval | Matched guest time | Original speed, original-only / preview | Offscreen submissions/s, original-only / preview |
| --- | ---: | ---: | ---: |
| Before the cutscene | 3.55 s | 98.48% / 78.68% | 59.03 / 47.16 |
| Cutscene entry through room return | 24.51 s | 83.75% / 80.02% | 34.75 / 37.68 |
| After room return | 13.20 s | 81.34% / 81.12% | 48.75 / 55.26 |

The preview retired capture for speed pressure 11 times and submitted 464 supplemental renders across the full run. Both replays kept their entire original sequence and matched all 6,071 controller polls. All 2,750 originals compared at shared ticks after the return matched. A one-field offset accounted for the 46 cutscene differences at shared ticks. One earlier picture differed. Both sampled loopback streams recorded zero discontinuities, invalid timestamps, or valid timestamp gaps over 2 ms. Both runs shut down normally at the original guest clock with zero ordinary interpreter fallback.

The display checker can measure an individual phase by original-frame range. On the earlier visible 165 Hz trace it measured 156.84 distinct picture changes/s at 100.17% guest speed over a selected 2.33-second gameplay interval. All 224 supplemental crops with both neighbors sampled differed from both. The extended physical-display measurement remains open. [Capture checker](../scripts/check_display_capture.py)

#### Separating video-event overhead from framebuffer readback

Two headless original-only OpenGL replays used the same native producer and the same input route. The trial combined the video-interface swap and the next-frame timing update into one queued callback for each of its 4,898 video fields. Over 13.20 matched guest seconds after the room return, speed went from 97.39% to 97.50% and the longest original interval went from 25.62 to 46.62 ms. The 24.51-guest-second cutscene interval went from 95.46% to 92.22% of original speed.

Both replays submitted every original in order, replayed all 6,071 inputs, passed the Windows loopback checks, and shut down with zero ordinary interpreter fallback. They matched every shared original image checksum before and during the cutscene. After the return, they matched 2,142 of 2,755 shared original checksums. The callback combination stays experimental.

The timing update and the draw flush at the head of the asynchronous queue stayed below the 4 ms trace threshold. The timed swap callbacks included framebuffer capture. Two slow swaps of 23.19 and 26.74 ms spent 13.63 and 16.93 ms between submitting the staging copy and completing its flush. A 29.85 ms cutscene swap spent 14.09 ms between mapping that copy and finishing the transfer. These spans isolate costs in the preview's framebuffer readback and publication.

#### Reusing the OpenGL staging texture for original frames

The private preview trial keeps an OpenGL readback texture while the framebuffer dimensions stay compatible. It still copies each mapped image into CPU memory before unmapping and publishing it. In a same-executable original-only pair, the control requested 4,235 allocations, and the reuse run allocated once for 4,232 original images.

Across 792 aligned transfers after the room return, median time from starting the transfer to queuing the staging copy fell from 188 to 128 µs. Median fetch-to-publication time fell from 799 to 658 µs. The 95th percentile fell from 1.29 to 1.12 ms. Over the same 13.20 guest seconds, game speed was 100.38% in the control and 100.21% in the trial. The longest original interval fell from 28.73 to 20.84 ms.

All 1,017 shared cutscene images matched. The two replays matched 1,760 of 2,753 shared checksums after the return. Both preserved every original submission and all 6,071 input polls, passed the sampled Windows audio checks, and shut down with zero ordinary interpreter fallback.

A separate hidden replay enabled two pose workers on the 165.003 Hz schedule. It compared 44 original images byte for byte against a fresh staging texture copied from the same framebuffer at the same guest tick. All 44 comparisons matched. The preview allocated its normal staging texture once and submitted all 4,232 original images in order plus 1,277 extra renders. The sampled Windows audio stream contained 6,199 packets with zero discontinuities, invalid timestamps or gaps over 2 ms.

The audited run averaged 80.74 offscreen submissions/s at 89.30% original game speed over 16.97 guest seconds of cutscene. In 23.99 guest seconds after the return, it reached 68.87 offscreen submissions/s at 96.57% original speed, with a longest original interval of 53.78 ms. Reuse stays in the private preview while sustained game speed and monitor presentation are verified.

Repeating the original-only control with the same executable and per-frame allocation matched all 1,017 shared cutscene checksums and 2,122 of 2,751 shared checksums over the full post-return phase. The first control-to-control difference occurred 35.4 guest seconds after the return. The first difference between the reuse run and either control occurred 29.4 seconds after the return. All three matched the 6,071 input polls, passed the sampled Windows audio checks and shut down with zero ordinary interpreter fallback. The repeated control reached 100.14% game speed with a longest original interval of 20.92 ms in the same 13.20-second window where the first control recorded 28.73 ms. The shorter worst interval is therefore within the observed control variation. The copy audit verifies the sampled same-frame readbacks, and the cross-run image differences still need attribution.

#### Moving OpenGL readback waits to a shared-context worker

A private OpenGL preview queued the copy on the video thread, took the room and camera metadata at the original guest tick, and waited for the completed copy on a worker with a shared OpenGL context. The worker published the copied image in original order. The queue accepted at most two outstanding images. The control reused the same staging texture synchronously. The worker assigned the frame timing stamp when it queued the copy, while the control assigned it after copying the mapped pixels. Publication intervals were timed independently.

| Matched replay interval | Synchronous readback | Shared-context readback |
| --- | ---: | ---: |
| Cutscene game speed | 95.47% | 98.13% |
| Cutscene offscreen submissions/s | 125.25 | 130.24 |
| Longest cutscene original publication interval | 98.77 ms | 78.89 ms |
| Post-return game speed | 99.55% | 97.42% |
| Post-return offscreen submissions/s | 149.13 | 130.97 |
| Longest post-return original publication interval | 34.30 ms | 42.05 ms |

Both runs used the same executable, two pose workers and the 165.003 Hz schedule. They matched all 1,017 shared cutscene images and 2,750 shared images after the return. The worker published all 4,230 originals in order with one staging allocation and no queue backpressure. A follow-up compared 44 worker readbacks byte for byte against fresh copies of their source framebuffers and matched all 44. That run published all 4,446 originals in order. All three replays matched 6,071 recorded controller polls, passed the sampled Windows audio checks and shut down with zero ordinary interpreter fallback. The preview retains synchronous staging reuse while the worker's mixed pacing is investigated.

#### Publishing directly from mapped OpenGL staging pixels

The private synchronous path can copy a tightly packed staging image straight into the shared frame slot and then unmap it. Images with a wider row pitch use the existing row-copy path. Both runs used the same executable, one reusable staging texture, two pose workers and the 165.003 Hz schedule. The direct path handled all 4,233 originals. Each run matched 44 sampled frames byte for byte against fresh readbacks of the same framebuffer.

Across 1,407 matched post-return frames that skipped the additional audit copy, median time from mapping the image to completing the transfer step fell from 95 to 1 µs. Median fetch-to-publication time fell from 630 to 511 µs, and the 95th percentile fell from 985 to 764 µs. That second measurement includes copying into the shared frame slot. The cutscene's median fetch-to-publication time fell from 735 to 587 µs across 907 aligned frames.

| Matched replay interval | Intermediate copy | Direct staging publication |
| --- | ---: | ---: |
| Cutscene game speed | 95.13% | 89.96% |
| Cutscene offscreen submissions/s | 117.40 | 113.84 |
| Post-return game speed | 97.94% | 100.00% |
| Post-return offscreen submissions/s | 70.79 | 159.93 |
| Post-return submission interval at p95 | 18.43 ms | 6.26 ms |

The earlier synchronous run without the image audit reached 149.13 offscreen submissions/s after the return. These runs show substantial variation in how long the speed guard holds extra renders. The transfer measurements establish the local copy saving independently of the larger pacing difference. Both replays preserved every original in order, matched all 1,017 shared cutscene images and 2,754 shared post-return images, and matched the 6,071 controller polls. The sampled Windows audio checks passed and both runs shut down with zero ordinary interpreter fallback.

A separate replay used the direct path with the additional audit copies disabled. The desktop activity guard allowed a 44.00-second fullscreen window at 2,560 × 1,440 on the 165.003 Hz primary display. Windows Graphics Capture verified all 4,304 submission markers in the 43.68-second observed span. It recorded 163.96 picture changes/s at 100.50% game speed across 1.92 seconds before the cut. Over 21.10 seconds of cutscene it recorded 98.85 picture changes/s at 99.37% game speed. In 17.12 seconds after the room return it recorded 93.28 picture changes/s at 95.92% game speed. All 612 supplemental pictures with both neighboring originals visible in that last interval differed from both originals.

During the visible post-return interval, the speed guard retired pose capture four times. The two longest gaps in the full display capture lasted 3.52 and 2.44 wall seconds, with 3.54 and 2.44 seconds of guest clock advance and corresponding gaps in original publication. The replay preserved all 4,231 originals and matched all 6,071 input polls. It passed the sampled Windows audio checks and shut down with zero ordinary interpreter fallback. The private preview still needs consistent post-return pacing at the original game speed.

In the 534 ms of guest time leading into each of the four visible post-return holds, the emulation thread spent 285–323 ms waiting on the FIFO. The video thread's decode scopes covered 260–295 ms and overlapped those waits. Across each whole window, the video thread used 422–516 ms of CPU time and 1.15–1.25 billion cycles. Seven nearby full-speed windows of the same guest duration used a median of 281 ms and 0.75 billion cycles. These counters leave the costly operations inside the decode scopes to be identified.

#### Separating recording from supplemental rendering after the return

Three hidden runs used one OpenGL executable with direct staging publication, the 486 MHz guest clock and the 165.003 Hz schedule. All twelve logical processors were available. The original-only run disabled the recorder and the workers. The recording run used two readers that drained the shared ring without creating renderers. The full preview used two Direct3D 11 pose workers. The comparison covers 23.99 matched guest seconds after the room return.

| Measurement | Original frames | Recording and command readers | Recording and pose renderers |
| --- | ---: | ---: | ---: |
| Game speed | 100.00% | 100.02% | 98.59% |
| Video-thread CPU time per guest second | 504 ms | 721 ms | 733 ms |
| FIFO decode scope per guest second | 205 ms | 412 ms | 430 ms |
| Longest original interval | 22.70 ms | 27.95 ms | 43.49 ms |
| Offscreen submissions/s | 59.94 | 59.95 | 142.56 |

The command readers each drained 3,796 packets over the full replay. In the measured gameplay phase, recording was active for 1,438 of 1,439 originals with the command readers, and for 1,244 with the pose renderers. The recording-versus-original comparison measures the work added before supplemental rendering. Differences in recording duration limit how much of the final column can be attributed to the pose renderers. All three replays matched all 1,017 shared cutscene images and 2,751 shared post-return images, and each preserved every original submission and all 6,071 controller polls. Native shutdown and the sampled Windows audio checks passed.

A follow-up tried fixed-size byte checks for nine- and twelve-word indexed transforms. The private recorder used the existing shadow and payload path when the bytes had changed. Of 12,334,074 eligible reads, 6,943,847 matched the shadow. The same-binary rendered comparison moved from 146.74 to 142.90 offscreen submissions/s after the return, with game speed moving from 97.74% to 98.12%. Video-thread CPU time fell from 782 to 748 ms per guest second. The trial recorded 97 fewer originals in that interval and its longest original gap grew from 35.75 to 48.86 ms. All shared cutscene and post-return images matched, and both runs passed the input, native shutdown and sampled audio checks. The preview keeps the existing comparison path.

#### Reusing frame buffers for immediate memory updates

After the first packet of each live stream, the private recorder can append the changed shadow bytes to a single buffer and retain an ordered list of offsets and guest addresses. It hands both buffers to the existing shared-ring writer. The video thread reuses them only after publication. The bootstrap packet and file recording retain their existing representation.

Two command-reader replays matched 1,641 of 1,829 serialized packets at shared guest ticks after the cutscene. The run with contiguous updates opened ten streams. The reference opened five. A separate same-frame audit retained the existing update objects for sampled packets and compared the published header, commands, ordered updates and payload bytes against that reference. All 59 sampled packets matched. The arena handled at least 5,352,051 updates across 3,431 reported packets and reused its storage for 3,425 of those packets. Both readers drained all 3,598 packets in the audited replay. All 4,232 originals stayed in order at their original ticks. The input, shutdown and sampled audio checks passed. A separate fixture verified update order after buffer growth and movement, recycling, and handling of the packet capacity limits.

The same Windows executable ran both modes with two Direct3D 11 pose workers and a hidden 165.003 Hz schedule. The reference ran first. The buffered trial reused storage for 2,882 of 2,892 reported packets. Those packets carried 4,589,679 updates.

| Matched replay interval | Separate payloads | Contiguous payload buffer |
| --- | ---: | ---: |
| Cutscene game speed | 95.71% | 98.34% |
| Cutscene offscreen submissions/s | 122.69 | 131.27 |
| Post-return game speed | 97.45% | 98.82% |
| Post-return offscreen submissions/s | 143.83 | 154.22 |
| Post-return longest original interval | 51.18 ms | 40.58 ms |
| Post-return submission interval at p95 | 12.37 ms | 6.59 ms |

Over 18.85 matched post-return guest seconds with both recorders active, video-thread cycles moved from 2.02 to 1.98 billion per guest second. Measured CPU time moved from 775 to 783 ms per guest second. All 2,760 shared post-return original pictures matched at their guest ticks. All 1,017 cutscene pictures matched in sequence, and the 18 differences at shared cutscene ticks matched within two video fields. Each replay preserved every original submission, matched the 6,071 controller polls, passed the sampled Windows audio checks and shut down with zero ordinary interpreter fallback.

In the buffered replay on the 2,560 × 1,440 primary display, Windows Graphics Capture verified 3,030 of 3,035 submission markers over 43.59 seconds. The observed gameplay after the room return averaged 62.90 picture changes/s at 93.72% original game speed over 15.02 seconds. All 101 supplemental pictures with both neighboring originals visible in that interval differed from both. The guarded replay preserved all 4,230 original submissions and matched all 6,071 controller polls. Native shutdown and the sampled Windows audio checks passed.

A second fullscreen replay used the same executable and display mode with Windows Graphics Capture disabled. Across 14.08 shared post-return guest seconds, compositor submissions rose from 62.85 to 67.49 per second and game speed moved from 93.64% to 94.66%. The 95th-percentile submission gap fell from 24.24 to 18.46 ms. All 845 original pictures at shared ticks matched. The second replay preserved all 4,238 original submissions, matched all 6,071 controller polls and passed the same shutdown and audio checks. Its submission rate remained well below the hidden run. The second replay measured compositor submissions only.

#### Comparing one pose worker with two during extended fullscreen playback

The same OpenGL producer and contiguous recorder ran a 119.880 Hz schedule with one Direct3D 11 feature-level 10.0 pose worker. The desktop stayed at 2,560 × 1,440 and 165.003 Hz. The compositor stayed visible for 44.01 seconds, and Windows Graphics Capture verified all 2,854 markers in the observed span.

| Matched fullscreen interval | Two workers, 165.003 Hz schedule | One worker, 119.880 Hz schedule |
| --- | ---: | ---: |
| Cutscene game speed | 93.09% | 95.38% |
| Cutscene submissions/s | 83.18 | 68.09 |
| Cutscene picture changes/s | 75.44 | 66.82 |
| Post-return game speed | 93.64% | 99.48% |
| Post-return submissions/s | 62.85 | 71.50 |
| Post-return picture changes/s | 62.91 | 71.50 |
| Post-return submission gap at p95 | 24.24 ms | 16.89 ms |
| Post-return capture retirements under pressure | 4 | 4 |

The matched windows span 20.97 guest seconds of cutscene and 14.08 after the return. The single-worker capture showed 118.87 picture changes/s over the 1.84 seconds before the cut and 70.01 changes/s over 16.21 seconds after the return. All 169 comparable supplemental pictures after the return differed from both neighboring originals. Four capture retirements in the matched post-return interval still interrupted the additional rendering.

All 1,017 shared cutscene pictures matched at their guest ticks. Of the 2,749 shared original ticks after the return, 697 matched at the same tick. Every other picture matched one video field later in the single-worker run. The single-worker replay preserved all 4,233 originals, matched all 6,071 controller polls, and passed native shutdown and Windows loopback checks.

#### Isolating the DXGI timing queries

Two more 44-second fullscreen replays used the same compositor binary, two feature-level 10.0 workers and a 165.003 Hz schedule. Both used Windows Graphics Capture and traced their submissions. The second replay skipped the compositor's DXGI frame-statistics queries. In the matched cutscene interval, visible picture changes moved from 88.06 to 88.31 per second and game speed moved from 98.19% to 98.98%. Across 16.27 guest seconds after the return, picture changes moved from 71.29 to 70.58 per second and game speed moved from 96.96% to 96.62%. Both runs retired capture five times during that gameplay interval. The DXGI queries collected 1,192 timing samples in the first run and were disabled in the second. The extended fullscreen slowdown persisted.

All 976 shared post-return originals and all 1,017 shared cutscene originals matched at the same guest ticks. Both replays presented every original in order, matched all 6,071 controller polls and completed native shutdown with zero ordinary interpreter fallback. Windows loopback reported zero discontinuities, invalid timestamps or gaps over 2 ms with valid timestamps.

#### Separating graphics recording from supplemental rendering in fullscreen

Two controls used the same OpenGL game executable, the 165.003 Hz schedule, and a 44-second fullscreen window observed with Windows Graphics Capture. The originals-only control disabled recording. The recording control kept the contiguous capture buffer and replaced both pose renderers with command readers. Each reader drained the same 1,762 packets across 13 streams. The comparison also includes the earlier replay with DXGI queries and both pose renderers active.

| Measurement over matched guest time | Originals only | Recording and command readers | Recording and pose renderers |
| --- | ---: | ---: | ---: |
| Cutscene game speed | 98.76% | 96.03% | 98.19% |
| Cutscene picture changes/s | 47.79 | 46.50 | 88.06 |
| Post-return game speed | 99.19% | 98.66% | 96.94% |
| Post-return picture changes/s | 59.44 | 59.16 | 71.35 |
| Post-return submission gap at p95 | 18.43 ms | 24.07 ms | 18.40 ms |
| Post-return capture retirements under pressure | Recording disabled | 5 | 5 |

The cutscene window spans 20.97 guest seconds and the post-return window spans 16.18. When recording was active with command readers, 155 matched post-return intervals covered 2.59 guest seconds at 89.33% game speed, compared with 97.48% in the originals-only control at those ticks. The video thread used 743 ms of CPU time per guest second, compared with 622 ms in the originals-only control. When recording was inactive in all three runs, the same video thread used 580–611 ms per guest second over 10.04 matched guest seconds. The command-reader run still hit the speed guard without any supplemental draws. This identifies capture work as a contributor to the recurring interruptions during fullscreen gameplay.

All 1,017 cutscene and 971 post-return original pictures at shared ticks in the measured windows matched. All three replays kept every original submission in order, matched all 6,071 controller polls and shut down with zero ordinary interpreter fallback. Windows loopback reported zero discontinuities, invalid timestamps or gaps over 2 ms with valid timestamps.

#### Packing immediate updates before handing the frame to the writer

The private recorder now has a trial that writes each immediate memory update into a reusable buffer in the existing shared-ring wire order. The writer checks the packet bounds, commits space for the full packet, and copies the packed update block once. The bootstrap and deferred capture paths retain their existing encoding. The same-frame audit matched the commands, guest addresses, update order, kinds and payload bytes of all 42 sampled packets against the existing path. Both command readers drained all 2,298 packets. A compiled fixture exercised buffer growth, ownership transfer, storage reuse, the maximum recorded command position and both capacity limits.

The same OpenGL executable then ran both paths with two Direct3D 11 feature-level 10.0 pose workers and hidden output on a 165.003 Hz schedule. The game, workers, compositor and audio collector could use both logical processors on four i5-11400 cores. Separate local validation ran on the other cores during part of the comparison. The existing path ran first.

| Matched replay interval | Separate metadata and payloads | Packed update block |
| --- | ---: | ---: |
| Cutscene game speed | 91.69% | 97.98% |
| Cutscene offscreen submissions/s | 111.65 | 128.95 |
| Post-return game speed | 96.57% | 96.86% |
| Post-return offscreen submissions/s | 77.32 | 118.50 |
| Longest post-return original interval | 84.73 ms | 43.58 ms |

The matched windows span 16.97 guest seconds of cutscene and 23.99 after the return. Over 5.31 matched post-return guest seconds with both recorders active, video-thread CPU time fell from 822 to 751 ms per guest second. The packed replay reused its buffer for 2,691 of 2,702 reported packets. The two runs matched all 1,017 shared cutscene original pictures and all 2,750 shared post-return original pictures at their guest ticks. Both preserved every original submission in order, matched all 6,071 input polls and shut down with zero ordinary interpreter fallback. Windows loopback reported zero discontinuities, invalid timestamps or gaps over 2 ms with valid timestamps.

The fullscreen pair ran the packed path first, let all twelve logical processors run the replay, and kept the same 165.003 Hz schedule. Over 20.97 matched cutscene guest seconds, screen capture measured 88.05 picture changes/s with the existing path and 89.36 with packing. Over 15.70 matched post-return guest seconds, it measured 69.27 and 65.75 changes/s, while original game speed moved from 94.64% to 93.10%. Both recordings retired four times in the post-return window. On the 2.00 matched guest seconds with recording active in both runs, video-thread CPU time moved from 929 to 905 ms per guest second, and game speed was below 78% in both runs. The CPU saving accompanied mixed pacing results. The packed path stays opt-in in the private preview.

All 1,017 shared fullscreen cutscene originals and 942 post-return originals matched. All 167 supplemental pictures from the packed run in the post-return screen capture differed from both neighboring originals. Both replays preserved all original submissions, matched all 6,071 input polls, passed Windows loopback checks and shut down with zero ordinary interpreter fallback.

#### Comparing direct memory checks with protected-page tracking

The hidden pursuit replay compared the existing protected-page tracker with direct byte comparisons of live and shadow memory. The direct comparison trial disabled both the tracker and its page-generation proofs. The current pair used the same packed-update OpenGL executable, two Direct3D 11 feature-level 10.0 pose workers, four available i5-11400 cores and a 165.003 Hz compositor schedule. A preliminary pair ran an earlier producer because the harness had omitted the flag that selects the packed-update executable. The rerun checked the runner hash before launch.

| Matched measurement | Protected-page tracking | Direct comparisons |
| --- | ---: | ---: |
| Cutscene offscreen submissions/s | 126.91 | 123.26 |
| Cutscene retirements under pressure | 2 | 4 |
| Post-return game speed | 98.81% | 98.92% |
| Post-return offscreen submissions/s | 90.20 | 75.79 |
| Post-return retirements under pressure | 6 | 6 |
| Post-return video-thread CPU ms per guest second with both recorders active | 767 | 858 |

The cutscene and post-return comparisons cover 16.97 and 23.99 aligned guest seconds. The post-return CPU sample covers 1.38 guest seconds with both recorders active. All 1,439 shared post-return originals matched. Of 926 shared cutscene originals, the 46 differences all matched the preceding 16.68 ms field in the tracker-enabled run. The same field shift appeared in the preliminary pair. Both current runs preserved every original submission in order, matched all 6,071 controller polls and shut down with zero ordinary interpreter fallback at 486 MHz. Windows loopback recorded 6,200 packets in each run with zero discontinuities, invalid timestamps or valid gaps over 2 ms. The preview keeps protected-page tracking. Sustained fullscreen output remains open.

#### Tracing the shifted pursuit cutscene fields

A private trace recorded the GPU's completed framebuffer copies and the presenter's selections before the compositor received them. Both ordinary-FIFO OpenGL runs used the same packed-update executable, four available i5-11400 cores, and two Direct3D 11 feature-level 10.0 pose workers. The trace retained events in memory and dumped them at shutdown. It recorded 1,172 field requests at the same guest ticks and 1,168 copies with the same address, size and stride sequence across both runs.

The 46 differing images occurred from 13.747 to 14.498 guest seconds after the cut. In each case, the video interface requested the other framebuffer address when page tracking was disabled. The presenter selected the newest completed copy at the requested address in both runs. On 45 of the 46 fields, the copy displayed by the tracker-enabled run was already available at the other address. All 46 images matched the preceding field of the tracker-enabled replay. The checksum divergence therefore starts at the guest's choice of framebuffer during video scanout.

Two more replays used the same instrumented executable with deterministic FIFO scheduling (`GPUDeterminismMode = fake-completion`). The harness verified the isolated configuration before launch. With page tracking enabled or disabled, the video interface requested identical framebuffer addresses at all 1,172 traced field ticks. The pair matched all 927 original images in the sampled cutscene window and all 1,439 in the post-return window. The 21 differing images just before the cut used the same addresses and copy order in both runs wherever the trace captured the corresponding copy.

| Matched measurement | Deterministic FIFO with page tracking | Deterministic FIFO with direct comparisons |
| --- | ---: | ---: |
| Cutscene game speed | 97.79% | 95.33% |
| Cutscene offscreen submissions/s | 112.57 | 99.56 |
| Post-return game speed | 98.89% | 97.85% |
| Post-return offscreen submissions/s | 142.08 | 70.23 |
| Post-return retirements under pressure | 2 | 7 |

The windows span 16.97 and 23.99 guest seconds, respectively. Another game session overlapped part of the direct-comparison run, so the pace figures include differences in host load. Both replays preserved original submission order and all 6,071 inputs at the original 486 MHz clock. They shut down with zero ordinary interpreter fallback, and Windows loopback reported no discontinuities, invalid timestamps or valid gaps over 2 ms. The deterministic replay with tracking supplies a timing reference for further work. Sustained fullscreen delivery and physical older hardware remain unverified.

#### Repeating ordinary and deterministic FIFO with page tracking

Two further replays kept the tracker enabled and selected deterministic FIFO first, followed by ordinary FIFO. The fullscreen harness kept both windows hidden because the desktop was receiving input when it would have opened them. Both runs used the same traced executable and 165.003 Hz schedule. They matched all 1,172 traced framebuffer addresses and all 931 shared original images in the trace, plus all 1,439 post-return originals. The two tracker-enabled deterministic replays still differed on the same 21 originals before the cut when compared across separate test sessions.

| Matched measurement | Deterministic FIFO | Ordinary FIFO |
| --- | ---: | ---: |
| Cutscene game speed | 98.29% | 99.49% |
| Cutscene offscreen submissions/s | 122.29 | 133.75 |
| Post-return game speed | 97.01% | 100.03% |
| Post-return offscreen submissions/s | 117.19 | 153.02 |
| Post-return retirements under pressure | 4 | 0 |

The cutscene and post-return windows span 16.97 and 23.99 guest seconds. Both runs kept the 486 MHz guest clock, preserved original submission order, matched all 6,071 controller polls, and shut down with zero ordinary interpreter fallback or Windows audio discontinuities. The tracker-enabled ordinary replay sustained the better pace in this pair and matched the deterministic reference during the measured cutscene. Monitor delivery still needs a visible replay.

#### Reusing display-list index bounds during immediate recording

The private preview extends the existing bounds cache to immediate recording when the deterministic decoder supplies an immutable display-list copy. It reuses bounds only after comparing the complete list bytes and checking the draw's index format and layout. The recorder still reads the live vertex arrays for the frame's memory updates.

The cache-enabled replay reused 81,427,500 bounds. It rescanned every 256th reuse and matched the fresh bounds in all 318,076 comparisons. The replay used the same four-core Windows profile, the original game clock, and two Direct3D 11 feature-level 10.0 pose workers.

| Matched measurement | Existing scans | Reused bounds |
| --- | ---: | ---: |
| Cutscene game speed | 96.83% | 98.13% |
| Cutscene offscreen submissions/s | 115.11 | 127.30 |
| Post-return game speed | 99.70% | 98.99% |
| Post-return offscreen submissions/s | 149.15 | 156.59 |
| Post-return p95 interval between submissions | 12.12 ms | 6.44 ms |
| Post-return retirements under pressure | 1 | 0 |

The same executable replayed both settings with deterministic FIFO and page tracking, with the cache enabled first. All 1,172 traced framebuffer addresses and 931 shared trace images matched. The runs also matched all 927 originals in the measured cutscene and all 1,439 after the return. Both preserved all 6,071 controller polls and original submissions at 486 MHz, passed Windows loopback checks, and shut down with zero ordinary interpreter fallback.

Both recorders were active for 22.22 matched guest seconds after the return. Video-thread CPU time moved from 480 to 475 ms per guest second, and its cycle count increased by 1.8%. The throughput and pacing results cover one hidden pair. The cache remains a private option while repeatability, fullscreen picture delivery, and older-hardware performance are checked.

The reverse-order pair kept the same executable and enabled the cache second. In the 23.99-guest-second gameplay sample, the cache increased offscreen submissions from 132.01 to 141.85 per second. Game speed was 97.96% and 98.04%, respectively. The measured cutscene moved from 113.77 to 105.63 submissions/s and from 98.28% to 96.72% game speed. On 17.08 matched post-return guest seconds with both recorders active, video-thread CPU time moved from 451 to 480 ms per guest second. The cache reused 66.1 million bounds and matched all 258,240 fresh-scan audits. Both settings preserved all 1,172 traced framebuffer addresses, all 931 shared trace images, and all 1,439 post-return originals. Both runs kept the original submission order and all 6,071 inputs. They shut down normally at 486 MHz with zero interpreter fallback or Windows audio discontinuities.

The display harness opened the reverse-order control's fullscreen window for 5.70 seconds. The compositor logged another window over the marker at startup, and Windows Graphics Capture verified zero submitted images. The cache-enabled replay stayed hidden under the input guard. Both reverse-order measurements came from offscreen intervals. The checker now identifies the covered-marker case when the trace contains that observation.

A follow-up limited the game, compositor and single Direct3D 11 feature-level 10.0 pose worker to one logical processor on each of two i5-11400 cores. With the same cache and deterministic FIFO settings, the 119.880 Hz offscreen schedule reached 99.34 submissions/s at 99.18% game speed after the return. The cutscene reached 87.10 submissions/s at 91.40% game speed. It matched the four-core cache replay at all 1,172 traced framebuffer addresses, all 927 sampled cutscene originals and all 1,439 post-return originals. It also matched all 267,247 fresh-scan audits and 6,071 controller polls. The session shut down at 486 MHz with zero interpreter fallback and passed Windows loopback checks. Sustained fullscreen output and physical older-hardware testing remain open.

The same two-core executable repeated the route with caching disabled. Over the 23.99-guest-second post-return sample, it delivered 90.57 submissions/s at 90.83% game speed. Of its 23 original-frame intervals above 50 ms in the measured gameplay window, 22 occurred with recording inactive, including the 180.77 ms maximum. The cache-enabled replay peaked at 46.25 ms. Across 15.90 aligned guest seconds with both recorders active, the original game speed was 98.31% with the cache disabled and 99.21% with the cache enabled. These observations leave the longer stalls unattributed.

In the cutscene, enabling the cache increased offscreen submissions from 82.23 to 87.10/s while game speed fell from 94.08% to 91.40%. All 927 shared cutscene originals and 1,439 shared post-return originals matched. Both runs preserved original submission order and all 6,071 inputs, and both shut down at 486 MHz with zero ordinary interpreter fallback. Windows loopback recorded two timestamp gaps over 2 ms in the cache-disabled run and zero in the cache-enabled run. The cache remains experimental while the cutscene slowdowns are investigated.

#### Comparing ordinary FIFO on two cores

The same executable replayed the route with ordinary FIFO, protected-page tracking and one Direct3D 11 feature-level 10.0 pose worker. The window stayed hidden and the output schedule ran at 119.880 Hz. The OpenGL producer, worker, compositor and audio capture shared one logical processor on each of two i5-11400 cores. The comparison used the same 16.97 guest seconds of cutscene and 23.99 guest seconds after the return. Desktop load was uncontrolled.

| Matched measurement | Deterministic FIFO, cache off | Deterministic FIFO, cache on | Ordinary FIFO |
| --- | ---: | ---: | ---: |
| Cutscene game speed | 94.08% | 91.40% | 94.57% |
| Cutscene offscreen submissions/s | 82.23 | 87.10 | 82.82 |
| Post-return game speed | 90.83% | 99.18% | 99.38% |
| Post-return offscreen submissions/s | 90.57 | 99.34 | 68.14 |
| Longest post-return original interval | 180.77 ms | 46.25 ms | 46.15 ms |
| Post-return retirements under pressure | 3 | 3 | 7 |

Ordinary FIFO preserved all 1,439 shared post-return originals and all 6,071 inputs. It delivered original submissions in order, passed Windows loopback with zero gaps over 2 ms, and shut down at 486 MHz with zero ordinary interpreter fallback. The video interface requested a different framebuffer at the ticks of all 46 differing cutscene images. Each image matched the preceding field in the deterministic reference. Both modes recorded the same parameters in the 1,168 traced framebuffer copies.

Across 3.59 matched post-return guest seconds with both cache-disabled recorders active, video-thread CPU time was 392 ms per guest second in deterministic FIFO and 741 ms in ordinary FIFO. Game speed was 98.72% and 91.22% in those intervals. Frequent capture retirements let ordinary FIFO recover original pacing while reducing the number of supplemental renders delivered over the full window.

The 180.77 ms interval in the deterministic control contained 45.38 ms of traced video work. The next-longest interval, at 149.66 ms, contained 2.08 ms of traced video work. These elapsed scopes cover FIFO decoding and asynchronous requests. The trace has limited coverage of what the emulation thread was doing, so it leaves most of both gaps unattributed.

An ordinary-FIFO control used the same executable and core limit with command recording and the pose worker disabled. It still hit a 212.27 ms gameplay gap and a 347.24 ms cutscene gap. The run averaged 98.26% game speed after the return and 90.02% in the cutscene. The longest gameplay gap contained 52.49 ms of traced video work and 58.91 ms of emulation-thread FIFO waits, with overlap between those scopes. The replay preserved all 1,439 shared post-return originals and all 6,071 inputs, logged one Windows loopback gap over 2 ms, and shut down with zero ordinary interpreter fallback.

A separate ordinary-FIFO trial waited for more bytes before decoding a known incomplete graphics command again. It skipped 1.34 million decoder calls across 9.87 million gathers. Cutscene output moved from 82.82 to 81.30 submissions/s as game speed moved from 94.57% to 95.26%. After the return, output increased from 68.14 to 78.79 submissions/s, game speed fell from 99.38% to 98.29%, and the longest original interval grew from 46.15 to 60.76 ms. Video-thread CPU time held at 733 ms per guest second across the 2.15 matched post-return seconds with both recorders active. The trial matched all 1,439 shared gameplay originals and all 6,071 inputs, passed Windows loopback checks and exited at 486 MHz with zero ordinary interpreter fallback. The 46 cutscene image differences matched a one-field shift in the requested framebuffer. The trial stays private while pacing and field selection remain under investigation.

#### Sampling CPU and video threads during the originals-only replay

A repeat used the same original-frame-only executable and two-core test profile. A sampler on a separate core observed each thread about every 8.29 ms. The cutscene held 99.79% game speed and the post-return window held 100.00%. The repeat's longest original intervals were 69.61 ms in the cutscene and 30.15 ms in gameplay.

In two consecutive cutscene intervals the guest advanced one 16.68 ms field while the host elapsed 67.32 and 69.61 ms. The first contained 19.25 ms of emulation-thread FIFO waits and 8.16 ms of traced video work. The video thread was ready in four of six samples. The second contained 54.68 ms of emulation-thread FIFO waits and 48.41 ms of traced video work, including 30.73 ms handling asynchronous requests. These elapsed scopes overlap. The adjacent intervals had different wait patterns. The earlier multi-hundred-millisecond stalls still need attribution.

Both originals-only runs matched all 1,172 traced framebuffer selections, 927 cutscene originals, 1,439 post-return originals and 6,071 input polls. The sampled repeat preserved the original submission order, reported no Windows loopback discontinuities or gaps over 2 ms, and shut down at 486 MHz with zero ordinary interpreter fallback.

#### Comparing mapped OpenGL delivery on two cores

The video-interface callback accounted for 30.66 ms of the repeat's 69.61 ms cutscene interval. Of that time, 22.09 ms elapsed while flushing the preview's staging copy. The originals-only control's 212.27 ms gameplay interval contained 5.18 ms in the video-interface callback. The two intervals expose different costs in source-frame delivery.

A private build moved staging waits and publication to a shared-context worker. Tightly packed mappings publish directly into the existing image slot. Padded rows still use a compact copy. The same executable can publish directly from the mapping synchronously on the video thread. The comparison used ordinary FIFO, protected-page tracking, one Direct3D 11 feature-level 10.0 pose worker and a hidden 119.880 Hz schedule. All preview and audio processes shared the same two i5-11400 cores.

| Matched measurement | Synchronous mapping | Shared-context worker |
| --- | ---: | ---: |
| Cutscene game speed | 97.56% | 96.38% |
| Cutscene offscreen submissions/s | 96.66 | 85.89 |
| Longest cutscene original interval | 89.32 ms | 78.27 ms |
| Cutscene p95 fetch-to-publication time | 1.60 ms | 9.69 ms |
| Post-return game speed | 99.34% | 94.12% |
| Post-return offscreen submissions/s | 104.85 | 62.30 |
| Post-return retirements under pressure | 2 | 6 |

The worker published all 4,239 originals in order from two staging allocations, with zero queue backpressure. In the cutscene, time from queueing to worker start reached 5.53 ms at p95, and waiting for and mapping the staging copy took 8.23 ms at p95. Both modes matched all 1,439 shared gameplay originals and 6,071 controller polls, passed Windows loopback and shut down at 486 MHz with zero ordinary interpreter fallback. All 13 differing cutscene originals matched the neighboring field selected by the video interface.

A repeat with synchronous mapped delivery reached 62.77 submissions/s at 91.77% game speed after the return. It preserved all 4,252 originals in order, but supplied 57 supplemental cutscene frames against the harness's 100-frame check. Windows loopback recorded four timestamp gaps over 2 ms. Another game process overlapped part of this run on a separate core. The scope of any shared GPU load is unknown.

A separate control used the same executable with synchronous pixel copying enabled. Compared with the first synchronous mapped run, post-return output was 98.99 versus 104.85 submissions/s and fetch-to-publication p95 was 1.24 versus 1.07 ms. Original game speed was 99.20% and 99.34%, respectively. The copying control hit a 263.88 ms cutscene original interval during 50.05 ms of guest advance. It included 60.30 ms of emulation-thread FIFO waits and 17.17 ms of timed FIFO decoding, with overlap between those scopes. It matched all 1,439 gameplay originals and all 1,172 traced framebuffer selections against the worker run and logged one audio timestamp gap over 2 ms. The runs support continued testing of synchronous mapping. Sustained pacing and the intermittent longer stalls remain open.

#### Isolating the pose worker on sibling logical processors

Two native OpenGL pursuit replays used the same synchronous mapped executable, one Direct3D 11 feature-level 10.0 pose worker and a hidden 119.880 Hz schedule. Windows confirmed that the game, compositor and audio collector used one logical processor on each of two i5-11400 cores. The first run restricted the pose worker to the sibling logical processors on the same cores. The second let it share the other processes' mask.

| Matched measurement | Shared processors | Pose worker on siblings |
| --- | ---: | ---: |
| Cutscene game speed | 98.28% | 96.49% |
| Cutscene offscreen submissions/s | 94.82 | 80.01 |
| Post-return game speed | 98.41% | 99.70% |
| Post-return offscreen submissions/s | 78.23 | 68.45 |
| Longest post-return original interval | 96.57 ms | 43.25 ms |
| Post-return retirements under pressure | 5 | 7 |

Both runs matched all 1,439 shared gameplay image checksums and all 6,071 inputs. A one-field framebuffer-selection shift accounted for the 46 differing cutscene images. Both preserved original submission order, passed Windows loopback with zero gaps over 2 ms and shut down normally at 486 MHz with zero ordinary interpreter fallback. The sibling layout shortened the longest gameplay gap in this pair and delivered fewer supplemental renders.

#### Reducing byte swaps in the immediate vertex-index scan

The private candidate uses one SSSE3 byte shuffle to convert each group of big-endian 16-bit vertex indices. It preserves the bounded loads, sentinel handling and index ranges of the SSE2 scan. The recorder selects the candidate only when the preview option is enabled and the CPU feature check reports SSSE3. The SSE2 path also handles machines without SSSE3.

The SSSE3 scan matched 175,515 scalar range checks at a protected page boundary. In a Windows fixture alternating scan order on the i5-11400, median thread cycles fell by 10–23% across five of six sampled layouts. The 12-vertex layout measured 83.08 cycles with SSE2 and 83.24 with SSSE3. A separate SSE2 trial with two independent accumulators cost more cycles in five layouts.

The two-core OpenGL comparison used one executable, synchronous mapped publication, ordinary FIFO and one feature-level 10.0 pose worker. The SSSE3 variant scanned 24,714,239 index groups and matched all 96,539 sampled comparisons against SSE2 during the live run.

| Matched measurement | SSE2 | SSSE3 |
| --- | ---: | ---: |
| Cutscene game speed | 98.58% | 96.82% |
| Cutscene offscreen submissions/s | 95.98 | 93.70 |
| Post-return game speed | 97.85% | 98.30% |
| Post-return offscreen submissions/s | 101.72 | 94.65 |
| Longest post-return original interval | 46.59 ms | 39.04 ms |
| Post-return retirements under pressure | 2 | 4 |

Across 12.11 matched cutscene guest seconds with both recorders active, video-thread CPU time moved from 477 to 455 ms per guest second, with similar cycle counts. It moved from 673 to 714 ms per guest second across 9.98 matched post-return guest seconds with both recorders active. The SSSE3 run performed sampled audits during timing. Both replays matched 1,439 post-return image checksums and all 6,071 inputs. The 27 differing cutscene images matched the preceding field in the SSE2 run. Both preserved original submission order, passed Windows loopback and shut down normally at 486 MHz with zero ordinary interpreter fallback. The scan remains a private option while sustained pacing is investigated.

A reverse-order pair ran SSSE3 first and disabled the sampled reference comparisons during timing. The SSSE3 counter recorded 20,072,541 scanned groups and zero reference scans. Both runs matched all 927 sampled cutscene images and all 1,439 post-return images, replayed all 6,071 inputs, and shut down normally at 486 MHz with zero ordinary interpreter fallback. Windows loopback found zero discontinuities, invalid timestamps or gaps over 2 ms in either run.

| Matched measurement | SSE2 | SSSE3 |
| --- | ---: | ---: |
| Cutscene offscreen submissions/s | 92.05 | 89.54 |
| Cutscene video-thread CPU ms per guest second while both recorders ran | 511.20 | 473.33 |
| Post-return game speed | 96.63% | 96.57% |
| Post-return offscreen submissions/s | 106.93 | 83.89 |
| Longest post-return original interval | 52.18 ms | 132.50 ms |
| Post-return retirements under pressure | 1 | 4 |

Across 9.98 matched post-return guest seconds with both recorders active, video-thread CPU time was 668.75 ms per guest second on SSE2 and 687.54 on SSSE3. The preview retains SSE2. Both orders showed lower sustained post-return delivery with SSSE3, and the longest original-frame gap varied between orders.

#### Checking original pictures in the compositor

The private continuous launcher already suppresses the producer's diagnostic framebuffer checksum in its lighter tracing mode. Two opposite-order pairs applied that switch on its own to the current two-core OpenGL pursuit replays. The compositor still hashed the full pixel buffer it received for every original and checked the original sequence and guest ticks against the producer. Each pair used the same native executable, synchronous mapped OpenGL publication, an SSE2 recorder, one Direct3D 11 feature-level 10.0 pose worker and a hidden 119.880 Hz schedule.

| Post-return measurement | Both processes check, first pair | Compositor checks, first pair | Both processes check, reverse pair | Compositor checks, reverse pair |
| --- | ---: | ---: | ---: | ---: |
| Offscreen submissions/s | 83.36 | 102.78 | 75.18 | 82.66 |
| Game speed | 97.79% | 97.92% | 97.18% | 98.17% |
| Longest original-frame interval | 56.25 ms | 40.35 ms | 54.48 ms | 43.16 ms |
| Median time from pixel transfer to publication with both recorders active | 139 µs | 98 µs | 142 µs | 105 µs |

The two timing comparisons covered 23.99 guest seconds after the room return. The publication medians used 624 and 319 matched frames with both recorders active and available timing data. Cutscene submissions increased from 88.88 to 93.70/s in the first pair and from 84.30 to 91.25/s in the reverse pair. Every run submitted each original in order and verified all 6,071 input polls. All 1,439 common gameplay pictures matched in each pair. The 46 and 27 differing common cutscene pictures each matched the adjacent field in its control. All four runs stayed at the 486 MHz guest clock, shut down normally with zero ordinary interpreter fallback, and had zero Windows loopback discontinuities, invalid timestamps or gaps over 2 ms. The results support keeping framebuffer verification in the compositor for timing runs. Sustained monitor-native delivery at original game speed remains open.

#### Isolating optional rendering with Vulkan GPU transfer

The same two-core preview replayed the pursuit on Vulkan at 1× with the native framebuffers shared directly with the hidden compositor. With recording and one pose worker active, all 4,234 originals used GPU transfer and the worker supplied 2,441 extra renders across the run. The originals-only control used the same executable, shared all 4,232 originals using GPU transfer and disabled both recording and the pose worker.

| Measurement | Originals only | Recording and one pose worker |
| --- | ---: | ---: |
| Cutscene game speed | 100.00% | 98.08% |
| Cutscene offscreen submissions/s | 54.58 | 93.71 |
| Post-return game speed | 100.00% | 96.43% |
| Post-return offscreen submissions/s | 59.94 | 105.91 |
| Longest post-return original-frame interval | 41.81 ms | 46.49 ms |

Both runs played all 6,071 input polls and preserved their full original submission order. Both completed at 486 MHz with zero ordinary interpreter fallback or Windows loopback discontinuities, invalid timestamps or gaps over 2 ms. GPU pixel audits were disabled in these timing runs. The original-speed control and GPU-only transfer counts isolate the remaining slowdown to the combined optional recording and rendering workload on this profile. Fullscreen delivery, GPU pixel equivalence in this pair and older hardware remain open.

A third replay enabled the recorder and replaced the renderer with one command-ring reader. It shared all 4,235 originals on the GPU, and the reader drained 2,776 packets across 11 streams. The replay reached 98.76% in the cutscene and 99.06% after the room return. The speed guard retired eight streams. The recorder was active for 923 of the 1,439 measured post-return originals, compared with 1,239 in the full preview.

Across 11.78 matched guest seconds when both recorders were active past their first eight originals, game speed was 99.83% in the originals-only control, 97.01% with the command reader and 95.41% with the renderer. Video-thread CPU time per guest second measured 490, 711 and 669 ms respectively. Both recording and rendering contribute to the slowdown on this profile. The new control kept the original sequence, passed all 6,071 input polls, and passed the same native shutdown and Windows audio checks.

#### Limiting Direct3D driver threading for the pose worker

Two opposite-order pairs used the same Vulkan producer and the same relinked Direct3D 11 pose worker. The tested option asked the Direct3D driver to limit internal threading in the worker process. Its device reported that the requested flag was active at feature level 10.0 in both trial runs. The replays used the same two available i5-11400 cores, RTX 3060 Ti, 119.880 Hz hidden schedule and original guest clock. [Direct3D device creation flags](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/ne-d3d11-d3d11_create_device_flag)

| Post-return measurement | Standard first, standard → limited | Limited first, standard → limited |
| --- | ---: | ---: |
| Offscreen submissions/s | 80.95 → 110.76 | 98.51 → 66.29 |
| Game speed | 97.34% → 96.66% | 96.22% → 95.97% |
| Longest original-frame interval | 59.29 → 36.26 ms | 56.55 → 78.60 ms |
| Originals with active recording at shared guest ticks | 666 → 1,342 | 1,142 → 333 |

Each pair covered 23.99 guest seconds after the room return. The limited mode sustained 96.15% game speed across the first pair's 9.81 matched guest seconds of active recording, compared with 91.93% in standard mode. In the reverse pair's 2.64 matched guest seconds, limited sustained 76.95% and standard sustained 97.47%. All four runs kept the original submission order, replayed all 6,071 inputs and passed native shutdown and Windows audio checks. The first pair transferred every original on the GPU. The reverse pair recorded one CPU fallback with standard threading and two with limited threading. GPU pixel audits stayed disabled. The preview keeps standard worker threading because the delivery gain reversed with run order.

#### Reducing pose packet header reads and timing divisions

An optional pose-worker path reads each four-field memory update header in one checked operation. For a direct replay packet it precomputes a fixed-point cycle factor, then corrects each estimate to the exact integer result before servicing timing events. Command order, memory-update bounds and timing-event conditions follow the existing replay path. The compiled fixture matched 2,000,280 clock positions and 68,000 complete or truncated update headers. In ten alternating runs over 500,003 positions, the isolated timing calculation took 0.61–0.74 ms with the factor and 1.21–1.59 ms with division.

Two paired native replays sent identical command packets to both workers at the same pose fraction, with the new path assigned to opposite workers. The first replay opened its stream after the cutscene and matched all 1,118 shared gameplay packets and 571 common full-pixel image hashes. It missed the harness's cutscene coverage check. A second correctness replay started capture in the cutscene with the startup speed gate disabled. It matched all 1,724 shared packets and all 829 common full-pixel image hashes, including 476 cutscene pictures and 337 after the return. Both replays checked the fixed-point result against integer division in the live worker. Each preserved all originals and all 6,071 controller polls at the 486 MHz guest clock and passed native shutdown and Windows loopback checks.

Two further comparisons swapped the candidate between the workers with the live reference divisions disabled. Across 5,216 shared packets, all 3,214 common full-pixel pose hashes matched. The paired median cycle changes in the cutscene and after the return were −1.66% and −1.48% with the candidate on the first worker, and +1.34% and +0.14% with it on the second. Both native replays preserved original submissions, the input sequence and clean shutdown. Both passed Windows loopback. The host was also running the Windows ending validation. The isolated calculation ran faster, while the worker comparisons varied by lane assignment. The preview keeps its existing packet path as the default. Sustained fullscreen pacing remains open.

#### Giving Vulkan capture and presentation separate CPU cores

Two opposite-order pairs ran the same Vulkan producer, Direct3D 11 feature-level 10.0 pose worker and hidden 119.880 Hz compositor on four physical i5-11400 cores, with one logical processor per core. The shared layout gave every process access to all four. The split layout gave the game two cores and the pose worker, compositor and audio collector the other two. This isolates process placement on the same host and renderer.

| Post-return measurement | Shared first | Split second | Split first | Shared second |
| --- | ---: | ---: | ---: | ---: |
| Offscreen submissions/s | 111.21 | 93.76 | 82.45 | 116.10 |
| Original game speed | 98.67% | 93.41% | 98.16% | 99.62% |
| Longest original-frame interval | 36.11 ms | 255.64 ms | 41.53 ms | 34.09 ms |
| Capture retirements under pressure | 1 | 4 | 4 | 0 |

Each gameplay comparison covered 23.99 guest seconds. The split layout retired capture more often and delivered fewer supplemental frames in both comparisons. The first shared run started recording only after the room return, so it missed the cutscene target. The three runs with cutscene capture delivered 95.98–97.66 offscreen submissions/s at 98.57–98.95% original game speed. All four replayed 6,071 input polls, kept all selected originals in order at their source ticks and shut down normally with zero ordinary interpreter fallback. Windows loopback recorded zero discontinuities and invalid timestamps, with one valid gap over 2 ms in each shared run and none in the split runs. Pixel equivalence and physical-monitor delivery were outside these timing samples.

#### Starting the first capture during a cutscene

The pursuit preview could miss every supplemental cutscene render if the first capture started too late for gameplay and the restart path had no previous stream to replace. The private trial lets the first worker take a fresh graphics snapshot during an eligible cutscene after two stable originals and guest-speed recovery. The room and camera checks still gate capture, and the gameplay return starts from a fresh snapshot. Both runs used the same Vulkan executable, four shared cores and a hidden 119.880 Hz compositor. A test flag withheld the initial capture until the cutscene in both runs.

| Measurement | Existing startup | Trial startup |
| --- | ---: | ---: |
| First recorded original | 1,533 | 601 |
| Supplemental cutscene renders | 0 | 677 |
| Cutscene offscreen submissions/s | 54.58 | 93.30 |
| Cutscene game speed | 100.00% | 98.76% |
| Post-return offscreen submissions/s | 119.01 | 78.93 |
| Post-return game speed | 100.07% | 97.15% |
| Post-return capture retirements | 0 | 6 |

The timing windows covered 16.97 cutscene and 23.99 post-return guest seconds. The first control ran without a stream replacement and triggered the harness's old assertion that expected one. The trace audit confirmed the expected first start after the return and matched the two transition ticks.

The reverse-order repeat used the corrected harness. The control again started after the room return. The trial opened at original 605 and submitted 631 supplemental cutscene renders. Cutscene delivery reached 88.95 offscreen submissions/s at 97.72% game speed in the trial and 49.44 submissions/s at 90.58% in the control. After the return, the trial reached 75.74 submissions/s at 97.74% game speed with six retirements. The control reached 64.01 submissions/s at 95.91% speed with seven retirements. The reverse repeat's cut and return occurred 0.40 and 0.75 guest seconds later in the trial, respectively, so its phase timings are descriptive.

All four runs kept their selected originals and source ticks in order, held supplemental renders at the cut and return, replayed all 6,071 input polls, and exited with zero ordinary interpreter fallback. Windows loopback had zero discontinuities and invalid timestamps, with one valid gap over 2 ms in the second control. Post-return pacing varied with run order and the trial remains opt-in. These hidden-window timings cover submission and source clocks. Pixel equivalence and monitor delivery remain open.

The longest selected-original interval after the return in the first trial lasted 67.58 ms. Timed FIFO decoding occupied 47.65 ms of that interval, overlapping a 47.84 ms emulation-thread FIFO flush. In the reverse pair, the longest gaps in both runs occurred after capture had stopped, at 71.84 ms in the control and 58.38 ms in the trial. Their timed decoding occupied 7.65 and 5.93 ms, respectively. The recorder and decoder work explain part of the slow intervals. More of the delay in the reverse pair occurred before the source frame was fetched, outside the instrumented FIFO spans.

#### Reducing trace overhead in the Vulkan preview

Two opposite-order pairs used the same Vulkan executable with first capture in the cutscene, four shared physical cores, one pose worker and a hidden 119.880 Hz schedule. The lighter profile omitted FIFO and framebuffer phase instrumentation, motion audit logging and guest DSP dumps. It kept original-frame timestamps, successful submissions, input verification and Windows process loopback. The cut and return occurred at the same guest ticks in all four runs.

| Measurement | Traced first | Lighter second | Lighter first | Traced second |
| --- | ---: | ---: | ---: | ---: |
| Supplemental cutscene renders | 721 | 720 | 690 | 717 |
| Cutscene offscreen submissions/s | 96.45 | 96.82 | 94.72 | 96.58 |
| Cutscene game speed | 99.36% | 99.80% | 99.45% | 99.74% |
| Post-return offscreen submissions/s | 117.30 | 114.71 | 118.71 | 119.26 |
| Post-return game speed | 98.50% | 100.00% | 100.00% | 100.04% |
| Longest post-return submission interval | 33.48 ms | 25.03 ms | 25.09 ms | 16.94 ms |

Each post-return sample covered 23.99 guest seconds. The lighter profile retired capture once in the first comparison and both profiles kept capture active throughout the reverse comparison. All four kept every original at its source tick, observed camera-cut holds, replayed all 6,071 input polls and shut down with zero ordinary interpreter fallback. Loopback recorded nonzero signal and zero discontinuities, invalid timestamps or gaps over 2 ms. The lighter profile reproduced full-speed gameplay in both tests. It did not improve submission rate in either pair. These runs measure hidden output and leave physical-monitor delivery and older-hardware performance open.

#### Using the 165 Hz schedule with the Vulkan producer

The fullscreen validation run retained the desktop activity guard. The guard kept the window hidden. The one-worker 119.880 Hz replay still submitted 112.51 images/s at 99.57% game speed across 23.99 guest seconds after the return, with all 4,242 originals and 6,071 controller polls preserved. Windows loopback reported zero discontinuities, invalid timestamps or gaps over 2 ms. No fullscreen images were measured.

Two more hidden replays used the monitor's 165.003 Hz schedule and the same producer on four shared i5-11400 cores. With two workers, the replay submitted 1,112 extra renders in the cutscene and reached 148.37 submissions/s at 96.36% game speed after the return. The one-worker run submitted 590 extra renders in the cutscene and reached 96.07 submissions/s at 93.31% game speed after the return. Both matched the transition ticks, kept original order and input, and shut down with zero ordinary interpreter fallback. The two-worker run recorded one Windows loopback gap over 2 ms. Both recorded zero discontinuities and invalid timestamps. The comparison shows what the additional worker delivered in this pair. Its speed and pacing still need to hold over repeated runs and on the display.

#### Removing per-frame transform diagnostics from the pose workers

The private Direct3D 11 workers can skip routine transform restoration and pose counter messages while retaining warnings and explicit audits. The trial removes about 14,400 log lines from a two-worker pursuit replay. Both sides of the comparison used the same worker executable and Vulkan producer, with the lighter producer tracing profile, four shared physical cores and the hidden 165.003 Hz schedule.

| Measurement | Logging first | Quiet second | Quiet first | Logging second |
| --- | ---: | ---: | ---: | ---: |
| Supplemental cutscene renders | 1,244 | 1,245 | 1,246 | 1,231 |
| Cutscene game speed | 99.44% | 98.98% | 99.26% | 99.10% |
| Post-return offscreen submissions/s | 158.33 | 164.57 | 163.28 | 160.19 |
| Post-return game speed | 99.75% | 100.00% | 100.00% | 99.64% |
| Longest post-return submission interval | 24.23 ms | 18.25 ms | 18.25 ms | 24.45 ms |

The two quiet runs each held the original game speed across 23.99 guest seconds after the return. All four replays preserved every original submission in order at its source tick, matched both transition ticks and all 6,071 controller polls, and shut down normally with zero ordinary interpreter fallback. Windows loopback recorded zero discontinuities, invalid timestamps or gaps over 2 ms. Both profiles kept capture active through the entire post-return sample. The quiet profile improved post-return throughput and the longest submission interval in both orders. Monitor delivery and representative older hardware remain open.

A separate visual audit fed the two workers the same replay stream at the same pose fraction, with routine diagnostics enabled on one lane. All 1,439 shared full-pixel worker hashes matched, including 478 cutscene and 961 post-return pictures. All 1,390 matched composited pose hashes agreed as well. The audit submitted all 4,231 originals in order, matched all 6,071 input polls and shut down with zero ordinary interpreter fallback. Windows loopback recorded no discontinuities, invalid timestamps or gaps over 2 ms. The audit used pixel readback for comparison. The throughput measurements above used the GPU transfer path.

#### Comparing 90 Hz and 120 Hz on two cores

With one worker at 119.880 Hz and two shared physical cores, disabling routine worker diagnostics changed post-return delivery from 89.50 to 80.95 submissions/s in a single pair. The traced and quiet runs held 98.36% and 98.68% game speed, respectively. The worker logging result from four cores did not carry over to throughput in this pair.

The next comparison used the quiet worker, same Vulkan producer and two-core affinity in opposite run orders. The single-worker schedule changed between 89.910 Hz and 119.880 Hz. Both schedules kept the original 486 MHz guest clock, and all four replays reached the cut and return at matching guest ticks.

| Measurement | 90 Hz first | 120 Hz second | 120 Hz first | 90 Hz second |
| --- | ---: | ---: | ---: | ---: |
| Cutscene game speed | 98.28% | 94.00% | 96.39% | 97.19% |
| Supplemental cutscene renders | 349 | 600 | 643 | 302 |
| Post-return offscreen submissions/s | 88.76 | 107.06 | 82.39 | 87.45 |
| Post-return game speed | 99.09% | 96.38% | 97.32% | 99.15% |
| Post-return submission interval, p95 | 11.34 ms | 16.71 ms | 16.86 ms | 11.35 ms |
| Longest post-return submission interval | 22.45 ms | 41.33 ms | 49.98 ms | 22.53 ms |
| Post-return capture retirements | 0 | 2 | 5 | 1 |

The post-return windows covered 23.99 guest seconds. The 90 Hz schedule held closer to original game speed, retired capture fewer times and had shorter submission gaps in both orders. The 120 Hz schedule delivered more cutscene poses and peaked higher in one gameplay replay. All four preserved original order and all 6,071 input polls, and shut down normally with zero ordinary interpreter fallback. Windows loopback reported zero discontinuities and invalid timestamps, with one valid gap over 2 ms in the first 120 Hz run. These are hidden submissions on an i5-11400 with restricted affinity. Display delivery and performance on older physical CPUs still need testing.

#### Measuring the quiet 165 Hz preview on the primary monitor

The Vulkan producer and two quiet Direct3D 11 pose workers ran on four shared i5-11400 cores. The guarded borderless window used the primary monitor's 2,560 × 1,440 desktop and the reported 165.003 Hz schedule. The compositor verified that the marker was visible and the foreground window was preserved. Windows Graphics Capture recovered 6,422 consecutive presentation markers over 43.73 seconds.

Over 24.01 wall seconds after returning to gameplay, all 3,886 consecutive markers arrived at distinct capture timestamps. The displayed crop changed 161.79 times/s at 99.96% original game speed. Display intervals measured 6.06 ms at p95 and 18.18 ms at maximum. All 2,445 supplemental crops with both neighboring originals available differed from both. The sampled tail of the cutscene delivered 92.96 distinct picture changes/s over 2.05 seconds, with 68 of 130 comparable supplemental crops differing from both neighbors.

The full visible interval averaged 145.40 distinct picture changes/s. Its longest displayed interval lasted 3.564 seconds between originals 1,479 and 1,480 at the cutscene return. The source also waited 3.565 host seconds between those images while the guest advanced 3.537 seconds. Two prior control replays with capture starting after the return had the same pair of source ticks. The capture report now includes the original indices and source delta for its longest interval.

The replay submitted all 4,235 originals at their source ticks in order, replayed all 6,071 controller polls and shut down at the original 486 MHz guest clock with zero ordinary interpreter fallback. Windows loopback recorded zero discontinuities, invalid timestamps or gaps over 2 ms. The desktop activity guard kept the repeat hidden. While hidden, the repeat retired capture six times and reached 74.85 submissions/s at 98.66% game speed in the same post-return window. This verifies one monitor sample and shows that the throughput is sensitive to run conditions. Repeatable display delivery, full cutscene coverage, variable refresh and representative older hardware remain open.

An isolated Windows fixture compared the existing timer fallback with an ordinary waitable timer that requested the same 1 ms timer period and aimed to leave 900 μs for its final wait. It sampled 640 deadlines per run at 119.880 and 165.003 Hz, with the variants in opposite orders. The ordinary timer used 4–18% fewer thread cycles per deadline in all four comparisons. The counts of wakeups more than 1 ms late changed from 7 to 3 and from 1 to 8 at 119.880 Hz, and from 8 to 6 and from 3 to 14 at 165.003 Hz. In the reverse 165.003 Hz pair the longest wakeup delay grew from 1.40 to 14.09 ms. These were synthetic waits on the local Windows host while other programs were active. The preview retains the existing fallback. [Windows waitable timers](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createwaitabletimerexw)

The full hidden trace recorded 11 pressure retirements after the return. In nine, the speed guard held extra output 31 originals after capture opened. The stream then retired 16 originals later. Measured source speed was 78.37–90.15% through those first 31 originals and 77.84–97.86% during the next 16. The guest regained time after capture stopped. The visible replay and both quiet offscreen comparisons recorded zero pressure retirements. The hidden comparison confirms that a slowdown persisted through the probe. The capture and replay costs during the restart still need to be isolated.

#### Comparing logical CPU access at 165 Hz

Four hidden Vulkan replays used the updated guest speed guard, two quiet Direct3D 11 pose workers, the same 165.003 Hz schedule, and the original 486 MHz clock. The game, workers, compositor and audio collector shared the first four physical i5-11400 cores. The two profiles allowed either one or both logical processors per core. Windows confirmed each process mask. The comparison repeated in the opposite order.

| Replay order | Game speed | Offscreen submissions/s | Longest submission gap | Capture retirements |
| --- | ---: | ---: | ---: | ---: |
| Four logical processors, first | 92.06% | 115.42 | 218.31 ms | 3 |
| Eight logical processors, second | 98.98% | 150.35 | 19.17 ms | 1 |
| Eight logical processors, first | 98.32% | 141.31 | 30.50 ms | 2 |
| Four logical processors, second | 100.34% | 159.10 | 24.53 ms | 0 |

Each sample covered the same 23.99 guest seconds after the cutscene. Across the whole replays, each compositor kept every original at its source tick and both workers drained their final packets. Every replay matched all 6,071 controller polls and shut down normally with zero ordinary interpreter fallback. Windows loopback recorded one valid timestamp gap over 2 ms in the reverse eight-processor run, with zero packet discontinuities and invalid timestamps across all four runs. The steady-state winner changed with run order. These measurements cover the local i5-11400 and leave legacy hardware and on-screen delivery open.

The five longest source intervals in the first four-processor run each covered one NTSC field in guest time, with 110.19–215.53 ms elapsed on the host. Capture was active during all five. The long gaps occurred inside an active stream, away from the first packet. The largest source interval across the other three runs was 38.97 ms. The recorded timestamps localize the stalls without attributing them to a particular thread or driver call.

#### Reducing producer trace volume at 165 Hz

The same private Vulkan producer binary ran two opposite-order comparisons with two pose workers and eight logical processors across four shared physical cores. Quiet mode suppressed per-original pose plans, combat eligibility, field selection and transform details. Source timestamps, room and speed-guard transitions, compositor submissions, controller checks and Windows audio capture remained available.

| Replay order | Original game speed | Offscreen submissions/s | Longest submission gap | Capture retirements |
| --- | ---: | ---: | ---: | ---: |
| Traced, first | 99.60% | 158.30 | 30.36 ms | 0 |
| Quiet, second | 99.25% | 137.34 | 30.40 ms | 2 |
| Quiet, first | 99.84% | 163.14 | 18.48 ms | 0 |
| Traced, second | 100.00% | 164.56 | 18.40 ms | 0 |

The table covers 23.99 guest seconds after the return. The producer logs fell from 945–952 kB to 7–13 kB. Every run preserved all originals and 6,071 controller polls, matched the cut and return guest ticks, and shut down with zero ordinary interpreter fallback. Windows process loopback reported zero discontinuities, invalid timestamps or valid gaps over 2 ms in all four samples. Both quiet runs had lower submission rates than their paired controls. The quiet profile remains available for private measurement.

#### Shedding the earlier pose at 98% game speed

The trial raised the threshold for the earlier of two supplemental poses from 93% to 98% after discounting a single isolated stall. The sustained hold still used the original threshold. Across six captured pursuit timelines, both planners produced identical original slots, later-pose eligibility and full holds for all 25,417 originals. The trial withheld an additional 1,631 earlier poses. The native fixture also exercised recovery to two poses as full game speed returned.

Two opposite-order Windows pairs used one Vulkan producer binary, two quiet Direct3D 11 pose workers, and one logical processor on each of four shared physical i5-11400 cores. Hidden output targeted 165.003 Hz.

| Replay order | Game speed | Offscreen submissions/s | Longest submission gap | Capture retirements |
| --- | ---: | ---: | ---: | ---: |
| 93%, first | 100.00% | 164.44 | 18.32 ms | 0 |
| 98%, second | 99.33% | 148.52 | 30.37 ms | 0 |
| 98%, first | 97.30% | 120.94 | 78.79 ms | 2 |
| 93%, second | 99.86% | 150.73 | 36.54 ms | 1 |

Across 23.99 matched guest seconds after the cutscene, the 98% profile shed the earlier pose in 262 and 520 intervals, compared with zero and 49 under the standard threshold. Every replay submitted all originals in order, matched all 6,071 recorded controller polls and shut down at the original guest clock with zero ordinary interpreter fallback. Windows loopback recorded zero discontinuities or invalid timestamps in all four runs and one gap over 2 ms in the first 93% run. The higher threshold left less supplemental output in both pairs and provided no game-speed benefit. The preview retains its current 93% threshold.

#### Attributing source delays during active Vulkan capture

Two native Windows replays enabled original-frame and FIFO timing on the same current Vulkan producer. The producer, two Direct3D 11 pose workers, compositor and audio collector shared one logical processor on each of four physical i5-11400 cores. A separate logical processor sampled the emulation and video threads without changing their priority. Output stayed hidden at the 165.003 Hz target.

In the 23.99-guest-second window after the cutscene, the two runs reached 163.65 and 158.12 offscreen submissions/s at 100.00% and 99.83% game speed. Capture remained active throughout both measured windows. The longest source-frame intervals were 39.67 and 29.81 ms. Each spanned a single 16.68 ms guest field. The 39.67 ms interval contained 18.71 ms of emulation-thread FIFO wait and 18.68 ms of video-thread decode work. The 29.81 ms interval contained 14.81 ms of FIFO wait and 13.83 ms of decode work. These scopes overlap. The time from framebuffer fetch to source publication was under 0.04 ms in both cases.

The five largest source intervals in each trace happened during an active capture stream. Both replays preserved all originals and 6,071 input polls and shut down at the original 486 MHz clock with zero ordinary interpreter fallback. The Windows audio audits found zero discontinuities, invalid timestamps or valid gaps over 2 ms. The 215 ms stalls from the earlier four-logical-processor run did not recur. The measured intervals place the delay before original publication and motivate reducing the decode work that the emulation thread waits for.

A link map generated from the same object files identifies `CoreTimingManager::Idle` as the caller that requested the FIFO flush in both stalls. The executable sections of the relink matched those of the instrumented runner byte for byte.

Four later hidden Vulkan replays compared matching guest fields while the recorder was active in some runs and inactive in others. They used the same four-core layout, excluding the intervals touching a stream start or retirement. Across 1,223 matched fields, the median active-minus-inactive difference was 3.98 ms for decode, 3.90 ms for the overlapping CPU flush and 1.10 ms for the original-frame interval. The two settings for detailed callback tracing did not produce callback records in this series. The existing FIFO spans were available in all four runs.

There were 31 intervals of at least 35 ms while capture was active and 47 while it was inactive. The longest original-frame gaps on either side were 176.85 ms and 154.28 ms. This comparison uses the recorder state observed during playback, which depends on game-speed protection and host load. It identifies both an active-capture decode cost and long gaps that can persist after recorder work stops.

#### Skipping incomplete FIFO commands during capture

The private Vulkan producer can defer another call to the decoder until the FIFO has enough bytes for the pending command. It clears the pending length after an asynchronous video request. Two opposite-order pairs compared that option with the existing path using the same binary and CPU placement as the active-capture traces. The two trials skipped 13.60–13.61% of decoder calls triggered by gathers across the replay.

| Replay order | Game speed | Offscreen submissions/s | Longest original gap | Capture retirements |
| --- | ---: | ---: | ---: | ---: |
| Existing, first | 100.00% | 164.56 | 22.22 ms | 0 |
| Deferred, second | 98.62% | 141.90 | 52.00 ms | 2 |
| Deferred, first | 98.57% | 121.25 | 57.84 ms | 3 |
| Existing, second | 95.46% | 146.63 | 170.41 ms | 1 |

The table covers 23.99 guest seconds after the return. Restricting each comparison to matching guest fields where capture was active for both runs covered 20.70 and 13.96 guest seconds. On those fields, deferring the calls changed video decode wall time from 455.18 to 468.30 ms per guest second in the first pair and from 464.65 to 456.59 ms per guest second in the reverse pair. Emulation-thread FIFO flush time changed from 464.72 to 491.09 and from 491.24 to 481.39 ms per guest second. The flush and decode scopes overlap and include time spent waiting to run.

All four replays preserved the original presentation order and all 6,071 input polls, matched the cut and return guest ticks, and exited at the original 486 MHz clock with zero ordinary interpreter fallback. Windows audio loopback recorded zero discontinuities, invalid timestamps or valid gaps over 2 ms. The trial delivered fewer submissions and retired capture more often in both orders. The preview retains the existing command path.

#### Scanning five to seven indices in tightly packed vertices

The SSE2 scanner can handle five to seven consecutive 16-bit indices even when fewer than 16 bytes remain in a vertex. It reads full vectors where the next vertex supplies the extra bytes and bounds the final read to the indices in the last vertex. The recorder can use those bounds in the original component order.

The Windows native fixture matched 125,628 scalar ranges, including empty input, one- and two-vertex draws, and vertices ending at a protected page boundary. A follow-up aligns the final vector load to end immediately after the last index. The loop reduces that load together with the other vertices. In two standalone timing runs on the i5-11400, each matched 173,917 guard-page comparisons. The final version used about 4–43% fewer per-thread scan cycles on the eight tested narrow layouts with 4–71 vertices against scanning the same indices in two groups. The private recorder trial checks sampled combined ranges against the scalar bounds. Gameplay frequency, picture parity, and sustained frame pacing with the new grouping remain open.

The first native Vulkan audit reached the cutscene and gameplay return. It used the combined scan for 1,025,214 groups covering 35,044,362 indices and matched every bound in all 4,004 sampled groups against the scalar reference. The replay reached its wall-clock limit before completing the extended gameplay segment. Its last status reported 42.58% speed under host CPU load. The runner shut down at the original 486 MHz clock with zero ordinary interpreter fallback. The partial run verifies the sampled bounds. It leaves throughput and matching pictures unverified.

A subsequent control and optimized run matched all 1,439 original guest ticks over 23.99 guest seconds after the cutscene return. Capture was inactive throughout that window in both runs, and both submitted all 1,439 originals with zero extra renders. The control measured 76.10% game speed and the optimized run measured 92.70%, with longest original gaps of 99.62 and 29.51 ms. The optimized run used 595,837 combined groups elsewhere in the session and later hit the replay harness timeout after reaching its gameplay frame target. Both processed all 6,071 input polls with zero value mismatches and shut down with zero ordinary interpreter fallback. The playback schedules were different, and these timings do not isolate the scan change.

## Three-field cutscene holds in the private preview

Two 165 Hz diagnostic replays each had 41 three-field gaps over 33.4 ms between cutscene submissions. In both, the combat-state guard withheld both supplemental poses in 32 intervals. The ordinary 50 ms limit withheld both in the other nine because three fields take 50.05 ms. These are recorded decisions before any later camera checks. They do not establish that all 41 intervals are safe for extra renders. Preserve actor, room, restart and camera checks when testing the existing guarded extension.

## Guarded NTSC cutscene replay

**Measurement correction.** The private recorder used for the guarded NTSC, camera-entry, motion and 146.47 calls/s timing trials requested periodic gameplay pauses even when the restart option was absent. It logged forced pauses as game speed pressure. These later gameplay sections exercised recovery and should not be used as uninterrupted gameplay benchmarks. The scheduled pauses began after the cutscene measurements.

The private Windows compositor and both workers tested a narrower exception to the 50 ms limit. The exception requires exactly 24,324,300 guest ticks (50.05 ms), eligible adjacent frames in the same room and confirmed camera continuity. The recorder, cold-history, repeated-field and guest-speed checks still apply. The preview used the cache-loop JIT experiment and a hidden 165.003 Hz output.

The exact-gap run submitted all 4,234 originals in order and 5,284 supplemental images. It matched the broader 60 ms trial at all 53 sampled original texture hashes and all seven comparable 512×448 worker images, byte for byte. Each run presented six extra images in the 41 three-field intervals. In the exact run, the cutscene averaged 119.06 submissions/s at 100.06% game speed and the following gameplay averaged 148.87 at 100.06%. The longest submission gaps were 90.675 ms and 24.155 ms respectively. These measurements describe hidden submissions. They cannot establish physical display cadence or visual correctness outside the sample.

The earlier combat-state label combines several reasons for withholding frames. In the exact run, the guest-speed guard stopped capture at original 1,193 and cleared at 1,209. Twelve three-field intervals were under pressure. Another 20 had recovered speed but no active recorder. The producer deferred five snapshot attempts on long intervals before resuming at 1,233. Two repeated originals and one missed deadline account for the other three gaps without a supplemental submission. The replay matched all 6,071 input polls and recorded zero ordinary interpreter steps, one failed chunk at shutdown and no detected loopback discontinuities or gaps over 2 ms.

A second private build checked the preceding refresh as well as the last retry. No worker image was ready at the earlier check in seven attempts. Two made the final retry. The 53 original and seven worker image samples still matched, but gameplay averaged 89.75 hidden submissions/s at 97.50% speed. Each worker had one terminal packet pending. The workloads differed in capture restarts and source timing, so the results cannot isolate the cost of the earlier check. Retain the single final retry. The exact-gap helper is available to the private preview only. No shipping display or speed setting changed.

## Cache-loop routing at original speed

On Windows build 2bb7cb7, eight 12-second Vulkan 1× samples compared the verified USA cache-loop range with standard routing. Each pair used one checkpoint, the same shader seed, normal priority, separate CPU and video threads, a 486 MHz guest clock and Cubeb. The second pair reversed the order for each checkpoint. CPU figures are process milliseconds per matched guest second. The private replay supplied the profile ranges after clearing inherited overrides. CPU cache batching stayed off.

| Checkpoint | Standard / JIT CPU, pair 1 | Standard / JIT CPU, pair 2 | Standard / JIT speed, pair 1 | Standard / JIT speed, pair 2 |
| --- | ---: | ---: | ---: | ---: |
| Ocelot | 1,828 / 1,772 | 1,622 / 1,632 | 98.20% / 100.26% | 100.26% / 100.14% |
| Tower A | 1,633 / 1,144 | 1,555 / 1,118 | 99.29% / 99.99% | 99.99% / 100.12% |

Tower A used 29.9% and 28.1% less CPU, with instruction fallback calls dropping from over 106 million to under 248 thousand per run. Ocelot showed no repeatable CPU saving. All eight passed with zero ordinary interpreter steps, no detected audio discontinuities or capture gaps over 2 ms and a maximum VBlank gap of 32.679 ms. Aligned DSP audio matched byte for byte for at least 15.35 seconds per pair. Keep this opt-in pending longer gameplay and transition checks.

A Direct3D 11 follow-up used the new benchmark range parameter on the same runner. Tower A fell from 1,705 to 1,255 CPU ms per guest second (26.4% less). Ocelot fell from 1,865 to 1,718 in this one pair. All four runs passed at 99.71–100.12% speed with zero ordinary interpreter steps, no detected audio discontinuities or gaps over 2 ms and a maximum VBlank gap of 33.031 ms. Aligned DSP audio matched for 15.387 and 15.463 seconds. The launcher and benchmark leave the profile disabled unless requested. These measurements predate the standalone keycap patch.
