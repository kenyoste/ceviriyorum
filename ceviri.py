"""Ücretsiz çeviri: Google'ın anahtarsız adresi, olmazsa MyMemory, o da olmazsa
bilgisayardaki model.

Tek bir arka plan iş parçacığı çalışır. Kesinleşen cümleler sırayla çevrilir;
henüz söylenmekte olan cümlenin yalnızca en son hâli çevrilir.
"""
import html
import threading
import time
from collections import OrderedDict, deque

import requests

import yerel_ceviri

_oturum = requests.Session()


def _google(metin, kaynak, hedef):
    hedef = "zh-CN" if hedef == "zh" else hedef
    r = _oturum.get(
        "https://translate.googleapis.com/translate_a/single",
        params={"client": "gtx", "sl": kaynak, "tl": hedef, "dt": "t", "q": metin},
        timeout=4,
    )
    r.raise_for_status()
    return "".join(p[0] for p in r.json()[0] if p[0]).strip()


def _mymemory(metin, kaynak, hedef):
    r = _oturum.get(
        "https://api.mymemory.translated.net/get",
        params={"q": metin[:450], "langpair": f"{kaynak}|{hedef}"},
        timeout=5,
    )
    r.raise_for_status()
    veri = r.json()
    durum = int(veri.get("responseStatus", 0))
    sonuc = (veri.get("responseData") or {}).get("translatedText") or ""
    if durum == 429 or "MYMEMORY WARNING" in sonuc:
        raise KotaDoldu("MyMemory günlük kotası doldu")
    if durum != 200:
        raise RuntimeError("MyMemory yanıt vermedi")
    return html.unescape(sonuc).strip()


class KotaDoldu(RuntimeError):
    pass


_bellek: "OrderedDict[tuple, tuple]" = OrderedDict()
_bekle = {}     # servis adı -> bu ana kadar denenmeyecek


def cevir(metin: str, kaynak: str, hedef: str) -> tuple:
    """(çeviri, kullanılan servis) döndürür."""
    if kaynak == hedef:
        return metin, ""
    anahtar = (metin, kaynak, hedef)
    if anahtar in _bellek:
        return _bellek[anahtar]
    hata = RuntimeError("çeviri servisi yok")
    for ad, servis in (("Google", _google), ("MyMemory", _mymemory)):
        if time.monotonic() < _bekle.get(ad, 0):
            continue
        try:
            sonuc = _bellek[anahtar] = servis(metin, kaynak, hedef), ad
            if len(_bellek) > 500:
                _bellek.popitem(last=False)
            return sonuc
        except Exception as e:
            # çalışmayan servisi her cümlede yeniden deneyip bekletme
            _bekle[ad] = time.monotonic() + (3600 if isinstance(e, KotaDoldu) else 60)
            hata = e
    if not yerel_ceviri.indirildi():
        _bekle.clear()
        raise hata
    return yerel_ceviri.cevir(metin, kaynak, hedef), "bilgisayardaki model"


class Cevirmen:
    def __init__(self, sonuc_geldi, hata_oldu, servis_degisti=lambda ad: None):
        """sonuc_geldi(no, metin, ceviri, kesin) ve hata_oldu(mesaj) arka plandan çağrılır."""
        self._sonuc = sonuc_geldi
        self._hata = hata_oldu
        self._servis_degisti = servis_degisti
        self._servis = "Google"
        self._kesinler = deque()
        self._gecici = None
        self._kosul = threading.Condition()
        threading.Thread(target=self._calis, daemon=True).start()

    def ekle(self, no, metin, kaynak, hedef, kesin):
        with self._kosul:
            if kesin:
                if self._gecici and self._gecici[0] == no:
                    self._gecici = None
                self._kesinler.append((no, metin, kaynak, hedef, True))
            else:
                self._gecici = (no, metin, kaynak, hedef, False)
            self._kosul.notify()

    def _calis(self):
        while True:
            with self._kosul:
                while not self._kesinler and not self._gecici:
                    self._kosul.wait()
                if self._kesinler:
                    is_ = self._kesinler.popleft()
                else:
                    is_, self._gecici = self._gecici, None
            no, metin, kaynak, hedef, kesin = is_
            try:
                ceviri, servis = cevir(metin, kaynak, hedef)
                if servis and servis != self._servis:
                    self._servis = servis
                    self._servis_degisti(servis)
                self._sonuc(no, metin, ceviri, kesin)
            except Exception as e:
                self._hata(f"Çeviri yapılamadı: internet bağlantısını kontrol et, yedek model henüz inmemiş ({type(e).__name__})")
