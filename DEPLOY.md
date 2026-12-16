# Railway'ga joylash

1. Kodni GitHub'ga **private** repozitoriy sifatida yuklang (`data/` va `.venv/` yuklanmaydi — `.gitignore` da bor).
2. railway.com → **New Project → Deploy from GitHub repo** → shu repozitoriyni tanlang.
3. Xizmat (service) ichida **Volumes → Add Volume**, mount path: `/data`
   (ma'lumotlar bazasi qayta ishga tushganda o'chib ketmasligi uchun shart).
4. **Variables** bo'limida qo'shing:
   `SMETA_DB=/data/smeta.db`
   `SMETA_ADMIN=sizning_loginingiz` — shu login **Boshqaruv** (`/admin`) sahifasini ko'radi va pullik bo'limlarni ochadi.
   Avval shu login bilan ro'yxatdan o'ting, keyin o'zgaruvchini qo'shing: qo'shilgandan keyin bu nom ro'yxatdan o'tishda band bo'ladi.
   `SMETA_CONTACT=+998 ...` — "Tariflar" sahifasida ko'rinadigan telefon yoki Telegram (ixtiyoriy).
5. **Settings → Networking → Generate Domain** — sizga `....up.railway.app` havolasi beriladi.
6. Havolani oching → **Ro'yxatdan o'tish** sahifasida o'zingizga hisob yarating.

Tarif narxlari `app/plans.py` faylining boshida turadi.

Ishga tushirish buyrug'i `railway.json` faylida yozilgan.
