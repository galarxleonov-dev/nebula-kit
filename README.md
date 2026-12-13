# Nebula Kit beta (v1.3)

Free, open-source toolkit for freelancers who work with design materials: colors, gradients, combos, templates,
brushes, plus local AI image tools (upscale, healing brush, aspect-ratio extension). Windows first.

**Beta.** Some features are not finished. Report problems with the log file (see below) and the Help center.

- Help center and updates: https://t.me/Galarx
- Created by Galarx Leonov (Galarx Design)

## Run from source

    python -m pip install -r requirements.txt
    python main.py

Python 3.12 is recommended. The first launch downloads the AI models that match your hardware
(Real-ESRGAN, Real-CUGAN on GPU tiers, LaMa for the healing brush). The splash waits until they are installed.

## Where things are stored

- Data, settings and models: `Documents/NebulaKit` (`settings.json`, `library.json`, `models/`).
- Logs: `Documents/NebulaKit/logs/nebula.log`. Settings → Report, or the splash's Report link, shows them and can export a copy.

## Project layout

- `main.py`: entry point, splash flow, right-click requests.
- `core.py`: data model, library storage, settings, logging.
- `ai/`: model registry (`registry.py`), downloads (`download.py`, `manager.py`), hardware tiers (`hardware.py`), engine (`engine.py`).
- `ui/`: pages (`pages.py`, `tools.py`, `playlist.py`, `settings.py`), main window and sidebar (`main_window.py`),
  splash (`splash.py`, `splash_layout.py`), theme (`theme.py`), translations (`i18n.py`, `i18n_strings.py`).
- `assets/`: icons, fonts, sounds, logos.
- `HANDOFF.md`: current status, known gaps and next steps for developers. `CHANGELOG.md`: version history.

## Not in this version

- Drive and Server connections, and Account (they show "Not available in this version!").
- Manual model upload for autopainting, and the tiered upscale model list.
- Video tools.

## License

To be decided before the stable release (the splash currently shows GPL-3.0). Model licences: Real-ESRGAN BSD-3-Clause,
Real-CUGAN MIT, LaMa Apache-2.0.
