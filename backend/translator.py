import os
import re
from typing import Any, Dict
import httpx

INDICTRANS2_MODEL = "ai4bharat/indictrans2-indic-en-1B"
SARVAM_MODEL = "sarvamai/sarvam-translate"

# Normalize digits across Indic scripts to ASCII 0-9
INDIC_DIGIT_TABLES = [
    str.maketrans("०१२३४५६७८९", "0123456789"),  # Devanagari (Hindi/Marathi)
    str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"),  # Bengali
    str.maketrans("੦੧੨੩੪੫੬੭੮੯", "0123456789"),  # Gurmukhi (Punjabi)
    str.maketrans("૦૧૨૩૪૫૬૭૮૯", "0123456789"),  # Gujarati
    str.maketrans("௦௧௨௩௪௫௬௭௮௯", "0123456789"),  # Tamil
    str.maketrans("౦౧౨౩౪౫౬౭౮౯", "0123456789"),  # Telugu
    str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789"),  # Kannada
    str.maketrans("൦൧൨൩൪൫൬൭൮൯", "0123456789"),  # Malayalam
]

INDIC_SCRIPT_RE = re.compile(r"[\u0900-\u0D7F]")

# Devanagari phrase/word replacements (avoid \b because Devanagari matras break \b)
DEVANAGARI_REPLACEMENTS = [
    (r"सरसों का तेल|सरसों तेल|सरसो तेल", "mustard oil"),
    (r"रिफाइंड तेल|खाने का तेल", "refined oil"),
    (r"देसी घी", "desi ghee"),
    (r"तूर दाल|अरहर दाल|तुअर दाल", "toor dal"),
    (r"मूंग दाल", "moong dal"),
    (r"चना दाल", "chana dal"),
    (r"बासमती चावल", "basmati rice"),
    (r"सादा चावल", "normal rice"),
    (r"चाय पत्ती|चाय की पत्ती", "tea powder"),
    (r"लाल मिर्च|मिर्च पाउडर", "red chilli"),
    (r"धनिया पाउडर", "coriander"),
    (r"हल्दी पाउडर", "turmeric"),
    (r"डबल रोटी", "bread"),
    (r"नया आइटम|नया सामान", "new item"),
    (r"ऐड करो|जोड़ो|जोड़ दो", "add"),
    (r"शुरू करो|चालू करो", "start billing"),
    (r"बिल बनाओ|बिल दो|टोटल बताओ|कितना हुआ", "complete bill"),
    (r"पेमेंट हुआ|पैसे मिले|कैश मिला", "payment done"),
    (r"खाता में जोड़ दो|खाते में जोड़ दो|खाता में लिखो|खाते में लिखो|खाते में डाल दो", "add to khata"),
    (r"हटा दो|निकाल दो", "remove"),
    (r"कर दो", "set"),
    (r"का रेट|की कीमत|का भाव", "price"),
    (r"(?:^|\s)आधा(?=\s|$)", " 0.5"),
    (r"(?:^|\s)पाव(?=\s|$)", " 0.25"),
    (r"(?:^|\s)पौने(?=\s|$)", " 0.75"),
    (r"(?:^|\s)डेढ़(?=\s|$)", " 1.5"),
    (r"(?:^|\s)ढाई(?=\s|$)", " 2.5"),
    (r"(?:^|\s)सवा(?=\s|$)", " 1.25"),
    (r"(?:^|\s)एक(?=\s|$)", " 1"),
    (r"(?:^|\s)दो(?=\s|$)", " 2"),
    (r"(?:^|\s)तीन(?=\s|$)", " 3"),
    (r"(?:^|\s)चार(?=\s|$)", " 4"),
    (r"(?:^|\s)पांच(?=\s|$)|(?:^|\s)पाँच(?=\s|$)", " 5"),
    (r"(?:^|\s)छह(?=\s|$)|(?:^|\s)छः(?=\s|$)", " 6"),
    (r"(?:^|\s)सात(?=\s|$)", " 7"),
    (r"(?:^|\s)आठ(?=\s|$)", " 8"),
    (r"(?:^|\s)नौ(?=\s|$)", " 9"),
    (r"(?:^|\s)दस(?=\s|$)", " 10"),
    (r"किलोग्राम|किलो", "kg"),
    (r"ग्राम", "gram"),
    (r"लीटर", "litre"),
    (r"पैकेट", "packet"),
    (r"पीस|नग", "piece"),
    (r"रुपये|रुपए|रुपया", "rupees"),
    (r"(?:^|\s)और(?=\s|$)", " and"),
    (r"आलू|बटाटा", "potato"),
    (r"प्याज|प्याज़|कांदा", "onion"),
    (r"टमाटर", "tomato"),
    (r"आटा", "wheat flour"),
    (r"चावल", "rice"),
    (r"चीनी|शक्कर", "sugar"),
    (r"नमक", "salt"),
    (r"दूध", "milk"),
    (r"घी", "desi ghee"),
    (r"तेल", "oil"),
    (r"दाल", "toor dal"),
    (r"कॉफी|कॉफ़ी", "coffee powder"),
    (r"हल्दी", "turmeric"),
    (r"मिर्च|मिर्ची", "red chilli"),
    (r"धनिया", "coriander"),
    (r"जीरा", "cumin"),
    (r"ब्रेड|पाव", "bread"),
    (r"अंडे|अंडा", "eggs"),
    (r"पनीर", "paneer"),
    (r"दही", "curd"),
    (r"बिस्कुट", "biscuits"),
    (r"मैगी", "maggi"),
    (r"सर्फ", "detergent"),
    (r"साबुन", "bath soap"),
    (r"कोलगेट|मंजन|टूथपेस्ट", "toothpaste"),
    (r"बेसन", "besan"),
    # Telugu common kirana terms, numbers & units
    (r"బంగాళదుంప|ఆలుగడ్డ", "potato"),
    (r"గోధుమ పిండి|పిండి", "wheat flour"),
    (r"ఉల్లిపాయ", "onion"),
    (r"టమాటా|టొమాటో", "tomato"),
    (r"బియ్యం", "rice"),
    (r"పాలు", "milk"),
    (r"చక్కెర|పంచదార", "sugar"),
    (r"ఉప్పు", "salt"),
    (r"పప్పు", "toor dal"),
    (r"నూనె", "oil"),
    (r"కిలో", "kg"),
    (r"లీటర్", "litre"),
    (r"ప్యాకెట్", "packet"),
    (r"రూపాయలు", "rupees"),
    (r"(?:^|\s)ఒక(?=\s|$)", " 1"),
    (r"(?:^|\s)రెండు(?=\s|$)", " 2"),
    (r"(?:^|\s)మూడు(?=\s|$)", " 3"),
    (r"(?:^|\s)అర(?=\s|$)", " 0.5"),
    # Tamil common kirana terms, numbers & units
    (r"உருளைக்கிழங்கு", "potato"),
    (r"கோதுமை மாவு", "wheat flour"),
    (r"வெங்காயம்", "onion"),
    (r"தக்காளி", "tomato"),
    (r"அரிசி", "rice"),
    (r"பால்", "milk"),
    (r"சர்க்கரை", "sugar"),
    (r"உப்பு", "salt"),
    (r"கிலோ", "kg"),
    (r"லிட்டர்", "litre"),
    (r"பாக்கெட்", "packet"),
    (r"(?:^|\s)ஒரு(?=\s|$)", " 1"),
    (r"(?:^|\s)இரண்டு(?=\s|$)", " 2"),
    (r"(?:^|\s)அரை(?=\s|$)", " 0.5"),
    # Kannada common kirana terms, numbers & units
    (r"ಆಲೂಗಡ್ಡೆ", "potato"),
    (r"ಗೋಧಿ ಹಿಟ್ಟು", "wheat flour"),
    (r"ಈರುಳ್ಳಿ", "onion"),
    (r"ಟೊಮೆಟೊ", "tomato"),
    (r"ಅಕ್ಕಿ", "rice"),
    (r"ಹಾಲು", "milk"),
    (r"ಕೆಜಿ|ಕಿಲೋ", "kg"),
    (r"ಲೀಟರ್", "litre"),
    (r"ಪ್ಯಾಕೆಟ್", "packet"),
    (r"(?:^|\s)ಒಂದು(?=\s|$)", " 1"),
    (r"(?:^|\s)ಎರಡು(?=\s|$)", " 2"),
    (r"(?:^|\s)ಅರ್ಧ(?=\s|$)", " 0.5"),
]

# Romanized Indic / Hinglish & English spoken-number replacements
HINGLISH_REPLACEMENTS = [
    (r"\baadha\b|\badha\b|\bara\b|\bhalf\b", "0.5"),
    (r"\bpaav\b|\bpav\b|\bquarter\b", "0.25"),
    (r"\bpaune\b", "0.75"),
    (r"\bdedh\b", "1.5"),
    (r"\bdhai\b", "2.5"),
    (r"\bsava\b|\bsawa\b", "1.25"),
    (r"\bek\b|\boka\b|\bondu\b|\bone\b", "1"),
    (r"\btwo\b", "2"),
    (r"\bteen\b|\bmoodu\b|\bmoonu\b|\bthree\b", "3"),
    (r"\bchar\b|\bchaar\b|\bnaalugu\b|\bfour\b", "4"),
    (r"\bpaanch\b|\bpanch\b|\baidu\b|\bfive\b", "5"),
    (r"\bchhe\b|\bche\b|\bsix\b", "6"),
    (r"\bsaat\b|\bseven\b", "7"),
    (r"\baath\b|\beight\b", "8"),
    (r"\bnau\b|\bnine\b", "9"),
    (r"(?<!\S)das(?!\S)|\bten\b", "10"),
    (r"\bkilo\b|\bkilogram\b|\bkgs\b", "kg"),
    (r"\bgrams\b|\bgram\b|\bgm\b|\bgms\b", "gram"),
    (r"\bliter\b|\bliters\b|\blitres\b|\bltr\b", "litre"),
    (r"\bpackets\b|\bpacket\b|\bpkt\b|\bpkts\b", "packet"),
    (r"\bpieces\b|\bpiece\b|\bpcs\b|\bnag\b", "piece"),
    (r"\b(kg|gram|litre|packet|piece)\s+of\b", r"\1"),
    (r"\brupaye\b|\brupay\b|\brupee\b|\broopayalu\b|\brs\b", "rupees"),
    (r"\bshuru\s*karo\b|\bchalu\s*karo\b", "start billing"),
    (r"\bhata\s*do\b|\bnikal\s*do\b|\bhatao\b", "remove"),
    (r"\bkar\s*do\b|\bkardo\b|\bkr\s*do\b", "set"),
    (r"\badd\s*karo\b|\bjod\s*do\b|\bjodo\b|\bdal\s*do\b|\blikh\s*do\b|\blikho\b", "add"),
    (r"\bkhata\s*mein\b|\bkhate\s*mein\b|\bkhata\s*me\b|\bkhate\s*me\b", "to khata"),
    (r"\bka\s*rate\b|\bka\s*price\b|\bki\s*kimat\b|\bka\s*bhaav\b|\bka\s*bhav\b", "price"),
    (r"\bnaya\s*item\b|\bnew\s*item\b", "new item"),
    (r"\b(ho\s*gaya|hogaya|ho\s*gayi|hogayi|mil\s*gaya|milgaya|mil\s*gaye|mila|de\s*diya|kar\s*diya|bhej\s*diya|hua)\b", "done"),
    (r"\baur\b|\bmariyu\b|\bmatthu\b", "and"),
]


class TranslatorService:
    def __init__(self) -> None:
        self.engine = os.getenv("TRANSLATION_ENGINE", "fallback").strip().lower()
        self.hf_token = os.getenv("HF_TOKEN", "").strip()
        self.ollama_url = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2").strip()

    def get_status(self) -> Dict[str, Any]:
        if self.engine in ("indictrans2", "sarvam"):
            if self.hf_token:
                model_id = INDICTRANS2_MODEL if self.engine == "indictrans2" else SARVAM_MODEL
                return {
                    "engine": self.engine,
                    "model": model_id,
                    "connected": True,
                    "fallback": False,
                    "badge": f"Translation: {self.engine} (HF API)",
                }
            return {
                "engine": self.engine,
                "model": INDICTRANS2_MODEL if self.engine == "indictrans2" else SARVAM_MODEL,
                "connected": False,
                "fallback": True,
                "badge": f"{self.engine} not configured — using Indic→EN fallback",
            }
        return {
            "engine": "fallback",
            "model": "multi-indic-normalizer",
            "connected": True,
            "fallback": True,
            "badge": "Translation: Indic → EN (Ollama + Local)",
        }

    def local_normalize(self, text: str) -> str:
        normalized = text.strip()
        for tbl in INDIC_DIGIT_TABLES:
            normalized = normalized.translate(tbl)

        for pattern, repl in DEVANAGARI_REPLACEMENTS:
            normalized = re.sub(pattern, f" {repl} ", normalized)

        normalized = re.sub(
            r"(^|,\s*|\band\s+|\s+)do\s+(kg|kilo|packet|pkt|litre|liter|piece|pcs|aalu|aata|doodh|anda|ande|bread|maggi|biscuit|potato|milk|wheat|rice|sugar|onion|tomato)\b",
            r"\g<1>2 \2",
            normalized,
            flags=re.IGNORECASE,
        )

        for pattern, repl in HINGLISH_REPLACEMENTS:
            normalized = re.sub(pattern, repl, normalized, flags=re.IGNORECASE)

        normalized = re.sub(r"\s+", " ", normalized).strip()
        return normalized

    async def _translate_via_ollama(self, text: str, source_lang: str) -> str:
        prompt = (
            f"Translate this Indian kirana shop voice command (source language hint: {source_lang}) "
            "into simple, literal English. Keep all numbers, quantities, units (kg, litre, packet, piece), "
            "prices (rupees), and customer names intact. Return ONLY the English translation, nothing else.\n\n"
            f"Input: {text}"
        )
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.post(
                    f"{self.ollama_url}/api/chat",
                    json={
                        "model": self.ollama_model,
                        "stream": False,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                if resp.status_code == 200:
                    out = resp.json().get("message", {}).get("content", "").strip()
                    if out:
                        return out
        except Exception:
            pass
        return ""

    async def translate_to_english(self, text: str, source_lang: str = "auto") -> Dict[str, Any]:
        original = text.strip()
        if not original:
            return {
                "original_text": original,
                "translated_text": "",
                "engine_used": "fallback",
                "fallback_used": True,
                "status_message": "Empty input",
            }

        # 1. HuggingFace IndicTrans2 / Sarvam-Translate if configured
        if self.engine in ("indictrans2", "sarvam") and self.hf_token:
            model_id = INDICTRANS2_MODEL if self.engine == "indictrans2" else SARVAM_MODEL
            url = f"https://api-inference.huggingface.co/models/{model_id}"
            headers = {"Authorization": f"Bearer {self.hf_token}"}
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.post(url, headers=headers, json={"inputs": original})
                    if resp.status_code == 200:
                        data = resp.json()
                        translated = ""
                        if isinstance(data, list) and data:
                            translated = data[0].get("translation_text") or data[0].get("generated_text") or ""
                        elif isinstance(data, dict):
                            translated = data.get("translation_text") or data.get("generated_text") or ""
                        if translated:
                            return {
                                "original_text": original,
                                "translated_text": self.local_normalize(translated),
                                "engine_used": self.engine,
                                "fallback_used": False,
                                "status_message": f"Translated via {model_id}",
                            }
            except Exception:
                pass

        # 2. Translate Indic script OR Romanized Indic/Hinglish into clean English via local Ollama if available
        hinglish_hint_re = re.compile(
            r"\b(karo|kar|hua|hogaya|ho\s*gaya|gaya|gaye|mila|diya|banao|batao|hata|nikal|mein|me|ke|ka|ki|hai|hain|rupaye|kilo|aadha|paav|dedh|dhai|aalu|aata|doodh|pyaz|chawal|cheeni|namak|khata|udhar|paise|kitna)\b",
            re.IGNORECASE,
        )
        if INDIC_SCRIPT_RE.search(original) or hinglish_hint_re.search(original):
            ollama_en = await self._translate_via_ollama(original, source_lang)
            if ollama_en and not INDIC_SCRIPT_RE.search(ollama_en):
                return {
                    "original_text": original,
                    "translated_text": self.local_normalize(ollama_en),
                    "engine_used": f"ollama-translate ({self.ollama_model})",
                    "fallback_used": False,
                    "status_message": f"Translated Indic → English via {self.ollama_model}",
                }

        # 3. Local multi-Indic & Hinglish normalizer fallback
        fallback_text = self.local_normalize(original)
        return {
            "original_text": original,
            "translated_text": fallback_text,
            "engine_used": "fallback",
            "fallback_used": True,
            "status_message": "Normalized via local Indic/Hinglish fallback",
        }


translator_service = TranslatorService()
