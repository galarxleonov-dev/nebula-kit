import re
# Uzbek Latin -> Cyrillic. Digraphs first, then letters; apostrophes map to ў/ғ or are dropped.
PROTECT = ["Nebula Kit", "Hangar", "GPU", "PSD", "XML", "Drive", "Server", "Telegram", "GNU GPL v3", "GNU",
           "Century Gothic", "Galarx Leonov", "Galarx", "Leonov", "Python", "pip", "requirements.txt", "Stable Diffusion",
           "SDXL", "LoRA", "AI", "Mbit/s", "MB", "GB", "VRAM", "OK", "Ctrl", "Shift", "Esc", "Delete", "F11", "Ctrl+K",
           ".nkp", ".safetensors", ".ckpt", ".pth", ".pt", ".onnx", ".bin", "hex", "prompt", "guidance", "negative prompt",
           "checkpoint", "mm:ss", "mm", "Explorer", "beta", "v1.3", "Windows", "Hz", "px", "PSD", "XML", "Ctrl K",
           "Mbps", "Telegram", "NKP", "NKT", "Pro", "Lora", "Seed", "seed", "Mbit", "https", "gnu", "gpl", "GPL"]
DIG = [("o'", "ў"), ("g'", "ғ"), ("O'", "Ў"), ("G'", "Ғ"), ("sh", "ш"), ("Sh", "Ш"), ("SH", "Ш"),
       ("ch", "ч"), ("Ch", "Ч"), ("CH", "Ч"), ("ng", "нг"), ("Ng", "Нг"), ("NG", "НГ"),
       ("yo", "ё"), ("Yo", "Ё"), ("YO", "Ё"), ("yu", "ю"), ("Yu", "Ю"), ("YU", "Ю"),
       ("ya", "я"), ("Ya", "Я"), ("YA", "Я"), ("ye", "е"), ("Ye", "Е"), ("YE", "Е")]
ONE = {"a": "а", "b": "б", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж", "k": "к",
       "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р", "s": "с", "t": "т", "u": "у",
       "v": "в", "x": "х", "y": "й", "z": "з", "c": "к",
       "A": "А", "B": "Б", "D": "Д", "E": "Е", "F": "Ф", "G": "Г", "H": "Ҳ", "I": "И", "J": "Ж", "K": "К",
       "L": "Л", "M": "М", "N": "Н", "O": "О", "P": "П", "Q": "Қ", "R": "Р", "S": "С", "T": "Т", "U": "У",
       "V": "В", "X": "Х", "Y": "Й", "Z": "З", "C": "К"}

def to_cyr(text):
    # protect brand names, placeholders and technical tokens
    slots = {}
    def hold(m):
        key = f"\u0001{len(slots)}\u0002"
        slots[key] = m.group(0)
        return key
    out = re.sub(r"\{\w+\}|<[^>]+>|https?://\S+", hold, text)
    for p in sorted(PROTECT, key=len, reverse=True):
        out = re.sub(r"(?<![\w])" + re.escape(p) + r"(?![\w])", lambda m: hold(m), out)
    for latin, cyr in DIG:
        out = out.replace(latin, cyr)
    out = "".join(ONE.get(ch, ch) for ch in out)
    out = out.replace("'", "").replace("’", "")
    for key, val in slots.items():
        out = out.replace(key, val)
    return out

if __name__ == "__main__":
    tests = ["Muallif ismi", "Nebula Kit beta versiyasi v1.3", "Chap", "O'ng tugma menyusi",
             "“{name}” o'chirilsinmi?", "Saqlandi: {path}", "Yordam markazi: Telegram'dagi yordam",
             "Hangar'ga ko'chirish", "Ctrl+K qidiruv · F11 to'liq ekran", "Yangilanishlar tekshirilmoqda… Bu bir lahza oladi."]
    for s in tests:
        print(s, "=>", to_cyr(s))
