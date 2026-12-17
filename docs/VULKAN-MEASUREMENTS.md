# Windows Vulkan measurements from the December 12 preview

For current verification and open issues, see [project status](STATUS.md).

## Vulkan GPU frame trace

The optional Windows Vulkan probe now records device timestamps for graphics submission batches and reads them after the command buffer fences already used by the renderer. The summary groups batches by windowed frame submission and counts overlapping spans once. The trace identifies batches that include the upload command buffer and retains the last submitted batches through shutdown. [Build and capture instructions](BUILDING.md#optional-vulkan-gpu-timestamps)

Windows Play restored the same Heliport checkpoint at 756 × 324 with 1× internal resolution on llvmpipe. The native FXAA run returned 269 timed batches for 200 windowed frame submissions, including 40 batches with uploads. The FSR 3.1 run returned 371 timed batches for 256 windowed frame submissions, including 47 batches with uploads, and selected 39 temporal composites. Both traces had complete fence sequences, no unavailable timestamp results and no Vulkan validation warnings or errors. Both runs shut down normally with zero ordinary interpreter fallback steps.

The FXAA startup control with tracing disabled completed 77 present callbacks and logged no timestamp records. Vulkan validation again reported zero warnings or errors.

On the RTX 3060 Ti, four Windows Play runs restored the same Heliport checkpoint at 756 × 324 and 1× internal resolution. The GPU batch trace and successful Vulkan present records matched 64 unique guest ticks across all four modes at the original 486 MHz guest clock. Every matched temporal frame selected a composite with its HUD. FSR and DLSS selected 1,024 × 896 composites, and DLAA selected 512 × 448 composites.

| Mode | Median GPU batch span | 95th percentile | Maximum | Median difference from FXAA at the same guest tick |
| --- | ---: | ---: | ---: | ---: |
| FXAA | 0.411 ms | 0.474 ms | 0.489 ms | — |
| FSR 3.1 | 8.215 ms | 9.043 ms | 9.362 ms | +7.804 ms |
| DLSS Super Resolution, Performance K | 8.812 ms | 9.506 ms | 10.031 ms | +8.385 ms |
| DLAA | 8.565 ms | 9.467 ms | 9.903 ms | +8.159 ms |

The spans include scene and HUD work, presentation draws and waits within the graphics submissions. Vulkan validation was enabled and reported no warnings or errors. All four runs shut down normally with zero ordinary interpreter fallback steps. These measurements cover one fixed Heliport view with the probe enabled.

The matched GPU timing checker now rejects intervals spanning a save-state load or a backward guest clock jump. The packaged 32:9 DLAA movie replay recorded 1,730 timed batches across four replay segments. Both GPU comparison modes rejected a window spanning the Heliport-to-movie state load. Restricting the window to the sampled footage retained 236 original presents. Those presents had a median GPU batch span of 0.259 ms with a 0.386 ms 95th percentile, and a median native final draw of 0.005 ms at 422 × 324.

Reprocessing the archived Heliport and Sniper Wolf captures on the RTX and Tower A final-draw capture on llvmpipe produced identical reports at 80, 34 and 36 matched guest ticks, respectively. A regression fixture also checks a forward state load first seen on an unmatched present and a backward guest clock jump in a legacy trace. [Matched trace command](BUILDING.md#optional-vulkan-gpu-timestamps)

The updated checker passed the 167-test feature suite and the 172-test dry-run merge against `3ff314c`. Both manifests passed schema validation. The combined standard and preview stages passed their launcher and runtime entry-point checks and matched 10,388 and 10,394 indexed files, respectively.

## FXAA cost on software Vulkan

Windows Play restored the same Disc 2 Tower A checkpoint in two opposite-order FXAA comparisons at each ultrawide ratio. The 1× diagnostic runner used llvmpipe with one software renderer thread, two available i5-11400 logical processors, below-normal priority and Vulkan validation enabled. The trace checker matched successful native-scaling and FXAA presents by guest tick from 38,550,000,000 through 38,840,000,000. The original 486 MHz guest clock remained selected.

| Output | Run order | Matched ticks | Native median span | FXAA median span | Median FXAA change per matched frame | 95th percentile change |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 756 × 324 | Native, FXAA | 36 | 127.310 ms | 124.596 ms | −3.058 ms | +6.310 ms |
| 756 × 324 | FXAA, Native | 36 | 126.660 ms | 132.803 ms | +5.607 ms | +26.593 ms |
| 1,152 × 324 | FXAA, Native | 36 | 133.512 ms | 134.047 ms | +0.017 ms | +24.683 ms |
| 1,152 × 324 | Native, FXAA | 36 | 134.594 ms | 138.106 ms | +3.007 ms | +9.161 ms |

All eight runs showed the expected FXAA choice in the View menu and closed normally after 81–87 present callbacks. Each used native dispatch with zero ordinary interpreter fallback steps and zero Vulkan validation warnings or errors. Seven runs recorded one self-modifying-code verification mismatch each. The submission spans include the whole frame and waits. The mixed direction of the 21:9 results and the spread across repeats leave the cost of the FXAA pass itself unresolved. Performance on physical older GPUs remains open. [Matched trace command](BUILDING.md#optional-vulkan-gpu-timestamps)

### Timing the final FXAA draw

The optional Vulkan trace now brackets the final SDR blit and matches it to a successful present by fence and guest tick. Four Windows Play runs restored the same Tower A checkpoint at 1× on llvmpipe (LLVM 22.1.8) with one raster worker. FXAA followed native scaling at 21:9 and ran first at 32:9. All comparisons use the same 36 present ticks within each pair.

| Output | Native draw median | FXAA draw median | Paired increase median | Paired increase p95 |
| --- | ---: | ---: | ---: | ---: |
| 756 × 324 (21:9) | 1.604 ms | 7.441 ms | 5.793 ms | 6.278 ms |
| 1,152 × 324 (32:9) | 2.396 ms | 11.071 ms | 8.631 ms | 9.719 ms |

All four sessions used the original 486 MHz guest clock, closed normally after 83–86 present callbacks and reported zero ordinary interpreter fallback steps or Vulkan validation warnings or errors. The 21:9 native and 32:9 FXAA runs each reported one self-modifying-code verification mismatch. The other two reported zero. These draw intervals include Vulkan pipeline waits. Costs on physical older GPUs remain open. [Matched draw timing procedure](BUILDING.md#optional-vulkan-gpu-timestamps)

### FXAA at larger ultrawide outputs on RTX 3060 Ti

Four Windows Play replays restored the same Tower A checkpoint at 1× internal resolution on the RTX 3060 Ti with driver 621.47. Each native and FXAA pair shared 36 successful present ticks. FXAA ran second at 21:9 and first at 32:9. The 32:9 control waited for a separate interval when the stability worker released the GPU.

| Output | Native draw median | FXAA draw median | Paired increase median | Paired increase p95 |
| --- | ---: | ---: | ---: | ---: |
| 2,520 × 1,080 (21:9) | 0.026 ms | 0.100 ms | 0.075 ms | 0.076 ms |
| 2,304 × 648 (32:9) | 0.015 ms | 0.057 ms | 0.042 ms | 0.043 ms |

The timing replays stayed at the original 486 MHz guest clock with Reflex Off and shut down normally after 106–125 present callbacks. All reported zero ordinary interpreter fallback steps and zero Vulkan validation warnings or errors. Three reported one self-modifying-code verification mismatch each. These measurements cover the final draw on this adapter. Physical older GPU measurements remain open.

A separate pair captured the final 21:9 image from the 10-bit SDR swapchain at XFB 16,441 and guest tick 38,837,447,848. FXAA changed 314,452 RGB pixels. In the central 75% of the picture in each dimension, 525 neighboring pairs had a native luma difference of at least eight levels. Their mean difference fell from 10.47 to 5.04 levels with FXAA.

## Temporal modes at larger ultrawide outputs

The packaged Windows Play entry point restored the same Tower A checkpoint in FSR 3.1, DLSS Super Resolution and DLAA on the RTX 3060 Ti with driver 621.47. Original scaling and FXAA used the same instrumented renderer with temporal processing disabled. All ten windowed runs used 1× internal resolution, Vulkan validation and Reflex Off at the original 486 MHz guest clock.

At each output size, the five modes shared 33 exact guest ticks and framebuffer IDs. Each matched temporal frame displayed its HUD composite with 19 indexed HUD draws. The GPU spans cover the graphics submissions and their waits. The timed window ended before the backbuffer readback. [GPU submission trace](BUILDING.md#optional-vulkan-gpu-timestamps)

| Mode | 2,520 × 1,080 median | 21:9 p95 | 2,304 × 648 median | 32:9 p95 |
| --- | ---: | ---: | ---: | ---: |
| Original scaling | 0.331 ms | 0.372 ms | 0.330 ms | 0.372 ms |
| FXAA | 0.413 ms | 0.454 ms | 0.363 ms | 0.458 ms |
| FSR 3.1 | 5.694 ms | 6.601 ms | 5.404 ms | 6.262 ms |
| DLSS Super Resolution, Performance K | 6.074 ms | 6.712 ms | 5.750 ms | 6.724 ms |
| DLAA | 5.823 ms | 6.755 ms | 5.811 ms | 6.428 ms |

All ten 10-bit SDR captures matched successful presentation of XFB 16,441 at guest tick 38,837,447,848. FSR and DLSS selected 1,024 × 896 composites, and DLAA selected 512 × 448. Template matches placed both equipment panels at the same pixel offsets as original scaling at both output sizes.

The initial 32:9 controls included host save-state notices over the life fill. Repeats with host notices disabled measured the original and FXAA life fills within two pixels of the FSR, DLSS and DLAA captures. The two repeats reached 95 and 101 present callbacks.

The ten timed sessions reached 101–138 present callbacks and shut down normally with zero ordinary interpreter fallback steps and zero Vulkan validation warnings or errors. Each recorded one code-verification mismatch. The 121 source tests and 130 dry-run merge tests against the stability branch at `f6764ac` passed.

## Post-processed Vulkan backbuffer capture

The experimental Vulkan probe can capture the final swapchain image at an exact guest tick. It records the copy before presenting and saves the PNG after the submission fence completes. The original screenshot command continues to sample the guest framebuffer. [Capture instructions](BUILDING.md#optional-vulkan-backbuffer-capture)

Native output, FXAA and FSR 3.1 captured the same Heliport frame at guest tick 148,605,477,184 through Windows Play on llvmpipe. All three produced a 756 × 324 RGB PNG and matched the captured XFB to a successful Vulkan present. The FXAA output changed 167,431 of 244,944 pixels relative to native output. Across the 7,369 horizontal and vertical neighbors with a native luma difference of at least 32 levels, the mean difference fell from 47.50 to 36.41 levels with FXAA. FSR selected a 1,024 × 896 HUD composite for its captured frame. All three runs reported zero Vulkan validation warnings or errors and zero ordinary interpreter fallback steps.

After adding packed 10-bit capture, an 8-bit llvmpipe FSR repeat at the same tick matched 244,937 of the 244,944 pixels from the earlier capture. The seven differing pixels changed by at most one level per RGB channel.

The RTX 3060 Ti selected a packed 10-bit SDR swapchain. Windows Play captured the same Heliport XFB at guest tick 148,605,477,184 with FXAA, FSR 3.1, DLSS Super Resolution and DLAA. All four 1,152 × 324 captures contained nonblack pixels along the full height of both outer columns. Each temporal mode presented its HUD composite on the captured frame. The four runs shut down normally with zero ordinary interpreter fallback steps or Vulkan validation warnings or errors.

## Matched pursuit backbuffer sequence

A single Windows Play session can now capture several exact guest ticks from the final Vulkan backbuffer. The previous probe completed the pursuit replay with zero PNGs when given the sequence settings. The updated probe saved five 1,152 × 324 PNGs in each of three 32:9 replays on llvmpipe. The FSR 3.1, FXAA and FSR forced-reset captures shared the same five guest ticks and framebuffer IDs. Each PNG matched a successful present.

| Frame | Framebuffer ID | FSR reset | RGB pixels changed against the FSR forced-reset control |
| --- | ---: | ---: | ---: |
| First sampled frame after restoring the checkpoint | 92,732 | 1 | 0 |
| First frame at the camera cut | 92,811 | 1 | 0 |
| First frame after the cut | 92,815 | 0 | 235,658 |
| Second frame after the cut | 92,819 | 0 | 256,577 |
| Third frame after the cut | 92,823 | 0 | 270,783 |

The FSR HUD replay drew 14–15 indexed overlays. The sampled life fill stayed at columns 16–87 and the alert region at columns 1017–1115 in all five frames. The weighted mean absolute RGB change between consecutive frames in the sampled world region was 1.62–1.88 levels over the three intervals after the cut. The previous single-image settings still captured framebuffer 92,815, which matched its sequence PNG pixel for pixel. A list with a duplicated tick produced zero PNGs and a configuration diagnostic.

The six software Vulkan replays ran at the original 486 MHz guest clock and shut down with native dispatch, zero ordinary interpreter fallback steps and zero Vulkan validation warnings or errors. They reported two code-verification mismatches in total. The sequence captures used synchronous readback. [Capture instructions](BUILDING.md#optional-vulkan-backbuffer-capture)

The 146 source tests, RecompLauncher schema and 261-file publication check passed. The local Windows stages verified 10,387 standard and 10,393 optional files. The dry-run merge against stability commit `8cd80f9` passed 148 tests and applied 136 pinned renderer patches plus four Vulkan overlays.

### Matched sequence on the RTX 3060 Ti

Windows Play on driver 621.47 matched the same five guest ticks and framebuffer IDs across FSR 3.1, DLSS Super Resolution, DLAA, 1× FXAA and 2× native rendering. Each configuration matched five successful 10-bit SDR presents at both 756 × 324 and 1,152 × 324. The native reference reported a 1,280 × 1,056 internal framebuffer. The mean absolute RGB difference uses a 490 × 219 crop around the pursuit vehicles and averages all five frames in 8-bit channel levels.

| Mode | Difference from 2× native at 21:9 | Difference from 2× native at 32:9 |
| --- | ---: | ---: |
| FXAA | 0.683 | 0.855 |
| FSR 3.1 | 1.023 | 1.188 |
| DLSS Super Resolution | 0.969 | 1.085 |
| DLAA | 1.049 | 1.199 |

All three temporal providers reset on the first captured frame and at the camera cut, then used history on the following three frames at both aspect ratios. At 32:9, the first two captures matched their forced-reset controls pixel for pixel for every provider. On the first frame after the cut, retaining history changed 235,449 pixels in FSR, 307,088 in DLSS Super Resolution and 315,657 in DLAA. The single-tick 32:9 FSR capture also matched its sequence PNG pixel for pixel.

The HUD replay drew 14–15 overlays per frame in all three providers. The sampled life fill and alert bounds stayed fixed within each replay. Differences between providers were at most one pixel per edge. The fourteen RTX replays ended at the original 486 MHz guest clock with Reflex Off, native dispatch, zero ordinary interpreter fallback steps and zero Vulkan validation warnings or errors. Thirteen reported one code-verification mismatch each.

The local Windows package checks passed, and the dry-run merge against stability commit `900368c` passed 148 tests. The merged 136-patch renderer and four optional Vulkan overlays reproduced the rebuilt capture sources.

### Moving details after the pursuit camera cut

An offline check paired the three successive post-cut presents with the same RTX 3060 Ti backbuffers from 2× native rendering. In the 490 × 219 vehicle crop, it selected pixels where the current and preceding native pictures differed by at least 24 levels in one 8-bit RGB channel. That yielded 1,156 pixel samples at 21:9 and 1,199 at 32:9. The table reports the share whose summed RGB difference was smaller against the preceding native picture than against the current picture.

| Mode | 21:9 | 32:9 | 32:9 with history reset each frame |
| --- | ---: | ---: | ---: |
| FXAA | 8.74% | 10.76% | |
| FSR 3.1 | 15.22% | 18.35% | 10.51% |
| DLSS Super Resolution | 11.76% | 14.93% | 11.01% |
| DLAA | 13.67% | 16.43% | 12.01% |

All three temporal modes had a higher share than FXAA at both aspect ratios with thresholds of 16, 24 and 32 levels. The 32:9 forced-reset controls had a lower share than their corresponding history-enabled captures at all three thresholds. Each provider logged identical jitter offsets in both runs at all five captured ticks. The samples cover three intervals of about 16.5–16.7 guest milliseconds. They measure color similarity to the preceding picture in one crop after one cut. Longer playback and visual review are still needed to judge perceptual ghosting.

The same 32:9 history-enabled and forced-reset captures also isolate the effect of history on stationary detail. Both runs per provider shared the five framebuffer IDs and guest ticks, and logged the same jitter offsets. Across the three post-cut intervals, 189,266 sample pairs in the 2× native vehicle crop changed by less than three levels in every RGB channel. The table shows the share of those samples where the provider output changed by at least six levels in one channel.

| Mode | History enabled | History reset every frame |
| --- | ---: | ---: |
| FSR 3.1 | 0.367% | 3.169% |
| DLSS Super Resolution | 0.628% | 3.364% |
| DLAA | 0.441% | 2.533% |

In this sample, retaining history reduced changes in stationary detail for all three providers and increased the share of moving samples closer to the preceding native picture. The matched timing and jitter isolate the history difference for this crop and camera cut.

### Extended pursuit capture on the integrated Windows package

Five 32:9 replays on the RTX 3060 Ti captured 16 identical guest ticks and framebuffer IDs from successful 1,152 × 324, 10-bit Vulkan presents. Windows Play selected FSR, DLSS Super Resolution and DLAA through their saved settings. The FXAA and 2× native controls used the same capture-enabled renderer with temporal processing disabled. All three providers reset at the first capture and at the camera cut, then used history for the next 14 frames. Each temporal sample replayed 14–15 HUD draws. The cyan life-fill region stayed at columns 16–87 with FSR and DLSS, and 15–87 with DLAA.

The sequence covered 0.2522 guest seconds. The crop around the pursuit vehicles contained 4,312 samples that changed by at least 24 levels in one RGB channel across the 14 post-cut intervals in the 2× native reference.

| Mode | Mean absolute difference from 2× native in 8-bit RGB levels | Moving samples closer to preceding 2× native frame | Stationary samples that changed by six RGB levels or more |
| --- | ---: | ---: | ---: |
| FXAA | 0.923 | 15.68% | 1.175% |
| FSR 3.1 | 1.813 | 42.95% | 0.585% |
| DLSS Super Resolution | 1.257 | 23.40% | 0.415% |
| DLAA | 1.432 | 28.50% | 0.321% |

The same crop had 861,411 stationary sample pairs, defined by a change below three levels in every 2× native RGB channel across consecutive frames. Compared with FXAA, all three temporal modes changed fewer of these stationary samples by six levels or more. They also resembled the preceding reference more often at moving samples. The ordering of the four modes for preceding-image similarity held at motion thresholds of 16, 24 and 32 RGB levels. This crop comparison covers one camera cut. The replays reached 40–52 presents at the original 486 MHz guest clock and completed with zero ordinary interpreter fallback steps and no Vulkan validation warnings or errors. Each temporal run recorded one code-verification mismatch. The two control runs recorded zero.

Applying the same stationary-pixel test to the earlier 21:9 RTX sequence gave 187,767 sample pairs over three post-cut intervals. FXAA changed 1.049% of those stationary samples by at least six RGB levels, compared with 0.274% for FSR, 0.461% for DLSS Super Resolution and 0.411% for DLAA. In both aspect ratios, the sampled temporal modes produced fewer changes in stationary detail and were closer to the preceding reference more often on the moving pixels.

The feature branch passed 184 tests, the RecompLauncher manifest schema and the 275-file publication check. Both Windows stages passed their file-hash checks, with 10,388 standard and 10,394 preview files. This checkpoint changed the measurements in `docs/STATUS.md`.

A repeat through the integrated Windows Play path at 21:9 captured all 16 matching guest ticks with FSR, DLSS Super Resolution and DLAA. All 48 images came from successful 756 × 324, 10-bit Vulkan presents. The first five images per mode matched the earlier 21:9 captures pixel for pixel. The three providers reset at startup and at the cut, and used history on the next 14 frames. Each replay drew 14–15 HUD overlays per sampled frame. The alert region stayed at columns 633–732 and rows 11–29 in every capture. The life-fill region stayed at columns 16–87 in FSR and DLSS and 16–88 in DLAA. The three replays reached 44, 42 and 48 presents, respectively, at the original guest clock with zero ordinary interpreter fallback steps and no Vulkan validation warnings or errors. Each recorded one code-verification mismatch.

The 2× native and FXAA controls captured the same 16 framebuffer IDs and guest ticks at 21:9. They reached 54 and 53 present callbacks, respectively, with no ordinary interpreter fallback or Vulkan validation warnings or errors. The 2× native run recorded one code-verification mismatch and FXAA recorded zero. The five sequences covered 0.2522 guest seconds. Across the 14 post-cut intervals, 4,513 samples in the vehicle crop met the moving threshold and 855,511 met the stationary threshold.

The 16 matched 10-bit presents at each ratio also verify pursuit HUD placement through the cut. The table gives the minimum intersection over union against the corresponding 2× native backbuffer across the 16 frames. The life mask requires green and blue each to exceed red by more than 15 levels. The alert mask requires red of at least 70 and red minus green and blue of at least 25 and 20, respectively. The masks use 8-bit RGB values from the captured images.

| Mode | Life fill at 21:9 | Life fill at 32:9 | Alert at 21:9 | Alert at 32:9 |
| --- | ---: | ---: | ---: | ---: |
| FXAA | 91.40% | 89.44% | 90.51% | 89.70% |
| FSR 3.1 | 100.00% | 99.22% | 98.98% | 99.92% |
| DLSS Super Resolution | 100.00% | 99.22% | 98.98% | 99.92% |
| DLAA | 98.10% | 96.23% | 95.11% | 95.25% |

The temporal alert masks kept the 2× native bounds at each ratio throughout the sequence. The life masks stayed within one pixel of the reference bounds. FXAA expanded the sampled life-fill edge by up to three pixels. This check covers the cyan fill and red alert artwork in the archived RTX 3060 Ti pursuit captures.

| 21:9 mode | Mean absolute difference from 2× native in 8-bit RGB levels | Moving samples closer to preceding 2× native frame | Stationary samples that changed by six RGB levels or more |
| --- | ---: | ---: | ---: |
| FXAA | 0.734 | 10.64% | 0.889% |
| FSR 3.1 | 1.583 | 34.39% | 0.429% |
| DLSS Super Resolution | 1.124 | 15.47% | 0.289% |
| DLAA | 1.270 | 20.92% | 0.258% |

The 21:9 and 32:9 samples showed the same ordering for stationary detail and similarity to the preceding image on moving pixels. The measurements cover a quarter-second around one pursuit cut. All 184 source tests, the official manifest check and the 275-file publication check passed. The standard and preview stages again matched all 10,388 and 10,394 indexed files.
