import json
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from database import db_session, init_db, list_customers, list_inventory
from llm_parser import llm_parser_service, match_customer_name, match_inventory_item
from translator import translator_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="KiranaVoice AI API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class VoiceParseRequest(BaseModel):
    text: str = ""
    mode: str = "billing"
    source_lang: str = "auto"
    wispr_audio_b64: Optional[str] = None
    auto_apply_inventory: bool = True


class InventoryCreate(BaseModel):
    name: str
    aliases: List[str] = Field(default_factory=list)
    price_per_unit: float
    unit: str = "kg"


class InventoryUpdate(BaseModel):
    name: Optional[str] = None
    aliases: Optional[List[str]] = None
    price_per_unit: Optional[float] = None
    unit: Optional[str] = None


class AliasAddRequest(BaseModel):
    alias: str


class CustomerCreate(BaseModel):
    name: str
    phone: str = ""


class KhataPayRequest(BaseModel):
    amount: float
    note: str = "Cash/UPI Payment Received"


class CheckoutItem(BaseModel):
    inventory_id: Optional[int] = None
    name: str
    qty: float
    unit: str
    price: float
    total: float


class CheckoutRequest(BaseModel):
    items: List[CheckoutItem]
    total_amount: float
    payment_method: str  # 'upi' | 'cash' | 'khata'
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None


@app.get("/api/health")
async def health():
    ollama_status = await llm_parser_service.check_ollama()
    translation_status = translator_service.get_status()
    wispr_configured = bool(os.getenv("WISPR_FLOW_API_KEY", "").strip())
    return {
        "status": "ok",
        "database": "connected",
        "ollama": ollama_status,
        "translation": translation_status,
        "wispr_flow": {
            "configured": wispr_configured,
            "badge": "Wispr Flow API ready" if wispr_configured else "Wispr Flow dictation input + Web Speech mic ready",
        },
    }


@app.post("/api/voice/parse")
async def parse_voice(req: VoiceParseRequest):
    raw_text = (req.text or "").strip()
    wispr_status = None

    # Optional Wispr Flow API hook if audio base64 & API key are provided
    wispr_key = os.getenv("WISPR_FLOW_API_KEY", "").strip()
    if not raw_text and req.wispr_audio_b64 and wispr_key:
        wispr_url = os.getenv("WISPR_FLOW_API_URL", "https://api.wisprflow.ai/v1/transcribe")
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    wispr_url,
                    headers={"Authorization": f"Bearer {wispr_key}"},
                    json={"audio": req.wispr_audio_b64, "language": "hi"},
                )
                if resp.status_code == 200:
                    raw_text = resp.json().get("text", "").strip()
                    wispr_status = "Transcribed via Wispr Flow API"
        except Exception:
            wispr_status = "Wispr Flow API unreachable — using local input"

    if not raw_text:
        raise HTTPException(status_code=400, detail="No voice text provided")

    inventory = list_inventory()
    customers = list_customers()

    translation = await translator_service.translate_to_english(raw_text, source_lang=req.source_lang)
    llm_res = await llm_parser_service.parse_command(
        translation["translated_text"], inventory, customers, mode=req.mode
    )

    parsed = llm_res["parsed"]
    intent = parsed["intent"]
    resolved_items = []

    for it in parsed["items"]:
        matched = None if intent == "add_stock" else match_inventory_item(it["name"], inventory)
        if matched:
            unit_price = it["price"] if it["price"] is not None else matched["price_per_unit"]
            resolved_items.append(
                {
                    "inventory_id": matched["id"],
                    "name": matched["name"],
                    "qty": it["qty"],
                    "unit": it["unit"] or matched["unit"],
                    "price": unit_price,
                    "total": round(unit_price * it["qty"], 2),
                    "matched": True,
                }
            )
        else:
            unit_price = it["price"] if it["price"] is not None else 0.0
            resolved_items.append(
                {
                    "inventory_id": None,
                    "name": it["name"],
                    "qty": it["qty"],
                    "unit": it["unit"] or "kg",
                    "price": unit_price,
                    "total": round(unit_price * it["qty"], 2),
                    "matched": False,
                }
            )

    # Resolve customer if add_to_khata
    resolved_customer = None
    if intent == "add_to_khata":
        cname = parsed.get("customer_name") or match_customer_name(translation["translated_text"], customers)
        if cname:
            for c in customers:
                if c["name"].lower() == cname.lower():
                    resolved_customer = c
                    break

    # Auto-apply inventory mutations for update_price / add_stock / add_alias / remove_alias / remove_item (in inventory mode)
    inventory_action_result = None
    if req.auto_apply_inventory and resolved_items and (
        intent in ("update_price", "add_stock", "add_alias", "remove_alias")
        or (req.mode == "inventory" and intent == "remove_item")
    ):
        target = resolved_items[0]
        now = datetime.now().isoformat(timespec="seconds")
        with db_session() as conn:
            if intent == "add_alias" and target["inventory_id"] is not None:
                raw_alias = (parsed.get("alias_to_add") or "").strip()
                new_aliases = [a.strip().lower() for a in raw_alias.split(",") if a.strip()]
                if new_aliases:
                    row = conn.execute("SELECT aliases, name FROM inventory WHERE id = ?", (target["inventory_id"],)).fetchone()
                    existing_aliases = json.loads(row["aliases"]) if row else []
                    merged = existing_aliases[:]
                    for na in new_aliases:
                        if na not in [ea.lower() for ea in merged]:
                            merged.append(na)
                    conn.execute(
                        "UPDATE inventory SET aliases = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(merged, ensure_ascii=False), now, target["inventory_id"]),
                    )
                    inventory_action_result = f"Added alias '{', '.join(new_aliases)}' to {row['name']}"
            elif intent == "remove_alias":
                raw_alias = (parsed.get("alias_to_add") or "").strip()
                to_remove = {a.strip().lower() for a in raw_alias.split(",") if a.strip()}
                if to_remove:
                    updated_names = []
                    candidate_rows = (
                        conn.execute("SELECT id, name, aliases FROM inventory WHERE id = ?", (target["inventory_id"],)).fetchall()
                        if target["inventory_id"] is not None
                        else conn.execute("SELECT id, name, aliases FROM inventory").fetchall()
                    )
                    for row in candidate_rows:
                        existing_aliases = json.loads(row["aliases"]) if row["aliases"] else []
                        filtered = [ea for ea in existing_aliases if ea.lower() not in to_remove]
                        if len(filtered) != len(existing_aliases):
                            conn.execute(
                                "UPDATE inventory SET aliases = ?, updated_at = ? WHERE id = ?",
                                (json.dumps(filtered, ensure_ascii=False), now, row["id"]),
                            )
                            updated_names.append(row["name"])
                    if updated_names:
                        inventory_action_result = f"Removed alias '{', '.join(to_remove)}' from {', '.join(updated_names)}"
            elif intent == "remove_item":
                removed_names = []
                for item_to_del in resolved_items:
                    if item_to_del["inventory_id"] is not None:
                        conn.execute("DELETE FROM inventory WHERE id = ?", (item_to_del["inventory_id"],))
                        removed_names.append(item_to_del["name"])
                if removed_names:
                    inventory_action_result = f"Removed {', '.join(removed_names)} from inventory"
            elif intent == "update_price" and target["inventory_id"] is not None and target["price"] > 0:
                conn.execute(
                    "UPDATE inventory SET price_per_unit = ?, updated_at = ? WHERE id = ?",
                    (target["price"], now, target["inventory_id"]),
                )
                inventory_action_result = f"Updated {target['name']} price to ₹{target['price']}/{target['unit']}"
            elif intent == "add_stock":
                existing = next(
                    (x for x in inventory if x["name"].lower() == target["name"].lower()),
                    None,
                )
                if existing:
                    new_price = target["price"] if target["price"] > 0 else existing["price_per_unit"]
                    conn.execute(
                        "UPDATE inventory SET price_per_unit = ?, unit = ?, updated_at = ? WHERE id = ?",
                        (new_price, target["unit"] or existing["unit"], now, existing["id"]),
                    )
                    inventory_action_result = f"Updated {existing['name']} price to ₹{new_price}/{target['unit'] or existing['unit']}"
                else:
                    aliases = [target["name"].lower()]
                    conn.execute(
                        "INSERT INTO inventory (name, aliases, price_per_unit, unit, updated_at) VALUES (?, ?, ?, ?, ?)",
                        (target["name"], json.dumps(aliases), target["price"], target["unit"], now),
                    )
                    inventory_action_result = f"Added new item {target['name']} at ₹{target['price']}/{target['unit']}"

    return {
        "original_text": raw_text,
        "translated_text": translation["translated_text"],
        "translation_engine": translation["engine_used"],
        "translation_status": translation["status_message"],
        "parser_used": llm_res["parser_used"],
        "parser_status": llm_res["status_message"],
        "wispr_status": wispr_status,
        "intent": intent,
        "items": resolved_items,
        "customer_name": resolved_customer["name"] if resolved_customer else parsed.get("customer_name"),
        "customer": resolved_customer,
        "payment_method": parsed.get("payment_method"),
        "inventory_action_result": inventory_action_result,
    }


# ---------------- Inventory Endpoints ----------------

@app.get("/api/inventory")
def get_inventory():
    return {"items": list_inventory()}


@app.post("/api/inventory")
def create_inventory_item(payload: InventoryCreate):
    now = datetime.now().isoformat(timespec="seconds")
    aliases = payload.aliases or [payload.name.lower()]
    with db_session() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO inventory (name, aliases, price_per_unit, unit, updated_at) VALUES (?, ?, ?, ?, ?)",
                (payload.name.strip(), json.dumps(aliases, ensure_ascii=False), payload.price_per_unit, payload.unit, now),
            )
            item_id = cur.lastrowid
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not create item: {exc}")
        row = conn.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
        d = dict(row)
        d["aliases"] = json.loads(d["aliases"])
        return d


@app.put("/api/inventory/{item_id}")
def update_inventory_item(item_id: int, payload: InventoryUpdate):
    now = datetime.now().isoformat(timespec="seconds")
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Item not found")
        name = payload.name.strip() if payload.name is not None else existing["name"]
        aliases = (
            json.dumps(payload.aliases, ensure_ascii=False)
            if payload.aliases is not None
            else existing["aliases"]
        )
        price = payload.price_per_unit if payload.price_per_unit is not None else existing["price_per_unit"]
        unit = payload.unit if payload.unit is not None else existing["unit"]
        conn.execute(
            "UPDATE inventory SET name = ?, aliases = ?, price_per_unit = ?, unit = ?, updated_at = ? WHERE id = ?",
            (name, aliases, price, unit, now, item_id),
        )
        row = conn.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
        d = dict(row)
        d["aliases"] = json.loads(d["aliases"])
        return d


@app.post("/api/inventory/{item_id}/aliases")
def add_inventory_alias(item_id: int, payload: AliasAddRequest):
    now = datetime.now().isoformat(timespec="seconds")
    new_aliases = [a.strip().lower() for a in payload.alias.split(",") if a.strip()]
    if not new_aliases:
        raise HTTPException(status_code=400, detail="Alias cannot be empty")
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Item not found")
        current_aliases = json.loads(existing["aliases"]) if existing["aliases"] else []
        merged = current_aliases[:]
        for na in new_aliases:
            if na not in [ca.lower() for ca in merged]:
                merged.append(na)
        conn.execute(
            "UPDATE inventory SET aliases = ?, updated_at = ? WHERE id = ?",
            (json.dumps(merged, ensure_ascii=False), now, item_id),
        )
        row = conn.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
        d = dict(row)
        d["aliases"] = json.loads(d["aliases"])
        return d


@app.post("/api/inventory/{item_id}/aliases/remove")
def remove_inventory_alias(item_id: int, payload: AliasAddRequest):
    now = datetime.now().isoformat(timespec="seconds")
    to_remove = {a.strip().lower() for a in payload.alias.split(",") if a.strip()}
    if not to_remove:
        raise HTTPException(status_code=400, detail="Alias cannot be empty")
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Item not found")
        current_aliases = json.loads(existing["aliases"]) if existing["aliases"] else []
        filtered = [ca for ca in current_aliases if ca.lower() not in to_remove]
        conn.execute(
            "UPDATE inventory SET aliases = ?, updated_at = ? WHERE id = ?",
            (json.dumps(filtered, ensure_ascii=False), now, item_id),
        )
        row = conn.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
        d = dict(row)
        d["aliases"] = json.loads(d["aliases"])
        return d


@app.delete("/api/inventory/{item_id}")
def delete_inventory_item(item_id: int):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM inventory WHERE id = ?", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found")
    return {"deleted": True}


# ---------------- Khata Endpoints ----------------

@app.get("/api/khata/customers")
def get_khata_customers():
    return {"customers": list_customers()}


@app.post("/api/khata/customers")
def create_khata_customer(payload: CustomerCreate):
    with db_session() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO khata_customers (name, phone, total_balance) VALUES (?, ?, 0.0)",
                (payload.name.strip(), payload.phone.strip()),
            )
            row = conn.execute("SELECT * FROM khata_customers WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not create customer: {exc}")


@app.get("/api/khata/customers/{customer_id}/transactions")
def get_customer_transactions(customer_id: int):
    with db_session() as conn:
        cust = conn.execute("SELECT * FROM khata_customers WHERE id = ?", (customer_id,)).fetchone()
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")
        txns = conn.execute(
            "SELECT * FROM khata_transactions WHERE customer_id = ? ORDER BY created_at DESC, id DESC",
            (customer_id,),
        ).fetchall()
        return {"customer": dict(cust), "transactions": [dict(t) for t in txns]}


@app.post("/api/khata/customers/{customer_id}/pay")
def record_khata_payment(customer_id: int, payload: KhataPayRequest):
    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be positive")
    now = datetime.now().isoformat(timespec="seconds")
    with db_session() as conn:
        cust = conn.execute("SELECT * FROM khata_customers WHERE id = ?", (customer_id,)).fetchone()
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")
        new_balance = max(0.0, round(cust["total_balance"] - payload.amount, 2))
        conn.execute(
            "UPDATE khata_customers SET total_balance = ? WHERE id = ?",
            (new_balance, customer_id),
        )
        conn.execute(
            """
            INSERT INTO khata_transactions (customer_id, bill_id, amount, type, items_summary, created_at)
            VALUES (?, NULL, ?, 'paid', ?, ?)
            """,
            (customer_id, payload.amount, payload.note, now),
        )
        updated = conn.execute("SELECT * FROM khata_customers WHERE id = ?", (customer_id,)).fetchone()
        return {"customer": dict(updated)}


# ---------------- Daily Sales & Checkout Endpoints ----------------

@app.get("/api/sales")
def get_daily_sales():
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM daily_sales ORDER BY created_at DESC, id DESC").fetchall()
        sales = []
        totals = {"total": 0.0, "upi": 0.0, "cash": 0.0, "khata": 0.0}
        for r in rows:
            d = dict(r)
            try:
                d["items"] = json.loads(d["items_json"])
            except Exception:
                d["items"] = []
            sales.append(d)
            amt = float(d["total_amount"])
            totals["total"] = round(totals["total"] + amt, 2)
            pm = d["payment_method"]
            if pm in totals:
                totals[pm] = round(totals[pm] + amt, 2)
        return {"sales": sales, "summary": totals}


@app.post("/api/sales/checkout")
def checkout_sale(payload: CheckoutRequest):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    if payload.payment_method not in ("upi", "cash", "khata"):
        raise HTTPException(status_code=400, detail="Invalid payment method")

    now = datetime.now().isoformat(timespec="seconds")
    items_json = json.dumps([it.model_dump() for it in payload.items], ensure_ascii=False)
    items_summary = ", ".join(f"{it.name} {it.qty} {it.unit}" for it in payload.items)
    status = "khata" if payload.payment_method == "khata" else "paid"

    with db_session() as conn:
        resolved_customer_id = payload.customer_id
        resolved_customer_name = payload.customer_name

        if payload.payment_method == "khata":
            cust_row = None
            if resolved_customer_id:
                cust_row = conn.execute(
                    "SELECT * FROM khata_customers WHERE id = ?", (resolved_customer_id,)
                ).fetchone()
            elif resolved_customer_name:
                cust_row = conn.execute(
                    "SELECT * FROM khata_customers WHERE LOWER(name) = LOWER(?)",
                    (resolved_customer_name.strip(),),
                ).fetchone()
                if not cust_row:
                    # Auto-create customer if spoken via voice and not yet in table
                    cur_c = conn.execute(
                        "INSERT INTO khata_customers (name, phone, total_balance) VALUES (?, '', 0.0)",
                        (resolved_customer_name.strip(),),
                    )
                    cust_row = conn.execute(
                        "SELECT * FROM khata_customers WHERE id = ?", (cur_c.lastrowid,)
                    ).fetchone()
            if not cust_row:
                raise HTTPException(status_code=400, detail="Customer is required for Khata checkout")

            resolved_customer_id = cust_row["id"]
            resolved_customer_name = cust_row["name"]

        cur = conn.execute(
            """
            INSERT INTO daily_sales (items_json, total_amount, payment_method, customer_name, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (items_json, payload.total_amount, payload.payment_method, resolved_customer_name, status, now),
        )
        bill_id = cur.lastrowid

        if payload.payment_method == "khata" and resolved_customer_id is not None:
            conn.execute(
                """
                INSERT INTO khata_transactions (customer_id, bill_id, amount, type, items_summary, created_at)
                VALUES (?, ?, ?, 'credit', ?, ?)
                """,
                (resolved_customer_id, bill_id, payload.total_amount, items_summary, now),
            )
            conn.execute(
                "UPDATE khata_customers SET total_balance = ROUND(total_balance + ?, 2) WHERE id = ?",
                (payload.total_amount, resolved_customer_id),
            )

    return {
        "bill_id": bill_id,
        "status": status,
        "payment_method": payload.payment_method,
        "total_amount": payload.total_amount,
        "customer_id": resolved_customer_id,
        "customer_name": resolved_customer_name,
    }
