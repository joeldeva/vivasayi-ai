# 🎙️ Vivasayi AI — End-to-End Voice Walkthrough & Demo Script

All steps below run **without `.env` or API keys** after running `docker compose up --build` and opening [`http://localhost:5173`](http://localhost:5173).

> **Activation:** Tap the large glowing **Voice Orb** once to grant browser microphone permission. From that point onward, **zero clicking or typing is needed**.

---

### Step 1: Persistent Farm Memory (Tamil / English / Tanglish)
- **Speak:** `"என் பெயர் முத்து, என் ஊர் தஞ்சாவூர், காவேரி வயலில் 4 ஏக்கர் நெல் உள்ளது"`  
  *(or in English: `"My name is Muthu, I am from Thanjavur, I have 4 acres paddy in Kaveri plot"`)*
- **Observe:**
  - Dashboard stays on **Overview**, saves farmer profile & plot to SQLite (`vivasayi_data`), and updates the header location indicator (`📍 Thanjavur`).
  - Unset fields (e.g., Seasonal Budget) honestly display `அமைக்கப்படவில்லை (Not set)`.

### Step 2: Voice-Controlled Weather with Automatic Context Hydration
- **Speak:** `"இன்று மழை வருமா?"` *(notice: you don't have to repeat Thanjavur!)*
- **Observe:**
  - Automatically hydrates `Thanjavur` from farm memory, fetches Open-Meteo live forecast, switches view to **Weather**, and renders temperature, rainfall probability, wind, and Spraying/Irrigation implications.
- **Ambiguous Location Test:** `"ஆத்தூர் வானிலை என்ன?"` → asks by voice whether you mean **Salem**, **Kanniyakumari**, or **Chengalpattu**. Say `"சேலம்"` to disambiguate.

### Step 3: Multi-Turn Source-Grounded Crop Advisory (RAG + Calculator)
- **Speak:** `"நெல்லுக்கு எவ்வளவு உரம் போடணும்?"`
- **Observe:** Auto-hydrates `4.0` acres from saved `Kaveri Plot`, automatically navigates to **Crop Advisory**, and calculates exact TNAU Urea, DAP, and MOP dosages.
- **Speak (Pest Query):** `"நெல் குலை நோய் இலைப் புள்ளி உள்ளது, தூர் கட்டும் பருவம்"`
- **Observe:** Displays source-grounded TNAU & Tamil Agri advisory card with clickable `agritech.tnau.ac.in` citation.
- **Speak (Unknown Symptom Guardrail):** `"நெல் இலையில் மர்மமான ஊதா புள்ளி"` → refuses to guess chemicals and refers to Kisan Call Centre (`1800-180-1551`).

### Step 4: Commodity Market Intelligence (Graceful "Key not set" Reporting)
- **Speak:** `"தக்காளி சந்தை விலை என்ன?"`
- **Observe:**
  - Automatically switches to **Market** view.
  - Displays `"DATA_GOV_API_KEY: Key not set"` and uses the dated AGMARKNET dataset (`2026-11-28`) with normalized `₹/Quintal` and `₹/Kg` market comparison table.

### Step 5: Voice Multi-Expense Extraction & Two-Step Confirmation
- **Speak:** `"நேற்று நெல்லுக்கு யூரியா 1200 ரூபாய், கூலி 2500 ரூபாய் செலவு பண்ணேன்"`
- **Observe:**
  - Automatically switches to **Expenses** view.
  - Reads back both extracted entries and waits for spoken confirmation (`ஆம் / சரி`).
- **Speak:** `"சரி"`
- **Observe:** Saves atomically to SQLite, updates Total Expenses KPI, category percentage bars, and expense ledger table.
- **Try Date Filter & Undo:**
  - `"Last 7 days expenses"` → updates date filter pill to `7 நாட்கள் • Last 7 Days`.
  - `"Undo"` / `"திரும்பப் பெறு"` → reverts last bookkeeping change cleanly.

### Step 6: Sales Revenue & Deterministic Profit Engine
- **Speak:** `"10 குவிண்டால் நெல் குவிண்டால் 2200 ரூபாய்க்கு ரமேஷ் கிட்ட விற்றேன், 15000 ரூபாய் கைக்கு வந்தது"`
- **Observe:** Automatically switches to **Revenue** view, computes `₹22,000` total, `₹15,000` cash received, and `₹7,000` outstanding balance, and awaits `"சரி"`.
- **Speak (after confirming):** `"என் மொத்த லாபம் எவ்வளவு?"`
- **Observe:** Automatically navigates to **Profit & Loss** view showing crop-wise P&L, margin %, break-even price, cash flow, and receivables.

### Step 7: Voice Dashboard Navigation & Hands-Free Loop Controls
- Say `"Open overview"` / `"முகப்பு பக்கம்"` → returns to **Overview** with live KPIs and plots.
- Say `"Filter by paddy"` then `"Clear filters"`.
- Say `"Repeat"` to replay the last response, `"Change language"` to toggle Tamil/English, or `"Stop"` / `"நிறுத்து"` to pause listening cleanly.
