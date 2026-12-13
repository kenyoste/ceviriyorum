"""Her şeyin üstünde duran, ekranı yatay kaplayan alt yazı penceresi."""
from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QPainter,
                           QPainterPath, QPen, QTextLayout, QTextOption)
from PySide6.QtWidgets import QWidget

KENAR = 28      # yazı ile kutu kenarı arası
DOLGU = 14


def satirlara_bol(metin: str, font: QFont, genislik: float, sagdan: bool) -> list:
    duzen = QTextLayout(metin, font)
    secenek = QTextOption()
    secenek.setWrapMode(QTextOption.WordWrap if " " in metin else QTextOption.WrapAnywhere)
    secenek.setTextDirection(Qt.RightToLeft if sagdan else Qt.LeftToRight)
    duzen.setTextOption(secenek)
    duzen.beginLayout()
    satirlar = []
    while True:
        satir = duzen.createLine()
        if not satir.isValid():
            break
        satir.setLineWidth(genislik)
        # QTextLayout konumları UTF-16 birimindedir
        ham = metin.encode("utf-16-le")
        bas, uz = satir.textStart() * 2, satir.textLength() * 2
        satirlar.append(ham[bas:bas + uz].decode("utf-16-le", "ignore").strip())
    duzen.endLayout()
    return [s for s in satirlar if s]


def sayfalara_bol(metin: str, font: QFont, genislik: float, sagdan: bool, satir: int) -> list:
    """Uzun cümleyi ekrana sığan bloklara ayırır; mümkünse noktalama yerinden böler."""
    kelimeler = metin.split() if " " in metin else list(metin)
    ara = " " if " " in metin else ""
    sayfalar = []
    while kelimeler:
        n = 1
        while n < len(kelimeler) and len(satirlara_bol(ara.join(kelimeler[:n + 1]), font, genislik, sagdan)) <= satir:
            n += 1
        if n < len(kelimeler):
            for i in range(n, n // 2, -1):
                if kelimeler[i - 1][-1] in ".!?,;:…،؟。！？、，":
                    n = i
                    break
            else:
                if len(kelimeler) - n < 3:      # son blokta tek iki kelime kalmasın
                    n = max(1, n - 2)
        sayfalar.append(ara.join(kelimeler[:n]))
        kelimeler = kelimeler[n:]
    return sayfalar


def dengeli_satirlar(metin: str, font: QFont, genislik: float, sagdan: bool) -> list:
    """Satır sayısını artırmadan satırları birbirine yakın uzunlukta yapar."""
    satirlar = satirlara_bol(metin, font, genislik, sagdan)
    if len(satirlar) < 2:
        return satirlar
    alt, ust = genislik / len(satirlar) * 0.8, genislik
    for _ in range(8):
        orta = (alt + ust) / 2
        if len(satirlara_bol(metin, font, orta, sagdan)) > len(satirlar):
            alt = orta
        else:
            ust = orta
    return satirlara_bol(metin, font, ust, sagdan)


class AltYazi(QWidget):
    tasindi = Signal(int)       # yeni dikey konum yüzdesi

    def __init__(self, ayar: dict):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("Çeviriyorum alt yazı")
        self.ayar = ayar
        self.metin = ""
        self.kaynak_metin = ""
        self.sagdan = False
        self.kaynak_sagdan = False
        self._surukle = None
        self.blok = False           # True: ekranda bir cümle bloğu var (kayan yazı değil)
        self._sira = deque()        # sırada bekleyen bloklar
        self._sil = QTimer(self, singleShot=True, timeout=self.temizle)
        self._sure = QTimer(self, singleShot=True, timeout=self._siradaki)
        self._opaklik = 1.0
        self._belir = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=180)
        self._belir.valueChanged.connect(self._opaklik_degisti)
        # bazı uygulamalar öne geçince alt yazıyı tekrar en üste al
        QTimer(self, interval=2000, timeout=lambda: self.isVisible() and self.raise_()).start()
        self.yenile()

    # ---------- yerleşim ----------
    def _ekran(self):
        ekranlar = QGuiApplication.screens()
        return ekranlar[min(self.ayar["ekran"], len(ekranlar) - 1)].availableGeometry()

    def _font(self, oran=1.0):
        s = self.ayar["stil"]
        f = QFont(s["yazi_tipi"])
        f.setPixelSize(max(10, int(s["boyut"] * oran)))
        f.setBold(s["kalin"])
        f.setItalic(s["italik"])
        return f

    def _yukseklik(self):
        satir = QFontMetricsF(self._font()).height()
        return int(satir * self.ayar["stil"]["satir"] + DOLGU * 2 + 8)

    def yenile(self):
        """Stil veya yerleşim ayarı değişince çağrılır."""
        e = self._ekran()
        g = int(e.width() * self.ayar["sabit_genislik" if self.ayar["sabit_kutu"] else "genislik"] / 100)
        y = self._yukseklik()
        x = e.x() + (e.width() - g) // 2
        ust = e.y() + int((e.height() - y) * self.ayar["konum_y"] / 100)
        self.setGeometry(x, ust, g, y)
        kilitli = self.ayar["kilitli"]
        if bool(self.windowFlags() & Qt.WindowTransparentForInput) != kilitli:
            gorunur = self.isVisible()
            self.setWindowFlag(Qt.WindowTransparentForInput, kilitli)
            if gorunur:
                self.show()
        self.setCursor(Qt.ArrowCursor if kilitli else Qt.SizeVerCursor)
        self.update()

    # ---------- içerik ----------
    def goster(self, metin, sagdan, kaynak_metin="", kaynak_sagdan=False, sureli=True):
        self._sira.clear()
        self._sure.stop()
        self._belir.stop()
        self.blok, self._opaklik = False, 1.0
        self.metin, self.sagdan = metin, sagdan
        self.kaynak_metin, self.kaynak_sagdan = kaynak_metin, kaynak_sagdan
        self._sil.stop()
        if sureli and self.ayar["silinme_sn"]:
            self._sil.start(self.ayar["silinme_sn"] * 1000)
        self.update()

    def sira_ekle(self, metin, sagdan, kaynak_metin="", kaynak_sagdan=False):
        """Biten cümleyi film altyazısı gibi blok blok sıraya koyar."""
        cift = self.ayar["orijinal_goster"] and self.ayar["stil"]["satir"] == 2
        satir = 1 if cift else self.ayar["stil"]["satir"]
        gen = self._yazi_genisligi()
        sayfalar = sayfalara_bol(metin, self._font(), gen, sagdan, satir)
        if not sayfalar:
            return
        # orijinal metni de aynı sayıda parçaya böl
        k, n = kaynak_metin.split(), len(sayfalar)
        for i, sayfa in enumerate(sayfalar):
            parca = " ".join(k[len(k) * i // n:len(k) * (i + 1) // n])
            self._sira.append((sayfa, sagdan, parca, kaynak_sagdan))
        if not self._sure.isActive():
            self._siradaki()

    def _siradaki(self):
        if not self._sira:
            return
        self.metin, self.sagdan, self.kaynak_metin, self.kaynak_sagdan = self._sira.popleft()
        self.blok = True
        # okuma süresi; sıra biriktiyse yetişmek için kısalt
        hiz, en_az = (26, 1.0) if len(self._sira) > 1 else (17, 1.6)
        self._sure.start(int(max(en_az, min(6.0, len(self.metin) / hiz)) * 1000))
        self._sil.stop()
        if self.ayar["silinme_sn"]:
            self._sil.start(self._sure.interval() + self.ayar["silinme_sn"] * 1000)
        self._belir.stop()
        self._opaklik = 0.0
        self._belir.start()
        self.update()

    def _opaklik_degisti(self, deger):
        self._opaklik = deger
        self.update()

    def _yazi_genisligi(self):
        sabit = self.ayar["sabit_kutu"]
        return self.width() - (DOLGU * 4 if sabit else 2 * (KENAR + DOLGU))

    def temizle(self):
        self._sil.stop()
        self._sure.stop()
        self._sira.clear()
        self.metin = self.kaynak_metin = ""
        self.update()

    def _satirlar(self):
        """[(metin, font, renk, sagdan)] — en fazla ayardaki satır kadar, hep son kısım."""
        s = self.ayar["stil"]
        gen = self._yazi_genisligi()
        yazi = QColor(s["yazi_rengi"])
        if self.ayar["orijinal_goster"] and self.kaynak_metin and s["satir"] == 2:
            kf = self._font(0.72)
            ust = satirlara_bol(self.kaynak_metin, kf, gen, self.kaynak_sagdan)[-1:]
            alt = satirlara_bol(self.metin, self._font(), gen, self.sagdan)[-1:]
            return ([(t, kf, QColor(s["kaynak_rengi"]), self.kaynak_sagdan) for t in ust]
                    + [(t, self._font(), yazi, self.sagdan) for t in alt])
        f = self._font()
        bol = dengeli_satirlar if self.blok else satirlara_bol
        return [(t, f, yazi, self.sagdan)
                for t in bol(self.metin, f, gen, self.sagdan)[-s["satir"]:]]

    # ---------- çizim ----------
    def paintEvent(self, _olay):
        s = self.ayar["stil"]
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)

        satirlar = self._satirlar() if (self.metin or self.kaynak_metin) else []
        sabit = self.ayar["sabit_kutu"]
        # sabit kutu yazı yokken de yerinde durur
        if not satirlar and not sabit:
            if not self.ayar["kilitli"]:
                # taşınabilsin diye boşken ince bir çerçeve
                p.setPen(QPen(QColor(255, 255, 255, 90), 1, Qt.DashLine))
                p.setBrush(QColor(0, 0, 0, 40))
                p.drawRoundedRect(QRectF(self.rect()).adjusted(KENAR, 2, -KENAR, -2), 8, 8)
            return

        olculer = [QFontMetricsF(f) for _, f, _, _ in satirlar]
        genislikler = [m.horizontalAdvance(t) for m, (t, *_) in zip(olculer, satirlar)]
        toplam = sum(m.height() for m in olculer)
        kutu_g = min(max(genislikler, default=0) + DOLGU * 4, self.width() - 2.0 * KENAR)
        kutu_y = toplam + DOLGU * 2
        kutu_x = {"sol": KENAR, "sag": self.width() - KENAR - kutu_g}.get(
            s["hizalama"], (self.width() - kutu_g) / 2)
        if sabit:
            kutu_x, kutu_g = 0.0, float(self.width())
            kutu_y = QFontMetricsF(self._font()).height() * s["satir"] + DOLGU * 2
        # kutu pencerenin alt yarısındaysa aşağıya, üst yarısındaysa yukarıya yaslanır
        kutu_ust = self.height() - kutu_y - 2 if self.ayar["konum_y"] >= 50 else 2

        # Tamamen saydam pikseller tıklanamaz; taşıma için neredeyse görünmez zemin bırak
        if not self.ayar["kilitli"]:
            p.fillRect(self.rect(), QColor(0, 0, 0, 2))

        if s["zemin_opakligi"]:
            zemin = QColor(s["zemin_rengi"])
            zemin.setAlphaF(s["zemin_opakligi"] / 100)
            p.setPen(Qt.NoPen)
            p.setBrush(zemin)
            p.drawRoundedRect(QRectF(kutu_x, kutu_ust, kutu_g, kutu_y), s["kose"], s["kose"])

        # cümle bloğu kutuda dikey ortalanır; kayan yazı üstten başlar ki zıplamasın
        y = kutu_ust + ((kutu_y - toplam) / 2 if self.blok else DOLGU)
        p.setOpacity(self._opaklik)
        for (metin, font, renk, sagdan), olcu, gen in zip(satirlar, olculer, genislikler):
            x = {"sol": kutu_x + DOLGU * 2, "sag": kutu_x + kutu_g - DOLGU * 2 - gen}.get(
                s["hizalama"], (self.width() - gen) / 2)
            yol = QPainterPath()
            p.setLayoutDirection(Qt.RightToLeft if sagdan else Qt.LeftToRight)
            yol.addText(QPointF(x, y + olcu.ascent()), font, metin)
            if s["golge"]:
                p.fillPath(yol.translated(2.5, 3), QColor(0, 0, 0, 150))
            if s["kontur"]:
                p.strokePath(yol, QPen(QColor(s["kontur_rengi"]), s["kontur"] * 2,
                                       Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.fillPath(yol, renk)
            y += olcu.height()

    # ---------- sürükleme ----------
    def mousePressEvent(self, o):
        if o.button() == Qt.LeftButton:
            self._surukle = o.globalPosition().y() - self.y()

    def mouseMoveEvent(self, o):
        if self._surukle is None:
            return
        e = self._ekran()
        bos = max(1, e.height() - self.height())
        yuzde = round((o.globalPosition().y() - self._surukle - e.y()) / bos * 100)
        self.ayar["konum_y"] = max(0, min(100, yuzde))
        self.yenile()
        self.tasindi.emit(self.ayar["konum_y"])

    def mouseReleaseEvent(self, _o):
        self._surukle = None
