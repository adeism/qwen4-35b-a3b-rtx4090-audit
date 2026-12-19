# Mini Autonomous Visual QA Loop (2 rounds) — Hydro-Slalom Mech Rig

Date: 2026-12-19. The visual QA loop ran on the local Swift
(`UkisAI-GSQ-RCO-IQ3_S`, Strata 0.1.83, MTP) vision endpoint
(`http://127.0.0.1:18099/v1`) after the main Swift benchmark was committed.
The target was a single HTML5 / Three.js page: a geometric mechanical slalom
water ride in 3D with a custom water shader and procedural foley audio, with
**no human or animal characters** and **no melodic music**.

Both rounds completed with **no page JavaScript errors**; the vision evaluator
passed all four requirement checks in Round 2 after fixing the Round 1 issues.

---

## Environment at run time

| Item | Value |
|---|---|
| GPU / display | RTX 4090 24,564 MiB, display on RTX 4090 at 1920×1080@60 (Intel UHD 770 present but not driving a display), driver 616.92 |
| RAM | 127.7 GiB total, 91.46 GiB free at spec check; 4×32 GB Corsair CMK64GX5M2B5200C40 currently running at **4000 MT/s** (not the 5200 MT/s audit setting) |
| Endpoint | Swift `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`, Strata 0.1.83, vision enabled (`/v1/status`: `vision.enabled=true, available=true, error=null`), server ready VRAM 19,307 MiB (4,832 MiB free) |
| Browser | Playwright 1.66.1 (`playwright-core`) driving installed Chrome, headless Chromium with SwiftShader/ANGLE flags; viewport 1440×900, device scale 1 |
| Page | `visual-qa/round1.html` and `visual-qa/round2.html`, referencing local `visual-qa/vendor/three.min.js` (Three.js r128) |

---

## Page and procedural audio

- **3D scene:** a 100-unit water channel with a serpentine `CatmullRomCurve3`
  path, 8 numbered ring gates alternating cyan/amber, geometric mechanical pod
  (no characters; icosahedron hull, cone nose, canopy dome, floats, fins,
  thruster, antenna), banks with pipes/rails, rotating gears, three overhead
  gantries with hooks, channel buoys, and low-poly distant peaks.
- **Water shader:** custom GLSL `ShaderMaterial` on a 170×150-segment plane:
  three-wave vertex displacement plus fragment layers for deep/mid/shallow
  colour mixing, moving noise crests, foam bands, specular streaks and
  distance fog. Time and camera position are updated each frame.
- **Procedural foley (Web Audio, no melody):** brown-noise ambient water loop
  through bandpass/lowpass with slow gain LFO; splashes (bandpass/highpass
  noise bursts) on gate passes and audio arm; mechanical clank/thump
  (square oscillator pitch drop through bandpass) on gate passes; periodic
  servo tick (short noise burst); no pitched sequences or melodic music.
- **Interaction:** `A` key, canvas pointerdown, or the **Arm foley audio**
  button starts/arms the loop. Playwright clicked the button before both
  screenshots: `audioOn=true`, `audioError=null`, HUD shows `FOLEY AUDIO LIVE`.

---

## Round 1 — first build and evaluation

Screenshot: [`visual-qa/round1.png`](../visual-qa/round1.png) (1,035,896 B).
State: pod at `u=0.654`, 6/8 gates cleared, HUD live, no page errors. The only
console messages were non-fatal Chromium `GPU stall due to ReadPixels` warnings
from screenshot readback.

Vision evaluator feedback (saved in
[`visual-qa/round1-vision.json`](../visual-qa/round1-vision.json)):

| Item | Verdict |
|---|---|
| Requirement compliance — geometric mechanical slalom elements | Pass |
| Requirement compliance — active water shader | Pass |
| Requirement compliance — no human/animal characters | Pass |
| Requirement compliance — HUD legibility | Pass |
| Requirement compliance — mechanical pod visible | **Fail** ("completely missing"; in fact hidden behind a foreground gate ring at bottom-left) |
| Visual bug — camera framing | Camera too low/close to water; foreground gate ring clips bottom-left corner |
| Visual bug — lighting/background | Dark flat-shaded mountains against bright orange sky create a harsh horizon; no ambient occlusion; metal structures look like floating wireframes |
| Requested fixes | (1) make pod visible on track, (2) pull camera back/up and center track, (3) enhance materials/lighting and soften horizon |

---

## Round 2 — fixes applied and evaluation

Screenshot: [`visual-qa/round2.png`](../visual-qa/round2.png) (1,033,767 B).
State: pod at `u=0.695`, 6/8 gates cleared, HUD live, no page errors.

**Fixes applied after Round 1:**

1. **Pod visibility:** pod scaled 1.28×, lighter hull material, added a cyan
   pod point light, soft dark blob shadow and cyan glow disc on the water
   surface, and a pulsing foam ring around the base.
2. **Camera framing:** raised chase camera (7.6 units behind, 4.9 units above
   pod, 2.0-unit side offset, look-ahead target), hidden gate labels close to
   the camera, and moved the initial pod position to `u=0.06` to center the
   start of the course.
3. **Gate clarity:** outer gate rings switched to saturated unlit cyan/amber
   materials with per-gate copies and pulse colour boost; white inner rings and
   contact-shadow blob planes added under gates.
4. **Grounding and horizon:** solid ground plane under/beyond the banks,
   softened teal/warm sky gradient, matched fog colour, reduced water highlight
   and foam overexposure.
5. **HUD:** updated to Round 2 labels (Round 2 fixes badge, Round 2 subtitle).

Vision evaluator feedback on Round 2 (saved in
[`visual-qa/round2-vision.json`](../visual-qa/round2-vision.json)):

| Item | Verdict |
|---|---|
| Geometric mechanical slalom ride | **Pass** — clear mechanical pod and ring gates |
| Visible water shader | **Pass** — stylized caustics and flow lines |
| Absence of human/animal characters | **Pass** |
| HUD legibility | **Pass** — clean, readable, well placed |
| Residual weakness — camera | Reviewer still found the camera low/close to the pod, partially occluding upcoming gates/water path |
| Residual weakness — lighting | Reviewer found lighting flat; pod lacks distinct shadows/rim light against the bright cyan background |
| Residual weakness — water | Reviewer found water reads like a glowing texture rather than liquid, lacking depth/reflection/foam wake |

**Outcome:** all four requirement checks pass in Round 2; the remaining
items are polish suggestions, not functional failures. The two-round loop
stopped after Round 2 as requested and the screenshot was not altered after
its evaluation.

---

## Loop metrics

Measured from the saved vision JSONs and the loop summary in
[`visual-qa/results.json`](../visual-qa/results.json):

| Metric | Value |
|---|---:|
| **Total endpoint requests** | **2** (one vision evaluation per round) |
| Vision HTTP 200 / FAIL | 2 / 0 |
| Prompt tokens (total) | 954 (477 per request) |
| Completion tokens (total) | 647 (308 Round 1, 339 Round 2) |
| Reasoning tokens | 0 |
| Cached tokens (total) | 0 |
| **Cache hit rate** | **0.0%** (0 cached / 954 prompt tokens) |
| Vision wall time (total) | 4.847 s (2.392 s + 2.455 s) |
| Vision TTFT | 1,487.6 ms Round 1 / 1,397.5 ms Round 2 |
| Browser page loads | 4 |
| Screenshots captured / kept | 4 / 2 (`round1.png`, final `round2.png`) |
| **Tool calls in the loop** | **43** |
| — environment checks | 3 |
| — server start + vendor copy | 1 |
| — page/script writes (round 1, harness, eval script) | 3 |
| — round 1 → round 2 copy | 1 |
| — Round 2 page edits | 24 |
| — Playwright screenshot calls | 4 |
| — screenshot image reads | 4 |
| — vision HTTP evaluation calls | 2 |
| — file/endpoint status shell | 1 |
| Page JavaScript errors | 0 |
| Audio armed in headless browser | yes (`audioOn=true`, `audioError=null`) |

Cache-hit note: both prompts had the same text but a different image input per
round; the server reported `cached_tokens=0` on both requests, so the measured
vision prompt cache-hit rate is **0.0%**. Tool calls are counted as actual tool
invocations during the 2-round loop; post-loop report writing and git commit
are excluded.

---

## Artifacts

- [`visual-qa/round1.html`](../visual-qa/round1.html) — Round 1 single page.
- [`visual-qa/round2.html`](../visual-qa/round2.html) — Round 2 fixed page.
- [`visual-qa/vendor/three.min.js`](../visual-qa/vendor/three.min.js) — local Three.js r128 (MIT).
- [`visual-qa/round1.png`](../visual-qa/round1.png), [`visual-qa/round2.png`](../visual-qa/round2.png) — Playwright screenshots (1440×900).
- [`visual-qa/round1-shot.json`](../visual-qa/round1-shot.json), [`visual-qa/round2-shot.json`](../visual-qa/round2-shot.json) — Playwright state, console and page-error logs.
- [`visual-qa/round1-vision.json`](../visual-qa/round1-vision.json), [`visual-qa/round2-vision.json`](../visual-qa/round2-vision.json) — raw vision responses and usage/timing.
- [`visual-qa/results.json`](../visual-qa/results.json) — aggregated loop metrics and round summaries.
- [`scripts/swift/visual_qa_eval.py`](../scripts/swift/visual_qa_eval.py) — OpenAI-compatible image evaluation client (base64 data URL, streaming usage capture).
- Local/gitignored: Playwright harness at `C:\Users\MSI\AppData\Local\Temp\opencode\visual-qa-harness\shot.mjs`, server logs under `logs/swift/swift-mtp-262k-visualqa-*`, console logs `logs/swift/visual-qa-round*-vision-console.log`.

## Reproduction

```powershell
# 1. Start Swift vision endpoint
.\scripts\swift\start_strata_swift.ps1 -Label swift-mtp-262k-visualqa -MaxContext 262144 -Run

# 2. Screenshot with Playwright (temp harness uses installed Chrome)
node shot.mjs visual-qa\round1.html visual-qa\round1.png visual-qa\round1-shot.json 1

# 3. Vision QA evaluation
python scripts\swift\visual_qa_eval.py --url http://127.0.0.1:18099 `
  --model qwen4-35b-a3b-ukisai-gsq-rco-iq3_s `
  --image visual-qa\round1.png --round 1 --out visual-qa\round1-vision.json
```

The server was stopped after the loop; idle VRAM returned to the desktop
baseline (~1.9 GiB with the display on the RTX 4090).
