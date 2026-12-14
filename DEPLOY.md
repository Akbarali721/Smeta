# Railway'ga joylash

1. Kodni GitHub'ga **private** repozitoriy sifatida yuklang (`data/` va `.venv/` yuklanmaydi — `.gitignore` da bor).
2. railway.com → **New Project → Deploy from GitHub repo** → shu repozitoriyni tanlang.
3. Xizmat (service) ichida **Volumes → Add Volume**, mount path: `/data`
   (ma'lumotlar bazasi qayta ishga tushganda o'chib ketmasligi uchun shart).
4. **Variables** bo'limida qo'shing:
   `SMETA_DB=/data/smeta.db`
5. **Settings → Networking → Generate Domain** — sizga `....up.railway.app` havolasi beriladi.
6. Havolani oching → **Birinchi sozlash** sahifasida administrator login va parolini yarating.
   Buni deploydan keyin darhol qiling: hali hech kim kirmagan paytda.

Ishga tushirish buyrug'i `railway.json` faylida yozilgan.
