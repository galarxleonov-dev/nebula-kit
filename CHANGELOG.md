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

## Fixed: model downloads on Windows
- Downloads failed with CERTIFICATE_VERIFY_FAILED on some PCs, so Real-ESRGAN and LaMa never installed.
  Downloads now check certificates against the certifi CA bundle, which the installer includes (`ai/download.py`, `certifi` pinned in requirements).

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
