"""Probe which MMS-TTS repositories exist on the gitcode mirror."""
import subprocess

CANDIDATES = {
    "af": ["afr"], "sq": ["sqi", "alb"], "ar": ["ara"], "hy": ["hye", "arm"],
    "eu": ["eus", "baq"], "bn": ["ben"], "bg": ["bul"], "ca": ["cat"],
    "cs": ["ces", "cze"], "da": ["dan"], "nl": ["nld", "dut"], "et": ["est"],
    "fi": ["fin"], "fr": ["fra", "fre"], "ka": ["kat", "geo"], "el": ["ell", "gre"],
    "gu": ["guj"], "he": ["heb"], "hi": ["hin"], "hu": ["hun"], "is": ["isl", "ice"],
    "id": ["ind"], "it": ["ita"], "ja": ["jpn"], "kn": ["kan"], "ko": ["kor"],
    "lv": ["lvs", "lav"], "lt": ["lit"], "lb": ["ltz"], "ml": ["mal"],
    "mr": ["mar"], "ne": ["npi", "nep"], "no": ["nob", "nor"], "fa": ["pes", "fas", "per"],
    "pl": ["pol"], "pt": ["por"], "ro": ["ron", "rum"], "ru": ["rus"],
    "sr": ["srp"], "si": ["sin"], "sk": ["slk", "slo"], "sl": ["slv"],
    "es": ["spa"], "sw": ["swh", "swa"], "sv": ["swe"], "ta": ["tam"],
    "te": ["tel"], "th": ["tha"], "tr": ["tur"], "uk": ["ukr"], "ur": ["urd"],
    "uz": ["uzb"], "vi": ["vie"], "cy": ["cym", "wel"],
    "my": ["mya", "bur"], "km": ["khm"], "lo": ["lao"], "mn": ["mon"],
    "am": ["amh"], "so": ["som"], "ha": ["hau"], "yo": ["yor"], "pa": ["pan"],
    "sd": ["snd"], "ps": ["pbt", "pus"], "fil": ["tgl", "fil"], "gl": ["glg"],
    "mt": ["mlt"], "hr": ["hrv"], "ga": ["gle"], "mk": ["mkd", "mac"],
    "ms": ["zlm", "msa", "may"], "ky": ["kir"], "tg": ["tgk"], "tk": ["tuk"],
    "az": ["azj", "aze"], "kk": ["kaz"], "ug": ["uig"], "zh": ["cmn"], "en": ["eng"],
}


def probe(code):
    url = "https://gitcode.com/hf_mirrors/facebook/mms-tts-%s" % code
    out = subprocess.run(["curl.exe", "-s", "-o", "NUL", "-m", "15",
                          "-w", "%{http_code}", url],
                         capture_output=True, text=True)
    return out.stdout.strip()


hits = {}
for iso, codes in sorted(CANDIDATES.items()):
    for code in codes:
        status = probe(code)
        if status in ("200", "301", "302"):
            hits[iso] = code
            print("%-4s -> %-4s ok" % (iso, code), flush=True)
            break
    else:
        print("%-4s -> none" % iso, flush=True)

print("")
print("covered=%d" % len(hits))
print(hits)
