import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

DATABASE_PATH = os.getenv("DATABASE_PATH", "kirana.db")

SEED_INVENTORY = [
    ("Potato (Aalu)", ["aalu", "aloo", "potato", "batata", "आलू"], 30.0, "kg"),
    ("Onion (Pyaz)", ["pyaz", "pyaaz", "kanda", "onion", "प्याज"], 40.0, "kg"),
    ("Tomato (Tamatar)", ["tamatar", "tomato", "टमाटर"], 50.0, "kg"),
    ("Wheat Flour (Aata)", ["aata", "atta", "wheat flour", "gehu aata", "आटा"], 45.0, "kg"),
    ("Toor Dal", ["toor dal", "arhar dal", "tuar dal", "dal", "तूर दाल"], 140.0, "kg"),
    ("Moong Dal", ["moong dal", "mung dal", "yellow dal", "मूंग दाल"], 130.0, "kg"),
    ("Chana Dal", ["chana dal", "bengal gram", "चना दाल"], 95.0, "kg"),
    ("Basmati Rice", ["basmati chawal", "basmati rice", "chawal", "rice", "चावल"], 110.0, "kg"),
    ("Normal Rice", ["sada chawal", "normal rice", "kolam rice", "sona masoori"], 60.0, "kg"),
    ("Sugar (Cheeni)", ["cheeni", "chini", "shakkar", "sugar", "चीनी"], 44.0, "kg"),
    ("Salt (Namak)", ["namak", "tata salt", "salt", "नमक"], 28.0, "packet"),
    ("Milk (Doodh)", ["doodh", "dudh", "milk", "amul doodh", "दूध"], 33.0, "packet"),
    ("Mustard Oil (Sarso Tel)", ["sarso tel", "mustard oil", "sarson ka tel", "tel", "सरसों तेल"], 165.0, "litre"),
    ("Refined Oil", ["refined oil", "fortune oil", "sunflower oil", "cooking oil"], 145.0, "litre"),
    ("Desi Ghee", ["ghee", "desi ghee", "amul ghee", "घी"], 580.0, "litre"),
    ("Tea Powder (Chai Patti)", ["chai patti", "tea", "tea powder", "tata tea", "चाय पत्ती"], 120.0, "packet"),
    ("Coffee Powder", ["coffee", "nescafe", "bru", "कॉफी"], 85.0, "packet"),
    ("Turmeric (Haldi)", ["haldi", "turmeric", "haldi powder", "हल्दी"], 45.0, "packet"),
    ("Red Chilli (Mirchi)", ["mirchi", "lal mirch", "red chilli", "chilli powder", "मिर्च"], 55.0, "packet"),
    ("Coriander (Dhaniya)", ["dhaniya", "dhaniya powder", "coriander", "धनिया"], 40.0, "packet"),
    ("Cumin (Jeera)", ["jeera", "jira", "cumin", "जीरा"], 80.0, "packet"),
    ("Bread", ["bread", "pav", "double roti", "ब्रेड"], 45.0, "packet"),
    ("Eggs (Ande)", ["ande", "anda", "egg", "eggs", "अंडे"], 8.0, "piece"),
    ("Paneer", ["paneer", "cottage cheese", "पनीर"], 95.0, "packet"),
    ("Curd (Dahi)", ["dahi", "curd", "yogurt", "दही"], 35.0, "packet"),
    ("Biscuits (Parle-G)", ["biscuit", "parle g", "parle-g", "biscuits", "बिस्कुट"], 10.0, "packet"),
    ("Maggi Noodles", ["maggi", "noodles", "maggie", "मैगी"], 14.0, "packet"),
    ("Detergent (Surf)", ["surf", "detergent", "surf excel", "washing powder", "सर्फ"], 65.0, "packet"),
    ("Bath Soap", ["sabun", "soap", "lifebuoy", "lux", "साबुन"], 35.0, "piece"),
    ("Toothpaste (Colgate)", ["colgate", "toothpaste", "paste", "मंजन"], 60.0, "packet"),
]

SEED_CUSTOMERS = [
    ("Sharma ji", "9876543210", 420.0),
    ("Verma ji", "9876501234", 185.0),
    ("Patel ji", "9820112233", 0.0),
    ("Ramesh", "9811223344", 310.0),
    ("Sunita", "9899887766", 150.0),
]


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db_session():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                aliases TEXT NOT NULL DEFAULT '[]',
                price_per_unit REAL NOT NULL,
                unit TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS khata_customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL DEFAULT '',
                total_balance REAL NOT NULL DEFAULT 0.0
            );

            CREATE TABLE IF NOT EXISTS khata_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                bill_id INTEGER,
                amount REAL NOT NULL,
                type TEXT NOT NULL CHECK(type IN ('credit', 'paid')),
                items_summary TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES khata_customers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS daily_sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                items_json TEXT NOT NULL,
                total_amount REAL NOT NULL,
                payment_method TEXT NOT NULL CHECK(payment_method IN ('upi', 'cash', 'khata')),
                customer_name TEXT,
                status TEXT NOT NULL CHECK(status IN ('paid', 'khata')),
                created_at TEXT NOT NULL
            );
            """
        )

        now = datetime.now().isoformat(timespec="seconds")

        inv_count = conn.execute("SELECT COUNT(*) FROM inventory").fetchone()[0]
        if inv_count == 0:
            for name, aliases, price, unit in SEED_INVENTORY:
                conn.execute(
                    """
                    INSERT INTO inventory (name, aliases, price_per_unit, unit, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (name, json.dumps(aliases, ensure_ascii=False), price, unit, now),
                )

        cust_count = conn.execute("SELECT COUNT(*) FROM khata_customers").fetchone()[0]
        if cust_count == 0:
            for name, phone, balance in SEED_CUSTOMERS:
                conn.execute(
                    """
                    INSERT INTO khata_customers (name, phone, total_balance)
                    VALUES (?, ?, ?)
                    """,
                    (name, phone, balance),
                )

            # Seed initial khata transactions & sample daily sales so pages look realistic
            yesterday = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
            today_morning = (datetime.now() - timedelta(hours=3)).isoformat(timespec="seconds")
            today_noon = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")

            sharma_id = conn.execute("SELECT id FROM khata_customers WHERE name = 'Sharma ji'").fetchone()["id"]
            verma_id = conn.execute("SELECT id FROM khata_customers WHERE name = 'Verma ji'").fetchone()["id"]
            ramesh_id = conn.execute("SELECT id FROM khata_customers WHERE name = 'Ramesh'").fetchone()["id"]
            sunita_id = conn.execute("SELECT id FROM khata_customers WHERE name = 'Sunita'").fetchone()["id"]

            sample_sales = [
                (
                    json.dumps([
                        {"name": "Wheat Flour (Aata)", "qty": 5, "unit": "kg", "price": 45, "total": 225},
                        {"name": "Toor Dal", "qty": 1, "unit": "kg", "price": 140, "total": 140},
                        {"name": "Milk (Doodh)", "qty": 1, "unit": "packet", "price": 33, "total": 33},
                    ]),
                    398.0,
                    "upi",
                    None,
                    "paid",
                    today_morning,
                ),
                (
                    json.dumps([
                        {"name": "Potato (Aalu)", "qty": 2, "unit": "kg", "price": 30, "total": 60},
                        {"name": "Onion (Pyaz)", "qty": 1, "unit": "kg", "price": 40, "total": 40},
                        {"name": "Sugar (Cheeni)", "qty": 1, "unit": "kg", "price": 44, "total": 44},
                    ]),
                    144.0,
                    "cash",
                    None,
                    "paid",
                    today_noon,
                ),
                (
                    json.dumps([
                        {"name": "Mustard Oil (Sarso Tel)", "qty": 1, "unit": "litre", "price": 165, "total": 165},
                        {"name": "Tea Powder (Chai Patti)", "qty": 1, "unit": "packet", "price": 120, "total": 120},
                    ]),
                    285.0,
                    "khata",
                    "Sharma ji",
                    "khata",
                    today_noon,
                ),
            ]

            for items_json, total_amount, method, cust_name, status, created in sample_sales:
                cur = conn.execute(
                    """
                    INSERT INTO daily_sales (items_json, total_amount, payment_method, customer_name, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (items_json, total_amount, method, cust_name, status, created),
                )
                if cust_name == "Sharma ji":
                    sharma_bill_id = cur.lastrowid

            conn.execute(
                """
                INSERT INTO khata_transactions (customer_id, bill_id, amount, type, items_summary, created_at)
                VALUES (?, NULL, 135.0, 'credit', 'Wheat Flour (Aata) 3 kg', ?)
                """,
                (sharma_id, yesterday),
            )
            conn.execute(
                """
                INSERT INTO khata_transactions (customer_id, bill_id, amount, type, items_summary, created_at)
                VALUES (?, ?, 285.0, 'credit', 'Mustard Oil 1 litre, Tea Powder 1 packet', ?)
                """,
                (sharma_id, sharma_bill_id, today_noon),
            )
            conn.execute(
                """
                INSERT INTO khata_transactions (customer_id, bill_id, amount, type, items_summary, created_at)
                VALUES (?, NULL, 185.0, 'credit', 'Basmati Rice 1 kg, Turmeric 1 packet, Potato 1 kg', ?)
                """,
                (verma_id, yesterday),
            )
            conn.execute(
                """
                INSERT INTO khata_transactions (customer_id, bill_id, amount, type, items_summary, created_at)
                VALUES (?, NULL, 310.0, 'credit', 'Toor Dal 1 kg, Sugar 2 kg, Milk 2 packet', ?)
                """,
                (ramesh_id, yesterday),
            )
            conn.execute(
                """
                INSERT INTO khata_transactions (customer_id, bill_id, amount, type, items_summary, created_at)
                VALUES (?, NULL, 150.0, 'credit', 'Paneer 1 packet, Curd 1 packet, Bread 1 packet', ?)
                """,
                (sunita_id, yesterday),
            )


def list_inventory() -> List[Dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM inventory ORDER BY name ASC").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["aliases"] = json.loads(d["aliases"])
            except Exception:
                d["aliases"] = []
            result.append(d)
        return result


def list_customers() -> List[Dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM khata_customers ORDER BY name ASC").fetchall()
        return [dict(r) for r in rows]
