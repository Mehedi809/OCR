# MedScan — প্রেসক্রিপশন স্ক্যানার

প্রেসক্রিপশনের ছবি → ওষুধের নাম, জেনেরিক নাম, কোম্পানি, strength।

| অংশ | কী | কোথায় |
|---|---|---|
| **Customer side** | ছবি তোলা/আপলোড, ফলাফল দেখা | `/` |
| **Admin side** | ওষুধ যোগ/edit/delete, CSV/Excel import, export, stats | `/admin` |
| **Backend** | Django REST Framework + Tesseract OCR + PostgreSQL | `backend/` |
| **Frontend** | Next.js (App Router, TypeScript) | `frontend/` |

## কীভাবে কাজ করে

```
ছবি ─▶ Tesseract OCR (সার্ভারে, ফ্রি) ─▶ লাইনগুলো পরিষ্কার করা ─▶ ডাটাবেসের ওষুধের নামের সাথে fuzzy matching ─▶ ফলাফল
```

- Admin নতুন ওষুধ যোগ করলে (হাতে বা CSV/Excel দিয়ে) **পরের scan থেকেই** সেটা detect হয়, কারণ প্রতি scan-এ ডাটাবেস থেকে তালিকা নতুন করে পড়া হয়।
- ছবি বা প্রেসক্রিপশনের লেখা কোথাও জমা হয় না। শুধু গণনা (কয়টা scan) রাখা হয়।
- ব্র্যান্ড নাম আর জেনেরিক নাম, দুটো দিয়েই মেলানো হয়।

## Render-এ deploy (ধাপে ধাপে)

1. এই repo GitHub-এ আছে। Render → **New → Blueprint** → এই repo বাছুন। `render.yaml` পড়ে তিনটা জিনিস বানাবে: `medscan-db` (PostgreSQL), `medscan-api` (Django, Docker), `medscan-web` (Next.js)।
2. `BACKEND_URL` জিজ্ঞেস করলে লিখুন `https://medscan-api.onrender.com`। নাম আগে থেকে নেওয়া থাকলে Render আলাদা URL দেয়: তখন `medscan-api` সার্ভিসের পেজ থেকে আসল URL নিয়ে `medscan-web` → **Environment → BACKEND_URL**-এ বসান। এতে rebuild লাগে না।
3. Deploy শেষ হলে **admin পাসওয়ার্ড** পাবেন `medscan-api` → **Environment → ADMIN_PASSWORD** (Render নিজে বানিয়েছে)। Username: `admin`।
4. `medscan-web`-এর URL খুলুন (customer page)। `…/admin`-এ গিয়ে login করুন। Login করে **Change password** দিয়ে নিজের পাসওয়ার্ড বসান।
5. আসল ওষুধের তালিকা **Import / Export** ট্যাবে আপলোড করুন। তারপর `medscan-api`-এ `SEED_SAMPLE` = `0` করে দিন এবং Medicines ট্যাব থেকে ১০টা নমুনা ওষুধ মুছে দিন।

### জানা দরকার
- **Free plan-এ সার্ভার ১৫ মিনিট ব্যবহার না হলে ঘুমিয়ে পড়ে।** পরের প্রথম scan-এ ১ মিনিট পর্যন্ত লাগতে পারে। পেজ সেটা ব্যবহারকারীকে জানায়। বাস্তব ব্যবহারে paid plan নিন।
- Render-এর free PostgreSQL-এর সময়সীমা বা সীমা থাকতে পারে। Render-এর বর্তমান শর্ত দেখে নিন; স্থায়ী ডাটার জন্য paid database নিন।
- Free plan-এর RAM কম (512 MB), তাই এক সময়ে একটাই OCR চলে (`OCR_CONCURRENCY=1`)। বেশি ব্যবহারকারী হলে বড় plan নিয়ে এই মান বাড়ান।
- `SEED_SAMPLE=1` দিলে যে ১০টা ওষুধ ঢোকে সেগুলো স্মৃতি থেকে লেখা, **যাচাই করা নয়**।

## Local-এ চালানো

Backend (Python 3.12+ এবং Tesseract লাগবে: `sudo apt install tesseract-ocr`):
```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
export DEBUG=1 ADMIN_PASSWORD=admin-pass-123 SEED_SAMPLE=1
python manage.py migrate && python manage.py ensure_admin && python manage.py seed_sample
python manage.py runserver 8000
```
Frontend (Node 20+), অন্য terminal-এ:
```bash
cd frontend
npm install
BACKEND_URL=http://127.0.0.1:8000 npm run dev
```
খুলুন http://localhost:3000, admin: http://localhost:3000/admin

Backend test: `cd backend && DEBUG=1 python manage.py test`

## AI (LLM) ইঞ্জিন — OCR-এর পাশে দ্বিতীয় পদ্ধতি

কাস্টমার পেজে তিনটি অপশন: **OCR** (Tesseract, সার্ভারেই), **AI (LLM)** (ভিশন মডেল ছবি পড়ে) আর **দুটোই — তুলনা** (একই ছবি দুই পদ্ধতিতে, পাশাপাশি, সময়সহ)।

- AI শুধু ওষুধের **নাম পড়ে**। কোম্পানি/জেনেরিক নাম সবসময় আপনার ডাটাবেস থেকে আসে (একই matcher), তাই AI কোম্পানির নাম বানিয়ে বলতে পারে না।
- ডিফল্ট প্রোভাইডার Google Gemini API (ফ্রি tier আছে)। যেকোনো OpenAI-compatible ভিশন API চলবে (Groq, OpenRouter ইত্যাদি)।
- **চালু করতে:** Render → `medscan-api` → Environment → `LLM_API_KEY` যোগ করুন (key নিজে বানান: https://aistudio.google.com/apikey), তারপর Save। key কখনো কোডে/GitHub-এ/চ্যাটে দেবেন না। key না থাকলে AI অপশন নিজে থেকেই বন্ধ দেখায়, OCR আগের মতো চলে।
- ফ্রি tier-এ ছবি প্রোভাইডারের কাছে যায় এবং তারা মডেল উন্নত করতে ব্যবহার করতে পারে। **আসল রোগীর প্রেসক্রিপশন দিয়ে টেস্ট করবেন না**; পেজেও এই সতর্কতা দেখানো হয়।
- ফ্রি মডেল মাঝে মাঝে "ব্যস্ত" (503) বলে। সার্ভার তখন কয়েক সেকেন্ড পর নিজে ২ বার আবার চেষ্টা করে; তবু না হলে বন্ধুসুলভ বার্তা দেখায়।
- ফ্রি কোটা শেষ হলে (429) পেজ বন্ধুসুলভ বার্তা দেখায়; "তুলনা" মোডে একটি ইঞ্জিন ব্যর্থ হলেও অন্যটির ফল দেখায়।

## Environment variables

**medscan-api**: `DATABASE_URL`, `SECRET_KEY` (দুটো দরকারি), `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_RESET_PASSWORD=1` (একবার চালিয়ে পাসওয়ার্ড জোর করে বদলাতে), `SEED_SAMPLE`, `MATCH_THRESHOLD` (ডিফল্ট 75; বাড়ালে কড়া মিল), `OCR_CONCURRENCY` (ডিফল্ট 1), `MAX_UPLOAD_MB` (10), `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`। AI ইঞ্জিনের জন্য (ঐচ্ছিক): `LLM_API_KEY` (গোপন), `LLM_MODEL` (ডিফল্ট `gemini-3.6-flash`; বন্ধ/বদলে গেলে এখানে ঠিক করুন), `LLM_BASE_URL` (ডিফল্ট Gemini-র OpenAI-compatible endpoint), `LLM_RETRIES` (ডিফল্ট 2; Google "ব্যস্ত"/503 বললে সার্ভার নিজে আবার চেষ্টা করে), `LLM_FALLBACK_MODEL` (ঐচ্ছিক বিকল্প মডেল, মূল মডেল ব্যস্ত থাকলে সেটায় যায়), `LLM_TIMEOUT` (60 সেকেন্ড), `LLM_MAX_SIDE` (1600)।

**medscan-web**: `BACKEND_URL`।

## Medicine CSV/Excel ফরম্যাট

প্রথম সারি header: `brand,generic,company,strength,form` (শুধু `brand` বাধ্যতামূলক)। `.csv` বা `.xlsx` দুটোই চলে। একই brand + company + strength আগে থাকলে সেটা update হয় (generic/form), না থাকলে নতুন যোগ হয়। Import কখনো কিছু মুছে ফেলে না।

## সীমাবদ্ধতা

- ছাপা লেখায় ভালো কাজ করে; **ডাক্তারের হাতের লেখায় ফ্রি OCR দুর্বল**। বাস্তবে হাতের লেখা পড়াটাই সবচেয়ে কঠিন। এ জন্য পরে Claude Vision-এর মতো শক্তিশালী OCR যোগ করা যায়।
- এটা চিকিৎসার সিদ্ধান্তের জন্য নয়। পেজে সতর্কতা দেখানো আছে; ওষুধ খাওয়ার আগে ডাক্তার/ফার্মাসিস্টের সাথে নিশ্চিত হতে হবে।
- ওষুধের কোম্পানির তথ্য ততটাই ঠিক যতটা আপনার ডাটাবেস ঠিক।
