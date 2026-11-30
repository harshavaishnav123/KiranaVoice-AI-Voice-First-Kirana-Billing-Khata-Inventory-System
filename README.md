# KiranaVoice AI — Voice-First Kirana Billing, Khata & Inventory System

A multilingual, voice-first billing, Khata (credit ledger), and inventory prototype built for Indian neighborhood kirana counters.

---

## The Problem

Traditional kirana shopkeepers across India struggle with slow, error-prone manual billing—especially for loose, unbarcoded staples like flour (*aata*), rice (*chawal*), dal, sugar, and oil. During rush hours, shopkeepers have to weigh items, remember fluctuating daily rates, calculate totals on a calculator or in their head, and scribble paper bills while a queue of customers waits. This leads to calculation mistakes, revenue leakage, and frustrated shoppers.

### Who Has It, Where & How Often
Millions of neighborhood kirana store owners and their helpers in **Tier 1, 2, and 3 cities and towns across India** face this problem at their shop counters every single day—dozens to hundreds of times daily, peaking during morning and evening rush hours.

### Why Voice Comes First
At a kirana counter, a shopkeeper's hands are constantly occupied—scooping grain, weighing produce, tying packets, and handling cash—often with flour or oil on their fingers. Typing item names on a touchscreen or using barcode scanners (which don't work on loose goods) slows them down more than pen and paper. Speaking is the only interface that lets them bill hands-free at the exact speed they serve customers, making voice essential rather than an add-on.

---

## How the Product Works (Step-by-Step)

1. **Speak Naturally in Local Language or Hinglish:**
   As the shopkeeper weighs or packs items, they speak naturally (e.g., *"1 kilo aata, aadha kilo toor dal, aur 2 packet doodh"* or in Hindi/Telugu/Tamil/Kannada/etc.).
2. **Indic → English Translation & Strict Inventory Lookup:**
   The app translates the spoken command into English, chunks items and quantities, and looks up **only** verified items and real-time prices from the shop's SQLite `inventory` (supporting regional aliases that the shopkeeper can add or remove anytime).
3. **Explicit Final Billing (`"Bill banao"` / `"Total batao"`):**
   When finished, the shopkeeper explicitly triggers billing by saying *"Total batao"* / *"Bill banao"* or pressing **Complete Bill**.
   - Any unverified (`Unlisted`) items not present in the shop's inventory are **automatically removed** from the cart before calculating the final total—the AI never invents prices.
   - The assistant speaks the grand total aloud, generates an itemized digital bill with a **Dynamic UPI QR code** (`upi://pay?pa=kirana@upi&pn=KiranaShop&am=<TOTAL>&cu=INR`), and waits for explicit payment confirmation (*"Payment hua"*, *"Payment hogaya"*, *"Cash mila"*, or tapping **UPI Paid** / **Cash Paid**).
4. **Instant Khata Credit Logging:**
   For regular customers, saying *"Sharma ji ke khate mein daal do"* (or selecting the customer) logs the bill to `khata_transactions`, updates their balance, and opens the **Khata Book** filtered to that customer.

---

## Design Philosophy: Rigid Verification Over Free-Hand AI

This system is intentionally **not** a free-hand AI agent that guesses prices, invents products, or auto-commits financial transactions silently:
- **Zero Price Hallucination:** Only items verified against the shopkeeper's `inventory` table (or its explicit aliases) can be billed. Unmatched items are flagged as `Unlisted` in the live cart and **stripped automatically** at final billing.
- **Explicit Final Billing & Payment Confirmation:** Generating a bill and confirming payment (UPI, Cash, or Khata) always requires an explicit voice command or button press from the shopkeeper.
- **Shopkeeper-Controlled Aliases:** Regional names and local spellings are managed explicitly by the shopkeeper via the **`+ Alias`** / **`×`** UI controls or voice (`"Add alias <alias> to <item>"`, `"Remove alias <alias> from <item>"`).

---

## Limitations & Current Assumptions

1. **No Live Thermal Printer or WhatsApp Business API Yet:**
   The prototype generates the itemized digital bill and dynamic UPI QR code on screen and speaks the total via Web Speech Synthesis. Physical Bluetooth/ESC-POS thermal printing and automated WhatsApp bill/Khata reminders are **planned for Phase 2** and are not wired in this prototype.
2. **Speech Recognition Depends on Browser / Wispr Flow:**
   - The built-in Mic uses the browser's **Web Speech API** (`SpeechRecognition`), which works best in Chrome/Edge and requires an internet connection on most browsers.
   - **Wispr Flow** desktop/mobile dictation works out-of-the-box via the auto-focused input bar (auto-submitting after a 1.6s pause), while server-side audio transcription requires `WISPR_FLOW_API_KEY`.
3. **Translation & LLM Quality Depends on Configured Engine:**
   - **Zero-Key Fallback:** Uses a built-in multi-Indic/Hinglish normalizer + `rapidfuzz` + regex parser. While it handles common Hindi, Telugu, Tamil, Kannada, Hinglish, and English commands without commas, uncommon regional vocabulary not yet added as an inventory alias will require an alias or external model.
   - **Local Ollama:** When running (`llama3.2` / `qwen2.5`), Ollama translates Indic scripts and Romanized Hinglish to English and extracts JSON entities, with a guardrail that falls back to the chunked parser if a small model lumps multiple items together.
   - **HuggingFace (`IndicTrans2` / `Sarvam-Translate`):** Requires `TRANSLATION_ENGINE=indictrans2` or `sarvam` plus a valid `HF_TOKEN`.
4. **Single-Shop SQLite Prototype:**
   Uses a single local SQLite database (`kirana.db`) auto-seeded with 30 items and 5 sample Khata customers. Multi-store auth, cloud sync, GST invoicing, and stock quantity deduction are outside the current prototype scope.
5. **Static Merchant VPA in Prototype:**
   The dynamic UPI QR code uses a placeholder VPA (`kirana@upi`). In production, each shopkeeper configures their own verified UPI ID.

---

## Quick Start (Zero-Key Startup)

Run everything with a single command (no `.env` file or secret API keys required):

```bash
docker compose up --build
```

- **Frontend:** http://localhost:3000
- **Backend API:** http://localhost:8000 (Swagger docs at http://localhost:8000/docs)

---

## Optional AI Configuration

Copy `.env.example` to `.env` if you want to enable external models:

- **Local Ollama:** Run `ollama serve` and `ollama pull llama3.2`. Set `OLLAMA_BASE_URL=http://host.docker.internal:11434` and `OLLAMA_MODEL=llama3.2`.
- **Indic → English Translation:** Set `TRANSLATION_ENGINE=indictrans2` (`ai4bharat/indictrans2-indic-en-1B`) or `TRANSLATION_ENGINE=sarvam` (`sarvamai/sarvam-translate`) with `HF_TOKEN`.
- **Wispr Flow API:** Set `WISPR_FLOW_API_KEY` for server-side audio transcription (desktop/mobile dictation works directly in the input bar without a key).

---

## Deliverables Included
- `/backend` — FastAPI, SQLite (`database.py`), Indic→EN translator (`translator.py`), Ollama + `rapidfuzz` parser (`llm_parser.py`)
- `/frontend` — React + Vite + Tailwind CSS + `qrcode.react`
- `docker-compose.yml` & `.env.example`
- `KiranaVoice_AI_Pitch_Deck.pdf` — Product pitch deck covering the problem, users, dependencies, limitations, and launch plan
# KiranaVoice-AI-Voice-First-Kirana-Billing-Khata-Inventory-System
# harshavaishnav123-KiranaVoice-AI-Voice-First-Kirana-Billing-Khata-Inventory-System
# KiranaVoice-AI-Voice-First-Kirana-Billing-Khata-Inventory-System
# KiranaVoice-AI-Voice-First-Kirana-Billing-Khata-Inventory-System
