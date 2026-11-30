import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx
from rapidfuzz import fuzz, process

VALID_INTENTS = {
    "start_billing",
    "add_item",
    "update_item",
    "remove_item",
    "complete_bill",
    "confirm_payment",
    "add_to_khata",
    "update_price",
    "add_stock",
    "add_alias",
    "remove_alias",
}

UNIT_ALIASES = {
    "kg": "kg",
    "kilo": "kg",
    "kilogram": "kg",
    "kgs": "kg",
    "g": "gram",
    "gm": "gram",
    "gms": "gram",
    "gram": "gram",
    "grams": "gram",
    "l": "litre",
    "ltr": "litre",
    "litre": "litre",
    "liter": "litre",
    "litres": "litre",
    "liters": "litre",
    "packet": "packet",
    "packets": "packet",
    "pkt": "packet",
    "pkts": "packet",
    "piece": "piece",
    "pieces": "piece",
    "pc": "piece",
    "pcs": "piece",
    "nag": "piece",
}

SYSTEM_PROMPT = """You are an AI intent and entity extractor for an Indian Kirana (grocery) shop billing and inventory system.
Given a user command (already normalized to English/Hinglish), return STRICT JSON matching this exact schema:
{
  "intent": "start_billing | add_item | update_item | remove_item | complete_bill | confirm_payment | add_to_khata | update_price | add_stock | add_alias | remove_alias",
  "items": [{"name": "item name", "qty": 1.0, "unit": "kg", "price": null}],
  "customer_name": null,
  "payment_method": "upi | cash | khata | null",
  "alias_to_add": null
}
Rules:
- Return ONLY valid JSON, no markdown, no extra text.
- IMPORTANT: A single sentence often contains MULTIPLE items without commas! Split EVERY item and its quantity into separate entries in "items".
  Example: "1 kg potato 0.5 kg wheat flour 2 packet milk" ->
  {"intent": "add_item", "items": [{"name": "Potato (Aalu)", "qty": 1.0, "unit": "kg", "price": null}, {"name": "Wheat Flour (Aata)", "qty": 0.5, "unit": "kg", "price": null}, {"name": "Milk (Doodh)", "qty": 2.0, "unit": "packet", "price": null}], "customer_name": null, "payment_method": null}
- For update_price / add_stock, put the item name, unit, and new price in "items[0].price".
- For add_to_khata, set "payment_method": "khata" and extract "customer_name".
- For confirm_payment, set "payment_method" to "upi" or "cash".
"""


def build_inventory_lookup(inventory: List[Dict[str, Any]]) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    alias_to_item: Dict[str, Dict[str, Any]] = {}
    choices: List[str] = []
    for item in inventory:
        canonical = item["name"].lower()
        alias_to_item[canonical] = item
        choices.append(canonical)
        clean_main = re.sub(r"\s*\([^)]*\)", "", canonical).strip()
        if clean_main and clean_main not in alias_to_item:
            alias_to_item[clean_main] = item
            choices.append(clean_main)
        for alias in item.get("aliases", []):
            a = alias.lower().strip()
            if a and a not in alias_to_item:
                alias_to_item[a] = item
                choices.append(a)
    return alias_to_item, choices


def match_inventory_item(query_name: str, inventory: List[Dict[str, Any]], threshold: int = 68) -> Optional[Dict[str, Any]]:
    if not query_name or not inventory:
        return None
    q = query_name.lower().strip()
    alias_to_item, choices = build_inventory_lookup(inventory)
    if q in alias_to_item:
        return alias_to_item[q]

    # Check whole-word match against choices (e.g. "potato" inside "fresh potato")
    q_words = set(re.findall(r"[a-z0-9\u0900-\u0D7F]+", q))
    for choice in choices:
        if choice in q_words:
            return alias_to_item[choice]

    # Use token_sort_ratio instead of WRatio to prevent short words like "egg" or "anda"
    # from falsely matching unrelated longer strings via partial_ratio.
    best = process.extractOne(q, choices, scorer=fuzz.token_sort_ratio)
    if best and best[1] >= threshold:
        return alias_to_item[best[0]]
    return None


def match_customer_name(text: str, customers: List[Dict[str, Any]]) -> Optional[str]:
    if not text or not customers:
        return None
    lower = text.lower()
    for c in customers:
        if c["name"].lower() in lower:
            return c["name"]
    names = [c["name"] for c in customers]
    cleaned = re.sub(
        r"\b(add|to|khata|mein|me|ke|ka|ki|for|in|credit|karo|likho|jodo|account|bill)\b",
        " ",
        lower,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned:
        best = process.extractOne(cleaned, names, scorer=fuzz.WRatio)
        if best and best[1] >= 65:
            return best[0]
    return None


def _normalize_schema(raw: Dict[str, Any]) -> Dict[str, Any]:
    intent = raw.get("intent", "add_item")
    if intent not in VALID_INTENTS:
        intent = "add_item"

    items_out = []
    for it in raw.get("items") or []:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name", "")).strip()
        if not name:
            continue
        try:
            qty = float(it.get("qty", 1.0)) if it.get("qty") is not None else 1.0
        except (TypeError, ValueError):
            qty = 1.0
        unit_raw = str(it.get("unit") or "kg").lower().strip()
        unit = UNIT_ALIASES.get(unit_raw, unit_raw)
        if unit == "gram":
            qty = round(qty / 1000.0, 3)
            unit = "kg"
        price = it.get("price")
        if price is not None:
            try:
                price = float(price)
            except (TypeError, ValueError):
                price = None
        items_out.append({"name": name, "qty": qty, "unit": unit, "price": price})

    payment_method = raw.get("payment_method")
    if payment_method not in ("upi", "cash", "khata", None):
        payment_method = None

    customer_name = raw.get("customer_name")
    if customer_name is not None:
        customer_name = str(customer_name).strip() or None

    return {
        "intent": intent,
        "items": items_out,
        "customer_name": customer_name,
        "payment_method": payment_method,
        "alias_to_add": raw.get("alias_to_add"),
    }


def _split_into_item_chunks(text: str) -> List[str]:
    """
    Split a sentence into per-item chunks, handling BOTH comma/and-separated
    and space-separated spoken orders (e.g. '1 kg potato 0.5 kg wheat flour 2 packet milk').
    """
    initial = re.split(r",|\band\b|\+", text, flags=re.IGNORECASE)
    chunks: List[str] = []
    for seg in initial:
        seg = seg.strip()
        if not seg:
            continue
        # Split before any "<qty> <unit> <item>" that starts a new item (must have an item word after the unit)
        sub = re.split(
            r"(?<=[^\d.\s])\s+(?=\d+(?:\.\d+)?\s*(?:kg|kilo|kilogram|kgs|gram|grams|gm|gms|g|litre|liter|litres|liters|ltr|l|packet|packets|pkt|pkts|piece|pieces|pc|pcs|nag)\s+[a-zA-Z\u0900-\u097F])",
            seg,
            flags=re.IGNORECASE,
        )
        for s in sub:
            s = s.strip()
            if s:
                chunks.append(s)
    return chunks


def _extract_items_from_segment(segment: str) -> Optional[Dict[str, Any]]:
    seg = segment.strip()
    if not seg:
        return None

    m = re.match(
        r"^(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>kg|kilo|kilogram|kgs|gram|grams|gm|gms|g|litre|liter|litres|liters|ltr|l|packet|packets|pkt|pkts|piece|pieces|pc|pcs|nag)?\s+(?P<name>.+)$",
        seg,
        flags=re.IGNORECASE,
    )
    if m:
        qty = float(m.group("qty"))
        unit_raw = (m.group("unit") or "").lower()
        unit = UNIT_ALIASES.get(unit_raw, "kg" if not unit_raw else unit_raw)
        if unit == "gram":
            qty = round(qty / 1000.0, 3)
            unit = "kg"
        name = m.group("name").strip(" ,.-")
        name = re.sub(r"\b(de do|dedo|chahiye|dena|lena|please|pls|add|karo)\b", "", name, flags=re.IGNORECASE).strip()
        if name:
            return {"name": name, "qty": qty, "unit": unit, "price": None}

    m2 = re.match(
        r"^(?P<name>[a-zA-Z\u0900-\u097F\s\-]+?)\s+(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>kg|kilo|kilogram|kgs|gram|grams|gm|gms|g|litre|liter|litres|liters|ltr|l|packet|packets|pkt|pkts|piece|pieces|pc|pcs|nag)?$",
        seg,
        flags=re.IGNORECASE,
    )
    if m2:
        qty = float(m2.group("qty"))
        unit_raw = (m2.group("unit") or "").lower()
        unit = UNIT_ALIASES.get(unit_raw, "kg" if not unit_raw else unit_raw)
        if unit == "gram":
            qty = round(qty / 1000.0, 3)
            unit = "kg"
        name = m2.group("name").strip(" ,.-")
        if name:
            return {"name": name, "qty": qty, "unit": unit, "price": None}

    clean = re.sub(r"\b(de do|dedo|chahiye|dena|add|please)\b", "", seg, flags=re.IGNORECASE).strip(" ,.-")
    if clean:
        return {"name": clean, "qty": 1.0, "unit": None, "price": None}
    return None


def local_fallback_parse(
    text: str,
    inventory: List[Dict[str, Any]],
    customers: List[Dict[str, Any]],
    mode: str = "billing",
) -> Dict[str, Any]:
    lower = text.lower().strip()

    # 1. Start billing (concept: start/new/begin + bill/billing)
    if re.search(r"\b(start|new|naya|begin|shuru|chalu|open)\b.*\b(bill|billing)\b|\b(bill|billing)\b.*\b(start|new|shuru|chalu|begin)\b", lower):
        return _normalize_schema({"intent": "start_billing", "items": [], "customer_name": None, "payment_method": None})

    # 2. Add to Khata (concept: khata/credit/udhar/ledger)
    if re.search(r"\b(khata|khate|credit|udhar|udhaar|ledger|account)\b", lower):
        cust = match_customer_name(text, customers)
        return _normalize_schema({
            "intent": "add_to_khata",
            "items": [],
            "customer_name": cust,
            "payment_method": "khata",
        })

    # 3. Confirm payment (concept: payment/cash/upi/paise/money + done/received/completed/paid, or standalone "paid")
    has_pay_noun = bool(re.search(r"\b(payment|pay|cash|upi|paise|paisa|money|amount)\b", lower))
    has_done_verb = bool(re.search(r"\b(done|paid|received|complete|completed|confirmed|confirm|settled|clear|ok|hua|hogaya|mila|gaya|gaye|diya|sent|transferred)\b", lower))
    if (has_pay_noun and has_done_verb) or re.fullmatch(r"\s*(paid|upi|cash|payment)\s*", lower):
        pm = "upi" if "upi" in lower else "cash"
        return _normalize_schema({
            "intent": "confirm_payment",
            "items": [],
            "customer_name": None,
            "payment_method": pm,
        })

    # 4. Complete bill (concept: bill/total/hisab/kitna + make/complete/finish/close/tell/checkout, or standalone "bill"/"total")
    has_bill_noun = bool(re.search(r"\b(bill|total|hisab|hisaab|kitna|amount|checkout)\b", lower))
    has_bill_action = bool(re.search(r"\b(make|complete|finish|close|ready|generate|tell|show|set|karo|banao|banado|batao|khatam|nikalo|do|please|pls|done)\b", lower))
    if (has_bill_noun and has_bill_action) or re.fullmatch(r"\s*(checkout|complete bill|make bill|total|bill)\s*", lower):
        return _normalize_schema({
            "intent": "complete_bill",
            "items": [],
            "customer_name": None,
            "payment_method": None,
        })

    if re.search(r"\b(alias|aliases)\b", lower):
        # Check remove/delete alias first
        if re.search(r"\b(remove|delete|hata|nikal|drop)\b", lower):
            alias_val = None
            target_part = None
            # 1: "remove (the) alias <alias> from/of/in/for/on <item>"
            r1 = re.search(r"(?:remove|delete|hata|nikal|drop)\s+(?:the\s+)?alias(?:es)?\s+(.+?)\s+(?:from|of|in|for|on)\s+(.+)$", lower)
            # 2: "remove <alias> alias from/of/in/for/on <item>"
            r2 = re.search(r"(?:remove|delete|hata|nikal|drop)\s+(.+?)\s+alias(?:es)?\s+(?:from|of|in|for|on)\s+(.+)$", lower)
            # 3: "remove <alias> from <item> alias"
            r3 = re.search(r"(?:remove|delete|hata|nikal|drop)\s+(.+?)\s+(?:from|of|in)\s+(.+?)\s+alias(?:es)?$", lower)
            # 4: "<item> alias <alias> remove/delete"
            r4 = re.search(r"^(.+?)\s+alias(?:es)?\s+(.+?)\s+(?:remove|delete|hata|nikal|drop)$", lower)
            # 5: "remove (the) alias <alias>" (auto-searches all items)
            r5 = re.search(r"(?:remove|delete|hata|nikal|drop)\s+(?:the\s+)?alias(?:es)?\s+(.+)$", lower)
            # 6: "remove <alias> alias"
            r6 = re.search(r"(?:remove|delete|hata|nikal|drop)\s+(.+?)\s+alias(?:es)?$", lower)

            if r1:
                alias_val, target_part = r1.group(1), r1.group(2)
            elif r2:
                alias_val, target_part = r2.group(1), r2.group(2)
            elif r3:
                alias_val, target_part = r3.group(1), r3.group(2)
            elif r4:
                target_part, alias_val = r4.group(1), r4.group(2)
            elif r5:
                alias_val = r5.group(1)
            elif r6:
                alias_val = r6.group(1)

            if alias_val:
                alias_val = re.sub(r"\b(the|a|an|item)\b", " ", alias_val).strip(" ,.-'\"")
                if target_part:
                    target_part = re.sub(r"\b(the|a|an|item|list)\b", " ", target_part).strip(" ,.-'\"")
                    matched = match_inventory_item(target_part, inventory, threshold=65)
                    item_name = matched["name"] if matched else target_part.title()
                    unit = matched["unit"] if matched else "kg"
                else:
                    item_name = alias_val
                    unit = "kg"
                return _normalize_schema({
                    "intent": "remove_alias",
                    "items": [{"name": item_name, "qty": 1.0, "unit": unit, "price": None}],
                    "customer_name": None,
                    "payment_method": None,
                    "alias_to_add": alias_val,
                })

        alias_val = None
        target_part = None
        # Pattern 1: "add (new/an) alias for/to <item> as/is <alias>"
        m1 = re.search(r"(?:add|set|put)?\s*(?:new\s+|an?\s+)?alias(?:es)?\s+(?:to|for|of)\s+(.+?)\s+(?:as|is|=|,)\s+(.+)$", lower)
        # Pattern 2: "add <alias> as (an) alias for/to <item>"
        m2 = re.search(r"(?:add|set|put)?\s*(.+?)\s+as\s+(?:an?\s+|new\s+)?alias(?:es)?\s+(?:to|for|of)\s+(.+)$", lower)
        # Pattern 3: "add (new/an) alias <alias> to/for/in/mein <item>"
        m3 = re.search(r"(?:add|set|put)?\s*(?:new\s+|an?\s+)?alias(?:es)?\s+(.+?)\s+(?:to|for|in|mein|on|of)\s+(.+)$", lower)
        # Pattern 4: "<item> mein <alias> alias add"
        m4 = re.search(r"^(.+?)\s+(?:mein|me|for|to)\s+(.+?)\s+alias(?:es)?\s*(?:add|set|karo)?$", lower)
        # Pattern 5: "<item> alias (is/as) <alias>"
        m5 = re.search(r"^(.+?)\s+alias(?:es)?\s+(?:is\s+|as\s+)?(.+)$", lower)

        if m1:
            target_part, alias_val = m1.group(1), m1.group(2)
        elif m2:
            alias_val, target_part = m2.group(1), m2.group(2)
        elif m3:
            alias_val, target_part = m3.group(1), m3.group(2)
        elif m4:
            target_part, alias_val = m4.group(1), m4.group(2)
        elif m5:
            target_part, alias_val = m5.group(1), m5.group(2)

        if alias_val and target_part:
            alias_val = re.sub(r"\b(the|a|an|item)\b", " ", alias_val).strip(" ,.-'\"")
            target_part = re.sub(r"\b(the|a|an|item)\b", " ", target_part).strip(" ,.-'\"")
            matched = match_inventory_item(target_part, inventory, threshold=65)
            item_name = matched["name"] if matched else target_part.title()
            unit = matched["unit"] if matched else "kg"
            return _normalize_schema({
                "intent": "add_alias",
                "items": [{"name": item_name, "qty": 1.0, "unit": unit, "price": None}],
                "customer_name": None,
                "payment_method": None,
                "alias_to_add": alias_val,
            })

    if re.search(r"\b(new item|naya item|add stock|add new|add item)\b", lower) or (
        mode == "inventory" and re.search(r"\badd\b", lower)
    ):
        cleaned = re.sub(r"\b(new item|naya item|add stock|add new|add item|add|karo|set|item)\b", " ", lower)
        cleaned = re.sub(r"[,:]", " ", cleaned)
        price_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:rupees|rupaye|rs|₹)?\s*(?:per\s*)?(kg|litre|liter|packet|piece)?", cleaned)
        price = float(price_match.group(1)) if price_match else 0.0
        unit = UNIT_ALIASES.get((price_match.group(2) or "kg").lower(), "kg") if price_match else "kg"
        name_part = cleaned[: price_match.start()].strip() if price_match else cleaned.strip()
        name_part = re.sub(r"\b(price|rate|of|ka|ki|at|for|to)\b", " ", name_part).strip()
        name_part = re.sub(r"\s+", " ", name_part).title() or "New Item"
        return _normalize_schema({
            "intent": "add_stock",
            "items": [{"name": name_part, "qty": 1.0, "unit": unit, "price": price}],
            "customer_name": None,
            "payment_method": None,
        })

    if mode == "inventory" or re.search(r"\b(price|rate|rupees|rupaye|rs|₹)\b", lower):
        price_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:rupees|rupaye|rs|₹)?\s*(?:per\s*)?(kg|litre|liter|packet|piece)?", lower)
        if price_match and (mode == "inventory" or re.search(r"\b(price|rate|rupees|rupaye|rs|₹)\b", lower)):
            price = float(price_match.group(1))
            unit_spoken = price_match.group(2)
            name_part = lower[: price_match.start()]
            name_part = re.sub(r"\b(update|set|change|make|price|rate|of|ka|ki|to|at|karo)\b", " ", name_part)
            name_part = re.sub(r"\s+", " ", name_part).strip()
            matched = match_inventory_item(name_part, inventory, threshold=70)
            if matched:
                unit = UNIT_ALIASES.get(unit_spoken.lower(), matched["unit"]) if unit_spoken else matched["unit"]
                return _normalize_schema({
                    "intent": "update_price",
                    "items": [{"name": matched["name"], "qty": 1.0, "unit": unit, "price": price}],
                    "customer_name": None,
                    "payment_method": None,
                })
            elif mode == "inventory" and name_part:
                unit = UNIT_ALIASES.get(unit_spoken.lower(), "kg") if unit_spoken else "kg"
                return _normalize_schema({
                    "intent": "add_stock",
                    "items": [{"name": name_part.title(), "qty": 1.0, "unit": unit, "price": price}],
                    "customer_name": None,
                    "payment_method": None,
                })

    if re.search(r"\b(remove|delete|hata|nikal|cancel)\b", lower):
        cleaned = re.sub(
            r"\b(remove|delete|hata|nikal|cancel|do|from|the|my|bill|cart|list|inventory|stock|item|items)\b",
            " ",
            lower,
        )
        segments = re.split(r",|\band\b", cleaned)
        items = []
        for seg in segments:
            seg = seg.strip()
            if not seg:
                continue
            matched = match_inventory_item(seg, inventory)
            items.append({"name": matched["name"] if matched else seg.title(), "qty": 1.0, "unit": "kg", "price": None})
        return _normalize_schema({
            "intent": "remove_item",
            "items": items,
            "customer_name": None,
            "payment_method": None,
        })

    is_update_qty = bool(re.search(r"\b(set|change|update|make)\b", lower))
    cleaned_for_split = re.sub(
        r"\b(please|give me|i want|i need|can i get|set|change|update|make|to|add|put|in the bill|to the bill|to cart)\b",
        " ",
        lower,
    ).strip()
    cleaned_for_split = re.sub(r"\s+", " ", cleaned_for_split)
    segments = _split_into_item_chunks(cleaned_for_split)
    parsed_items = []
    for seg in segments:
        extracted = _extract_items_from_segment(seg)
        if extracted:
            matched = match_inventory_item(extracted["name"], inventory)
            if matched:
                extracted["name"] = matched["name"]
                if not extracted["unit"]:
                    extracted["unit"] = matched["unit"]
            elif not extracted["unit"]:
                extracted["unit"] = "kg"
            parsed_items.append(extracted)

    return _normalize_schema({
        "intent": "update_item" if is_update_qty and parsed_items else "add_item",
        "items": parsed_items,
        "customer_name": None,
        "payment_method": None,
    })


class LLMParserService:
    def __init__(self) -> None:
        self.base_url = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/")
        self.model = os.getenv("OLLAMA_MODEL", "llama3.2").strip()

    async def check_ollama(self) -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                if resp.status_code == 200:
                    models = [m.get("name", "") for m in resp.json().get("models", [])]
                    return {
                        "connected": True,
                        "model": self.model,
                        "available_models": models[:5],
                        "badge": f"Ollama connected ({self.model})",
                    }
        except Exception:
            pass
        return {
            "connected": False,
            "model": self.model,
            "available_models": [],
            "badge": "Ollama not connected — using local fallback",
        }

    async def parse_command(
        self,
        translated_text: str,
        inventory: List[Dict[str, Any]],
        customers: List[Dict[str, Any]],
        mode: str = "billing",
    ) -> Dict[str, Any]:
        item_names = [it["name"] for it in inventory[:35]]
        cust_names = [c["name"] for c in customers]
        user_prompt = (
            f"Mode: {mode}\n"
            f"Known inventory items: {', '.join(item_names)}\n"
            f"Known khata customers: {', '.join(cust_names)}\n"
            f"Command: {translated_text}"
        )

        # Always compute local fallback so we can cross-check Ollama's multi-item splitting
        fallback_result = local_fallback_parse(translated_text, inventory, customers, mode=mode)
        if fallback_result["intent"] in ("add_alias", "remove_alias"):
            return {
                "parsed": fallback_result,
                "parser_used": "local_fallback",
                "fallback_used": True,
                "status_message": "Parsed alias command",
            }

        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model,
                        "format": "json",
                        "stream": False,
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                if resp.status_code == 200:
                    content = resp.json().get("message", {}).get("content", "")
                    parsed_json = json.loads(content)
                    normalized = _normalize_schema(parsed_json)

                    matched_count = 0
                    for it in normalized["items"]:
                        matched = match_inventory_item(it["name"], inventory)
                        if matched and normalized["intent"] != "add_stock":
                            it["name"] = matched["name"]
                            matched_count += 1

                    # Guardrail: if Ollama lumped a multi-item sentence into 1 unmatched item,
                    # prefer the chunked local fallback when it matched multiple items.
                    fallback_matched = sum(
                        1 for it in fallback_result["items"] if match_inventory_item(it["name"], inventory)
                    )
                    if (
                        normalized["intent"] in ("add_item", "update_item")
                        and len(normalized["items"]) <= 1
                        and matched_count == 0
                        and fallback_matched >= 1
                    ):
                        return {
                            "parsed": fallback_result,
                            "parser_used": "local_fallback",
                            "fallback_used": True,
                            "status_message": "Used chunked local parser for multi-item accuracy",
                        }

                    if normalized["intent"] == "add_to_khata" and not normalized["customer_name"]:
                        normalized["customer_name"] = match_customer_name(translated_text, customers)
                    return {
                        "parsed": normalized,
                        "parser_used": "ollama",
                        "fallback_used": False,
                        "status_message": f"Parsed via Ollama ({self.model})",
                    }
        except Exception:
            pass

        return {
            "parsed": fallback_result,
            "parser_used": "local_fallback",
            "fallback_used": True,
            "status_message": "Ollama not connected — using local fallback",
        }


llm_parser_service = LLMParserService()
