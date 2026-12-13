# Nebula Kit — handoff for the next AI or developer

Read this first. It says where the project stands, what works, what is broken, and what to do next, in order.

## 1. What the app is
Desktop app (Windows first) for design materials and AI image tools. Python 3.12, PySide6 (Qt) UI, PyTorch for models.
Entry point: `python main.py`. Right-click menu entries call `main.py --action hangar|upscale|resize <file>`.

## 2. Status at hand-off (version 1.3 beta)
- v1.3 changes: Tools renamed Laboratory; txt2img/img2img enabled in the tool list (SDPage, NOT run with real checkpoint); crash reports written to logs/crashes; see CHANGELOG.md.
- v1.3 performance: ai/performance.py (planner, modes, automatic choice), engine gate before jobs, Settings mode picker. Tested offscreen with PySide6 6.12.
- v1.3 background removal: ai/bgremove.py + Tools page, tested with real U2-Net weights (GitHub source, MD5 checked).
- v1.3 hardware: iGPU and NPU detection added (ai/hardware.py), tested with fake device names (dev/test_hardware_detect.py). Not run on a real Ryzen APU or NPU.
- v1.3 LoRA: Engine._apply_loras in txt2img/img2img. No picker in the UI. Not tested with real LoRA files.
- v1.3 model catalog: ai/catalog.py (source of truth), MODELS.md (generated). Background removal model selectable and tested with all three verified models on real weights (speed on this 1-CPU sandbox: U2-Net Light 0.36 s, U2-Net 0.86 s, ISNet 2.33 s). Tests: dev/test_catalog.py.
- Autopainting: no working model in this build. The old IOPaint path (MAT, PowerPaint) was removed from the registry. The only working fill is LaMa (healing and canvas extension). SD 1.5 inpainting is listed in the catalog but not wired to a tool.
- r3 NOT tested here: .pth conversion (needs PyTorch), custom Real-ESRGAN .pth loading (no loader yet), video upscale through the engine (needs PyTorch), Autopainting engine (not built). Tested: image formats, export, video codecs (H.264/H.265/VP9/ProRes), background removal on video with real U2-Net Light weights, safetensors checks, every tab's loader.
- Milestone 1 (r4): tested offscreen: logo removed, video upscale 2/3/4x (stub engine), export screens rendered, local music scan and linking, original file kept after delete. Not tested: real Real-ESRGAN upscale of video (needs PyTorch), Uzbek 100% (not done: uz 88/424, uz_cy 55/424, splash 12 keys missing), Autopainting engine (not built).
- r6 tested offscreen: AI tools name and icon, toast rule and placement, Nebula sound, titles, update check logic and dialog, two-model upscale blend (stub engine), video trim/rotate/speed and colour on real video (dev/test_milestone2.py). Not tested: real Real-ESRGAN/CUGAN blend (PyTorch), Windows title bar text (not reproducible here), the update download against a real GitHub release (UPDATE_REPO is empty).
- NOT built: default SD models on splash (no verified links), video healing/autopaint, advanced AI parameters, full UI/UX audit.
- r7 tested: A1111 module (dev/test_a1111.py), page and engine wiring with a stub engine (dev/test_sd_page.py), Civitai resolver with a sample API response (dev/test_civitai.py), video tabs on real video, titles, dead buttons removed (dev/test_milestone3.py). NOT tested: Engine.generate with real weights and diffusers, compel prompt weights, hires fix, real LoRA loading, the live Civitai download (Civitai is not reachable from the build sandbox; some models need an API key), Windows title bar text, update download against a real release.
- r8: generation path tested only against dev/stubs (strict stand-ins), NOT with real PyTorch, diffusers or a real checkpoint. If generation fails on a PC, ask for the report from Settings > AI & models > Check image generation and the log (Report on the splash, or Logs).
- Engine merge (Image Studio): `inpaint`, `auto_mask`, `upscale_custom`, OOM tile retry, header-based SDXL detection added to ai/engine.py. Tested only with dev/stubs (dev/test_engine_merge.py), NOT with real weights. No UI uses them yet. Not merged: Image Studio's rembg background removal (ai/bgremove.py already covers it), its sampler list (ai/a1111.py), Apple/Intel device selection.
- NOT built: video Autopainting (no autopaint engine), A1111 restore faces, seamless tiling, ControlNet, scripts.
- NOT built: 3D model generation (needs torch and Hugging Face weights), autopainting (needs IOPaint and model weights not in the registry).
- NOT tested with real weights: SD 1.5 / SDXL txt2img and img2img (Hugging Face blocked in the build sandbox), Real-ESRGAN and LaMa through the new gate (torch not installed there), 3D generation, autopainting, LoRA.
- Not started in v1.3: ComfyUI engine, LoRA, 3D model generation, Drive backup, Server, forced stable updates, crash upload.

Verified in this sandbox (offscreen Qt, real network, real weights):
- App builds all 7 pages and the splash starts. `python /tmp/startup.py`-style check passes (see section 5).
- Model downloader: resumable, cancellable, md5-checked. Tested against GitHub: 21 MB cancel, resume, byte-identical result.
- Upscale: Real-ESRGAN x4plus (`ai/archs.py` RRDBNet) loads with strict=True and runs; Real-CUGAN up4x loads strict=True and runs. Tile overlap set to 32 px (measured seams).
- Heal: LaMa (`big-lama.pt`, JIT) downloaded with md5 and run. Masked-area PSNR vs truth 8.3 dB -> 24.7 dB; pixels outside the mask unchanged.
- Outpaint: MAT (`Places_512_FullData_G.pth`, md5 checked) run via IOPaint 1.6.0. Original region exactly preserved. Quality of generated area NOT judged yet.
Not verified:
- Text to image / image to image (diffusers path in `ai/engine.py`, `_load_sd`): code written, never run with a real checkpoint.
- PowerPaint outpaint (IOPaint path, HF snapshot): code written, never run.
- Civitai download: not built.
- Splash gating (must not close until required models installed): code in `ui/splash.py` and `ai/manager.py`, not run end to end.
- Playlist covers, gradient/combo editor (12-colour limit), Dashboard fill, language switch on all pages: code exists, not tested.

Known gaps against the owner's 10-point request:
1. Music covers: upload code exists; untested.
2. Language change must update every screen: only main frame updates now. Pages must be rebuilt on language change.
3. Dashboard: empty half of screen must be filled; category chips must look rounded (they render rounded in tests but the owner's screenshot showed sharp ones — the cause is unknown; check the running app's stylesheet on the owner's Windows build).
4. Gradient and combo upload with editable stops, max 12 colours.
5. Playlist: remove Stop button; no groups; keep list + add music + play area.
6. Models really used: upscale, heal, outpaint verified; txt2img / img2img / PowerPaint / Civitai still to test.
7. Tool icons for Upscale, heal, etc.: partly done.
8-9. UI/UX pass: no iPhone-style pill nav, no rounded icon covers, professional look.
10. Bugs, completeness, publish-ready packaging.

## 2a. Scope (owner decision, latest)
The app downloads ONLY these models: Real-ESRGAN x4plus, Real-CUGAN (upscale) and LaMa (healing brush).
MAT, PowerPaint and Stable Diffusion were removed from the registry. Autopainting, text-to-image and
image-to-image code is still in ui/tools.py but is hidden from the tool list. The Video mode is hidden
(its tools have no models). Civitai support is not needed in this version.

## 2a2. Work plan (owner request) — status
1. Splash from the design package (Splash_screen_process.zip): DONE. Layout from the reference, stage texts, sharp background at device pixel density. Not yet seen at 150% scaling.
2. Hardware detection and tiers (ai/hardware.py): DONE, tested with fake hardware. cpu = no GPU or under 4 GB VRAM; gpu_small 4–6 GB; gpu_mid 6–8 GB; gpu_large 8 GB+. Windows reads the true VRAM from the display-adapter registry. NOT yet run on a real Windows PC with an NVIDIA or AMD card.
3. Models per tier (ai/registry.py required(tier)): DONE. cpu = Real-ESRGAN + LaMa; GPU tiers add Real-CUGAN. Accelerator: CUDA for NVIDIA; DirectML for AMD/Intel on Windows (needs torch-directml, not in requirements yet); CPU otherwise. CPU models use a GPU when one exists.
4. AI & models tab: DONE. Shows the recommended tier for this PC and the manual-upload note for txt2img and img2img checkpoints.
5. Resize tab as aspect-ratio extension: DONE. ai/engine.py extend_to_ratio fills the new area with LaMa; the original pixels stay identical (verified max diff 0). Presets 1:1, 4:3, 3:4, 16:9, 9:16 and custom.
6. Adjustments lag: DONE. 800 px preview, redraw at most every 30 ms, full size only on save. One preview redraw measured at 75 ms.
7. Sidebar and page animations: DONE. The sidebar slides open and closed (240 ms); pages fade in (200 ms). Item-level animations are NOT added yet.
8. Flat 2D look: DONE. Outlines and strokes removed from panels, cards, tiles, inputs, buttons, drop areas and list selections. Separation is by fill tone only.

Open items: translations for uz, uz_cy, ja, zh, kk; DirectML package for AMD on Windows; item animations; test on real NVIDIA and AMD hardware.

## 2b. Progress log (newest first)
- Wordmark + splash (latest): see CHANGELOG. NOT run in Qt yet (written where PySide6 was unavailable). Verified: layout against the
  eight design images with `dev/check_splash_layout.py` (worst error 5 artwork units = 1.7 px), and the stage logic with a stubbed Qt.
  To check on Windows: splash text sharpness at 125/150% scaling, wordmark in the top bar (BRAND_PX in ui/main_window.py), About page.
  Design text kept as drawn, including "removal,color" (no space) in the "why" text.
- Icons (latest): pack icons without a stroke rendered black. Fixed in ui/icons.py (_recolor). Also fixed invalid SVG (duplicate attributes) that made some icons vanish. All 64 mapped icons verified: valid XML and visible.
- Splash (latest): description box is fixed-size and switches to the features text after 15 s (splash_features). Process line sits above the progress bar; the download speed sits at the right; version is shown only in the Settings dialog; license line unchanged. Stage titles were raw keys; now translated.
- Bottom bar (latest): one dark pill holds all five icons; the active item opens into a capsule with its label (per the owner's reference image). Styles: QFrame#dock and QToolButton#dockBtn in ui/theme.py.
- Upscale through the Tools page: DONE, verified with real weights (160 px -> 640 px). CPU takes ~50 s for that crop.
- Healing brush through the Tools page: DONE, verified (error inside mask 71 -> 0.7 on a 0-255 scale).
- Splash gating: DONE, verified. Stays open while a required model is missing (22 s of failures tested), closes ~4.4 s after the models are ready. Skip works.
- Playlist (step 4): DONE. Stop button removed (stop_track kept internally), track covers upload and display, no groups. Rendered and checked.
- Gradient and combo editor (step 3): DONE, tested. 12-colour cap, 2-point minimum, close stops kept, reverse, save and card render all pass.
- Dashboard (step 2): DONE. Cards overlapped; fixed by placing cards at explicit positions (QGridLayout ignored fitted heights). Quick-create tiles fill the gap. Open point: the owner's Windows screenshot showed sharp chips; they render rounded in tests. Check on Windows.
- Language switch (step 1): DONE. Every page rebuilds on language change (MainWindow._rebuild_pages), current page kept.
- Translations (step 1b): every key the code uses has an English string. Russian covers the main screens. Uzbek (Latin, Cyrillic), Japanese, Chinese, Kazakh: NOT written, these languages show English. Add their columns to ui/i18n_strings.py (EN and RU tables are the template).
- Bugs fixed: Playlist opening crashed (removed method still called); right-click handle_request was missing; splash/tools strings showed raw keys.
- Known small issues: QThread destroyed while running when the app exits during a download (add manager.cancel_all() on quit); CPU upscale is slow; Stable Diffusion/PowerPaint cannot be tested here (disk space).

## 2c. Next steps, in order
1. Translations for uz, uz_cy, ja, zh, kk (ui/i18n_strings.py), then a coverage check with /tmp/missing.py-style spy (every t() key must exist).
2. Stop downloads cleanly on app quit (ai/manager.py: cancel_all in QApplication.aboutToQuit).
3. Design pass (item 9): flat professional icon buttons, no pill-style bottom bar, no rounded icon covers. Review screenshots of every page.
4. Packaging (item 10): PyInstaller spec, pinned requirements (torch CPU wheel is the default for the installer), README for users, licence file. Confirm licences: Real-ESRGAN BSD-3, Real-CUGAN MIT, LaMa Apache-2.0.
5. Re-run every test in section 5 before publishing.

## 3. Licences (decide before publishing)
- MAT and PowerPaint are no longer downloaded, so their licences no longer apply to the app.
- PowerPaint V1: see model card on Hugging Face.
- Real-ESRGAN: BSD-3-Clause. Real-CUGAN: MIT. LaMa: Apache-2.0. Stable Diffusion 1.5: CreativeML OpenRAIL-M.

## 4. File map
- `main.py` — startup, splash flow, IPC, right-click requests.
- `core.py` — Item, Track, Library (JSON in Documents/NebulaKit), Settings, logging, colour helpers.
- `ai/registry.py` — every model: source URL, target path, md5, size, required flag, install test. Single source of truth.
- `ai/download.py` — http_download (resume, cancel, md5), extract_zip, hf_snapshot.
- `ai/archs.py` — RRDBNet (ESRGAN) and UpCunet4x (CUGAN) definitions matching the published weights.
- `ai/engine.py` — Engine: upscale, heal, outpaint, txt2img, img2img, resize. Lazy imports; `AIUnavailable` for user-facing messages.
- `ai/manager.py` — background ModelManager (QThread), one download at a time, status signals.
- `ai/runtime.py` — checks/install of Python packages, RAM and hardware summary.
- `ui/splash.py` — launch splash with stages, download list, skip, report.
- `ui/main_window.py` — shell: top bar, sidebar, pages, bottom bar, handle_request.
- `ui/pages.py` — Dashboard (LibraryPage), Libraries, Upload.
- `ui/tools.py` — Tools: Upscale, Heal, Autopaint, Resize, txt2img, img2img, Video.
- `ui/playlist.py` — music player.
- `ui/settings.py` — settings including AI & models (ModelRow).
- `ui/gradient_editor.py`, `ui/swatch.py` — gradient/combo editing and rendering.
- `ui/controls.py` — buttons, segmented control, dialogs.
- `ui/theme.py` — stylesheet (`build_qss`).
- `ui/i18n.py` — translations, 7 languages (en, ru, uz, uz_cy, ja, zh, kk).
- `ui/shell.py` — Windows HKCU right-click entries (no admin). `ui/ipc.py` — single instance.

## 5. How to check the project yourself
```
pip install -r requirements.txt
python -c "import sys; sys.path.insert(0,'.'); import main"   # imports every module
```
Offscreen tests need `QT_QPA_PLATFORM=offscreen`. In this sandbox QAudioOutput segfaults (no audio device); stub it as the test scripts do.
Model weights are downloaded by the app; they are NOT in the zip. Test weights used by the sandbox: `/tmp/models` (gone after the session; re-download from `ai/registry.py`).

## 6. Next steps, in order (see also section 2)
1. Finish language rebuild of every page (item 2).
2. Dashboard fill + chip styling check (item 3).
3. Gradient/combo upload and 12-colour limit (item 4); test the editor with QTest.
4. Playlist: remove Stop, cover upload (items 1, 5).
5. Test txt2img/img2img with SD 1.5 (`ai/engine.py`) — download SD1.5 via the app, then generate.
6. Test PowerPaint outpaint via IOPaint with the HF snapshot.
7. Civitai downloader with token setting.
8. Splash gating test: required models must block closing until installed.
9. UI pass: remove pill bottom bar look, use flat professional icon buttons, consistent spacing.
10. Packaging: PyInstaller spec, pinned requirements, README, licence file, MAT decision.

## 7. Rules for whoever continues
- Test every feature with a real run and look at a screenshot before reporting it done.
- Do not claim a model works until it has produced output from the real weights.
- Keep this file current: update section 2 after each step.
