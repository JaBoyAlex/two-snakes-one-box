# Windows Vulkan preview measurements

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

## Disc 1 combat replays

### Ocelot fight on RTX Vulkan

Windows Play restored the same fight checkpoint and accepted 18 steering fields in each mode. The three runs captured the final 10-bit SDR swapchain image from XFB 181039 at guest tick 213,948,183,440 and matched that XFB to a successful Vulkan present in each trace. Each shown composite replayed 24 HUD draws. The gameplay captures changed after steering.

| Mode | Swapchain | Successful Armory composites | Total present callbacks |
| --- | ---: | ---: | ---: |
| FSR 3.1 | 1,152 × 324 | 51 | 113 |
| DLSS Super Resolution | 756 × 324 | 48 | 90 |
| DLAA | 1,152 × 324 | 51 | 100 |

The motion checker reprocessed the archived RTX captures from the earlier fight checkpoint at ticks 224,683,948,498 through 224,700,069,358. FSR, DLSS and DLAA shared all three input sets. The first two frames reset with zero valid vectors. The third had 198,501 valid samples, including 831 moving pixels after applying the 0.25-pixel threshold and border exclusion. Correcting for projection jitter, mean absolute RGB error per channel fell from 2.5865 levels without motion to 1.7592 with motion. Reversing motion raised it to 3.4280. The same check on the matched DLSS and DLAA Liquid steering frames reduced error from 2.9092 to 0.9931 and from 3.1944 to 0.9913. The unmatched FSR steering run was excluded. [Motion check](GRAPHICS-INTEGRATION.md#comparing-exported-inputs-between-providers)

Three separate 32:9 readback runs used an earlier fight checkpoint. The 512 × 448 scene color, depth, per-pixel motion and original display copy matched byte for byte across all three modes at each of three shared guest ticks. All modes reset history on load and again when the effective projection changed. Both reset frames had zero valid historical vectors. The following frame contained 1,442 valid samples moving at least 0.1 input pixels while the camera pose stayed fixed.

The three readback runs presented all nine sampled composites. They preserved the captured depth and alpha when seeding the HUD replay. Each composite replayed 25 HUD draws, including the life and equipped-item regions. The composed RGB matched the image selected by the presenter at every pixel. These six RTX 3060 Ti runs reported zero Vulkan validation warnings or errors, zero ordinary interpreter fallback steps and one self-modifying-code verification mismatch per run. The Play replays used the original 486 MHz guest clock.

### First Sniper Wolf fight temporal preview

The previous Windows Play preview selected original output in the first Sniper Wolf fight in `area15a`. It reached 96 present callbacks at 21:9 with zero FSR composites. The new preview recognizes the full-viewport overlay that starts with the jammed radar card. All 46 sampled draw sequences placed this overlay immediately after the world draws.

Windows Play on llvmpipe accepted steering and camera inputs at both ratios. Both final swapchain captures matched successfully presented XFB 15,779 at guest tick 37,004,464,624.

| Output | FSR 3.1 composites | Boss gauge / jammed radar width | Present callbacks |
| --- | ---: | ---: | ---: |
| 21:9, 756 × 324 | 80 | 152 / 107 px | 96 |
| 32:9, 1,152 × 324 | 80 | 148 / 101 px | 100 |

Each presented composite replayed 21 or 22 HUD draws. In each run, all 15 detected camera discontinuities reached successful FSR presents with history reset. The runs reached 3,666,699 and 3,714,194 native dispatches at the original 486 MHz guest clock setting. Both shut down normally with zero ordinary interpreter fallback steps, zero code-verification mismatches and zero Vulkan validation warnings or errors.

The separate buffer audit used a 1,152 × 304 swapchain for three presented composites. Each 512 × 448 original framebuffer matched the FSR-disabled control byte for byte at the same guest tick. The HUD replay preserved seeded alpha and depth, changed pixels in the boss gauge, jammed radar and equipment panels, and matched the selected composite at every RGB pixel. The state load and subsequent projection change reset history.

A 1,152 × 324 motion audit issued scripted steering and presented three further composites. The first reset history with zero valid motion samples. The next two had 227,161 and 227,148 valid samples, including 378 and 371 moving at least 0.1 input pixels while the guest camera pose stayed fixed. All three depth and motion buffers contained finite values. The audit reached 43 presents with zero ordinary interpreter fallback steps and zero Vulkan validation warnings or errors. It reported one code-verification mismatch.

#### RTX 3060 Ti replay

Windows Play accepted steering and camera inputs in all six Vulkan replays on NVIDIA driver 621.47. Each successfully presented composite replayed 21 or 22 HUD draws. The first composite and all 16 detected camera discontinuities in each run reset history.

| Mode | 21:9 composites | 32:9 composites |
| --- | ---: | ---: |
| FSR 3.1 | 104 | 107 |
| DLSS Super Resolution | 97 | 103 |
| DLAA | 98 | 97 |

All six 10-bit SDR swapchain captures matched presented XFB 15,779 at guest tick 37,004,464,624. The boss gauge measured 151–152 pixels at 21:9 and 147–148 at 32:9. The jammed radar measured 108–109 pixels at 21:9 and 101 at 32:9. The runs reached 128–159 present callbacks at the original 486 MHz guest clock and exited with zero ordinary interpreter fallback steps or Vulkan validation warnings or errors. Five runs reported one code-verification mismatch each. The 32:9 FSR run reported zero. Each preview used shared CPU and video threading and preserved the profile's separate-thread setting.

#### Matched GPU cost and output at 32:9

Five fixed-camera Windows Play replays used the instrumented RTX 3060 Ti build at 1× internal resolution and 1,152 × 324 output. The timings cover 34 common successful present ticks from 37,036,827,842 to 37,304,391,326. The image comparison used the 10-bit swapchain capture of XFB 15,779 at guest tick 37,004,464,624 in every mode. The luma column measures the mean step across 732 scene edges with a native luma difference of at least 32 levels.

| Mode | Median GPU batch span | 95th-percentile GPU batch span | Mean luma step |
| --- | ---: | ---: | ---: |
| Native | 0.400 ms | 0.526 ms | 43.92 |
| FXAA | 0.415 ms | 0.514 ms | 29.48 |
| FSR 3.1 | 9.265 ms | 10.217 ms | 21.98 |
| DLSS Super Resolution | 9.447 ms | 10.620 ms | 23.57 |
| DLAA | 9.339 ms | 10.657 ms | 20.94 |

FXAA added a median 0.014 ms to the paired GPU batch spans. The Windows View menu confirmed the respective FXAA settings in the native and FXAA controls. The five runs reached 96–133 present callbacks at the original 486 MHz guest clock and shut down with zero ordinary interpreter fallback steps and zero Vulkan validation warnings or errors. Each reported one code-verification mismatch.

### Tank and Ninja temporal preview

The previous renderer's temporal guard classified the Tank fight in `area08a` and the Ninja fight in `area12b` as unsupported. Separate software Vulkan draw traces found a full-viewport textured overlay immediately after the perspective draws in all 45 Tank frames and all 46 Ninja frames sampled. Both use the existing standard HUD blend and leave depth unwritten. The optional preview uses that boundary in both fights to capture the scene and replay the HUD afterward.

At 32:9 on llvmpipe, three FSR 3.1 composites in each fight reached successful presents. All six original 512 × 448 display copies matched their pre-change original-rendering controls byte for byte at the same guest ticks. The compositing pass preserved seeded alpha and depth and reproduced the RGB of the selected composite at every pixel. After a history reset, one Ninja frame carried 229,330 valid motion vectors, including 746 moving at least 0.1 input pixel. The stationary Tank sample with history contained 229,373 valid vectors. A separate Tank steering replay reset history on its first composite. The next two presented composites each had more than 229,000 valid vectors moving at least 0.1 input pixel.

Packaged Windows Play used the saved preview choices on an RTX 3060 Ti with driver 621.47. All four replays accepted steering and reset history on the first eligible frame.

| Fight | Saved mode | Output | Successful composites | HUD draws per composite |
| --- | --- | ---: | ---: | ---: |
| Tank | FSR 3.1 | 756 × 324 | 42 | 17 |
| Tank | DLSS Super Resolution | 1,152 × 324 | 40 | 17 |
| Ninja | FSR 3.1 | 1,152 × 324 | 45 | 16 |
| Ninja | DLAA | 756 × 324 | 43 | 16 |

The two Tank runs captured the final 10-bit SDR swapchain from the same successfully presented XFB 16,036 at guest tick 36,899,781,745. The Ninja hardware runs were verified through the frames selected for successful Vulkan presents and the gameplay captures. All four used the original 486 MHz guest clock setting and shut down after 65–76 present callbacks. Each reported zero Vulkan validation warnings or errors, zero ordinary interpreter fallback steps and one self-modifying-code verification mismatch.

### Psycho Mantis temporal preview

A 32:9 software Vulkan draw trace sampled 44 frames after restoring the Disc 1 Psycho Mantis checkpoint in `area13a`. The first 12 used the encounter's blackout overlay. Each original display copy had 561 nonblack pixels in the label near the upper-right corner. The remaining 32 frames used the standard full-viewport HUD boundary. A separate Commander Room checkpoint used that standard boundary in all 44 sampled frames. The preview recognizes the standard HUD in this room and leaves the blackout on the original rendering path.

The room also makes non-clearing 64 × 64 texture copies from an orthographic workspace beside the displayed image. The original auxiliary-scene guard rejected these copies. The preview now keeps the measured workspace copy on the guest's texture path while retaining the isolated scene. The exception checks the room, projection, scissor, copy rectangle, and presence of prior mirrored feedback.

In the 32:9 llvmpipe audit, all 12 blackout frames reached successful Vulkan presents and matched their original 512 × 448 display copies byte for byte at the same guest ticks. The next three frames presented FSR 3.1 composites at 1,024 × 896. Their original display copies also matched all 917,504 RGBA bytes. The HUD pass preserved the seeded alpha and depth, and its final RGB matched the selected display copy. The first composite reset history and had zero valid historical vectors. The following two stationary frames had 229,226 and 229,124 valid vectors.

A separate 1,152 × 324 steering replay presented three composites. The first reset history. In the next two frames, 229,180 and 229,185 valid vectors moved by at least 0.1 input pixel. The motion samples were finite. The replay reported zero Vulkan validation warnings or errors, zero ordinary interpreter fallback steps and one self-modifying-code verification mismatch.

Windows Play with FSR 3.1 saved in the launcher profile presented 34 composites at 756 × 324 on llvmpipe, with 21 mirrored HUD draws each. F2 moved the primary mapping to port 4 and back to port 1. The guest sampled two distinct digital input transitions on port 4 while FSR composites were reaching presentation. The replay completed 65 present callbacks at the original 486 MHz guest clock. The audit and Play reported zero Vulkan validation warnings or errors and zero ordinary interpreter fallback steps. The audit reported zero self-modifying-code verification mismatches and Play reported one.

A second saved-profile Windows Play replay used the Commander Room checkpoint at 1,152 × 324. It presented 29 FSR 3.1 composites with 15 mirrored HUD draws each and completed 41 present callbacks at 486 MHz. It reported zero Vulkan validation warnings or errors, zero ordinary interpreter fallback steps and one self-modifying-code verification mismatch.

The initial RTX 3060 Ti replays used saved launcher settings in Windows Play. In each replay all 12 blackout XFBs reached successful presents on the original path. The first gameplay composite reset history and presented XFB 44,966. Every successful composite replayed 21 HUD draws.

| Saved mode | Swapchain | Composites presented | Total present callbacks |
| --- | --- | ---: | ---: |
| FSR 3.1 | 756 × 324 | 24 | 99 |
| FSR 3.1 | 1,152 × 324 | 34 | 97 |
| DLSS Super Resolution (Performance K) | 756 × 324 | 22 | 83 |
| DLSS Super Resolution (Performance K) | 1,152 × 324 | 23 | 77 |
| DLAA | 756 × 324 | 22 | 75 |
| DLAA | 1,152 × 324 | 23 | 85 |

The 21:9 DLSS and 32:9 DLAA replays captured the final 10-bit SDR backbuffer at XFB 44,966 and guest tick 61,526,365,552. The lower-right equipment panel border measured 77 pixels wide with a 12-pixel edge inset in both captures. The upper-left life-bar border measured 132 pixels at 21:9 and 130 pixels at 32:9. The 21:9 DLAA blackout screenshot matched the original-rendering control byte for byte at the same guest tick. At 32:9, F2 moved the primary mapping to port 4 and back while FSR was active. The game sampled two distinct digital input transitions on port 4. All six sessions used the original 486 MHz guest clock and reported zero Vulkan validation warnings or errors and zero ordinary interpreter fallback steps. The 32:9 DLAA replay reported zero self-modifying-code verification mismatches. Each other replay reported one.

#### GPU cost during the blackout

Five fixed-input Windows Play replays used the instrumented RTX 3060 Ti build at 1× internal resolution and 1,152 × 324 output. The original and FXAA controls used the same executable with temporal processing disabled. GPU batch spans were paired by XFB ID and exact guest tick across 11 blackout frames and 34 gameplay frames that presented composites in all three temporal modes. The View menu confirmed the FXAA selection in every run.

| Saved mode | Blackout median | Blackout p95 | Gameplay median | Gameplay p95 |
| --- | ---: | ---: | ---: | ---: |
| Native | 0.790 ms | 1.053 ms | 0.716 ms | 0.946 ms |
| FXAA | 0.773 ms | 1.001 ms | 0.713 ms | 0.877 ms |
| FSR 3.1 | 18.254 ms | 28.687 ms | 17.466 ms | 20.138 ms |
| DLSS Super Resolution | 18.382 ms | 27.616 ms | 17.841 ms | 20.593 ms |
| DLAA | 19.111 ms | 27.713 ms | 17.103 ms | 20.366 ms |

All blackout frames used original rendering. The temporal preview still submitted auxiliary scene draws before it reached the blackout overlay. The paired FXAA median differed from native by 0.001 ms during the blackout and by less than 0.001 ms during gameplay. All five replays reported zero Vulkan validation warnings or errors and zero ordinary interpreter fallback steps.

The preview now recognizes Mantis's video-channel label at the end of the frame. It skips auxiliary scene drawing after confirming the blackout and uses original rendering for the frame that confirms gameplay has returned. The first subsequent temporal composite resets history. In the 32:9 llvmpipe audit, all 12 blackout frames and the recovery frame matched 917,504 original display-copy bytes apiece at their exact guest ticks. The next three FSR composites reached successful Vulkan presents. The HUD preserved seeded alpha and depth, and its final RGB matched the selected display copies. The first resumed composite had zero valid historical motion vectors. The next two had 229,136 and 229,217. The audit reported zero Vulkan validation warnings or errors and zero ordinary interpreter fallback steps.

The RTX 3060 Ti replays matched 11 confirmed blackout frames at exact guest ticks before and after the change. Those frames made no auxiliary scene starts in any updated mode. The first blackout frame still starts the auxiliary scene because the label has yet to appear.

| Saved mode | Updated blackout median | Updated blackout p95 | Paired median reduction | Updated gameplay median |
| --- | ---: | ---: | ---: | ---: |
| FSR 3.1 | 0.791 ms | 0.953 ms | 17.507 ms | 17.264 ms |
| DLSS Super Resolution | 0.769 ms | 0.991 ms | 17.585 ms | 17.601 ms |
| DLAA | 0.791 ms | 1.270 ms | 18.311 ms | 17.723 ms |

After the blackout, original XFB 44,966 reached presentation in all three runs. The first resumed composite reset history on XFB 44,977. The gameplay timings cover 33 composites per mode matched at exact guest ticks. The FSR, DLSS and DLAA replays completed 147, 131 and 148 present callbacks, respectively, with zero Vulkan validation warnings or errors and zero ordinary interpreter fallback steps. The FSR and DLSS replays each reported one self-modifying-code verification mismatch. DLAA reported zero.

The updated 21:9 Windows Play replay on llvmpipe presented the same 12 original blackout frames and one original gameplay frame before restoring FSR. It presented 16 composites at 756 × 324 with 21 mirrored HUD draws each and completed 47 present callbacks with zero Vulkan validation warnings or errors and zero ordinary interpreter fallback steps.

The same build completed a 32:9 Tower A pause-map replay through Windows Play on llvmpipe. The measured map hold presented 26 original frames with zero auxiliary scene starts or provider dispatches. After closing the map, 89 gameplay composites reached presentation. The first resumed composite reset history with zero paired motion geometry. The replays kept the original 486 MHz guest clock and reported zero Vulkan validation warnings or errors and zero ordinary interpreter fallback steps.

## Disc 2 combat and pursuit replays

### Final pursuit with the saved temporal modes

Five private pursuit checkpoints returned `area27a` from the location field and `area27b` from the stage field used by the temporal renderer. The samples covered the second gate at story progress 338 and four final-chase checkpoints at progress 345. The renderer's existing pursuit HUD rule matched that stage. [Location field reference](https://github.com/bmn/livesplit_asl_misc/blob/6283cde294c935b40449150ce1b612d98655f020/MGSTwinSnakes-Dolphin.asl#L183-L186)

Windows Play used the saved RecompLauncher graphics choices on the RTX 3060 Ti with driver 621.47. Each run loaded the same progress-345 checkpoint, accepted steering input and replayed 14–15 HUD draws per successful composite.

| Mode | Successful composites at 21:9 | Successful composites at 32:9 |
| --- | ---: | ---: |
| FSR 3.1 | 81 | 81 |
| DLSS Super Resolution | 80 | 76 |
| DLAA | 75 | 78 |

All six runs reset history on the first composite and again at the detected camera cut. They presented the same XFB 92,819 at guest tick 166,020,898,352. The replays used the original 486 MHz guest clock with Reflex Off and ended normally after 120–133 present callbacks with zero ordinary interpreter fallback steps and zero Vulkan validation warnings or errors. Each recorded one self-modifying-code verification mismatch.

A separate 32:9 software Vulkan audit paired three original 512 × 448 RGBA copies with the temporal-disabled control at the same guest ticks. All 917,504 bytes per copy matched. Each FSR composite preserved seeded alpha and depth before the HUD replay. Its final RGB matched the display copy selected for presentation. The first composite and the camera-cut composite reset history and had zero valid historical motion samples. The next frame had 2,662 valid samples, of which 2,639 moved at least 0.1 input pixel. Both audit sessions used the original guest clock with zero ordinary interpreter fallback steps or Vulkan validation warnings or errors. Each recorded one self-modifying-code verification mismatch.

### Raven fight temporal preview

The Disc 2 Raven fight in `area23a` previously selected the original framebuffer because its room had no admitted HUD boundary. In nine sampled frames, the last perspective draw was followed by a depth-tested fullscreen effect and then the standard HUD blend. The preview now admits this room through that HUD check and keeps the preceding effect in the scene pass.

At 32:9, the llvmpipe audit successfully presented three 1,024 × 896 FSR 3.1 composites. Each paired original display copy matched all 917,504 RGBA bytes against the original-rendering control at the same guest tick. HUD compositing preserved the seeded alpha and depth, and the final composited RGB matched the selected display copy. The first dispatch reset history and produced zero valid historical vectors. The next frame had 757 valid samples moving at least 0.1 input pixels. The third frame reset again after the projection changed.

Reprojecting the preceding 512 × 448 scene with the exported vectors and compensating for projection jitter reduced mean absolute RGB error from 8.44 to 6.15 levels per channel over those 757 moving samples. Reversing the vectors raised the error to 11.67. The camera trace recorded zero translation or basis change at that frame, and the error across 149,497 valid samples moving less than 0.01 input pixels stayed at 1.51 levels. All three composited copies matched successful Vulkan presents by XFB ID and guest tick, and both history resets cleared the vector-validity channel. This measures one moving frame on llvmpipe.

Windows Play at 21:9 accepted scripted steering and successfully presented 29 FSR 3.1 composites with 21 HUD draws each. Play completed 44 present callbacks in a 756 × 324 Vulkan window on llvmpipe at the original 486 MHz guest clock. The audit and Play recorded zero ordinary interpreter fallback steps, zero Vulkan validation warnings or errors, and one self-modifying-code verification mismatch each.

A 32:9 Windows Play run on the RTX 3060 Ti accepted steering and successfully presented 47 FSR 3.1 composites with 21 HUD draws each. It used a 1,152 × 324 Vulkan swapchain at the original 486 MHz guest clock and completed 62 present callbacks. It recorded zero ordinary interpreter fallback steps, Vulkan validation warnings or errors, and self-modifying-code verification mismatches.

On the same RTX, Windows Play with DLSS Super Resolution at 21:9 and DLAA at 32:9 accepted steering and successfully presented 41 and 40 Raven fight composites, respectively. Both reset temporal history on the first dispatch, replayed 21 HUD draws per composite, and captured the final 10-bit SDR swapchain at the same guest tick and XFB ID. In the 756 × 324 and 1,152 × 324 captures, both equipped-item panel borders measured 77 pixels wide and sat 12 pixels from their corresponding screen edges. The runs completed 77 and 69 present callbacks at the original 486 MHz guest clock. Both recorded zero ordinary interpreter fallback steps or Vulkan validation warnings or errors, and one self-modifying-code verification mismatch each.

#### Warehouse gameplay after Raven

A 32:9 Vulkan draw trace sampled 52 frames from the return to gameplay after the story Codec. In each frame, the last perspective draw was followed by a depth-tested fullscreen scene effect, then the standard HUD blend. The existing Raven boundary left the effect in the scene and replayed ten HUD draws per FSR composite.

The matched software Vulkan comparison used two 1,152 × 324 windows. For three samples, all 917,504 bytes of the original XFB matched the temporal-disabled control by framebuffer ID. The HUD pass preserved the seeded depth and alpha, changed 1,860 life-bar pixels and 7,866 equipment-area pixels per composite, and matched every RGB pixel selected for presentation. The first composite reset history. The next two retained 211,558 and 211,308 valid motion samples in the stationary view. An earlier comparison used a headless control and a differently sized window, which produced different original pixels.

Neither Warehouse frame with history had valid vectors of at least 0.1 input pixels. Across the in-bounds samples moving less than 0.01 input pixels, adding the exported vectors after jitter correction left the mean absolute RGB error at 1.86 and 2.35 levels per channel, respectively. All three composited copies matched successful presents by XFB ID and guest tick. These frames provide a stationary control for the moving Raven sample with the same type of fullscreen scene effect.

The follow-up motion analysis used existing captures. All 184 source tests passed, the manifest schema and 275-file publication allowlist passed, and the staged standard and preview packages matched all 10,388 and 10,394 recorded file hashes. The dry-run merge against stability commit `92cafc3` was clean.

Packaged Windows Play restored a post-Raven Warehouse save with the saved preview choice. Steering changed the captured image in all three runs.

| Adapter | Saved mode | Client size | Successful temporal presents | Present callbacks |
| --- | --- | ---: | ---: | ---: |
| llvmpipe | FSR 3.1 | 756 × 324 | 28 | 43 |
| RTX 3060 Ti | DLSS Super Resolution | 756 × 324 | 49 | 111 |
| RTX 3060 Ti | DLAA | 1,152 × 324 | 54 | 116 |

The RTX captures used driver 621.47 and matched 10-bit SDR presents at guest tick 36,418,174,031 and XFB ID 16,613. Both equipment panel borders measured 77 pixels, 12 pixels from their nearest edges in each capture. DLSS and DLAA reset history on the first dispatch. The three Play sessions used the original 486 MHz guest clock and shut down normally with zero ordinary interpreter fallback steps and zero Vulkan validation warnings or errors. FSR recorded one code-verification mismatch. Both NVIDIA replays recorded zero.

All 153 source tests passed, along with the manifest schema and the 263-file publication allowlist. The standard and optional Windows stages verified 10,387 and 10,393 files. The dry-run merge against stability commit `28dab38` passed 155 tests and applied 140 pinned renderer patches and four Vulkan overlays. Reflex On and On + Boost remain gated on stable presentation pacing.

### Hind fight temporal preview

The optional Vulkan preview now recognizes the full-viewport HUD boundary in the Disc 2 Hind fight in `area19a`. A draw trace found the same boundary in all 30 sampled frames. The previous preview used original rendering in this room.

At 32:9, three FSR 3.1 composites reached successful presents on llvmpipe. Their three original 512 × 448 display copies matched the control byte for byte at the same guest ticks. The preview preserved the seeded alpha and depth and composited both health bars and the equipped-item panel over the 1,024 × 896 output. The first dispatch and the third dispatch after a projection change reset history and had zero valid historical vectors. The second had 10,191 valid vectors.

During a separate 32:9 steering audit, the first of three presented composites reset history. The next two had 90,100 and 90,264 valid historical vectors. Of those, 6 and 455 moved at least 0.1 input pixel, respectively. All three motion buffers contained finite values.

Windows Play at 21:9 accepted steering and presented 29 FSR composites with 15 HUD draws each. The 756 × 324 session reached 46 present callbacks at the original 486 MHz guest clock and shut down with native dispatch, zero ordinary interpreter fallback steps, zero Vulkan validation errors or warnings, and one self-modifying-code verification mismatch.

Windows Play on the RTX 3060 Ti accepted steering in all six configurations. Each provider reset history on its first dispatch and replayed 15 HUD draws per presented composite.

| Mode | Successful composites at 21:9 | Successful composites at 32:9 |
| --- | ---: | ---: |
| FSR 3.1 | 51 | 50 |
| DLSS Super Resolution | 46 | 43 |
| DLAA | 47 | 45 |

All six 10-bit SDR swapchain captures matched guest tick 36,833,896,515 and the same successfully presented XFB. The 756 × 324 and 1,152 × 324 images kept the player life-bar border 14 pixels from the left edge and 131–132 pixels wide. The equipped-item panel border began 12 pixels from the left edge and was 76–77 pixels wide. All six runs reached 86–102 present callbacks at the original 486 MHz guest clock and shut down with zero ordinary interpreter fallback steps or Vulkan validation errors or warnings, and one self-modifying-code verification mismatch each.

#### Matched native, FXAA and FSR output

Windows Play on llvmpipe displayed the same Hind fight XFB at guest tick 36,833,896,515 with native scaling, FXAA and FSR 3.1. All three captures came from the final 8-bit 1,152 × 324 swapchain and matched a successful present. The in-game View menu showed the expected Off and On selections for the native and FXAA controls. The FSR run selected the 1,024 × 896 composite for the captured frame.

Across 1,377 horizontal and vertical world-picture edges with a native luma difference of at least 32 levels, FXAA reduced the mean difference from 40.72 to 28.04 levels. FXAA changed 119,139 of the 373,248 RGB pixels and raised the median luma of the sampled dark life-bar border from 0 to 3.22 levels. These measurements cover one frame on software Vulkan. The native, FXAA and FSR sessions used the original 486 MHz guest clock and shut down normally after 90, 64 and 62 present callbacks, respectively, with zero ordinary interpreter fallback steps. The native control reported zero self-modifying-code verification mismatches. The FXAA and FSR sessions reported one each.

The RTX 3060 Ti controls matched the same guest tick and XFB on the 10-bit SDR swapchain. With the same 32-level cutoff, FXAA reduced mean luma difference from 42.17 to 31.19 across 1,596 world-picture edges and changed 94,969 of 373,248 captured RGB pixels. The native and FXAA runs shut down normally after 107 and 88 present callbacks at the original 486 MHz guest clock, respectively, with zero ordinary interpreter fallback steps. The native control reported one self-modifying-code verification mismatch and the FXAA run reported zero.

### REX and Liquid temporal previews

With FSR 3.1 selected, the previous Windows package used original output in the REX fight in `area25a` and the Liquid fight in `area26a`. The RTX replays reached 82 and 88 present callbacks, respectively, with zero temporal composites. Software Vulkan draw traces sampled 45 frames in each fight. In all 90 frames, the first full-viewport textured overlay after the perspective draws used the standard HUD blend in REX or the pursuit overlay blend in Liquid, with depth writes disabled. The preview now uses the measured boundary for each fight to capture the scene and render the HUD afterward.

At 32:9 on llvmpipe, three FSR 3.1 composites in each fight reached successful Vulkan presents. All six original 512 × 448 display copies matched their previous-runtime controls byte for byte at the same guest ticks. The HUD pass preserved seeded alpha and depth. Its final RGB matched the framebuffer selected for presentation in every sample. A REX frame with history recorded 215,421 valid motion vectors, including 7,043 moving at least 0.1 input pixel. The stationary Liquid sample with history recorded 194,176 valid vectors. In a separate Liquid steering replay, the first composite reset history and the next two presented frames contained 173,655 and 180,582 valid vectors above the same motion threshold.

Packaged Windows Play used the saved preview choices on an RTX 3060 Ti with driver 621.47. Each run accepted steering and reset history on its first presented composite.

| Fight | Saved mode | Output | Successful composites | HUD draws per composite |
| --- | --- | ---: | ---: | ---: |
| REX | FSR 3.1 | 1,152 × 324 | 42 | 11 |
| REX | DLSS Super Resolution | 756 × 324 | 40 | 11 |
| Liquid | FSR 3.1 | 756 × 324 | 40 | 16 |
| Liquid | DLAA | 1,152 × 324 | 36 | 16 |

Both REX modes captured the final 10-bit SDR swapchain at XFB 16,712 and guest tick 36,948,350,363. Both Liquid modes captured XFB 17,040 at guest tick 36,890,408,585. The four replays used the original 486 MHz guest clock and shut down after 82–103 present callbacks with zero ordinary interpreter fallback steps or Vulkan validation warnings or errors. Both Liquid runs reported one self-modifying-code verification mismatch. The REX runs reported zero.

The RTX 3060 Ti diagnostic runner from the staged Windows preview exported three more Liquid fight composites per provider. Each reached a successful Vulkan present and matched the post-HUD RGB buffer after 16 HUD draws. All three providers reset on the first captured frame and retained history on the two following frames. FSR 3.1 and DLAA used 1,152 × 324 swapchains. The DLSS diagnostic window measured 1,152 × 304. DLSS and DLAA matched all three guest ticks, and their scene color, depth, motion and original XFB buffers were byte-identical. Steering took effect after those two diagnostic captures. The FSR run had different guest ticks and sampled movement. Jitter-compensated reprojection reduced mean RGB error from 15.61 to 3.45 levels over 1,021 moving samples with a fixed camera and from 1.47 to 0.96 over 82,731 moving samples during camera translation. The three diagnostic runs reached 59–64 presents at the original 486 MHz guest clock. Each shut down with zero ordinary interpreter fallback steps or Vulkan validation warnings or errors and one code-verification mismatch.

A later DLSS diagnostic capture started during steering on a 1,152 × 324 swapchain. It reset history on the first sample. On the following two samples, the camera translated 39.19 and 44.20 guest units. Exported vectors lowered jitter-compensated mean RGB error from 2.91 to 0.99 and from 3.19 to 0.99 levels across 178,096 and 175,709 moving pixels. The composite RGB matched the post-HUD buffer on all three successful presents. The session reached 55 presents at the original guest clock and reported zero ordinary interpreter fallback steps, Vulkan validation warnings or errors, and code-verification mismatches.

DLAA repeated the steering capture at 1,152 × 324 on the RTX 3060 Ti. The three samples matched the later DLSS run at the same guest ticks and XFB IDs. Scene color, depth, motion and original XFB bytes matched for all three frames. DLAA reset history on the first sample and retained it on both moving frames. All three composites matched the post-HUD RGB after 16 HUD draws and reached successful Vulkan presents. The run reached 54 present callbacks at the original 486 MHz guest clock, with zero ordinary interpreter fallback steps or Vulkan validation warnings or errors and one self-modifying-code verification mismatch.

FSR 3.1 also captured the same three XFB IDs during steering at 1,152 × 324. The guest ticks and camera transforms differed from the NVIDIA runs, and the FSR reprojection measurement used its own consecutive frames. The first sample reset history. On the next two, the camera translated 36.12 and 39.17 guest units. The vectors lowered mean RGB reprojection error from 2.71 to 0.94 and from 2.91 to 0.98 levels over 179,894 and 177,829 moving pixels. All three samples reached successful Vulkan presents and matched post-HUD RGB after 16 HUD draws. The replay reached 52 present callbacks at the original 486 MHz guest clock, with zero ordinary interpreter fallback steps or Vulkan validation warnings or errors and one self-modifying-code verification mismatch.

Comparing the RGB buffers immediately before and after the HUD draws isolated the same 30,013 changed pixels on all six FSR and DLSS steering frames. The three DLAA masks each contained the same 7,554 pixels. Doubling each DLAA pixel along both axes gave 98.83% intersection over union with the 1,024 x 896 masks. The left panel bounds agreed exactly. The right panel started one row higher in the doubled DLAA mask and its other three edges agreed. This compares overlay placement independently of the underlying scene and steering phase.

The capture checker matched three archived RTX Liquid steering composites between DLSS and DLAA at guest ticks 37,028,230,562 through 37,044,475,996. Each presented XFB matched its own post-HUD RGB. Including the earlier FSR run rejected the first tick, 37,028,230,620, even though the XFB ID matched. [Capture comparison instructions](GRAPHICS-INTEGRATION.md#comparing-exported-inputs-between-providers)
