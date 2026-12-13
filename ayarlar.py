"""Ayarların okunup yazılması, diller ve hazır alt yazı stilleri."""
import json
import os
import sys
from pathlib import Path

# exe olarak çalışırken ayarlar ve modeller kullanıcı klasöründe (exe nereye indirilirse indirilsin),
# yazı tipi ve simge paketin içinde
if getattr(sys, "frozen", False):
    KOK = Path(os.environ["LOCALAPPDATA"]) / "Ceviriyorum"
    KOK.mkdir(parents=True, exist_ok=True)
    KAYNAKLAR = Path(sys._MEIPASS)
else:
    KOK = KAYNAKLAR = Path(__file__).resolve().parent
AYAR_DOSYASI = KOK / "ayarlar.json"

# kod -> görünen ad
DILLER = {
    "tr": "Türkçe",
    "en": "English",
    "ar": "العربية",
    "fr": "Français",
    "de": "Deutsch",
    "es": "Español",
    "it": "Italiano",
    "pt": "Português",
    "nl": "Nederlands",
    "ru": "Русский",
    "az": "Azərbaycanca",
    "fa": "فارسی",
    "ur": "اردو",
    "id": "Indonesia",
    "zh": "中文",
    "ja": "日本語",
    "ko": "한국어",
}
SAGDAN_SOLA = {"ar", "fa", "ur"}

VARSAYILAN_STIL = {
    "yazi_tipi": "Kanit",
    "boyut": 44,
    "kalin": False,
    "italik": False,
    "yazi_rengi": "#ffffff",
    "kaynak_rengi": "#9fb0c8",
    "kontur_rengi": "#000000",
    "kontur": 3,
    "golge": True,
    "zemin_rengi": "#000000",
    "zemin_opakligi": 60,
    "kose": 14,
    "hizalama": "orta",
    "satir": 2,
}

HAZIR_STILLER = {
    "Klasik": {},
    "Sinema": {"yazi_tipi": "Noto Sans", "kalin": True, "yazi_rengi": "#ffd84d",
               "kontur": 5, "zemin_opakligi": 0},
    "Sade": {"yazi_tipi": "Noto Sans", "boyut": 38, "kontur": 0, "golge": False,
             "zemin_opakligi": 82, "kose": 4},
    "Yayın": {"yazi_tipi": "Oswald", "boyut": 48, "kontur": 0,
              "zemin_rengi": "#05a335", "zemin_opakligi": 92, "kose": 8},
    "Açık": {"yazi_rengi": "#111827", "kaynak_rengi": "#4b5563", "kontur": 0,
             "golge": False, "zemin_rengi": "#ffffff", "zemin_opakligi": 94},
}

VARSAYILAN = {
    "kaynak": "tr",
    "hedef": "en",
    "mikrofon": "",
    "orijinal_goster": False,
    "kilitli": False,
    "ekran": 0,
    "genislik": 100,
    "akis": "cumle",         # "cumle": film altyazısı gibi, "anlik": konuşurken akar
    "sabit_kutu": True,     # kutu boyutu yazıya göre değişmesin
    "sabit_genislik": 90,
    "konum_y": 92,          # 0 = en üst, 100 = en alt
    "silinme_sn": 6,
    "stil": dict(VARSAYILAN_STIL),
}


def yukle() -> dict:
    ayar = json.loads(json.dumps(VARSAYILAN))
    try:
        kayitli = json.loads(AYAR_DOSYASI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ayar
    stil = kayitli.pop("stil", {})
    ayar.update(kayitli)
    ayar["stil"].update(stil)
    return ayar


def kaydet(ayar: dict) -> None:
    AYAR_DOSYASI.write_text(json.dumps(ayar, ensure_ascii=False, indent=2), encoding="utf-8")
