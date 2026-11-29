"""Reads an Alight Motion scene (.xml) and summarises it: size, length, layers, text.
Media the scene references (am:... images) are not inside the XML, so they are reported as missing."""
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


def read_scene(path):
    root = ET.parse(path).getroot()
    if root.tag != "scene":
        raise ValueError("This XML is not an Alight Motion scene.")
    counts = Counter(e.tag for e in root.iter())
    texts = [t.text.strip() for t in root.iter("content") if t.text and t.text.strip()][:12]
    media = [m.get("uri", "") for m in root.iter("media")]
    total_ms = int(root.get("totalTime", "0") or 0)
    return {
        "title": root.get("title", Path(path).stem),
        "width": root.get("width", "?"),
        "height": root.get("height", "?"),
        "fps": root.get("fps", "?"),
        "duration_s": round(total_ms / 1000, 2),
        "shapes": counts.get("shape", 0),
        "text_layers": counts.get("text", 0),
        "effects": counts.get("effect", 0),
        "keyframes": counts.get("kf", 0),
        "texts": texts,
        "media_refs": len(media),
        "app": root.get("am", ""),
    }


def summary_text(info):
    lines = [
        f"Title: {info['title']}",
        f"Canvas: {info['width']} × {info['height']} · {info['fps']} fps",
        f"Length: {info['duration_s']} s",
        f"Layers: {info['shapes']} shapes · {info['text_layers']} text · {info['effects']} effects",
        f"Keyframes: {info['keyframes']}",
    ]
    if info["media_refs"]:
        lines.append(f"Media referenced: {info['media_refs']} (not included in the XML, so these must be re-added)")
    if info["texts"]:
        lines.append("Text in scene: " + " · ".join(info["texts"][:6]))
    return "\n".join(lines)
