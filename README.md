# Smeta — Excel materiallar ro'yxatidan smeta va tijorat taklifi

PTO muhandisi materiallar ro'yxatini Excel shablonda yuklaydi, sayt narxlarni kompaniya narx bazasidan topadi, smetani hisoblaydi va tijorat taklifini (KP) tayyorlaydi.

## Ishga tushirish (Windows)

1. Python 3.10 yoki undan yangisi o'rnatilgan bo'lsin (`python --version`).
2. `run.bat` faylini ikki marta bosing. Birinchi marta kutubxonalar o'rnatiladi (1–2 daqiqa).
3. Brauzerda http://127.0.0.1:8000 ochiladi.

Qo'lda ishga tushirish:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## Ishlash tartibi

1. **Sozlamalar** — kompaniya rekvizitlari (KP blankasi uchun) va foizlar: transport, ustama, QQS.
2. **Narx bazasi** — narx shablonini yuklab oling, to'ldiring va yuklang.
3. **Smetalar** — materiallar shablonini to'ldirib yuklang. Sayt:
   - har bir materialni kod → nom → o'xshash nom bo'yicha qidiradi (kirill/lotin, Ø/d farqini tushunadi);
   - topilmagan narxlarni qo'lda kiritishni so'raydi (hammasi kiritilmaguncha smeta "Qoralama");
   - smetani formulali Excel faylga chiqaradi;
   - "Tijorat taklifi" sahifasini kompaniya blankasida tayyorlaydi → "PDF saqlash" tugmasi.
4. **Tasdiqlash** — tasdiqlangan smetani o'zgartirib bo'lmaydi, faqat nusxa olinadi.

## Tuzilishi

```
app/
  domain/        biznes logika (bazaga ham, saytga ham bog'liq emas)
    models.py      ma'lumot turlari, pul faqat Decimal
    calculator.py  smeta hisoblash, KP narxi
    words.py       summani so'z bilan yozish
  services/
    excel_reader.py  shablonlarni o'qish va tekshirish
    price_book.py    narxni topish (kod, nom, o'xshash nom)
    exporters.py     formulali Excel smeta
  db.py          SQLite (data/smeta.db)
  main.py        sayt sahifalari (FastAPI)
  templates/     HTML sahifalar
  static/        CSS
tests/           avtomatik testlar: python -m pytest
```

## Biznes qoidalari

- Pul `Decimal` turida; qator summasi tiyingacha, umumiy jami so'mgacha yaxlitlanadi. Excel'dagi formulalar ham xuddi shunday `ROUND` qiladi.
- Smeta yaratilganda narxlar va foizlar smetaga yozib qo'yiladi: narx bazasi yoki sozlamalar keyin o'zgarsa, eski smetalar o'zgarmaydi.
- Topilmagan narx hech qachon nol deb olinmaydi.
- KP'da mijoz faqat yakuniy narxni ko'radi: narx × (1 + transport%) × (1 + ustama%), QQS alohida qatorda.
- QQS stavkasi standart holatda 12% qilib qo'yilgan; amaldagi stavkani tekshirib, Sozlamalarda o'zgartiring.

## Hozircha yo'q (keyingi bosqich)

- Bir nechta kompaniya va foydalanuvchi, kirish paroli (hozir bitta kompaniya uchun, lokal kompyuterda).
- Internetga joylashtirish (server, domen, HTTPS).
- Telegram-bot, ShNK normalari, erkin formatdagi Excel'ni o'qish.
