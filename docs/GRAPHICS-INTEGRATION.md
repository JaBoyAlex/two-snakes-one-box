# FSR, DLSS and Reflex prerequisites

The December 12 audit used the dev.501 runtime sources, an offscreen Disc 2 graphics capture and three saved Direct3D 11 preview traces. The traces came from hidden windows at a 165 Hz target. This work used existing captures and required no timing, graphics or input changes in the runtime.

## Temporal upscaling

| Input | Finding |
| --- | --- |
| Scene color before the game HUD | The Disc 2 pursuit capture already contains the life bar, alert timer and radar message. It comes from the guest's external framebuffer (XFB), which the presenter also passes to FXAA. The presenter draws its own ImGui overlays afterward. A clean input needs an earlier point in the guest draw stream. |
| Sampleable depth | `FramebufferManager::ResolveEFBDepthTexture` can expose embedded framebuffer depth. A capture must pair that depth with the same scene render, viewport and crop as the color. The backend's normal or reversed depth convention also needs to be recorded. |
| Motion vectors and jitter | The vertex stage has the current projection and transforms, and the preview replays poses. Producing a dense per-pixel velocity buffer remains an implementation task. Static camera reprojection can establish coordinate conventions for a fixture. The moving characters and vehicles need previous transforms or previous positions from the same objects. |
| History and composition | The presenter reports whether it selected a new XFB. That signal is available alongside separate preview submission IDs. The history path also needs explicit resets for camera cuts, room changes, save-state loads, size changes and a return from movies or other passthrough content. |

The first Vulkan capture should prove the draw boundary on a steady gameplay camera at original timing. Capture aligned scene color and depth, save the later HUD draws separately, and compare the recomposed frame with the ordinary output. Then verify that an unmoving object gives zero motion after jitter is removed, that a controlled camera move gives the expected direction and scale, and that a moving actor gets a vector independent of the camera. Repeat the checks around alpha-blended effects, codec overlays and a camera cut. Keep history on the same scene sample for repeated XFBs and reset it on a return from passthrough. Keep the scene render resolution and target viewport explicit so scaling and letterboxing can be verified separately.

The AMD FSR API supports Vulkan and Direct3D 12, which makes Vulkan the initial target among our existing renderers. Use the shared scene inputs for FSR 3.1 first, then DLSS Super Resolution and DLAA. Confirm adapter and driver support at runtime before making either feature available. Direct3D 11 and OpenGL can continue to use the existing scaling and FXAA paths. [AMD backend requirements](https://gpuopen.com/manuals/fsr_sdk/whats-new/version_1_1/) · [FSR upscaler inputs](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-upscaler/) · [DLSS resource tags](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS.md#40-tag-all-required-resources)

### Checking the guest draw order

An offline probe used the pinned GX command decoder to track projection changes, depth and blend state, and embedded framebuffer (EFB) copies through the captured command stream. A synthetic control matched the expected command order, depth settings, blending and copy flags. The game sample covered 60 consecutive Dock frames and 94 distinct one-frame pursuit bootstrap captures. The empty boot fixture lacked the register snapshot required for analysis.

| Capture | XFB copies | Returned to perspective after an orthographic draw | Trailing orthographic draws with depth-dependent comparisons | Trailing orthographic draws with depth writes enabled |
| --- | ---: | ---: | ---: | ---: |
| Dock | 60 | 60 | 60 | 60 |
| Pursuit bootstrap | 94 | 94 | 50 | 50 |

All 154 copies had a trailing orthographic group that used blending. Each also had at least one intermediate EFB copy, and 110 captured intervals included an intermediate clear. The intermediate copies all occurred before the final perspective draw. All 154 final copies selected the same top-left 512 × 448 region at unit vertical scale. Use that copy rectangle for both inputs. Orthographic commands after the last perspective draw can still affect scene depth and color. The follow-up below locates the first draw in the depth-independent suffix. Earlier traces identified five ordered `RenderView` call sites before the display copy in both Dock and flashback scenes. They provide a concrete place to start tracking layer ownership. [Guest render-call measurements](PERFORMANCE.md#frame-rate-investigation)

### Checking motion vector coordinates

A CPU reference extracted the projection, viewport and scissor offset in effect at the last perspective draw of those same 154 captures. The 512 × 448 copy had a local center of (256, 224), with the GX viewport's signed half-height of −224. The reference made 924 projection round trips across three logical depth samples at 1× and 2×. A fixed point produced zero motion after subtracting the test jitter. Controlled translations matched the expected current-to-previous direction and doubled in pixel magnitude at 2×. A synthetic off-axis projection with a nonzero crop origin also passed, and the projection rejected a point behind the camera. [FSR motion-vector convention](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-upscaler/#providing-motion-vectors)

The motion test used recorded projection registers with controlled points and displacements. Live velocity export still needs paired transforms for the same objects, aligned color and depth textures, and backend rasterization checks.

An adjacent-frame Dock comparison found that 5,986 of 186,465 shared unique perspective draw signatures changed ordinal. This happened in 17 of 59 adjacent pairs, with shifts of up to 63 positions. The probe hashed each primitive's vertex payload and input layout and counted signatures that occurred exactly once in each frame of a pair. Those signatures are diagnostics. Moving-object history needs an identity tied to the guest object and view rather than a position in the draw list.

### Rasterizing motion from the captured geometry

A private software-renderer probe paired consecutive Dock vertex batches using their local positions, matrix indices, texture coordinates and draw state. It kept previous clip positions for signatures that appeared once in each frame. Clipped vertices inherited the same edge interpolation, and the rasterizer used perspective-correct interpolation to calculate where each accepted pixel landed in the previous frame. The probe exported two floating-point motion components and a validity mask at the pre-radar boundary. It rejected ambiguous batches and pixels whose last color write depended on blending or could not be paired with the captured depth.

The first frame had no previous positions. Across the next 59 frames, the 512 × 448 buffer held valid motion for 190,937–221,309 pixels per frame. The stationary wall had 1,358,726 valid samples, all below 0.05 pixels of motion. Of those frames' valid samples in the region around Snake, 67,184 moved by at least 0.05 pixels. Using their vectors to sample the previous image reduced mean absolute RGB error from 2.2028 to 1.7897 levels per channel. All 60 final color and depth buffers matched the ordinary software replay byte for byte.

A second pass shifted previous clip positions by a known +2 pixels horizontally and −1 vertically. All 2,375,168 valid samples across 11 frame pairs reproduced the displacement within 0.00075 pixels per component. An explicit history reset before frame 6 cleared its motion and recovered the matching uninterrupted vectors at frame 7. All 12 pre-radar and final color and depth buffers matched their corresponding controls during that reset test. This exercised a controlled reset. Live cut detection, Vulkan velocity output, and robust identity for changing or duplicated geometry remain open.

### Checking the color and depth capture

A Vulkan 1.3 software fixture on Mesa lavapipe 25.2.8 used a 640 × 528 framebuffer and the 512 × 448 top-left crop observed in the GX traces. The scene contained an opaque background and a nearer occluder. A later translucent overlay blended over the background, updated its depth and failed the depth test where the occluder was nearer. The fixture compared uninterrupted rendering with two split paths. Both copied the cropped scene color. One also copied the D32F depth aspect and the other sampled the live depth into an R32F texture. Each then resumed rendering with the original color and depth attachments loaded.

| EFB scale | Crop | Pre-overlay pixel pairs checked per depth convention | Final pixel pairs checked per depth convention |
| --- | --- | ---: | ---: |
| 1× | 512 × 448 | 229,376 | 337,920 |
| 2× | 1,024 × 896 | 917,504 | 1,351,680 |

With forward and reversed depth, the two cropped snapshots matched each other bit for bit and retained the expected values after the overlay rendered. Both split paths also produced final color and depth identical to the uninterrupted render. The Khronos validation layer reported zero warnings or errors with synchronization validation enabled. The fixture used single-sample synthetic geometry and Vulkan dynamic rendering. The game's EFB, hardware GPU drivers, multisampling and the placement of the guest overlay boundary still need validation. [Vulkan image copy](https://docs.vulkan.org/refpages/latest/refpages/source/vkCmdCopyImage.html) · [Vulkan synchronization examples](https://docs.vulkan.org/guide/latest/synchronization_examples.html)

In the pinned backend, `VKTexture::CopyRectangleFromTexture` ends the active render pass and uses the color aspect for both images. `StateTracker::BeginRenderPass` resumes with the framebuffer's load pass. For a game capture, use the same scaled EFB rectangle for color and depth and allocate independent snapshots. The EFB resolve helpers can return live attachment pointers in single-sample mode. Use the existing color copy for RGBA8 and exercise a shader export to R32F for depth. Confirm the copy and resumed GX draw preserve viewport, scissor, color and depth at a tagged guest view boundary before adding temporal history. [Pinned Vulkan copy](https://github.com/ExpansionPak/RecompCore/blob/cf8ceb81b47d6172164cd0572f57aa7624719f33/Source/Core/VideoBackends/Vulkan/VKTexture.cpp#L278-L319) · [Pinned render pass](https://github.com/ExpansionPak/RecompCore/blob/cf8ceb81b47d6172164cd0572f57aa7624719f33/Source/Core/VideoBackends/Vulkan/StateTracker.cpp#L286-L330) · [Pinned EFB resolve](https://github.com/ExpansionPak/RecompCore/blob/cf8ceb81b47d6172164cd0572f57aa7624719f33/Source/Core/VideoCommon/FramebufferManager.cpp#L319-L380)

### Locating the capture point in the guest draw stream

A second offline GX pass examined 773,121 primitives across the same 60 Dock frames and 94 pursuit bootstrap captures. Each frame ended with orthographic draws that left depth unchanged and used a depth comparison that always passes. The Dock suffix contained one draw in 23 frames and two in 37 frames. Its last draw wrote color with a logic operation. Pursuit had four draws in each of the 50 captures with earlier depth-dependent orthographic draws and ten draws in each of the other 44 captures. Its last draw blended color in all 94 captures.

The streaming probe used the projection, viewport and scissor recorded at the start of the suffix in the first Dock frame. It looked for the first color-writing orthographic draw with those settings and no depth dependence after a perspective draw. Its candidate matched the boundary found by inspecting the complete frame in the other 59 Dock frames and all 94 pursuit captures. The scan found zero earlier matches. A synthetic control matched early, invalidated the candidate on a return to perspective and reseeded at the eventual boundary. A second synthetic case ended after invalidating the candidate and produced no boundary.

Draw-state matching identifies where the depth-independent suffix begins. The pixel replay below checks which overlays that command position separates. The Dock sample was consecutive and the pursuit sample consisted of bootstrap frames. Recheck the detector on codec, movie and pause transitions before using it to feed an upscaler.

### Checking the radar and late overlays in captured pixels

A headless CPU replay rendered 12 consecutive Dock frames from the captured GX stream. It saved the original 512 × 448 EFB color and depth at the late boundary and at the display copy. The final color and depth matched an uninterrupted control bit for bit in all 12 frames. Suppressing the late draws removed the credits and radar border and changed 3,616–3,627 RGB pixels per frame. The radar map remained visible and depth was identical across those late draws.

The earlier radar draws used a 120 × 104 scissor at (376, 29). In all 60 decoded Dock frames and 50 pursuit bootstrap samples, this group started immediately after the last perspective primitive and ended just before the late overlays. The other 44 pursuit samples reached the late overlays directly. In the 12 Dock pixel replays, the early radar group changed both color and depth at all 12,480 pixels of its scissor and left both attachments identical elsewhere. Taking the earlier snapshot and completing the original draws produced final color and depth identical to the control. Suppressing both produced the same color and depth as the earlier snapshot, with the full radar and credits absent.

Two bootstrap pixel replays covered the other draw patterns. In the radar sample, the late boundary removed the radar border and stealth icon and left the map visible. The earlier boundary separated the complete radar, with the same 12,480-pixel color and depth changes as in Dock. In the other sample, the late boundary removed the alert panel and timer from the pursuit corridor, changing 8,137 RGB pixels and leaving depth intact. In both samples, recording snapshots and finishing the original draws reproduced the uninterrupted final color and depth exactly.

Use the earlier boundary in frames with the radar group. The late boundary is the candidate for frames that go directly to the depth-independent overlays. Any replay of the early radar should preserve its depth test, depth writes and blend order. This experiment used the software backend with captured GX commands at native EFB resolution. A live Vulkan capture and scaled overlay composition still need validation.

### Exporting the pair through the Vulkan backend

A private Windows build replayed captured Dock and pursuit GX commands through the project's Vulkan backend. The Vulkan loader exposed only the lavapipe 26.2.4 CPU adapter. At the earlier radar boundary in Dock and the late overlay boundary in pursuit, the probe flushed pending draws, copied the same scaled EFB rectangle to a separate RGBA8 texture, and point-sampled the depth attachment into a separate R32F texture. It restored the EFB and the saved viewport and scissor before the next guest draw. The control and capture runs both read the final EFB immediately before the display copy.

| Capture | Scale | Compared frames | Capture size | RGB pixels changed by later draws per frame | Depth pixels changed by later draws per frame |
| --- | ---: | ---: | --- | ---: | ---: |
| Dock | 1× | 3 | 512 × 448 | 15,926 | 12,480 |
| Dock | 2× | 2 | 1,024 × 896 | 63,907 | 49,920 |
| Pursuit corridor | 1× | 1 | 512 × 448 | 8,135 | 0 |

The final RGBA8 and R32F buffers were byte-identical to the corresponding controls in all six frame pairs. The exported depth was finite. The Dock viewport stored smaller values nearer the camera, even though the backend supports reversed viewport depth ranges. Only the scaled Dock radar rectangle changed depth after capture. The probe used synchronous readback and single-sample EFBs. The next probe checks motion rasterization alongside these textures in Vulkan. [Windows software Vulkan build](https://github.com/jakoch/rasterizers/releases/tag/20261006)

### Rasterizing motion through Vulkan

A private Windows Vulkan replay collected the actual vertex streams submitted by the backend and paired unique local geometry and matrix-index signatures across adjacent frames. At the pre-radar boundary it rerasterized the paired triangles into a separate RGBA16F texture. The shader used perspective-correct previous positions and accepted candidates whose depth agreed with the captured EFB within 0.000001. The output stored current-to-previous motion in render pixels and a validity channel.

The three 1× Dock frames and two 2× frames reproduced the earlier Vulkan color and depth buffers byte for byte both before the HUD and at the end of the render. Each run started with an empty motion buffer. The two 1× samples with history had 229,237 and 229,206 valid pixels. The 2× sample with history had 916,938. The stationary wall stayed below 0.05 native pixels of motion at both scales.

On 10,687 moving samples in the region around Snake that passed both renderers' masks, the Vulkan and software vectors differed by 0.00383 pixels at the median and 0.01840 at the 95th percentile. Comparing the 2× vectors in native pixel units with 1× gave a median difference of 0.00208 pixels and a 95th-percentile difference of 0.09433 over 5,387 moving samples around Snake. Vulkan reprojection reduced mean absolute RGB error from 5.101 to 2.911 levels per channel over 10,790 moving samples in that region.

The same Windows diagnostic also loaded the native module and resumed a live Dock checkpoint on lavapipe. It captured three consecutive frames. History started empty and supplied 228,967 and 228,969 valid motion pixels in the next two frames. With the motion pass disabled, pre-radar and final RGBA8 color and R32F depth matched byte for byte in all three frames. Both runs recorded 173,297 native dispatches, zero ordinary fallback steps, 38,032 instruction-hook fallbacks and one self-modifying-code verification mismatch. The checkpoint compares the motion pass with its control. It provides no timing or driver compatibility measurement.

This is a diagnostic second geometry pass on the software Vulkan adapter. It uses depth agreement for visibility and omits unsupported blend modes. Full material coverage, physical GPU validation and frame-history handling across game transitions remain open.

### Connecting the FidelityFX Vulkan provider

The audit used AMD's signed Vulkan library from FidelityFX SDK v1.1.4 at commit `c6efa6bf7f2027b3ec94f28578bb5965eabb9e55`. It prepared 512 × 448 pre-radar color, depth and motion textures for the FSR 3.1 SDK. The Dock projection's depth limit was 0.999962. Dividing the raw EFB depth by that limit converts it to the forward infinite-far projection used by the SDK, with a normalized near distance of about 50.0038 guest units and a vertical field of view of 0.717541 radians. The conversion has its own R32F target, leaving the captured depth available to motion rasterization. [Pinned FidelityFX release](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/releases/tag/v1.1.4) · [FidelityFX upscaler input requirements](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-upscaler/)

The signed provider asked for `vkGetBufferMemoryRequirements2KHR` and called it even when the device exposed only the promoted core entry point. Returning the Vulkan 1.1 equivalent let the provider create its first internal image. Context creation then returned SDK runtime error 3 before allocating that image. The CPU adapter exposed one memory type with flags `0xF`, which include both device-local and host-visible memory. The pinned SDK's Vulkan backend skips every host-visible type when looking for device-local image memory. The diagnostic source build preserved the preference for device-local-only memory and accepted a compatible shared type when that was the adapter's only option. [Vulkan entry points](https://docs.vulkan.org/refpages/latest/refpages/source/vkGetBufferMemoryRequirements2.html) · [Pinned Vulkan allocator](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/c6efa6bf7f2027b3ec94f28578bb5965eabb9e55/sdk/src/backends/vk/ffx_vk.cpp#L397)

The pinned source built as a Windows Vulkan provider and reported FSR 3.1.4. Retaining the depth-conversion pipeline through command submission resolved an access violation during the first readback. The Khronos validation layer also detected that the SDK declared `rw_luma_history` as `rgba8` in GLSL and allocated it as RGBA16F. The diagnostic build corrected the shader declaration to `rgba16f`. The loader confirmed that the validation layer loaded in both repeat replays, which reported zero validation warnings or errors. [Pinned luma history shader](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/c6efa6bf7f2027b3ec94f28578bb5965eabb9e55/sdk/include/FidelityFX/gpu/fsr3upscaler/ffx_fsr3upscaler_callbacks_glsl.h#L398) · [Pinned luma history allocation](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/c6efa6bf7f2027b3ec94f28578bb5965eabb9e55/sdk/src/components/fsr3upscaler/ffx_fsr3upscaler.cpp#L592)

Two three-frame Dock replays processed the same Vulkan textures at 512 × 448 and wrote finite RGBA16F pixels at 1,024 × 896. The first frame was identical between the two runs. Resetting history on every frame instead of only the first changed 801,478 RGB pixels on frame 2 and 804,876 on frame 3. All six frames' captured color, depth and motion and the original final color and depth matched the pre-FSR references byte for byte. Both SDK contexts destroyed cleanly.

The same build loaded the native module and resumed a live Dock checkpoint on lavapipe. Three consecutive pre-radar game frames produced finite 1,024 × 896 output. The original pre-radar color, depth and motion and final color and depth matched the capture-only reference in all three frames. This run and the reference both recorded 173,297 native dispatches, zero ordinary fallback steps, 38,032 instruction-hook fallbacks and one self-modifying-code verification mismatch at normal shutdown.

That audit dispatched with zero camera jitter and read back the upscaler surface while the game used its original EFB.

### Applying camera jitter in Vulkan

The diagnostic queried the SDK's 32-phase sequence for 2× upscaling. It translated the perspective projections in the uploaded Vulkan vertex uniforms, preserved guest projection state and orthographic HUD uniforms, and passed the same pixel offsets to FSR. The motion pass rasterized its current triangles at the shifted sample positions for depth agreement and removed the shift from the motion calculation. [FSR camera jitter](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-upscaler/#camera-jitter)

In three replay frames and three live Dock frames, planar samples of the captured depth measured the scene displacement within 0.001 pixels of the requested offset on either axis. Across the four frames with motion history, all 24,510 valid wall samples per frame stayed below 0.001 pixels of motion. The final depth matched the unjittered control at all 12,480 pixels written by the radar in each frame. All six FSR surfaces contained finite 1,024 × 896 RGBA16F pixels. The validated replay emitted zero Vulkan warnings or errors, and the live run recorded 173,297 native dispatches, zero ordinary fallback steps, 38,032 instruction-hook fallbacks and one self-modifying-code verification mismatch. With jitter disabled, all 18 captured buffers matched the corresponding earlier FSR run byte for byte.

On the first two replay frames, comparing the 2× FSR output with the corresponding 2× native scene render gave mean absolute RGB errors of 1.46 and 1.39 levels per channel with jitter, versus 1.52 and 1.52 with zero jitter. In the region around Snake the errors were 2.17 and 2.11 with jitter, and 2.24 and 2.34 with zero jitter. This measures those two archived frames on software Vulkan. Material and camera-cut coverage, on-screen HUD composition and physical GPU measurements remain open.

### Replaying the HUD over the upscaled scene

A separate 2× Dock replay loaded the saved 1,024 × 896 FSR scene for each matching frame at the pre-radar boundary. A Vulkan draw replaced the EFB RGB in that rectangle and kept its existing alpha and depth. The original guest draw stream then rendered the radar and later overlays over the FSR scene. Both frames matched the expected RGBA8 conversion of the FSR RGB at every pixel before the overlay. After the overlays, alpha and depth matched the uninterrupted 2× render byte for byte. Vulkan validation reported zero warnings or errors.

Black and white input replays measured how the overlay used the background color. In both frames, 853,554 pixels retained the FSR RGB exactly. All 3,462 and 3,455 opaque pixels matched the original 2× HUD RGB byte for byte. Across the two frames, 120,951 of 120,983 other overlay pixels were within two RGB levels per channel of the straight-line prediction from the black and white inputs. The remaining 16 pixels in each frame differed by up to 10.86 RGB levels. Replaying the real draws preserved those results without approximating the blend.

A headless 2× run loaded the native module and resumed the Dock save. It drew three consecutive HUD frames over the matching FSR surfaces from the earlier 1× live run. The uploaded scene RGB again matched the expected conversion at every pixel. The original overlay changed 57,064 RGB pixels in each frame. Pre-overlay alpha, final alpha and pre-overlay and final depth matched the 2× live control byte for byte. The composition run recorded 133,553 native dispatches and 29,638 instruction-hook fallbacks. The control recorded 173,297 native dispatches and 38,032 instruction-hook fallbacks. Both recorded zero ordinary fallback steps and one self-modifying-code verification mismatch before normal shutdown.

These tests drove the original overlay draws on the software Vulkan adapter using FSR surfaces from earlier runs.

### Compositing the same Vulkan frame

A private Dock build sampled the live FSR output image directly while seeding a 1,024 × 896 color and depth target. It expanded alpha and depth from the 512 × 448 pre-radar captures using nearest sampling. The game executed its late indexed draws against the native EFB and mirrored them into the alternate target with scaled viewport and scissor values. Both targets used the same Vulkan color and depth formats and sample count. The diagnostic mapped the upscaled and composed surfaces only after the overlay draws. [Vulkan render-pass compatibility](https://docs.vulkan.org/spec/latest/chapters/renderpass.html#renderpass-compatibility)

In three replay frames and three native Dock frames, every seeded RGB pixel matched the expected 8-bit conversion of that frame's FSR image. Seeded alpha and depth matched the expected nearest expansion exactly. The original pre-radar color, depth and motion and final color and depth remained byte-identical to the jittered capture without mirroring. The independently run upscaler matched RGB exactly in five of six frames. Eight pixels in replay frame 3 differed by up to 0.000366 in normalized RGB. The replay reported zero Vulkan validation warnings or errors.

Correcting the viewport for the source pixel center brought the mirrored HUD within two RGB levels of the separate 2× replay at every pixel in both compared frames. Across the two frames, 1,834,485 of 1,835,008 RGB pixels were identical. In the live Dock checkpoint, all 917,504 RGB pixels matched the independent 2× HUD render in each of the three frames. The live overlay changed 57,064 RGB pixels and 49,920 depth pixels per frame. The run recorded 212,698 native dispatches, zero ordinary fallback steps, 46,312 instruction-hook fallbacks and one self-modifying-code verification mismatch at normal shutdown.

This probe produced a separate composited texture at the pre-display-copy boundary.

### Filtering and selecting the composited display copy

The Windows Vulkan diagnostic reused the guest's VRAM display-copy shader for the composed texture alongside the original XFB copy. The replay alternated between two guest addresses and sometimes selected the previous copy after the next one was ready. The diagnostic retained alternate surfaces by native texture-cache entry and checked the entry's identity, address, dimensions and stride when the presenter selected its source. In the replay, each of the three composed surfaces reached the matching cache entry, including the two frames that reused the same address.

The default Dock copy settings used coefficients 0/64/0 and reproduced the input RGB pixel for pixel. With the game's vertical filter enabled, the copy used 16/32/16 coefficients, unity gamma and clamping at both crop edges. All 917,504 RGB pixels matched the corresponding CPU calculation in each of three replay and three native gameplay frames. The filter changed 467,967–469,486 pixels per replay frame and 468,177–468,632 per live frame. The original 1× XFB and guest color, depth and motion captures matched their corresponding same-settings control byte for byte in all three replay and all three live frames. The validated replay reported zero Vulkan warnings or errors.

The normal presenter entry point selected the corresponding alternate surface and used its usual blit at 1,024 × 896 into a headless target. Its RGB matched the filtered source exactly across all six frames. All three live filtered surfaces also matched a separate 2× live render through the original XFB copy shader at every RGB pixel. The live alternate path logged 212,698 native dispatches and 46,312 instruction-hook fallbacks at shutdown. The 1× and 2× live controls each logged 173,297 native dispatches and 38,032 hook fallbacks. All three recorded zero ordinary fallback steps and one self-modifying-code verification mismatch.

The headless audit used the original XFB for guest memory and frame identity. Visible window and monitor output and physical GPU validation remain open.

### Clearing history at camera and stage transitions

A private single-threaded Vulkan build used a save-state generation, the stage tag and a camera sample to invalidate motion history and remove queued alternate display surfaces. A discontinuity armed the SDK reset for the next eligible frame. The probe required a recognized pre-radar boundary and a matching 512 × 448 guest display copy before the presenter could use the upscaled surface. Camera detection used the measured elevator-route thresholds of 0.25 for the largest basis-element change or 128 game units of translation. [FidelityFX guidance for camera jumps](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-upscaler/#camera-jump-cuts)

On llvmpipe, the first three Dock frames reached the headless presenter with FSR reset flags 1, 0 and 0 and valid 1× motion at 0, 228,967 and 228,969 pixels. Loading the elevator save during the same session advanced the state generation. Across 2,877 original display copies, all 23 camera jumps detected in the elevator stage produced original-only copies, including three discontinuities detected during the frame. The presenter selected the corresponding original surface for all 17 of those copies it consumed. The cutscene had zero recognized pre-radar boundaries and stayed on the original path with camera jitter disabled. Vulkan reported zero validation warnings or errors. Native shutdown recorded 271,560,764 dispatches, zero ordinary fallback steps, 182,935,474 instruction-hook fallbacks and one self-modifying-code verification mismatch.

A control loaded the same elevator save with the upscaler disabled. At four matching guest timestamps, including the first restored image and three camera jumps, the original display copy matched all 917,504 RGBA bytes in each frame.

A separate live run restored a Heliport gameplay save after the three Dock dispatches. All three eligible Heliport frames reached the presenter with reset flags 1, 0 and 0 and valid motion at 0, 229,128 and 229,205 pixels. Across those frames, the original XFB and captured motion matched a fresh launch of the same save byte for byte. Presented RGBA matched exactly on the first two frames. On the third frame, 8 of 3,670,016 bytes differed by one level across four pixels. Both runs reported zero Vulkan validation warnings or errors and zero ordinary fallback steps. Repeating the restore reproduced all three presented frames exactly. Comparing two fresh launches found a third-frame difference of 22 channel bytes across 12 pixels, with a maximum of four levels. In a longer Heliport replay, the distance threshold triggered six consecutive resets during sustained camera movement. The cut heuristic needs calibration before broader use.

Uninterrupted Dock-to-Heliport traversal, jittered fallback, material coverage, visible-window output and physical GPU coverage remain open.

### Retaining history through a decelerating pan

The shared temporal camera rule retains the initial large movement as a discontinuity. It preserves history on subsequent large steps when adjacent guest sample intervals are regular, movement slows in nearly the same direction, and the change in rotation stays within tolerance. The native fixture covers the first move, continued pan, acceleration, reversals, rotation jumps, missing timing and nonfinite inputs.

Replaying 2,125 camera samples from the earlier Heliport steering route classified 35 large movements. The rule allowed history through 29 easing steps and retained the other six discontinuities. All 29 easing steps had a consistent guest camera call site in that capture.

A private headless llvmpipe run replayed the Heliport steering input at the original guest clock with jitter disabled. The 2,187-unit first step cleared FSR history and presented a frame with zero valid motion vectors. The next 14 pan frames presented with the reset flag clear and 164,350–229,361 valid motion pixels per 512 × 448 input. The run completed 216 original display copies with 7,824,528 native dispatches and 2,226,819 instruction-hook fallbacks. The live sample verified the reset sequence and motion coverage.

The same build replayed the elevator cutscene for 238 original display copies. It produced no FSR frames and presented the original XFB at all four camera jumps. The elevator replay recorded 13,776,079 native dispatches and 3,664,579 instruction-hook fallbacks. Both runs reported zero ordinary fallback steps and zero Vulkan validation warnings or errors. Hardware image quality, jittered fallback, and a matched strict-rule image comparison on the steering route remain open.

## Reflex and input latency

| Hidden-window Disc 2 trace | Original submissions | Supplemental submissions | Original sequence numbers shared across submissions |
| --- | ---: | ---: | ---: |
| Ready handoff, first run | 1,791 | 293 | 170 |
| Ready handoff, second run | 1,784 | 522 | 308 |
| Frame audit | 1,781 | 79 | 76 |

In all three traces, the submission queue IDs increased by one and matched the submit records by original sequence and phase. The combination of sequence and phase was unique within each capture. The source and submission timestamps establish ordering. Measuring end-to-end latency also requires physical input sample timestamps and display observations.

Start with original cadence and give each measured frame an ID that can be joined across controller sampling, the guest update that consumes the sample, GPU submission and the actual present call. Use one host clock for the markers. Keep a source input ID when a source frame feeds more than one presentation, and skip fabricated simulation markers for supplemental frames and repeated images. The guest controller polling function, video-interface timing and presenter events are candidate observation points. The current presenter stamps its host time before calling the graphics backend and labels it as a present in progress. Use visible-window display timing or an external measurement to validate what reached the monitor.

Start the Reflex test with PCL markers and the project pacing policy, then compare **Off**, **On** and **On + Boost** on adapters that report the feature. Streamline calls for PCL markers in every supported mode, including Off. Measure CPU-bound and GPU-bound scenes at the same original guest speed, and compare latency, pacing, clocks and power. Review the documented On-default recommendation before choosing the public default. [NVIDIA PCL Stats integration](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuidePCL.md) · [NVIDIA Reflex integration and checklist](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideReflex.md#80-nvidia-reflex-qa-checklist)
