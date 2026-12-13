"""Bilgisayarı kontrol eder, eksik parçaları indirir.

İndirilen her büyük dosya, kaynağın (PyPI, Hugging Face) bildirdiği SHA-256 ile doğrulanır.
Yarım kalan indirme kaldığı yerden sürer.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import requests

from ayarlar import KOK

# ad -> (depo, klasör, görünen ad, yaklaşık GB); hepsi indirilir, hangisinin kullanılacağına program karar verir
MODELLER = {
    "turbo": ("mobiuslabsgmbh/faster-whisper-large-v3-turbo", "model", "Büyük model (turbo)", 1.6),
    "small": ("Systran/faster-whisper-small", "model-small", "Orta model (small)", 0.5),
    "base": ("Systran/faster-whisper-base", "model-base", "Küçük model (base)", 0.15),
}
YEDEK_DEPO = "JustFrederik/nllb-200-distilled-1.3B-ct2-int8"
YEDEK_KLASOR = KOK / "model-ceviri"
YEDEK_GB = 1.4

# NVIDIA'nın PyPI'daki resmi paketleri
KUTUPHANELER = {"cublas": ("nvidia-cublas-cu12", "12.9.1.4"),
                "cudnn": ("nvidia-cudnn-cu12", "9.20.0.48")}
KUTUPHANE_GB = 1.2

_oturum = requests.Session()


# ---------- kontrol ----------
def ekran_karti():
    """(ad, bellek_GB) ya da NVIDIA kart yoksa None."""
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() < 1:
            return None
    except Exception:
        return None
    try:
        cikti = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW
        ).stdout.splitlines()[0]
        ad, mb = cikti.rsplit(",", 1)
        return ad.strip(), int(mb) / 1024
    except Exception:
        return "NVIDIA ekran kartı", 4.0


def onerilen_model(kart) -> str:
    if kart and kart[1] >= 3.5:
        return "turbo"
    if kart:
        return "small"
    return "small" if (os.cpu_count() or 4) >= 8 else "base"


def kutuphane_klasorleri() -> list:
    """NVIDIA DLL klasörleri: exe'nin indirdikleri ya da kaynaktan çalışırken pip ile kurulanlar."""
    kokler = [KOK / "nvidia"]
    if not getattr(sys, "frozen", False):
        kokler.append(Path(sys.prefix) / "Lib" / "site-packages" / "nvidia")
    return [b for k in kokler for b in k.glob("*/bin")]


def kutuphaneler_var() -> bool:
    adlar = {d.name for k in kutuphane_klasorleri() for d in k.glob("*.dll")}
    return "cublas64_12.dll" in adlar and "cudnn_ops64_9.dll" in adlar


def model_klasoru(ad: str) -> Path:
    return KOK / MODELLER[ad][1]


def model_var(ad: str) -> bool:
    return (model_klasoru(ad) / "model.bin").exists()


def yedek_var() -> bool:
    return (YEDEK_KLASOR / "model.bin").exists() and (YEDEK_KLASOR / "sentencepiece.bpe.model").exists()


# ---------- indirme ----------
def _dosya_indir(url, hedef: Path, boyut: int, sha256, ilerleme):
    """ilerleme(indirilen_bayt_bu_dosyada) sık sık çağrılır."""
    if hedef.exists() and hedef.stat().st_size == boyut:
        ilerleme(boyut)
        return
    hedef.parent.mkdir(parents=True, exist_ok=True)
    yarim = hedef.with_name(hedef.name + ".part")
    var = yarim.stat().st_size if yarim.exists() else 0
    if var > boyut:
        var = 0
    if var < boyut:
        baslik = {"Range": f"bytes={var}-"} if var else {}
        with _oturum.get(url, headers=baslik, stream=True, timeout=30) as r:
            r.raise_for_status()
            if r.status_code != 206:
                var = 0
            with open(yarim, "ab" if var else "wb") as d:
                for parca in r.iter_content(1 << 20):
                    d.write(parca)
                    var += len(parca)
                    ilerleme(var)
    if sha256:
        ozet = hashlib.sha256()
        with open(yarim, "rb") as d:
            while parca := d.read(1 << 22):
                ozet.update(parca)
        if ozet.hexdigest() != sha256:
            yarim.unlink()
            raise RuntimeError(f"{hedef.name} bozuk indi, yeniden dene")
    if yarim.stat().st_size != boyut:
        raise RuntimeError(f"{hedef.name} eksik indi, yeniden dene")
    yarim.replace(hedef)


def _hf_dosyalari(depo: str) -> list:
    r = _oturum.get(f"https://huggingface.co/api/models/{depo}/tree/main", timeout=30)
    r.raise_for_status()
    return [(f["path"], f["size"], (f.get("lfs") or {}).get("oid")) for f in r.json()
            if f["type"] == "file" and not f["path"].startswith(".") and not f["path"].endswith(".md")]


def _depo_indir(depo, klasor: Path, ad, ilerleme, atla=()):
    dosyalar = [f for f in _hf_dosyalari(depo) if not f[0].startswith(atla)]
    toplam, biten = sum(f[1] for f in dosyalar), 0
    # model.bin en son: varlığı "indirme tamam" demek
    for yol, boyut, sha in sorted(dosyalar, key=lambda f: f[0] == "model.bin"):
        _dosya_indir(f"https://huggingface.co/{depo}/resolve/main/{yol}", klasor / Path(yol).name,
                     boyut, sha, lambda n: ilerleme(ad, (biten + n) / toplam))
        biten += boyut


def model_indir(ad: str, ilerleme):
    _depo_indir(MODELLER[ad][0], model_klasoru(ad), MODELLER[ad][2], ilerleme)


def yedek_indir(ilerleme):
    _depo_indir(YEDEK_DEPO, YEDEK_KLASOR, "Yedek çeviri modeli", ilerleme, atla=("tokenizer",))


def kutuphane_indir(ilerleme):
    for kisa, (paket, surum) in KUTUPHANELER.items():
        r = _oturum.get(f"https://pypi.org/pypi/{paket}/{surum}/json", timeout=30)
        r.raise_for_status()
        w = next(u for u in r.json()["urls"] if u["filename"].endswith("win_amd64.whl"))
        arsiv = KOK / w["filename"]
        ad = f"Ekran kartı kütüphanesi ({kisa})"
        _dosya_indir(w["url"], arsiv, w["size"], w["digests"]["sha256"],
                     lambda n: ilerleme(ad, n / w["size"]))
        ilerleme(ad + " açılıyor", 1.0)
        hedef = KOK / "nvidia" / kisa / "bin"
        hedef.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(arsiv) as z:
            for uye in z.namelist():
                if uye.lower().endswith(".dll"):
                    gecici = hedef / (Path(uye).name + ".part")
                    with z.open(uye) as k, open(gecici, "wb") as h:
                        shutil.copyfileobj(k, h, 1 << 22)
                    gecici.replace(hedef / Path(uye).name)
        arsiv.unlink()


def eksikler(kart) -> list:
    """(ad, GB, indirme_fonksiyonu) listesi; dinlemek için gerekenler en başta."""
    ana = onerilen_model(kart)
    liste = []
    if kart and not kutuphaneler_var():
        liste.append(("kutuphane", KUTUPHANE_GB, kutuphane_indir))
    for ad in sorted(MODELLER, key=lambda a: a != ana):
        if not model_var(ad):
            liste.append((ad, MODELLER[ad][3], lambda i, a=ad: model_indir(a, i)))
    if not yedek_var():
        liste.append(("yedek", YEDEK_GB, yedek_indir))
    return liste


def kur(liste: list, ilerleme, bitti=lambda ad: None):
    """bitti(ad) her parça tamamlanınca çağrılır."""
    KOK.mkdir(parents=True, exist_ok=True)
    gereken = sum(gb for _, gb, _ in liste) + 2.0     # açma sırasında geçici yer
    bos = shutil.disk_usage(KOK).free / 1e9
    if bos < gereken:
        raise RuntimeError(f"Diskte yer yok: {gereken:.1f} GB gerekiyor, {bos:.1f} GB boş")
    for sira, (ad, _, indir) in enumerate(liste, 1):
        indir(lambda yazi, oran: ilerleme(f"{sira}/{len(liste)} · {yazi}", oran))
        bitti(ad)
