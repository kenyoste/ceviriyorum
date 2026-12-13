"""İnternet servisleri olmayınca devreye giren, bilgisayarda çalışan çeviri (NLLB-200 1.3B, CC-BY-NC 4.0)."""
import re
import threading

from ayarlar import KOK

MODEL = "JustFrederik/nllb-200-distilled-1.3B-ct2-int8"

# uygulamadaki dil kodu -> NLLB dil kodu
KODLAR = {
    "tr": "tur_Latn", "en": "eng_Latn", "ar": "arb_Arab", "fr": "fra_Latn", "de": "deu_Latn",
    "es": "spa_Latn", "it": "ita_Latn", "pt": "por_Latn", "nl": "nld_Latn", "ru": "rus_Cyrl",
    "az": "azj_Latn", "fa": "pes_Arab", "ur": "urd_Arab", "id": "ind_Latn", "zh": "zho_Hans",
    "ja": "jpn_Jpan", "ko": "kor_Hang",
}
KLASOR = KOK / "model-ceviri"

_kilit = threading.Lock()
_model = None
_sp = None


def indirildi() -> bool:
    return (KLASOR / "model.bin").exists() and (KLASOR / "sentencepiece.bpe.model").exists()


def indir() -> None:
    from huggingface_hub import snapshot_download
    snapshot_download(MODEL, local_dir=str(KLASOR), ignore_patterns=["tokenizer*", "*.md"])


def _yukle():
    global _model, _sp
    import ctranslate2
    import sentencepiece
    if ctranslate2.get_cuda_device_count() > 0:
        try:
            _model = ctranslate2.Translator(str(KLASOR), device="cuda", compute_type="int8_float16")
        except Exception as e:
            print("Çeviri modeli ekran kartında açılamadı:", e)
    if _model is None:
        _model = ctranslate2.Translator(str(KLASOR), device="cpu", compute_type="int8")
    # sentencepiece Türkçe karakterli yolu açamıyor; dosyayı biz okuyoruz
    _sp = sentencepiece.SentencePieceProcessor(model_proto=(KLASOR / "sentencepiece.bpe.model").read_bytes())


def cevir(metin: str, kaynak: str, hedef: str) -> str:
    with _kilit:
        if _model is None:
            _yukle()
    # model birden fazla cümleyi tek seferde verince bazılarını atlayabiliyor
    cumleler = [c for c in re.split(r"(?<=[.!?…؟。！？])\s*", metin) if c]
    girdi = [_sp.encode(c, out_type=str) + ["</s>", KODLAR[kaynak]] for c in cumleler]
    cikti = _model.translate_batch(girdi, target_prefix=[[KODLAR[hedef]]] * len(girdi),
                                   beam_size=4, max_decoding_length=256)
    ara = "" if hedef in ("zh", "ja") else " "
    return ara.join(_sp.decode(c.hypotheses[0][1:]) for c in cikti).strip()
