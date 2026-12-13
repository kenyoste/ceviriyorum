"""Ücretsiz çeviri: Google'ın anahtarsız adresi, olmazsa MyMemory.

Tek bir arka plan iş parçacığı çalışır. Kesinleşen cümleler sırayla çevrilir;
henüz söylenmekte olan cümlenin yalnızca en son hâli çevrilir.
"""
import html
import threading
from collections import OrderedDict, deque

import requests

_oturum = requests.Session()


def _google(metin, kaynak, hedef):
    hedef = "zh-CN" if hedef == "zh" else hedef
    r = _oturum.get(
        "https://translate.googleapis.com/translate_a/single",
        params={"client": "gtx", "sl": kaynak, "tl": hedef, "dt": "t", "q": metin},
        timeout=6,
    )
    r.raise_for_status()
    return "".join(p[0] for p in r.json()[0] if p[0]).strip()


def _mymemory(metin, kaynak, hedef):
    r = _oturum.get(
        "https://api.mymemory.translated.net/get",
        params={"q": metin[:450], "langpair": f"{kaynak}|{hedef}"},
        timeout=8,
    )
    r.raise_for_status()
    veri = r.json()
    if int(veri.get("responseStatus", 0)) != 200:
        raise RuntimeError("MyMemory kotası dolmuş olabilir")
    return html.unescape(veri["responseData"]["translatedText"]).strip()


_bellek: "OrderedDict[tuple, str]" = OrderedDict()


def cevir(metin: str, kaynak: str, hedef: str) -> str:
    if kaynak == hedef:
        return metin
    anahtar = (metin, kaynak, hedef)
    if anahtar in _bellek:
        return _bellek[anahtar]
    try:
        sonuc = _google(metin, kaynak, hedef)
    except Exception:
        sonuc = _mymemory(metin, kaynak, hedef)
    _bellek[anahtar] = sonuc
    if len(_bellek) > 500:
        _bellek.popitem(last=False)
    return sonuc


class Cevirmen:
    def __init__(self, sonuc_geldi, hata_oldu):
        """sonuc_geldi(no, metin, ceviri, kesin) ve hata_oldu(mesaj) arka plandan çağrılır."""
        self._sonuc = sonuc_geldi
        self._hata = hata_oldu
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
                self._sonuc(no, metin, cevir(metin, kaynak, hedef), kesin)
            except Exception as e:
                self._hata(f"Çeviri yapılamadı: internet bağlantısını kontrol et ({type(e).__name__})")
