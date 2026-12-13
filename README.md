# Çeviriyorum — masaüstü canlı alt yazı çevirisi

Mikrofonu dinler, konuşmayı yazıya döker, seçtiğin dile çevirir ve ekranın üstünde duran bir alt yazı olarak gösterir. Ücretsiz; hesap ya da API anahtarı gerekmez.

*Free live speech translation subtitles for Windows: local Whisper recognition, always-on-top stylable overlay.*

**Web sürümü:** kurulum yapmadan tarayıcıda denemek için [kenyoste.com/ceviriyorum](https://kenyoste.com/ceviriyorum/). Bu depo masaüstü programını içerir.

![Hazır alt yazı stilleri](docs/altyazi.png)

## İndir

**[Ceviriyorum.exe](https://github.com/kenyoste/ceviriyorum/releases/latest/download/Ceviriyorum.exe)** — tek dosya, kurulum sihirbazı içinde.

1. Exe'yi indirip çalıştır. İmzasız olduğu için Windows uyarabilir: **Ek bilgi → Yine de çalıştır**.
2. İlk açılışta program bilgisayarını kontrol eder ve gereken her şeyi **kendiliğinden** indirir. Hiçbir seçim yapmana gerek yok.
3. Ana model inince dinlemeye başlayabilirsin; kalanlar arka planda iner. Yarıda kalan indirme kaldığı yerden sürer.

**İndirme boyutu:** yaklaşık 3,7 GB (tüm modeller), NVIDIA kartı olanlarda ayrıca 1,2 GB ekran kartı kütüphanesi. Program hangi modeli kullanacağına bilgisayara göre kendisi karar verir.

Modeller ve ayarlar `%LOCALAPPDATA%\Ceviriyorum` klasöründe durur. Kaldırmak için exe'yi ve bu klasörü silmek yeterli.

## Özellikler

- Her pencerenin üstünde duran, sürüklenebilir ve tıklamaya kapatılabilir alt yazı (en fazla 2 satır)
- İki akış: **cümle cümle** (film altyazısı gibi) ya da **anlık** (konuşurken akar)
- Sabit veya yazıya göre büyüyen kutu, ayarlanabilir genişlik
- 5 hazır stil; yazı tipi, boyut, renk, kontur, gölge, zemin, köşe, hizalama
- 17 dil ve otomatik dil algılama
- Konuşma kaydını kopyalama ve TXT olarak kaydetme

![Yönetim paneli](docs/panel.png)

## Gereksinimler

- Windows 10/11 (64 bit), mikrofon, internet (kurulum ve çeviri için)
- NVIDIA ekran kartı zorunlu değil. Kart yoksa işlemcide küçük bir modelle çalışır: hata oranı daha yüksektir ve alt yazı biraz daha geriden gelir.

## Gizlilik

Ses bilgisayarından çıkmaz; tanıma yerel [faster-whisper](https://github.com/SYSTRAN/faster-whisper) ile yapılır. Çeviri için yazıya dönen metin Google Translate'in anahtarsız (resmi olmayan) adresine, o çalışmazsa [MyMemory](https://mymemory.translated.net/) servisine gönderilir. İkisi de olmazsa (kota, internet yok) çeviri bilgisayarda [NLLB-200 1.3B](https://huggingface.co/facebook/nllb-200-distilled-1.3B) modeliyle yapılır; model ilk açılışta diğerleriyle birlikte iner (1,4 GB). Kalitesi internet servislerinden biraz düşüktür.

## Kaynaktan çalıştırma

Python 3.11 ile:

```bat
py -3.11 -m venv venv
venv\Scripts\pip install -r gereksinimler.txt
venv\Scripts\python ceviriyorum.py
```

Kurulumdan sonra `Ceviriyorum.vbs` ile konsol penceresi olmadan açılır. Exe üretmek için:

```bat
venv\Scripts\pip install pyinstaller
venv\Scripts\python derle.py
```

| Dosya | Görevi |
|---|---|
| `ceviriyorum.py` | Yönetim paneli |
| `altyazi.py` | Alt yazı penceresi |
| `tanima.py` | Mikrofon ve konuşma tanıma |
| `ceviri.py` | Çeviri |
| `kurulum.py` | Bilgisayar kontrolü ve doğrulamalı indirme |
| `yerel_ceviri.py` | Yedek, internetsiz çeviri |
| `ayarlar.py` | Diller, ayarlar, hazır stiller |

## Lisans

Kod [MIT](LICENSE) lisanslıdır. `fontlar/` klasöründeki Kanit, Oswald ve Noto Sans yazı tipleri SIL Open Font License 1.1 ile dağıtılır. Exe paketi ayrıca Qt/PySide6 (LGPL), faster-whisper ve CTranslate2 (MIT) içerir. NVIDIA cuBLAS/cuDNN pakette değildir; kurulum sırasında NVIDIA'nın PyPI paketlerinden indirilir (NVIDIA lisansı). Ayrıca indirilen yedek çeviri modeli NLLB-200 [CC-BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) lisanslıdır: **ticari amaçla kullanılamaz**.
