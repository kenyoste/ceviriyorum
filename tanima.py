"""Mikrofonu dinler, konuşmayı ekran kartında Whisper ile canlı yazıya döker."""
import os
import queue
import threading
import time

import numpy as np

import kurulum

HIZ = 16000                 # Whisper'ın örnekleme hızı
SESSIZLIK_SN = 0.7          # bu kadar susunca cümle biter
EN_UZUN_SN = 8.0            # susmadan konuşulursa burada bölünür
ARA_SN = 0.6                # geçici yazının yenilenme aralığı

# Whisper'ın sessizlikte/gürültüde uydurduğu kalıplar
UYDURMALAR = ("altyazı m.k", "izlediğiniz için teşekkür", "abone olmayı", "altyazı:",
              "thanks for watching", "thank you for watching", "subtitles by", "amara.org")


def _cuda_yollari():
    """NVIDIA DLL klasörlerini Windows'a tanıt."""
    for klasor in kurulum.kutuphane_klasorleri():
        os.add_dll_directory(str(klasor))
        os.environ["PATH"] = str(klasor) + os.pathsep + os.environ["PATH"]


def mikrofonlar() -> list:
    """(ad, aygıt_no) listesi; yalnız varsayılan ses sistemi (tekrarsız)."""
    import sounddevice as sd
    sistem = sd.default.hostapi
    return [(a["name"], i) for i, a in enumerate(sd.query_devices())
            if a["max_input_channels"] > 0 and a["hostapi"] == sistem]


class Tanima:
    def __init__(self, hazir, gecici, kesin, seviye, hata):
        """Tüm geri çağrılar arka plan iş parçacıklarından gelir.

        hazir(aygit_adi), gecici(no, metin, dil), kesin(no, metin, dil),
        seviye(0..1), hata(mesaj)
        """
        self._hazir, self._gecici, self._kesin = hazir, gecici, kesin
        self._seviye, self._hata = seviye, hata
        self.ara_yaz = True         # cümle bitmeden geçici yazı üretilsin mi
        self.model = None
        self.yukleniyor = False
        self._kuyruk = queue.Queue()
        self._dur = threading.Event()
        self._is = None
        self._akis = None
        self._no = 0

    # ---------- model ----------
    def modeli_yukle(self, ad: str):
        """ad: kurulum.MODELLER anahtarı; dosyaları indirilmiş olmalı."""
        self.model = None
        self.yukleniyor = True
        threading.Thread(target=self._yukle, args=(ad,), daemon=True).start()

    def _yukle(self, ad):
        try:
            _cuda_yollari()
            from faster_whisper import WhisperModel
            klasor = str(kurulum.model_klasoru(ad))
            model = None
            if kurulum.ekran_karti() and kurulum.kutuphaneler_var():
                try:
                    model = WhisperModel(klasor, device="cuda", compute_type="int8_float16")
                    list(model.transcribe(np.zeros(HIZ, np.float32), language="en")[0])
                    aygit = "Ekran kartı"
                except Exception as e:
                    print("CUDA açılamadı, işlemciye geçiliyor:", e)
                    model = None
            if model is None:
                model = WhisperModel(klasor, device="cpu", compute_type="int8")
                aygit = "İşlemci"
            self.model = model
            self.yukleniyor = False
            self._hazir(aygit)
        except Exception as e:
            self.yukleniyor = False
            self._hata(f"Konuşma tanıma modeli yüklenemedi: {e}")

    # ---------- dinleme ----------
    def baslat(self, mikrofon_adi: str, dil: str):
        """dil boşsa otomatik algılanır. Mikrofon açılamazsa istisna fırlatır."""
        import sounddevice as sd
        aygit = next((i for ad, i in mikrofonlar() if ad == mikrofon_adi), None)
        self._dur.clear()
        self._kuyruk = queue.Queue()

        def ses_geldi(veri, _kare, _zaman, _durum):
            blok = veri[:, 0].copy()
            self._kuyruk.put(blok)
            self._seviye(min(1.0, float(np.sqrt(np.mean(blok ** 2))) * 12))

        self._akis = sd.InputStream(samplerate=HIZ, channels=1, dtype="float32",
                                    blocksize=HIZ // 20, device=aygit, callback=ses_geldi)
        self._akis.start()
        self._is = threading.Thread(target=self._dinle, args=(dil or None,), daemon=True)
        self._is.start()

    def durdur(self):
        self._dur.set()
        if self._akis:
            self._akis.stop()
            self._akis.close()
            self._akis = None
        if self._is:
            self._is.join(timeout=5)
            self._is = None
        self._seviye(0.0)

    def _konusma_bolgeleri(self, ses):
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        return get_speech_timestamps(ses, VadOptions(
            threshold=0.5, min_speech_duration_ms=120,
            min_silence_duration_ms=100, speech_pad_ms=30))

    def _yaziya_dok(self, ses, dil):
        parcalar, bilgi = self.model.transcribe(
            ses, language=dil, beam_size=1, temperature=0.0,
            condition_on_previous_text=False, without_timestamps=True)
        metin = " ".join(
            p.text.strip() for p in parcalar
            if not (p.no_speech_prob > 0.6 and p.avg_logprob < -0.8)
        ).strip()
        if any(u in metin.lower() for u in UYDURMALAR):
            metin = ""
        return metin, dil or bilgi.language

    def _dinle(self, dil):
        try:
            cumle = np.zeros(0, np.float32)
            konusuluyor = False
            son_yazim = 0.0
            while not self._dur.is_set():
                try:
                    bloklar = [self._kuyruk.get(timeout=0.2)]
                except queue.Empty:
                    continue
                while not self._kuyruk.empty():
                    bloklar.append(self._kuyruk.get_nowait())
                cumle = np.concatenate([cumle, *bloklar])

                pencere = cumle[-int(HIZ * 1.5):]
                bolgeler = self._konusma_bolgeleri(pencere)

                if not konusuluyor:
                    if bolgeler:
                        konusuluyor = True
                        self._no += 1
                        son_yazim = 0.0
                    else:
                        cumle = cumle[-int(HIZ * 0.4):]   # baştaki heceyi kaçırmamak için pay
                        continue

                sessiz = (len(pencere) - bolgeler[-1]["end"]) / HIZ if bolgeler else len(pencere) / HIZ
                sure = len(cumle) / HIZ

                if sessiz >= SESSIZLIK_SN:
                    self._bitir(cumle, dil)
                    cumle = np.zeros(0, np.float32)
                    konusuluyor = False
                elif sure >= EN_UZUN_SN:
                    kes = self._en_sessiz_yer(cumle)
                    self._bitir(cumle[:kes], dil)
                    cumle = cumle[kes:]
                    self._no += 1
                    son_yazim = 0.0
                elif self.ara_yaz and sure >= 0.6 and time.monotonic() - son_yazim >= ARA_SN:
                    metin, algilanan = self._yaziya_dok(cumle, dil)
                    son_yazim = time.monotonic()
                    if metin:
                        self._gecici(self._no, metin, algilanan)

            if konusuluyor and len(cumle) > HIZ // 2:
                self._bitir(cumle, dil)
        except Exception as e:
            self._hata(f"Dinleme durdu: {e}")

    def _bitir(self, ses, dil):
        metin, algilanan = self._yaziya_dok(ses, dil)
        # boş metin de bildirilir: geçici yazı ekranda asılı kalmasın
        self._kesin(self._no, metin, algilanan)

    @staticmethod
    def _en_sessiz_yer(ses):
        """Son 3 saniyenin en sessiz 0,2 sn'lik yeri: kelime ortasından kesmemek için."""
        adim = HIZ // 5
        bas = len(ses) - HIZ * 3
        enerji = [np.mean(ses[i:i + adim] ** 2) for i in range(bas, len(ses) - adim, adim // 2)]
        return bas + int(np.argmin(enerji)) * (adim // 2) + adim // 2
