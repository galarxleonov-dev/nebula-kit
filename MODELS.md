# Nebula Kit AI models

Generated from `ai/catalog.py` by `dev/make_models_doc.py`. Edit the catalog, then run the script again.

## Ranks

- **A · high (GPU 8 GB+)**
- **B · mid (GPU 4–8 GB)**
- **C · low (CPU, or GPU under 4 GB)**

A model is listed under every rank it runs on. The default for a task is chosen from the rank of your PC and the free disk space (see `ai/catalog.py`). You can change any choice in Settings → AI & models.

## Background removal

| Model | Rank | Size | Quality | Speed | Licence | Requirements | Status | Note |
|---|---|---|---|---|---|---|---|---|
| U2-Net Light | C | 5 MB | 2/5 | 5/5 | Apache-2.0 | Any PC, about 0.5 GB RAM | verified | Fastest and smallest. Rough edges on fine hair. |
| U2-Net | C, B | 176 MB | 3/5 | 3/5 | Apache-2.0 | Any PC, about 1 GB RAM | verified | Good general choice on CPU. |
| ISNet general use | B, A | 179 MB | 4/5 | 4/5 | Apache-2.0 | GPU with 4 GB VRAM recommended (slow on CPU) | verified | Best edges of the background models. |

## Upscale

| Model | Rank | Size | Quality | Speed | Licence | Requirements | Status | Note |
|---|---|---|---|---|---|---|---|---|
| Real-ESRGAN x4plus | C, B, A | 64 MB | 4/5 | 3/5 | BSD-3-Clause | Any PC with PyTorch; GPU makes it fast | verified | Photos and general images, 4x. |
| Real-CUGAN | B, A | 54 MB | 4/5 | 4/5 | MIT | GPU with 4 GB VRAM | verified | Anime and illustration, 4x. |

## Healing brush

| Model | Rank | Size | Quality | Speed | Licence | Requirements | Status | Note |
|---|---|---|---|---|---|---|---|---|
| LaMa | C, B, A | 206 MB | 4/5 | 3/5 | Apache-2.0 | Any PC with PyTorch; GPU makes it fast | verified | Removes objects and blemishes; also used to fill extended canvas. |

## Autopainting (fill)

| Model | Rank | Size | Quality | Speed | Licence | Requirements | Status | Note |
|---|---|---|---|---|---|---|---|---|
| Stable Diffusion 1.5 inpainting | B, A | ≈2300 MB | 4/5 | 2/5 | CreativeML OpenRAIL-M | GPU with 4 GB VRAM | not tested here | Paints new content from a prompt. Not tested in this build. |

## Text to image

| Model | Rank | Size | Quality | Speed | Licence | Requirements | Status | Note |
|---|---|---|---|---|---|---|---|---|
| epiCRealism | B, A | ≈2100 MB | 4/5 | 3/5 | see the model page on Civitai | Dedicated GPU with 4 GB VRAM, 8 GB RAM | not tested here | Default image model. Realistic photos from Stable Diffusion 1.5. Downloaded from Civitai when this PC qualifies. |
| Stable Diffusion 1.5 | B, A | ≈2100 MB | 3/5 | 3/5 | CreativeML OpenRAIL-M | GPU with 4 GB VRAM (SD 1.5 runs at 512 px) | not tested here | Should run on a 4 GB GPU at 512 px. Not tested with real weights in this build. |
| SDXL 1.0 base | A | ≈6900 MB | 5/5 | 2/5 | OpenRAIL++-M | GPU with 8 GB VRAM | not tested here | Best quality here. Does not fit a 4 GB GPU; the planner falls back to CPU and RAM. |
| SD Turbo | B, A | ≈2500 MB | 3/5 | 5/5 | SD-Turbo research licence | GPU with 4 GB VRAM | not tested here, non-commercial | Very fast, few steps. Non-commercial licence, so it is never a default. |

## 3D model

| Model | Rank | Size | Quality | Speed | Licence | Requirements | Status | Note |
|---|---|---|---|---|---|---|---|---|
| TripoSR | B, A | ≈1700 MB | 3/5 | 3/5 | MIT | GPU with 6 GB VRAM | planned (not built) | Image to 3D model. Not built yet. |

