## Engine merged with Image Studio's engine (v1.3, no version change)
- `Engine.inpaint`: repaints a masked area with a normal SD 1.x / SDXL checkpoint. "Only masked" redraws the area at the model's full size, the rest of the picture stays untouched. Dedicated 9-channel inpainting checkpoints are refused with a reason.
- `Engine.auto_mask`: selects an area by words (CLIPSeg, about 600 MB, downloaded on first use) and returns a mask.
- `Engine.upscale_custom`: upscales with any ESRGAN-family model file through `spandrel` (optional package).
- Upscaling now retries with half the tile size when the GPU runs out of memory (down to 64 px).
- SD 1.x and SDXL are told apart by the safetensors header first; the size and name rule is the fallback.
- The Tools pages do not call the new methods yet. Test: `python dev/test_engine_merge.py` (stand-ins, no real model).

# Nebula Kit beta — v1.3

## Tools
- **Text to image** and **Image to image** are now in the Laboratory list. They need a Stable Diffusion checkpoint (.safetensors) in the models folder.
- Fixed: reloading the model list crashed because the two generation pages were not in the tool list.
- **Laboratory**: the Tools page is renamed Laboratory in every language (sidebar, page title).

## Hardware
- AI & models tab keeps suggesting the model tier for this PC based on the detected GPU and VRAM (unchanged, now listed here for the release).

## Crashes
- Every uncaught exception (main thread, background thread) writes a crash report to `Documents/NebulaKit/logs/crashes/`. It holds the app version, Python version, OS and the traceback, and no personal file data.
- Reports are not sent yet: sending needs the server, which is not available in this version.

## Performance modes (planner)
- New `ai/performance.py`: eight modes from Low to Ultra GPU, plus Custom, and an automatic choice that picks the fastest mode that fits the model and PC.
- The planner checks VRAM and RAM before a job starts and says why a job cannot run. Ultra GPU never spills to RAM.
- Experimental modes (Low-Mid, High, Extreme) are never picked automatically.
- The engine checks the saved mode before a generation or upscale or healing job loads anything (`Engine._gate`).
- Settings → AI & models → Performance mode: Automatic (recommended), the eight modes, or Custom.
- Tests: `python dev/test_performance.py` and `python dev/test_engine_gate.py` (no GPU needed).

## Background removal
- New Tools page **Remove background** (U2-Net, ONNX, optional download of about 176 MB, MD5 checked). Runs on CPU, or on GPU when onnxruntime has one.
- Tested with the real U2-Net weights: the subject is opaque, the background is transparent.

## Hardware detection
- Integrated graphics (Intel UHD/Iris, AMD Radeon Graphics on Ryzen APUs) are recognised and never picked as the dedicated GPU.
- NPUs are found through Windows compute accelerator devices (Intel AI Boost, Ryzen AI, Qualcomm Hexagon) and Linux accel devices.
- Tests: `python dev/test_hardware_detect.py`.

## LoRA (engine only)
- txt2img and img2img accept LoRA files (weight per file). The Tools page does not have a LoRA picker yet, and LoRA is not tested with real files.

## AI model catalog and choices
- New `ai/catalog.py` lists every model: task, hardware rank (A high, B mid, C low), size, quality, speed, licence and requirements. `MODELS.md` is generated from it.
- Background removal has three models: U2-Net Light, U2-Net and ISNet general use. The user chooses one in Settings → AI & models; the Tools page uses that choice.
- The default is chosen from the PC's rank and the free disk space. The default background model is downloaded with the first-launch models.
- Models with non-commercial licences are never a default.

## Changes in this build (r2)
- Laboratory icon (flask) replaces the old tools icon. Sidebar toggle is a menu button; the logo is no longer a button.
- Help center moved from the top bar to the bottom of the sidebar.
- Background model selector moved from Settings to the Remove background tool.
- Healing brush shows its model (LaMa).
- Colour correction: eight presets (Original, Warm, Cool, Vivid, Soft fade, Cinematic, High contrast, Black & white).
- Sidebar section label is translated.
- Removed an unused variable in the SD loader.
- Translation audit: English and Russian complete; Uzbek, Japanese and Chinese about 12% translated.

## Changes in this build (r3)
- Every AI tab shows a model loader: Upscale (its picker), Healing brush, Autopainting (new), Remove background, Video remove background, Video upscale, and the checkpoint pickers for text and image to image.
- Export: every AI result can be saved as JPEG, PNG, WebP, HEIC, TIFF or BMP. Several formats can be chosen at once. JPEG and BMP flatten transparency onto white.
- Image files: JPE, JPEG, JFIF, PNG, APNG, WebP, BMP, DIB, GIF, TIFF and AVIF open in every tool. EXIF rotation from phone photos is applied.
- Video tools: Remove background and Upscale, selected with the Image/Video switch. Export: H.264 or H.265 in MP4 or MOV. Transparent output: WebM (VP9) or MOV (ProRes 4444).
- Upload: only .safetensors is checked and filed (SD 1.5, SD 1.5 inpainting, SDXL, LoRA). .pth, .pt and .bin are converted with torch.load(weights_only=True) when PyTorch is installed; without PyTorch they are refused with a reason. .ckpt is refused.
- Engine: Autopainting has no working engine path yet, so its tab stays hidden.
- Engine fix: the upscale docstring again sits directly under the signature.
- Tests: dev/test_formats.py, dev/test_checkpoints.py, dev/test_export.py, dev/test_video_tools.py, dev/test_tabs.py.

## Milestone 1 (r4)
- Logo removed from the top bar; the menu button stays.
- Video upscale: 2×, 3× and 4× choice. Output size and engine scale verified with a stub engine.
- Export screens in the CapCut style: progress screen with cancel (video), finished screen with preview, file details, Show in folder, Copy path and Done. Used for video and for image exports.
- Upload music dialog redesigned: cover and file card at the top, required fields first, details in two columns.
- Find music on this PC: scans Music, Downloads and Desktop, lists new audio files, and adds the chosen ones as linked tracks. Files are not copied; deleting a linked track never deletes the original. Titles and artists come from 'Artist - Title' file names.
- Uzbek and Uzbek Cyrillic: NOT complete (Latin 88/424, Cyrillic 55/424 strings). 12 splash keys still missing in Uzbek.
- Autopainting: its loader is there; no engine or model yet.

## Milestone 1.1 (r5): languages
- Five interface languages are complete: English, Russian, Uzbek (Latin), Uzbek (Cyrillic) and Japanese, plus Chinese. Every string used in the code has text in each language (326 keys, checked by dev/test_languages.py).
- Uzbek Cyrillic is produced by a fixed transliterator (ui/translit.py) from the Uzbek Latin text. Brand names and technical terms stay in Latin.
- Kazakh has been removed from the language picker: it was 33 of 424 strings translated and was not requested.
- Translations that were hard-coded in English are now translated: sidebar labels, search placeholders, file dialog filters, the logs window buttons and the shortcut hint.
- The file dialog filters and search placeholders follow the language chosen in Settings.
- Native-speaker review is still recommended for Uzbek, Japanese and Chinese. Translations were written without a native reviewer.

## Milestone 2 (r6)
- Laboratory is now AI tools, with a tools icon in the same style as the others.
- Notifications are Nebula's own: a frameless toast drawn by the app, with its own sound (assets/sfx/notify.wav). Windows tray balloons are gone.
- The toast is not shown while you are on the Playlist tab with Nebula Kit in front. It is shown when you have left the app (the window is in the background or minimised) and when a new track starts; also when you are in another tab.
- Window and message titles no longer add the application name. The application display name is no longer set in main.py.
- Upscale: 'Use two models' runs two upscale models and blends the results. Weight sets how much the first model counts; Blend mode is Weighted average or Detail from the stronger model.
- Video tools: Edit section with start and end time (mm:ss), rotate (0, 90, 180, 270) and speed (0.5x to 2x; audio follows the speed), plus colour correction presets applied to every frame.
- Update check before the splash: when a newer GitHub release exists (set UPDATE_REPO in ui/updater.py), an 'Update required' screen offers Update (downloads the file and opens it) and Exit. Offline or no repo set: the app opens normally.
- Not done: default text-to-image and image-to-image models downloaded on the splash (needs verified download links); healing and autopainting in video; the UI/UX audit; advanced parameters for AI models.

## Milestone 3 (r7)
- Export: HEIC is disabled with a reason when pillow-heif is missing; every export failure now shows its reason. The splash now installs onnxruntime, imageio-ffmpeg, pillow-heif and compel when they are missing (they were not in the package check before, so background removal, video and HEIC could fail on a fresh PC).
- Updates: the check points at galarxleonov-dev/nebula-kit and reads all releases (pre-releases count, drafts do not).
- Titles: every window, dialog and message box has a blank title (Qt adds the application name to titles otherwise).
- Upscale: type Single, Dual, Triple or Quad. Model rows appear only for the chosen type; each model has its own weight; blend is weighted average or detail from the stronger model.
- Video tabs: Upscale, Remove background, Healing brush, Color correction (8 sliders and presets, live preview) and Video editing (trim, rotate, speed; H.264 or H.265 in MP4 or MOV). Times accept mm:ss, h:mm:ss, decimals and seconds. Fixed: fractional times were silently ignored.
- Text and image to image: A1111 settings (prompt, negative prompt, 14 samplers, schedule type, steps, CFG scale, seed, size, batch count and size, clip skip, denoising strength, hires fix), prompt weights, LoRA rows and <lora:name:weight> tags, 'Paste A1111 settings', and the A1111 'parameters' text written into PNG files.
- Default image model: epiCRealism (Civitai model 25694). Downloaded on the splash when the PC has a dedicated GPU with 4 GB, 8 GB RAM and free disk. The link and SHA-256 come from Civitai's API when the download starts. The API key is sent only to civitai.com and huggingface.co.
- Removed buttons that did nothing: Drive and Server (sidebar, scope tabs, upload dialog), Account, Sign up.
- Design: empty preview for generation uses a picture icon, not a paperclip; themed checkboxes; flat number fields; clean dropdown arrows; 'Options' heading instead of a repeated title; compact model rows.
- Audit: no file or asset from the original uploads is missing; only five names were removed, all on purpose.

## Milestone 4 (r8)
- Restored the buttons that show 'Not available in this version!': Local / Drive / Server tabs (Dashboard and Libraries), Drive and Server in the sidebar with the Connections heading and the Local · Connected line, the Account button in the bottom bar, the Sign up link on the splash, and the 'Drive / Server not available' note in the upload dialog. Their labels follow the language.
- Image generation: the performance mode now decides how the model is loaded (GPU in fp16, offload to RAM, or CPU in fp32) and memory saving (attention and VAE slicing) is switched on for GPUs with 6 GB or less. Before, the mode only blocked or allowed the job and the model was always put fully on the GPU, which could run out of memory on 4 GB cards.
- Failures while generating now give plain messages: not enough GPU memory, mismatched AI packages (with the pip command), no internet for the model configuration, damaged checkpoint, wrong model type. The log gets one line with package versions and the GPU.
- The hires fix no longer reloads the model; a seeded generator falls back to the CPU where the device has none.
- New: Settings > AI & models > Check image generation. Lists PyTorch, GPU, diffusers, huggingface_hub, transformers, peft, accelerate, compel, checkpoints, LoRA files and whether the performance mode allows the job, with the exact command for each problem and a Copy report button.
- Tests: dev/test_engine_generate.py and dev/test_generate_ui.py run the generation path against strict stand-ins for PyTorch, diffusers and compel (dev/stubs). They check Nebula Kit's code, not a real model.

## Not in this version
- ComfyUI engine, LoRA support, 3D model generation, Google Drive support and backup, Server, forced updates for stable releases. The Drive and Server scopes still show "Not available in this version!".

# Nebula Kit beta — v1.2

## Launch splash
- About 12% smaller (1120 x 373), text still legible.
- The big paragraphs now change on a timer, not on download/install steps: each paragraph stays 6 s, then the next one comes.
  The list plays twice, then the last paragraph stays until the app opens (`PARA_MS`, `PARA_LOOPS` in `ui/splash.py`).

## Inputs and buttons
- Inputs, search, drop areas, combo boxes and secondary buttons have a 1 px outline; focus and hover turn the outline violet.

## Top bar and sidebar
- The search bar sits exactly at the centre of the top bar (logo on the left, Help and Settings on the right).
- Help button (info icon) opens the Help center: https://t.me/Galarx
- The sidebar is an overlay: it slides over the page and never changes the page size. It closes when you click anywhere
  else (the click still works), when you press Escape, or when you pick an item in it.

## Popups
- "Not available in this version!" has a Learn more button that opens https://t.me/Galarx

## Resize (aspect-ratio extension)
- Ratio tiles with canvas icons: 1:1, 3:4, 4:5, 16:9, 1:2 (Custom: enter any W:H).
- Vertical / Horizontal switches the preset orientation.
- Picture position (3 x 3 grid) and picture size (20-100%) inside the new canvas.
- The live preview shows the exact result; the engine uses the same layout (`ai/engine.py` extend_layout, extend_canvas).

## Logs and crashes
- Every line is written to disk immediately (nothing is lost on a crash).
- Uncaught exceptions in the main thread, in background threads and in Qt slots are written to the log with a traceback.
- Qt warnings are written to the log.
- The log records start, quit, sidebar and popup actions, and help opens.
- Downloads are cancelled cleanly when the app quits.

# Nebula Kit beta — v1.1 (wordmark and splash update)

## Wordmark
- "Nebula Kit beta" is now one wordmark everywhere: Neuroxa, colour #E3D9FC, "beta" a quarter of the title size at the top right
  (measured from untitled.jpg). `ui/brand.py` draws it (splash, top bar on every page including the dashboard, Settings > About,
  Downloads dialog). Window titles and message boxes stay plain text because the OS draws them.

## Splash
- Rebuilt from the design package (Splash_screen_process.zip). Layout, sizes and colours come from `ui/splash_layout.py`
  (artwork units, 3 per logical pixel). No extra shade over the background. Bar fill #5600FF, track #060608.
- The description changes with the stage (five texts from the images; "Created by" / "Those were all for you!" lines included).
- Stage order now follows the design percentages: check, checked, updates, download, install, core, interface, preparing.
- Percent is shown as in the images: "4,1% done", "92% done"; during download "3,1 Mbps/ 7,2% done".
- Russian translations of the new texts added; other languages show English until translated.
- `dev/check_splash_layout.py <design folder>` compares the layout with the design images (Pillow only).

# Nebula Kit beta — v1.1

## Tools tab
- **X button** (top right of every loaded image) removes the uploaded image and any result, and stops work still running on it.
- **Zoom**: − / % / + buttons (bottom right; click the % to fit to window), **Ctrl + wheel** zooms around the cursor.
- **Pan**: **Shift + wheel** scrolls side to side; the plain wheel scrolls up/down once zoomed in; middle-button drag pans;
  left-button drag pans too (except in the Heal brush, where the left button paints).
- **Upscale**: **Before / Compare / After** buttons appear when a result exists. Compare is the split view with the draggable divider.
- Enlarged pixels are drawn sharp above 2x; only the visible part is drawn, so deep zoom stays fast.

## Icons
- The supplied icon pack is now the app's icon set (`assets/icons_nk`, outline versions; `name_1.svg` = the pack's "name (1).svg").
- Icons the pack lacked were drawn in the same style (white, 1.5 px round strokes, 24 px grid): upload, edit, close, copy,
  trash, folder, file, check, plus, minus, link, refresh, key, info, terminal, code, attachment, headphones, play, pause,
  skip-back, skip-forward, video, disk, zoom-in, zoom-out.
- The older pack (`assets/icons`) stays only as a last-resort fallback.

## Name and version
- The app is now **Nebula Kit beta**, version **v1.1** (window title, top bar, splash, About, sidebar). Set in `core.py`
  (`APP_NAME`, `APP_VERSION`). The data folder stays `Documents/NebulaKit`, so nothing is lost on upgrade.

## Sound
- `assets/sfx/first_launch.mp3` plays the first time Nebula Kit opens (when `Documents/NebulaKit/first_run.done` does not exist yet;
  delete that file to hear it again).
- `assets/sfx/not_available.mp3` plays with every "Not available in this version!" popup.
- Settings → General → **Sound effects** turns both off. No sound (and no error) if Qt Multimedia is missing.
