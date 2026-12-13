"""Çeviriyorum masaüstü — yönetim paneli ve uygulama girişi."""
import sys
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFontComboBox, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar, QPushButton, QSlider,
    QTabWidget, QVBoxLayout, QWidget)

import ayarlar
import kurulum
import yerel_ceviri
from altyazi import AltYazi
from ceviri import Cevirmen, _google
from tanima import Tanima, mikrofonlar

GORUNUM = """
QWidget { background:#0b0f19; color:#f1f5f9; font-family:'Segoe UI'; font-size:14px; }
QFrame#kart { background:#141c2b; border:1px solid #26324a; border-radius:12px; }
QFrame#kart QLabel, QFrame#kart QCheckBox { background:transparent; }
QLabel#baslik { font-size:22px; font-weight:700; }
QLabel#soluk { color:#94a3b8; }
QComboBox, QFontComboBox { background:#1e293b; border:1px solid #334155; border-radius:8px; padding:6px 10px; }
QComboBox QAbstractItemView { background:#1e293b; selection-background-color:#05a335; }
QPushButton { background:#1e293b; border:1px solid #334155; border-radius:8px; padding:7px 12px; }
QPushButton:hover { border-color:#05a335; }
QPushButton#baslat { background:#05a335; border:none; font-size:17px; font-weight:700; padding:13px; }
QPushButton#baslat[dinliyor="true"] { background:#dc2626; }
QPushButton#baslat:disabled { background:#334155; color:#94a3b8; }
QPlainTextEdit { background:#0f1626; border:1px solid #26324a; border-radius:8px; padding:8px; }
QSlider { background:transparent; }
QSlider::groove:horizontal { height:4px; background:#334155; border-radius:2px; }
QSlider::sub-page:horizontal { background:#05a335; border-radius:2px; }
QSlider::handle:horizontal { width:16px; margin:-6px 0; border-radius:8px; background:#f1f5f9; }
QProgressBar { background:#1e293b; border:none; border-radius:3px; max-height:6px; }
QProgressBar::chunk { background:#05a335; border-radius:3px; }
QTabWidget::pane { border:none; }
QTabBar::tab { background:transparent; padding:8px 16px; color:#94a3b8; }
QTabBar::tab:selected { color:#f1f5f9; border-bottom:2px solid #05a335; }
QCheckBox::indicator { width:17px; height:17px; border:1px solid #475569; border-radius:4px; background:#1e293b; }
QCheckBox::indicator:checked { background:#05a335; border-color:#05a335; }
"""

ORNEK = {
    "tr": "Merhaba, bu alt yazı böyle görünecek. Konuşmaya başladığınızda çeviri burada akacak.",
    "en": "Hello, this is how your subtitles will look. Start speaking and the translation appears here.",
    "ar": "مرحباً، هكذا ستظهر الترجمة على الشاشة. ابدأ بالكلام وسيظهر النص هنا.",
    "fr": "Bonjour, voici à quoi ressembleront vos sous-titres. Parlez et la traduction s'affiche ici.",
    "de": "Hallo, so werden Ihre Untertitel aussehen. Sprechen Sie und die Übersetzung erscheint hier.",
}


class Kopru(QObject):
    """Arka plan iş parçacıklarından arayüze güvenli geçiş."""
    hazir = Signal(str)
    gecici = Signal(int, str, str)
    kesin = Signal(int, str, str)
    cevrildi = Signal(int, str, str, bool)
    seviye = Signal(float)
    bilgi = Signal(str)
    ilerleme = Signal(str, float)
    kuruldu = Signal(str)
    ana_hazir = Signal()
    hata = Signal(str)


class Panel(QWidget):
    def __init__(self):
        super().__init__()
        self.ayar = ayarlar.yukle()
        self.dinliyor = False
        self.model_hazir = False
        self.parcalar = {}      # no -> [kaynak_metin, çeviri, kesin]
        self.kayit = []         # [(saat, kaynak_metin, çeviri)]

        self.kopru = k = Kopru()
        k.hazir.connect(self._model_hazir)
        k.bilgi.connect(lambda m: self.durum.setText(m))
        k.ilerleme.connect(self._ilerleme)
        k.kuruldu.connect(self._kuruldu)
        k.ana_hazir.connect(self._modeli_yukle)
        self.kart = kurulum.ekran_karti()
        self.kuruluyor = False
        k.gecici.connect(lambda n, m, d: self._tanindi(n, m, d, False))
        k.kesin.connect(lambda n, m, d: self._tanindi(n, m, d, True))
        k.cevrildi.connect(self._cevrildi)
        k.hata.connect(self._hata)
        self.tanima = Tanima(k.hazir.emit, k.gecici.emit, k.kesin.emit, k.seviye.emit, k.hata.emit)
        self.cevirmen = Cevirmen(
            k.cevrildi.emit, k.hata.emit, lambda ad: k.bilgi.emit(f"● Çeviri: {ad}"))

        self.altyazi = AltYazi(self.ayar)
        self._kayit_saati = QTimer(self, singleShot=True, interval=500,
                                   timeout=lambda: ayarlar.kaydet(self.ayar))
        self._kur()
        k.seviye.connect(lambda v: self.seviye.setValue(int(v * 100)))
        self.altyazi.tasindi.connect(self._konum_tasindi)
        self.altyazi.show()
        self._ornek()
        self._baslangic_kontrolu()

    # ================= arayüz =================
    def _kur(self):
        self.setWindowTitle("Çeviriyorum")
        self.setMinimumWidth(560)
        ana = QVBoxLayout(self)
        ana.setContentsMargins(16, 14, 16, 16)
        ana.setSpacing(12)

        ust = QHBoxLayout()
        ust.addWidget(QLabel("Çeviriyorum", objectName="baslik"))
        ust.addStretch()
        self.durum = QLabel("Kontrol ediliyor…", objectName="soluk")
        ust.addWidget(self.durum)
        ana.addLayout(ust)

        # --- dil ve mikrofon
        kart, g = self._kart()
        self.kaynak = self._dil_kutusu(self.ayar["kaynak"], otomatik=True)
        self.hedef = self._dil_kutusu(self.ayar["hedef"])
        degis = QPushButton("⇄", toolTip="Dilleri değiştir", clicked=self._dilleri_degistir)
        g.addWidget(QLabel("Konuştuğun dil", objectName="soluk"), 0, 0)
        g.addWidget(QLabel("Alt yazı dili", objectName="soluk"), 0, 2)
        g.addWidget(self.kaynak, 1, 0)
        g.addWidget(degis, 1, 1)
        g.addWidget(self.hedef, 1, 2)
        self.mikrofon = QComboBox()
        self.mikrofon.addItem("Windows varsayılan mikrofonu", "")
        for ad, _ in mikrofonlar():
            self.mikrofon.addItem(ad, ad)
        self.mikrofon.setCurrentIndex(max(0, self.mikrofon.findData(self.ayar["mikrofon"])))
        g.addWidget(QLabel("Mikrofon", objectName="soluk"), 2, 0)
        g.addWidget(self.mikrofon, 3, 0, 1, 3)
        self.seviye = QProgressBar(textVisible=False, maximum=100)
        g.addWidget(self.seviye, 4, 0, 1, 3)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(2, 1)
        ana.addWidget(kart)

        self.kaynak.currentIndexChanged.connect(lambda: self._dil_degisti())
        self.hedef.currentIndexChanged.connect(lambda: self._dil_degisti())
        self.mikrofon.currentIndexChanged.connect(self._mikrofon_degisti)

        self.baslat = QPushButton("Dinlemeyi Başlat", objectName="baslat", clicked=self._ac_kapat)
        self.baslat.setEnabled(False)
        ana.addWidget(self.baslat)

        self.sekmeler = sekmeler = QTabWidget()
        sekmeler.addTab(self._stil_sekmesi(), "Yazı stili")
        sekmeler.addTab(self._yerlesim_sekmesi(), "Ekran")
        sekmeler.addTab(self._kayit_sekmesi(), "Konuşma kaydı")
        self.kurulum_sekmesi = self._kurulum_sekmesi()
        sekmeler.addTab(self.kurulum_sekmesi, "Kurulum ve kontrol")
        ana.addWidget(sekmeler, 1)

    def _kart(self):
        kart = QFrame(objectName="kart")
        g = QGridLayout(kart)
        g.setContentsMargins(14, 12, 14, 12)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        return kart, g

    def _dil_kutusu(self, secili, otomatik=False):
        k = QComboBox()
        if otomatik:
            k.addItem("Otomatik algıla", "")
        for kod, ad in ayarlar.DILLER.items():
            k.addItem(ad, kod)
        k.setCurrentIndex(max(0, k.findData(secili)))
        return k

    def _kaydirici(self, g, sira, etiket, hedef, anahtar, en_az, en_cok, birim=""):
        deger = QLabel(f"{hedef[anahtar]}{birim}", objectName="soluk")
        deger.setMinimumWidth(52)
        s = QSlider(Qt.Horizontal, minimum=en_az, maximum=en_cok, value=hedef[anahtar])

        def degisti(v):
            hedef[anahtar] = v
            deger.setText(f"{v}{birim}")
            self._gorunum_degisti()

        s.valueChanged.connect(degisti)
        g.addWidget(QLabel(etiket), sira, 0)
        g.addWidget(s, sira, 1, 1, 2)
        g.addWidget(deger, sira, 3)
        return s

    def _onay(self, etiket, hedef, anahtar):
        c = QCheckBox(etiket, checked=hedef[anahtar])

        def degisti(v):
            hedef[anahtar] = v
            self._gorunum_degisti()

        c.toggled.connect(degisti)
        return c

    def _renk_dugmesi(self, etiket, anahtar):
        d = QPushButton(etiket)

        def boya():
            r = self.ayar["stil"][anahtar]
            yazi = "#000000" if QColor(r).lightness() > 140 else "#ffffff"
            d.setStyleSheet(f"background:{r}; color:{yazi};")

        def sec():
            r = QColorDialog.getColor(QColor(self.ayar["stil"][anahtar]), self, etiket)
            if r.isValid():
                self.ayar["stil"][anahtar] = r.name()
                boya()
                self._gorunum_degisti()

        d.clicked.connect(sec)
        boya()
        return d

    def _stil_sekmesi(self):
        self._stil_kabi = QWidget()
        self._stil_duzen = QVBoxLayout(self._stil_kabi)
        self._stil_duzen.setContentsMargins(0, 10, 0, 0)
        self._stil_duzen.addWidget(self._stil_icerigi())
        return self._stil_kabi

    def _stil_icerigi(self):
        s = self.ayar["stil"]
        kart, g = self._kart()

        hazirlar = QHBoxLayout()
        for ad in ayarlar.HAZIR_STILLER:
            hazirlar.addWidget(QPushButton(ad, clicked=lambda _=False, a=ad: self._hazir_stil(a)))
        g.addLayout(hazirlar, 0, 0, 1, 4)

        akis = QComboBox()
        akis.addItem("Cümle cümle (film altyazısı gibi)", "cumle")
        akis.addItem("Anlık (konuşurken akar)", "anlik")
        akis.setCurrentIndex(max(0, akis.findData(self.ayar["akis"])))
        akis.currentIndexChanged.connect(
            lambda: (self.ayar.__setitem__("akis", akis.currentData()), self._kayit_saati.start(),
                     setattr(self.tanima, "ara_yaz", akis.currentData() == "anlik")))
        g.addWidget(QLabel("Akış"), 8, 0)
        g.addWidget(akis, 8, 1, 1, 3)

        tip = QFontComboBox()
        tip.setCurrentFont(QFont(s["yazi_tipi"]))

        def tip_degisti(f):
            s["yazi_tipi"] = f.family()
            self._gorunum_degisti()

        tip.currentFontChanged.connect(tip_degisti)
        g.addWidget(QLabel("Yazı tipi"), 1, 0)
        g.addWidget(tip, 1, 1, 1, 3)
        self._kaydirici(g, 2, "Boyut", s, "boyut", 18, 96, " px")

        secenekler = QHBoxLayout()
        secenekler.setSpacing(16)
        secenekler.addWidget(self._onay("Kalın", s, "kalin"))
        secenekler.addWidget(self._onay("İtalik", s, "italik"))
        secenekler.addWidget(self._onay("Gölge", s, "golge"))
        secenekler.addStretch()
        for etiket, anahtar, degerler in (
                ("Hizalama", "hizalama", [("Sola", "sol"), ("Ortaya", "orta"), ("Sağa", "sag")]),
                ("Satır", "satir", [("1 satır", 1), ("2 satır", 2)])):
            kutu = QComboBox(toolTip=etiket)
            for ad, deger in degerler:
                kutu.addItem(ad, deger)
            kutu.setCurrentIndex(kutu.findData(s[anahtar]))
            kutu.currentIndexChanged.connect(
                lambda _, k=kutu, a=anahtar: (s.__setitem__(a, k.currentData()), self._gorunum_degisti()))
            secenekler.addWidget(kutu)
        g.addLayout(secenekler, 3, 0, 1, 4)

        renkler = QHBoxLayout()
        for etiket, anahtar in (("Yazı", "yazi_rengi"), ("Orijinal yazı", "kaynak_rengi"),
                                ("Kontur", "kontur_rengi"), ("Zemin", "zemin_rengi")):
            renkler.addWidget(self._renk_dugmesi(etiket, anahtar))
        g.addLayout(renkler, 4, 0, 1, 4)
        self._kaydirici(g, 5, "Kontur", s, "kontur", 0, 10, " px")
        self._kaydirici(g, 6, "Zemin koyuluğu", s, "zemin_opakligi", 0, 100, " %")
        self._kaydirici(g, 7, "Köşe yuvarlaklığı", s, "kose", 0, 40, " px")
        return kart

    def _hazir_stil(self, ad):
        self.ayar["stil"].update({**ayarlar.VARSAYILAN_STIL, "satir": self.ayar["stil"]["satir"],
                                  **ayarlar.HAZIR_STILLER[ad]})
        eski = self._stil_duzen.takeAt(0).widget()
        eski.hide()
        eski.deleteLater()
        self._stil_duzen.addWidget(self._stil_icerigi())
        self._gorunum_degisti()

    def _yerlesim_sekmesi(self):
        kap = QWidget()
        d = QVBoxLayout(kap)
        d.setContentsMargins(0, 10, 0, 0)
        kart, g = self._kart()
        ekran = QComboBox()
        for i, e in enumerate(QGuiApplication.screens()):
            ekran.addItem(f"Ekran {i + 1} ({e.size().width()}×{e.size().height()})", i)
        ekran.setCurrentIndex(max(0, ekran.findData(self.ayar["ekran"])))
        ekran.currentIndexChanged.connect(
            lambda: (self.ayar.__setitem__("ekran", ekran.currentData()), self._gorunum_degisti()))
        g.addWidget(QLabel("Ekran"), 0, 0)
        g.addWidget(ekran, 0, 1, 1, 3)
        self._kaydirici(g, 1, "Hareketli alan genişliği", self.ayar, "genislik", 30, 100, " %")
        self.konum = self._kaydirici(g, 2, "Dikey konum", self.ayar, "konum_y", 0, 100, " %")
        self._kaydirici(g, 3, "Susunca silinsin", self.ayar, "silinme_sn", 0, 30, " sn")
        g.addWidget(self._onay("Orijinal konuşmayı da göster (üst satırda)",
                               self.ayar, "orijinal_goster"), 4, 0, 1, 4)
        g.addWidget(self._onay("Alt yazıyı kilitle (fare tıklamaları arkaya geçsin)",
                               self.ayar, "kilitli"), 5, 0, 1, 4)
        g.addWidget(QLabel("Kilit kapalıyken alt yazıyı fareyle yukarı aşağı sürükleyebilirsin.",
                           objectName="soluk"), 6, 0, 1, 4)
        self.gizle = QPushButton("Alt yazıyı gizle", clicked=self._gizle_goster)
        g.addWidget(self.gizle, 7, 0, 1, 2)
        g.addWidget(QPushButton("Örnek yazı göster", clicked=self._ornek_goster), 7, 2, 1, 2)
        g.addWidget(self._onay("Sabit kutu (boyutu yazıya göre değişmesin)",
                               self.ayar, "sabit_kutu"), 8, 0, 1, 4)
        self._kaydirici(g, 9, "Sabit kutu genişliği", self.ayar, "sabit_genislik", 30, 100, " %")
        d.addWidget(kart)
        d.addStretch()
        return kap

    def _kayit_sekmesi(self):
        kap = QWidget()
        d = QVBoxLayout(kap)
        d.setContentsMargins(0, 10, 0, 0)
        self.metin_kutusu = QPlainTextEdit(readOnly=True,
                                           placeholderText="Söylenenler ve çevirileri burada birikir.")
        d.addWidget(self.metin_kutusu)
        alt = QHBoxLayout()
        alt.addWidget(QPushButton("Kopyala", clicked=lambda: QGuiApplication.clipboard().setText(
            self.metin_kutusu.toPlainText())))
        alt.addWidget(QPushButton("TXT kaydet", clicked=self._txt_kaydet))
        alt.addStretch()
        alt.addWidget(QPushButton("Temizle", clicked=self._temizle))
        d.addLayout(alt)
        return kap

    # ================= kurulum ve kontrol =================
    def _kurulum_sekmesi(self):
        kap = QWidget()
        d = QVBoxLayout(kap)
        d.setContentsMargins(0, 10, 0, 0)
        kart, g = self._kart()
        self.denetim = {}
        for sira, (anahtar, ad) in enumerate((
                ("kart", "Ekran kartı"), ("kutuphane", "Kart kütüphaneleri"),
                ("model", "Tanıma modelleri"), ("yedek", "Yedek çeviri modeli"),
                ("mikrofon", "Mikrofon"), ("internet", "Çeviri bağlantısı"))):
            g.addWidget(QLabel(ad), sira, 0)
            self.denetim[anahtar] = QLabel("…", objectName="soluk", wordWrap=True)
            g.addWidget(self.denetim[anahtar], sira, 1)
        g.setColumnStretch(1, 1)

        self.kur_dugmesi = QPushButton("Eksikleri indir", objectName="baslat", clicked=self._indir)
        g.addWidget(self.kur_dugmesi, 6, 0, 1, 2)
        self.cubuk = QProgressBar(textVisible=False, maximum=1000)
        g.addWidget(self.cubuk, 7, 0, 1, 2)
        self.cubuk_yazisi = QLabel("", objectName="soluk", wordWrap=True)
        g.addWidget(self.cubuk_yazisi, 8, 0, 1, 2)
        g.addWidget(QPushButton("Yeniden kontrol et", clicked=self._kontrol_et), 9, 0, 1, 2)
        d.addWidget(kart)
        d.addStretch()
        return kap

    def _kontrol_et(self):
        def yaz(anahtar, tamam, yazi):
            self.denetim[anahtar].setText(("✔ " if tamam else "✖ ") + yazi)
            self.denetim[anahtar].setStyleSheet(f"color:{'#4ade80' if tamam else '#fbbf24'};")

        if self.kart:
            yaz("kart", True, f"{self.kart[0]} ({self.kart[1]:.0f} GB)")
            var = kurulum.kutuphaneler_var()
            yaz("kutuphane", var, "kurulu" if var else "indirilecek (1,2 GB)")
        else:
            yaz("kart", True, "NVIDIA kart yok, işlemci kullanılacak")
            yaz("kutuphane", True, "gerekmiyor")
        var = sum(kurulum.model_var(a) for a in kurulum.MODELLER)
        hepsi = var == len(kurulum.MODELLER)
        yaz("model", hepsi, "kurulu" if hepsi else f"{var}/{len(kurulum.MODELLER)} kurulu")
        yedek = kurulum.yedek_var()
        yaz("yedek", yedek, "kurulu" if yedek else "indirilecek")
        adlar = [a for a, _ in mikrofonlar()]
        yaz("mikrofon", bool(adlar), f"{len(adlar)} mikrofon bulundu" if adlar else "mikrofon bulunamadı")

        self.denetim["internet"].setText("deneniyor…")

        def internet():
            try:
                _google("merhaba", "tr", "en")
                self.kopru.ilerleme.emit("internet:1", 0)
            except Exception:
                self.kopru.ilerleme.emit("internet:0", 0)

        threading.Thread(target=internet, daemon=True).start()

        if not self.kuruluyor:
            gb = sum(e[1] for e in kurulum.eksikler(self.kart))
            self.kur_dugmesi.setEnabled(gb > 0)
            self.kur_dugmesi.setText(f"Eksikleri indir ({gb:.1f} GB)" if gb else "Her şey hazır")

    def _baslangic_kontrolu(self):
        self._kontrol_et()
        eksik = kurulum.eksikler(self.kart)
        if kurulum.model_var(kurulum.onerilen_model(self.kart)):
            self._modeli_yukle()
        else:
            self.sekmeler.setCurrentWidget(self.kurulum_sekmesi)
        if eksik:
            self._indir()       # her şey kendiliğinden iner, kullanıcıya bir şey sorulmaz

    def _modeli_yukle(self):
        if self.tanima.model is None and not self.tanima.yukleniyor:
            self.durum.setText("Model yükleniyor…")
            self.tanima.modeli_yukle(kurulum.onerilen_model(self.kart))

    def _indir(self):
        eksik = kurulum.eksikler(self.kart)
        if self.kuruluyor or not eksik:
            return
        self.kuruluyor = True
        self.kur_dugmesi.setEnabled(False)
        self.kur_dugmesi.setText("İndiriliyor…")
        ana = kurulum.onerilen_model(self.kart)

        def calis():
            son = [0.0]

            def ilerleme(yazi, oran):
                if oran >= 1 or time.monotonic() - son[0] > 0.2:
                    son[0] = time.monotonic()
                    self.kopru.ilerleme.emit(yazi, oran)

            def bitti(ad):
                if ad == ana:       # kalanlar inerken dinleme başlayabilir
                    self.kopru.ana_hazir.emit()

            try:
                kurulum.kur(eksik, ilerleme, bitti)
                self.kopru.kuruldu.emit("")
            except Exception as e:
                self.kopru.kuruldu.emit(f"{type(e).__name__}: {e}")

        threading.Thread(target=calis, daemon=True).start()

    def _ilerleme(self, yazi, oran):
        if yazi.startswith("internet:"):
            tamam = yazi.endswith("1")
            self.denetim["internet"].setText("✔ çalışıyor" if tamam else "✖ ulaşılamadı")
            self.denetim["internet"].setStyleSheet(f"color:{'#4ade80' if tamam else '#fbbf24'};")
            return
        self.cubuk.setValue(int(oran * 1000))
        self.cubuk_yazisi.setText(f"{yazi}: %{oran * 100:.0f}")
        if self.tanima.model is None and not self.tanima.yukleniyor:
            self.durum.setText("İndiriliyor…")

    def _kuruldu(self, hata):
        self.kuruluyor = False
        if hata:
            self.cubuk_yazisi.setText(f"İndirme yarıda kaldı: {hata}. Düğmeye basınca kaldığı yerden sürer.")
            if self.tanima.model is None:
                self.durum.setText("Kurulum tamamlanmadı")
        else:
            self.cubuk.setValue(1000)
            self.cubuk_yazisi.setText("Kurulum tamam.")
        self._kontrol_et()

    # ================= olaylar =================
    def _gorunum_degisti(self):
        self.altyazi.yenile()
        self._kayit_saati.start()
        if not self.dinliyor:
            self._ornek_goster()

    def _konum_tasindi(self, yuzde):
        self.konum.setValue(yuzde)

    def _ornek(self):
        if self.dinliyor:
            return
        h, k = self.hedef.currentData(), self.kaynak.currentData() or "tr"
        self.altyazi.goster(ORNEK.get(h, ORNEK["en"]), h in ayarlar.SAGDAN_SOLA,
                            ORNEK.get(k, ORNEK["tr"]), k in ayarlar.SAGDAN_SOLA, sureli=False)

    def _gizle_goster(self):
        self._alt_yazi_gorunur(not self.altyazi.isVisible())
        self._ornek()

    def _alt_yazi_gorunur(self, gorunur):
        self.altyazi.setVisible(gorunur)
        self.gizle.setText("Alt yazıyı gizle" if gorunur else "Alt yazıyı göster")

    def _ornek_goster(self):
        self._alt_yazi_gorunur(True)
        self._ornek()

    def _dilleri_degistir(self):
        k, h = self.kaynak.currentData(), self.hedef.currentData()
        if not k:
            return
        self.kaynak.setCurrentIndex(self.kaynak.findData(h))
        self.hedef.setCurrentIndex(self.hedef.findData(k))

    def _dil_degisti(self):
        kaynak_degisti = self.kaynak.currentData() != self.ayar["kaynak"]
        self.ayar["kaynak"] = self.kaynak.currentData()
        self.ayar["hedef"] = self.hedef.currentData()
        self._kayit_saati.start()
        if self.dinliyor and kaynak_degisti:
            self._durdur()
            self._baslat()
        elif not self.dinliyor:
            self._ornek()

    def _mikrofon_degisti(self):
        self.ayar["mikrofon"] = self.mikrofon.currentData()
        self._kayit_saati.start()
        if self.dinliyor:
            self._durdur()
            self._baslat()

    def _model_hazir(self, aygit):
        self.model_hazir = True
        self.baslat.setEnabled(True)
        self.durum.setText(f"Hazır · {aygit}")
        self._kontrol_et()

    def _ac_kapat(self):
        self._durdur() if self.dinliyor else self._baslat()

    def _baslat(self):
        # cümle cümle akışta ara yazıya gerek yok; işlemci boşuna yorulmasın
        self.tanima.ara_yaz = self.ayar["akis"] == "anlik"
        try:
            self.tanima.baslat(self.ayar["mikrofon"], self.ayar["kaynak"])
        except Exception as e:
            self._hata(f"Mikrofon açılamadı: {e}")
            return
        self.dinliyor = True
        self.parcalar.clear()
        self.altyazi.temizle()
        self._alt_yazi_gorunur(True)
        self._dugme("Dinlemeyi Durdur")
        self.durum.setText("● Dinliyorum")

    def _durdur(self):
        self.tanima.durdur()
        self.dinliyor = False
        self.altyazi.temizle()
        self._alt_yazi_gorunur(False)
        self._dugme("Dinlemeyi Başlat")
        self.durum.setText("Durduruldu")

    def _dugme(self, yazi):
        self.baslat.setText(yazi)
        self.baslat.setProperty("dinliyor", self.dinliyor)
        self.baslat.style().unpolish(self.baslat)
        self.baslat.style().polish(self.baslat)

    def _hata(self, mesaj):
        self.durum.setText(mesaj[:90])
        self.durum.setToolTip(mesaj)

    # ---------- metin akışı ----------
    def _tanindi(self, no, metin, dil, kesin):
        if not metin:
            if no in self.parcalar:
                del self.parcalar[no]
                self._ekrana_yaz()
            return
        parca = self.parcalar.setdefault(no, [metin, "", False])
        if parca[2]:
            return
        parca[0] = metin
        anlik = self.ayar["akis"] == "anlik"
        if kesin or anlik:
            self.cevirmen.ekle(no, metin, dil, self.ayar["hedef"], kesin)
        if anlik and self.ayar["orijinal_goster"]:
            self._ekrana_yaz()

    def _cevrildi(self, no, metin, ceviri, kesin):
        parca = self.parcalar.get(no)
        if parca is None or parca[2]:
            return
        parca[1], parca[2] = ceviri, kesin
        if kesin:
            parca[0] = metin
            self.kayit.append((time.strftime("%H:%M:%S"), metin, ceviri))
            satir = f"[{self.kayit[-1][0]}] {metin}"
            if ceviri != metin:
                satir += f"\n            → {ceviri}"
            self.metin_kutusu.appendPlainText(satir)
        for eski in sorted(self.parcalar)[:-4]:
            del self.parcalar[eski]
        if self.ayar["akis"] == "anlik":
            self._ekrana_yaz()
        elif kesin:
            self.altyazi.sira_ekle(ceviri, self.ayar["hedef"] in ayarlar.SAGDAN_SOLA,
                                   metin, self.ayar["kaynak"] in ayarlar.SAGDAN_SOLA)

    def _ekrana_yaz(self):
        sirali = [self.parcalar[n] for n in sorted(self.parcalar)]
        ceviri = " ".join(p[1] for p in sirali if p[1])
        kaynak = " ".join(p[0] for p in sirali)
        hedef, dil = self.ayar["hedef"], self.ayar["kaynak"]
        self.altyazi.goster(ceviri, hedef in ayarlar.SAGDAN_SOLA, kaynak, dil in ayarlar.SAGDAN_SOLA)

    # ---------- kayıt ----------
    def _txt_kaydet(self):
        yol, _ = QFileDialog.getSaveFileName(
            self, "Kaydet", time.strftime("ceviriyorum-%Y-%m-%d-%H%M.txt"), "Metin (*.txt)")
        if yol:
            try:
                with open(yol, "w", encoding="utf-8") as d:
                    d.write(self.metin_kutusu.toPlainText())
            except OSError as e:
                self._hata(f"Kaydedilemedi: {e}")

    def _temizle(self):
        self.kayit.clear()
        self.parcalar.clear()
        self.metin_kutusu.clear()
        self.altyazi.temizle()

    def closeEvent(self, olay):
        if self.dinliyor:
            self._durdur()
        ayarlar.kaydet(self.ayar)
        self.altyazi.close()
        olay.accept()
        QApplication.quit()


def kontrol():
    """`--kontrol` (ve `--kur`): pencere açmadan kurup/deneyip sonucu kontrol.txt'ye yazar."""
    from tanima import Tanima, _cuda_yollari
    satirlar = []
    try:
        kart = kurulum.ekran_karti()
        ad = kurulum.onerilen_model(kart)
        satirlar.append(f"kart={kart} model={ad}")
        if "--kur" in sys.argv:
            kurulum.kur(kurulum.eksikler(kart), lambda *a: None)
        sonuc = []
        t = Tanima(sonuc.append, None, None, None, sonuc.append)
        t._yukle(ad)
        satirlar.append(f"tanima={sonuc}")
        if kurulum.yedek_var():
            _cuda_yollari()
            satirlar.append("yedek=" + yerel_ceviri.cevir("Bugün hava çok güzel.", "tr", "en"))
    except Exception as e:
        satirlar.append(f"HATA: {type(e).__name__}: {e}")
    (ayarlar.KOK / "kontrol.txt").write_text("\n".join(satirlar), encoding="utf-8")


def main():
    if sys.stdout is None:      # pythonw: konsol yok, hataları dosyaya yaz
        sys.stdout = sys.stderr = open(ayarlar.KOK / "hata.log", "w", encoding="utf-8", buffering=1)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("kenyoste.ceviriyorum")
    if "--kontrol" in sys.argv or "--kur" in sys.argv:
        return kontrol()
    uygulama = QApplication(sys.argv)
    uygulama.setStyle("Fusion")
    for font in (ayarlar.KAYNAKLAR / "fontlar").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(font))
    uygulama.setStyleSheet(GORUNUM)
    uygulama.setWindowIcon(QIcon(str(ayarlar.KAYNAKLAR / "simge.ico")))
    panel = Panel()
    panel.resize(600, 760)
    panel.show()
    sys.exit(uygulama.exec())


if __name__ == "__main__":
    main()
