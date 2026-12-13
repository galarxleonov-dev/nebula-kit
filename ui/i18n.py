"""Interface translations. Codes: en, ru, uz (Latin), uz_cy (Cyrillic), ja, zh, kk.
t(key) returns the text for the current language, falling back to English."""
LANG_CODES = {
    "English": "en",
    "Русский": "ru",
    "O'zbekcha (Lotin)": "uz",
    "Ўзбекча (Кирилл)": "uz_cy",
    "日本語": "ja",
    "中文": "zh",
}
LANGUAGE_NAMES = list(LANG_CODES.keys())
_current = "en"

STRINGS = {
    "my_library": {"en": "My Library", "ru": "Моя библиотека", "uz": "Mening kutubxonam", "uz_cy": "Менинг кутубхонам", "ja": "マイライブラリ", "zh": "我的库", "kk": "Менің кітапханам"},
    "libraries": {"en": "Libraries", "ru": "Библиотеки", "uz": "Kutubxonalar", "uz_cy": "Кутубхоналар", "ja": "ライブラリ", "zh": "库", "kk": "Кітапханалар"},
    "hangar": {"en": "Hangar", "ru": "Ангар", "uz": "Angar", "uz_cy": "Ангар", "ja": "ハンガー", "zh": "机库", "kk": "Ангар"},
    "connections": {"en": "CONNECTIONS", "ru": "ПОДКЛЮЧЕНИЯ", "uz": "ULANISHLAR", "uz_cy": "УЛАНИШЛАР", "ja": "接続", "zh": "连接", "kk": "ҚОСЫЛЫМДАР"},
    "connected": {"en": "Connected", "ru": "Подключено", "uz": "Ulangan", "uz_cy": "Уланган", "ja": "接続済み", "zh": "已连接", "kk": "Қосылған"},
    "connect": {"en": "Connect", "ru": "Подключить", "uz": "Ulash", "uz_cy": "Улаш", "ja": "接続", "zh": "连接", "kk": "Қосу"},
    "search_assets": {"en": "Search colors, files, text", "ru": "Поиск цветов, файлов, текста", "uz": "Ranglar, fayllar, matnni qidirish", "uz_cy": "Ранглар, файллар, матнни қидириш", "ja": "色、ファイル、テキストを検索", "zh": "搜索颜色、文件、文本", "kk": "Түстер, файлдар, мәтінді іздеу"},
    "search_music": {"en": "Search music by title, author, album", "ru": "Поиск музыки по названию, автору, альбому", "uz": "Musiqani nomi, muallifi, albomi bo'yicha qidirish", "uz_cy": "Мусиқани номи, муаллифи, альбоми бўйича қидириш", "ja": "曲名、アーティスト、アルバムで検索", "zh": "按曲名、作者、专辑搜索", "kk": "Әнді атауы, авторы, альбомы бойынша іздеу"},
    "dashboard": {"en": "Dashboard", "ru": "Панель", "uz": "Boshqaruv paneli", "uz_cy": "Бошқарув панели", "ja": "ダッシュボード", "zh": "仪表盘", "kk": "Басқару тақтасы"},
    "tools": {"en": "Laboratory", "ru": "Лаборатория", "uz": "Laboratoriya", "uz_cy": "Лаборатория", "ja": "ラボ", "zh": "实验室", "kk": "Зертхана"},
    "upload": {"en": "Upload", "ru": "Загрузка", "uz": "Yuklash", "uz_cy": "Юклаш", "ja": "アップロード", "zh": "上传", "kk": "Жүктеу"},
    "account": {"en": "Account", "ru": "Аккаунт", "uz": "Hisob", "uz_cy": "Ҳисоб", "ja": "アカウント", "zh": "账户", "kk": "Есепжазба"},
    "playlist": {"en": "Playlist", "ru": "Плейлист", "uz": "Ijro ro'yxati", "uz_cy": "Ижро рўйхати", "ja": "プレイリスト", "zh": "播放列表", "kk": "Ойнату тізімі"},
    "settings": {"en": "Settings", "ru": "Настройки", "uz": "Sozlamalar", "uz_cy": "Созламалар", "ja": "設定", "zh": "设置", "kk": "Параметрлер"},
    "local": {"en": "Local", "ru": "Локально", "uz": "Mahalliy", "uz_cy": "Маҳаллий", "ja": "ローカル", "zh": "本地", "kk": "Жергілікті"},
    "add_tab": {"en": "+ Add tab", "ru": "+ Вкладка", "uz": "+ Tab qo'shish", "uz_cy": "+ Табга қўшиш", "ja": "+ タブ追加", "zh": "+ 添加标签", "kk": "+ Қойынды қосу"},
    "size": {"en": "Size", "ru": "Размер", "uz": "Hajm", "uz_cy": "Ҳажм", "ja": "サイズ", "zh": "大小", "kk": "Өлшем"},
    "upload_first": {"en": "Upload first item", "ru": "Загрузить первый элемент", "uz": "Birinchi elementni yuklash", "uz_cy": "Биринчи элементни юклаш", "ja": "最初の項目をアップロード", "zh": "上传第一个项目", "kk": "Алғашқы элементті жүктеу"},
    "select": {"en": "Select", "ru": "Выбрать", "uz": "Tanlash", "uz_cy": "Танлаш", "ja": "選択", "zh": "选择", "kk": "Таңдау"},
    "delete": {"en": "Delete", "ru": "Удалить", "uz": "O'chirish", "uz_cy": "Ўчириш", "ja": "削除", "zh": "删除", "kk": "Жою"},
    "cancel": {"en": "Cancel", "ru": "Отмена", "uz": "Bekor qilish", "uz_cy": "Бекор қилиш", "ja": "キャンセル", "zh": "取消", "kk": "Болдырмау"},
    "selected_n": {"en": "{n} selected", "ru": "Выбрано: {n}", "uz": "{n} ta tanlandi", "uz_cy": "{n} та танланди", "ja": "{n} 件選択", "zh": "已选择 {n} 项", "kk": "{n} таңдалды"},
    "add_music": {"en": "Add music", "ru": "Добавить музыку", "uz": "Musiqa qo'shish", "uz_cy": "Мусиқа қўшиш", "ja": "音楽を追加", "zh": "添加音乐", "kk": "Музыка қосу"},
    "hide_list": {"en": "Hide list", "ru": "Скрыть список", "uz": "Ro'yxatni yashirish", "uz_cy": "Рўйхатни яшириш", "ja": "リストを隠す", "zh": "隐藏列表", "kk": "Тізімді жасыру"},
    "show_list": {"en": "Show list", "ru": "Показать список", "uz": "Ro'yxatni ko'rsatish", "uz_cy": "Рўйхатни кўрсатиш", "ja": "リストを表示", "zh": "显示列表", "kk": "Тізімді көрсету"},
    "language": {"en": "Language", "ru": "Язык", "uz": "Til", "uz_cy": "Тил", "ja": "言語", "zh": "语言", "kk": "Тіл"},
    "font": {"en": "Font", "ru": "Шрифт", "uz": "Shrift", "uz_cy": "Шрифт", "ja": "フォント", "zh": "字体", "kk": "Қаріп"},
    "text_size": {"en": "Text size", "ru": "Размер текста", "uz": "Matn hajmi", "uz_cy": "Матн ҳажми", "ja": "文字サイズ", "zh": "文字大小", "kk": "Мәтін өлшемі"},
    "sign_up": {"en": "Sign up", "ru": "Регистрация", "uz": "Ro'yxatdan o'tish", "uz_cy": "Рўйхатдан ўтиш", "ja": "新規登録", "zh": "注册", "kk": "Тіркелу"},
    "report": {"en": "Report", "ru": "Отчёт", "uz": "Hisobot", "uz_cy": "Ҳисобот", "ja": "レポート", "zh": "报告", "kk": "Есеп"},
    "hangar_add": {"en": "Add files", "ru": "Добавить файлы", "uz": "Fayllar qo'shish", "uz_cy": "Файллар қўшиш", "ja": "ファイルを追加", "zh": "添加文件", "kk": "Файл қосу"},
    "hangar_empty": {"en": "Hangar is empty. Add files, or send them here from the right-click menu.", "ru": "Ангар пуст. Добавьте файлы или отправьте их сюда через меню правой кнопки.", "uz": "Angar bo'sh. Fayllar qo'shing yoki o'ng tugma menyusidan yuboring.", "uz_cy": "Ангар бўш. Файллар қўшинг ёки ўнг тугма менюсидан юборинг.", "ja": "ハンガーは空です。ファイルを追加するか、右クリックメニューから送ってください。", "zh": "机库为空。添加文件，或通过右键菜单发送到这里。", "kk": "Ангар бос. Файл қосыңыз немесе тінтуірдің оң жақ мәзірінен жіберіңіз."},
    "language_note": {"en": "Language applies to the main screens. Some text stays in English until it is translated.", "ru": "Язык применяется к основным экранам. Часть текста останется на английском, пока не будет переведена.", "uz": "Til asosiy ekranlarga qo'llanadi. Ba'zi matnlar tarjima qilinmaguncha inglizcha qoladi.", "uz_cy": "Тил асосий экранларга қўлланади. Баъзи матнлар таржима қилинмагунча инглизча қолади.", "ja": "言語はメイン画面に適用されます。一部のテキストは翻訳されるまで英語のままです。", "zh": "语言设置适用于主要界面。部分文字翻译完成前仍为英文。", "kk": "Тіл негізгі экрандарға қолданылады. Кейбір мәтіндер аударылғанға дейін ағылшынша қалады."},
}


def set_language(code):
    global _current
    _current = code if code in set(LANG_CODES.values()) else "en"


def current():
    return _current


def t(key, **kwargs):
    entry = STRINGS.get(key, {})
    text = entry.get(_current) or entry.get("en") or key
    return text.format(**kwargs) if kwargs else text


# ---- second half of the table (see i18n_strings.py). Missing translations fall back to English.
from ui.i18n_strings import EN as _EN, RU as _RU  # noqa: E402

for _k, _text in _EN.items():
    STRINGS.setdefault(_k, {})
    STRINGS[_k].setdefault("en", _text)
for _k, _text in _RU.items():
    STRINGS.setdefault(_k, {})["ru"] = _text

from ui.i18n_extra import EXTRA as _EXTRA  # noqa: E402
for _k, _langs in _EXTRA.items():
    STRINGS.setdefault(_k, {}).update(_langs)
def _load_locales():
    """Translation files in ui/locales/*.json: one file per language code. Keys already set are kept."""
    import json
    from pathlib import Path
    for path in sorted((Path(__file__).parent / "locales").glob("*.json")):
        for key, text in json.loads(path.read_text(encoding="utf-8")).items():
            STRINGS.setdefault(key, {}).setdefault(path.stem, text)


_load_locales()


def _fill_cyrillic():
    """Any key with Uzbek Latin text but no Uzbek Cyrillic text gets it from the transliterator."""
    from ui.translit import to_cyr
    for langs in STRINGS.values():
        if langs.get("uz") and not langs.get("uz_cy"):
            langs["uz_cy"] = to_cyr(langs["uz"])


_fill_cyrillic()


def model_note(model_id, fallback=""):
    """Translated one-line description for a model id such as 'realesrgan_x4plus' or 'sd15'."""
    key = "model_note_" + model_id.split("_")[0]
    entry = STRINGS.get(key, {})
    return entry.get(_current) or entry.get("en") or fallback


_BUILTIN = {"All": "all", "Colors": "colors", "Templates": "templates", "Brushes": "brushes",
            "Palettes": "palettes", "Gradients": "gradients", "Combos": "combos",
            "Drive": "drive", "Server": "server", "Local": "local_tab"}


def name_t(name):
    """Translate a built-in tab/category/connection name; user-created names are returned unchanged."""
    key = _BUILTIN.get(name)
    return t(key) if key else name
