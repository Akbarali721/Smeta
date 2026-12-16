"""Interfeys tillari: o'zbekcha (asosiy) va ruscha.

Kalit — o'zbekcha matn. Ruscha tarjima topilmasa, o'zbekcha matn ko'rsatiladi.
"""
from __future__ import annotations

import re

LANGS = ("uz", "ru")
DEFAULT_LANG = "uz"
COOKIE = "lang"

RU: dict[str, str] = {
    # Menyu va umumiy
    "Smeta": "Смета",
    "ShNK kalkulyator": "Калькулятор ШНК",
    "Smetalar": "Сметы",
    "Narx bazasi": "База цен",
    "Sozlamalar": "Настройки",
    "Smeta №": "Смета №",
    "transport": "транспорт",
    "ustama": "наценка",
    "QQS": "НДС",
    "so'm": "сум",
    "so'm/soat": "сум/час",
    "Sana": "Дата",
    "Nomi": "Наименование",
    "O'lch.": "Ед. изм.",
    "Miqdor": "Количество",
    "Narx, so'm": "Цена, сум",
    "Summa, so'm": "Сумма, сум",
    "Kod": "Код",
    "Saqlash": "Сохранить",
    "ixtiyoriy": "необязательно",
    "narx": "цена",
    # Holatlar va narx manbalari
    "Qoralama": "Черновик",
    "Hisoblangan": "Рассчитана",
    "Tasdiqlangan": "Утверждена",
    "kod bo'yicha": "по коду",
    "nom bo'yicha": "по наименованию",
    "o'xshash nom": "похожее наименование",
    "qo'lda kiritilgan": "введена вручную",
    "topilmadi": "не найдена",
    "Bo'limsiz": "Без раздела",
    # Smetalar sahifasi
    "Yangi smeta": "Новая смета",
    "Materiallar ro'yxatini shablon bo'yicha to'ldiring va yuklang. Sayt narxlarni bazadan topib, smetani hisoblab beradi.":
        "Заполните список материалов по шаблону и загрузите его. Программа найдёт цены в базе и рассчитает смету.",
    "Narx bazasi hali bo'sh. Avval": "База цен пока пуста. Сначала",
    "narx ro'yxatini yuklang": "загрузите прайс-лист",
    ", aks holda barcha materiallar \"narxi topilmadi\" bo'ladi.":
        ", иначе у всех материалов будет «цена не найдена».",
    "Faylda xatolar bor, tuzatib qayta yuklang:": "В файле есть ошибки, исправьте и загрузите снова:",
    "Obyekt nomi": "Название объекта",
    "Masalan: Data Center, 1-bino": "Например: Дата-центр, корпус 1",
    "Materiallar fayli (.xlsx)": "Файл материалов (.xlsx)",
    "Smetani hisoblash": "Рассчитать смету",
    "Bo'sh shablonni yuklab olish": "Скачать пустой шаблон",
    "Smetalar tarixi": "История смет",
    "Obyekt": "Объект",
    "Holat": "Статус",
    "Hali smeta yo'q.": "Смет пока нет.",
    # Smeta sahifasi
    "{n} ta materialning narxi bazada topilmadi. Narxini jadvalda kiriting va \"Narxlarni saqlash\" tugmasini bosing. Hamma narx kiritilmaguncha smeta qoralama bo'lib qoladi.":
        "Для {n} материалов цена в базе не найдена. Введите цены в таблице и нажмите «Сохранить цены». "
        "Пока не введены все цены, смета остаётся черновиком.",
    "Smetani Excel'da yuklab olish": "Скачать смету в Excel",
    "Tijorat taklifi (KP) yaratish": "Создать коммерческое предложение (КП)",
    "Tasdiqlash": "Утвердить",
    "Nusxa olish": "Копировать",
    "Material": "Материал",
    "Narx manbai": "Источник цены",
    "bazada:": "в базе:",
    "Narxlarni saqlash": "Сохранить цены",
    "Materiallar jami": "Итого материалы",
    "Transport xarajatlari": "Транспортные расходы",
    "Ustama": "Наценка",
    "Umumiy jami": "Всего",
    "(to'liq emas)": "(неполная)",
    # KP
    "Tijorat taklifi": "Коммерческое предложение",
    "PDF saqlash / chop etish": "Сохранить PDF / печать",
    "Ma'lumotlarni o'zgartirish": "Изменить данные",
    "Smetaga qaytish": "Вернуться к смете",
    "Kompaniya nomi (Sozlamalarda kiriting)": "Название компании (укажите в Настройках)",
    "Tel.:": "Тел.:",
    "STIR:": "ИНН:",
    "Kimga:": "Кому:",
    "TIJORAT TAKLIFI": "КОММЕРЧЕСКОЕ ПРЕДЛОЖЕНИЕ",
    "{company} “{obj}” obyekti uchun quyidagi materiallarni yetkazib berishni taklif qiladi:":
        "{company} предлагает поставку следующих материалов для объекта «{obj}»:",
    "Kompaniyamiz": "Наша компания",
    "Narx, so'm (QQSsiz)": "Цена, сум (без НДС)",
    "Jami (QQSsiz)": "Итого (без НДС)",
    "Jami QQS bilan": "Итого с НДС",
    "Jami:": "Итого:",
    "QQS bilan.": "с НДС.",
    "To'lov shartlari:": "Условия оплаты:",
    "Yetkazib berish:": "Доставка:",
    "Taklif {date} gacha amal qiladi.": "Предложение действительно до {date}.",
    "Rahbar:": "Руководитель:",
    "M.O'.": "М.П.",
    "KP — smeta №": "КП — смета №",
    "Tijorat taklifi: smeta №": "Коммерческое предложение: смета №",
    "KP'da mijoz faqat yakuniy narxlarni ko'radi: tannarx, yetkazib beruvchi va ustama foizi ko'rsatilmaydi.":
        "В КП клиент видит только итоговые цены: себестоимость, поставщик и процент наценки не показываются.",
    "Bu smetada narxi topilmagan materiallar bor. KP yaratishdan oldin":
        "В этой смете есть материалы без цены. Перед созданием КП",
    "smetani to'ldiring": "заполните смету",
    "Mijoz (kompaniya nomi)": "Клиент (название компании)",
    "Masalan: “Namuna Qurilish” MChJ": "Например: ООО «Намуна Курилиш»",
    "Taklif amal qilish muddati (kun)": "Срок действия предложения (дней)",
    "To'lov shartlari": "Условия оплаты",
    "Masalan: 30% oldindan, 70% yetkazib berilgach": "Например: 30% предоплата, 70% после поставки",
    "Yetkazib berish shartlari": "Условия доставки",
    "Masalan: obyektgacha, 10 ish kuni ichida": "Например: до объекта, в течение 10 рабочих дней",
    "KP'ni ko'rish": "Просмотр КП",
    # ShNK kalkulyator
    "ShNK bo'yicha ish narxi": "Стоимость работ по ШНК",
    "Hududni, ish turini va hajmni tanlang. Dastur smeta-resurs normasi bo'yicha mehnat sarfi, material sarfi va narxni hisoblaydi.":
        "Выберите регион, вид работ и объём. Программа рассчитает трудозатраты, расход материалов "
        "и стоимость по сметно-ресурсным нормам.",
    "Hudud": "Регион",
    "Ish turi": "Вид работ",
    "Beton va temir-beton (SRN 4.02.06) — hajm m³ da": "Бетон и железобетон (СРН 4.02.06) — объём в м³",
    "Metall konstruksiyalar (SRN 4.02.09) — hajm tonnada": "Металлоконструкции (СРН 4.02.09) — объём в тоннах",
    "Hajm": "Объём",
    "Masalan: 120": "Например: 120",
    "O'lchov birligi": "Единица измерения",
    "m² (maydon)": "м² (площадь)",
    "m³ (hajm)": "м³ (объём)",
    "t (tonna)": "т (тонна)",
    "Beton ishlari m² yoki m³ da kiritiladi": "Бетонные работы вводятся в м² или м³",
    "Qalinlik, mm (m² uchun)": "Толщина, мм (для м²)",
    "Masalan: 200": "Например: 200",
    "Beton ishlarida maydon (m²) × qalinlik = hajm (m³). Metall ishlari tonnada kiritiladi.":
        "Для бетонных работ: площадь (м²) × толщина = объём (м³). Металлоконструкции вводятся в тоннах.",
    "Beton narxi, so'm/m³": "Цена бетона, сум/м³",
    "Armatura narxi, so'm/t": "Цена арматуры, сум/т",
    "Po'lat konstruksiya, so'm/t": "Стальные конструкции, сум/т",
    "Brigadir ustamasi, %": "Наценка бригадира, %",
    "Brigada taklif qilgan narx, so'm (1 birlik uchun)": "Цена, предложенная бригадой, сум (за единицу)",
    "ixtiyoriy, masalan 250000": "необязательно, например 250000",
    "Taklif narxi siz kiritgan birlikda: m² tanlansa 1 m² uchun, m³ tanlansa 1 m³ uchun, metallda 1 t uchun.":
        "Цена предложения — в выбранной единице: за 1 м², за 1 м³, для металла — за 1 т.",
    "Hisoblash": "Рассчитать",
    "Umumiy narx:": "Общая стоимость:",
    "QQSsiz": "без НДС",
    "Manba:": "Источник:",
    "Norma {base} {unit} uchun berilgan.": "Норма дана на {base} {unit}.",
    "Hudud:": "Регион:",
    "stavka": "ставка",
    "ijtimoiy soliq 12% bilan": "с соцналогом 12%",
    "Brigada narxi (faqat ish, materiallarsiz)": "Цена бригады (только работа, без материалов)",
    "ShNK bo'yicha ish haqi": "Оплата труда по ШНК",
    "Brigadir ustamasi": "Наценка бригадира",
    "Brigada narxi, jami": "Цена бригады, итого",
    "1 {unit} uchun": "За 1 {unit}",
    "Brigada taklifi: 1 {unit} uchun": "Предложение бригады: за 1 {unit}",
    "Brigada taklifi, jami": "Предложение бригады, итого",
    "Taklif ShNK narxidan {pct}% farq qiladi —": "Предложение отличается от цены по ШНК на {pct}% —",
    "me'yorida": "в норме",
    "(±15% oralig'ida).": "(в пределах ±15%).",
    "qimmat": "дорого",
    "Narxni pasaytirish bo'yicha gaplashish mumkin.": "Можно договариваться о снижении цены.",
    "juda arzon": "слишком дёшево",
    "Sifat, muddat va ishchilar soniga e'tibor bering.": "Обратите внимание на качество, сроки и численность бригады.",
    "Batafsil hisob": "Подробный расчёт",
    "Resurs": "Ресурс",
    "Norma": "Норма",
    "Hajmga": "На объём",
    "Mehnat sarfi": "Трудозатраты",
    "Qurilish ishchilari": "Рабочие-строители",
    "kishi-soat": "чел.-ч",
    "Mashinistlar": "Машинисты",
    "(mashina narxiga kiradi, alohida hisoblanmaydi)": "(входит в стоимость машин, отдельно не считается)",
    "Asosiy materiallar": "Основные материалы",
    "kiritilmagan": "не указана",
    "Ish haqi": "Оплата труда",
    "Materiallar": "Материалы",
    "1 {unit} narxi": "Цена за 1 {unit}",
    "Narxi kiritilmagan:": "Не указана цена:",
    "Bu materiallar jamiga qo'shilmadi.": "Эти материалы не включены в итог.",
    "Hisobga kirmagan: mashina va mexanizmlar narxi, opalubka yog'ochi, mix, sim, elektrod kabi yordamchi materiallar, transport, ustama va QQS. Normalar 2023-yildan majburiy emas, tavsiyaviy asos sifatida ishlatiladi.":
        "Не учтены: стоимость машин и механизмов, вспомогательные материалы (лес на опалубку, гвозди, "
        "проволока, электроды), транспорт, наценка и НДС. С 2023 года нормы не обязательны и применяются "
        "как рекомендательная основа.",
    "Beton (sinfi loyiha bo'yicha)": "Бетон (класс по проекту)",
    "Armatura": "Арматура",
    "Po'lat konstruksiyalar": "Стальные конструкции",
    "m³": "м³",
    "m²": "м²",
    "t": "т",
    "mm": "мм",
    "2026-yil III chorak": "III квартал 2026 г.",
    # Hududlar
    "O'zbekiston bo'yicha o'rtacha": "В среднем по Узбекистану",
    "Qoraqalpog'iston Respublikasi": "Республика Каракалпакстан",
    "Andijon viloyati": "Андижанская область",
    "Buxoro viloyati": "Бухарская область",
    "Jizzax viloyati": "Джизакская область",
    "Qashqadaryo viloyati": "Кашкадарьинская область",
    "Navoiy viloyati": "Навоийская область",
    "Namangan viloyati": "Наманганская область",
    "Samarqand viloyati": "Самаркандская область",
    "Surxondaryo viloyati": "Сурхандарьинская область",
    "Sirdaryo viloyati": "Сырдарьинская область",
    "Toshkent viloyati": "Ташкентская область",
    "Farg'ona viloyati": "Ферганская область",
    "Xorazm viloyati": "Хорезмская область",
    "Toshkent shahri": "город Ташкент",
    # Narx bazasi
    "Narx ro'yxatini shablon bo'yicha yuklang. Yangi fayl yuklanganda eski narxlar arxivga o'tadi; avval tuzilgan smetalar o'z narxlarini saqlab qoladi.":
        "Загрузите прайс-лист по шаблону. При загрузке нового файла старые цены уходят в архив; "
        "ранее составленные сметы сохраняют свои цены.",
    "{n} ta narx yuklandi.": "Загружено цен: {n}.",
    "Faylda xatolar bor:": "В файле есть ошибки:",
    "Narx ro'yxati (.xlsx)": "Прайс-лист (.xlsx)",
    "Yuklash": "Загрузить",
    "Narx shablonini yuklab olish": "Скачать шаблон прайс-листа",
    "Faol narxlar": "Действующие цены",
    "Yetkazib beruvchi": "Поставщик",
    "Baza bo'sh.": "База пуста.",
    # Sozlamalar
    "Saqlandi. Yangi foizlar keyingi smetalarga qo'llanadi.": "Сохранено. Новые проценты применятся к следующим сметам.",
    "Kompaniya rekvizitlari (KP blankasi uchun)": "Реквизиты компании (для бланка КП)",
    "Kompaniya nomi": "Название компании",
    "STIR (INN)": "ИНН",
    "Manzil": "Адрес",
    "Telefon": "Телефон",
    "Bank rekvizitlari": "Банковские реквизиты",
    "Bank, h/r, MFO": "Банк, р/с, МФО",
    "Rahbar F.I.O.": "Ф.И.О. руководителя",
    "Hisoblash foizlari": "Проценты для расчёта",
    "Transport, %": "Транспорт, %",
    "Ustama, %": "Наценка, %",
    "QQS, %": "НДС, %",
    "Foizlar smeta yaratilgan paytda smetaga yozib qo'yiladi: keyin o'zgartirsangiz, eski smetalar o'zgarmaydi.":
        "Проценты фиксируются в смете при её создании: если изменить их позже, старые сметы не изменятся.",
    # Excel smeta
    "LOKAL SMETA №": "ЛОКАЛЬНАЯ СМЕТА №",
    "Obyekt:": "Объект:",
    "Sana:": "Дата:",
    "Bo'lim": "Раздел",
    "Material nomi": "Наименование материала",
    "O'lch. bir.": "Ед. изм.",
    "Narx (so'm)": "Цена (сум)",
    "Summa (so'm)": "Сумма (сум)",
    "UMUMIY JAMI": "ВСЕГО",
    "Jami summa so'z bilan:": "Итого прописью:",
    "DIQQAT: ba'zi materiallarning narxi topilmagan, smeta qoralama holatida.":
        "ВНИМАНИЕ: для некоторых материалов цена не найдена, смета в статусе черновика.",
    "Tuzdi:": "Составил:",
    "Tekshirdi:": "Проверил:",
    "Tasdiqlayman:": "Утверждаю:",
    "Tekshirish kerak": "Требует проверки",
    "Bazadagi nom": "Наименование в базе",
    # Login
    "Kirish": "Вход",
    "Birinchi sozlash": "Первоначальная настройка",
    "Administrator uchun login va parol o'ylab toping. Keyin dasturga faqat shu login bilan kirish mumkin bo'ladi.":
        "Придумайте логин и пароль администратора. После этого войти в программу можно будет только с ними.",
    "Login": "Логин",
    "Parol": "Пароль",
    "Parolni takrorlang": "Повторите пароль",
    "Saqlash va kirish": "Сохранить и войти",
    "Chiqish": "Выход",
    "Parolni o'zgartirish": "Сменить пароль",
    "Parol o'zgartirildi.": "Пароль изменён.",
    "Joriy parol": "Текущий пароль",
    "Yangi parol": "Новый пароль",
    "Login 1 dan 50 belgigacha bo'lishi kerak": "Логин должен содержать от 1 до 50 символов",
    "Parol kamida 8 belgidan iborat bo'lishi kerak": "Пароль должен содержать не менее 8 символов",
    "Parollar bir xil emas": "Пароли не совпадают",
    "Joriy parol noto'g'ri": "Неверный текущий пароль",
    "Login yoki parol noto'g'ri": "Неверный логин или пароль",
    "Juda ko'p urinish. 10 daqiqadan keyin qayta urinib ko'ring.": "Слишком много попыток. Повторите через 10 минут.",
    # Smetani tekshirish
    "Smetani tekshirish": "Проверка сметы",
    "Tayyor ShNK smetasini (resurs usuli, Excel) yuklang. Dastur har bir qatorni qayta hisoblab, xatolar va shubhali joylar ro'yxatini chiqaradi.":
        "Загрузите готовую смету по ШНК (ресурсный метод, Excel). Программа пересчитает каждую строку "
        "и выдаст список ошибок и сомнительных мест.",
    "Smeta fayli (.xlsx)": "Файл сметы (.xlsx)",
    "Tekshirish": "Проверить",
    "Tekshiriladi: miqdor × narx = summa; norma × hajm = loyiha miqdori; yakuniy qatorlar (ВСЕГО, ИТОГО, НДС) va foizlar; birlik, kod va raqamlash xatolari; ish haqi stavkasi ShNK bilan solishtiriladi.":
        "Проверяется: количество × цена = сумма; норма × объём = количество по проекту; итоговые строки "
        "(ВСЕГО, ИТОГО, НДС) и проценты; ошибки единиц, кодов и нумерации; ставка оплаты труда сравнивается с ШНК.",
    "Tekshiruv natijasi": "Результат проверки",
    "Varaq": "Лист",
    "ishlar": "работ",
    "resurs qatorlari": "строк ресурсов",
    "pozitsiyalar": "позиций",
    "{n} ta xato topildi": "Найдено ошибок: {n}",
    "summa bo'yicha farq": "расхождение по сумме",
    "Hisob xatolari topilmadi.": "Арифметических ошибок не найдено.",
    "{n} ta joyni tekshirib ko'rish tavsiya etiladi.": "Рекомендуется проверить мест: {n}.",
    "Ish haqi (qatorlar bo'yicha)": "Оплата труда (по строкам)",
    "Materiallar va uskunalar (qatorlar bo'yicha)": "Материалы и оборудование (по строкам)",
    "Fayldagi yakuniy summa": "Итоговая сумма в файле",
    "Xatolar": "Ошибки",
    "Ma'lumot uchun": "Для сведения",
    "Qator": "Строка",
    "Izoh": "Комментарий",
    "Farq, so'm": "Расхождение, сум",
    "Farq ijobiy bo'lsa — faylda summa kam hisoblangan, manfiy bo'lsa — ortiqcha. Natija avtomatik tekshiruv; yakuniy qarorni smetachi qabul qiladi.":
        "Положительное расхождение — в файле сумма занижена, отрицательное — завышена. Это автоматическая "
        "проверка; окончательное решение принимает сметчик.",
    "Bo'lim raqami takrorlangan ({row}-qatordagi bilan bir xil)": "Номер раздела повторяется (как в строке {row})",
    "Ish qatorida ShNK norma kodi ko'rsatilmagan": "В строке работы не указан шифр нормы ШНК",
    "Tartib raqami {no} takrorlangan ({row}-qatorda ham bor)": "Порядковый номер {no} повторяется (есть и в строке {row})",
    "Loyiha miqdori noto'g'ri: norma {q1} × hajm {vol} = {exp}, faylda {got}":
        "Неверное количество по проекту: норма {q1} × объём {vol} = {exp}, в файле {got}",
    "Summa noto'g'ri: {q} × {p} = {exp}, faylda {got}": "Неверная сумма: {q} × {p} = {exp}, в файле {got}",
    "Birlik \"{unit}\", lekin narx {p} — tonna narxiga o'xshaydi. Birlikni tekshiring":
        "Единица «{unit}», но цена {p} похожа на цену за тонну. Проверьте единицу измерения",
    "Yakuniy qator: qatorlar bo'yicha {exp}, faylda {got}": "Итоговая строка: по строкам {exp}, в файле {got}",
    "Yakuniy qator: tarkibiy qismlar yig'indisi {exp}, faylda {got}": "Итоговая строка: сумма составляющих {exp}, в файле {got}",
    "Foiz hisobi mos kelmadi: {pct}% hech qaysi jami summaga to'g'ri kelmaydi":
        "Процент не сходится: {pct}% не соответствует ни одной итоговой сумме",
    "Yakuniy qator: oldingi jami + qo'shimchalar = {exp}, faylda {got}":
        "Итоговая строка: предыдущий итог + начисления = {exp}, в файле {got}",
    "Ish haqi stavkasi {rate} so'm/soat. ShNK bo'yicha (2026 III chorak): eng yaqini — {region} {nrate}; Toshkent shahri {tash}":
        "Ставка оплаты труда {rate} сум/час. По ШНК (III кв. 2026): ближайшая — {region} {nrate}; город Ташкент {tash}",
    "Uskunalar ({rows}-qatorlar) materiallar summasiga ham kirgan; materiallarga transport qo'shilgan, uskunaga esa yana alohida transport hisoblangan — ikki marta bo'lishi mumkin ({amount})":
        "Оборудование (строки {rows}) включено и в сумму материалов; транспорт начислен на материалы, "
        "а на оборудование — ещё раз отдельно, возможен двойной счёт ({amount})",
    "Uskunalar ({rows}-qatorlar) materiallar summasiga ham kirgan — ikki marta hisoblanmaganini tekshiring":
        "Оборудование (строки {rows}) включено и в сумму материалов — проверьте, нет ли двойного счёта",
    "Smeta sarlavhasi topilmadi: \"Наименование работ\" ustuni bo'lishi kerak.":
        "Не найдена шапка сметы: должна быть колонка «Наименование работ».",
    "Faylda smeta qatorlari topilmadi. Resurs usulidagi ShNK smetasini yuklang.":
        "В файле не найдены строки сметы. Загрузите смету по ШНК ресурсным методом.",
    # Ro'yxatdan o'tish va rollar
    "Ro'yxatdan o'tish": "Регистрация",
    "Firmangiz uchun hisob yarating. Keyin Sozlamalar bo'limida xodimlarni qo'shishingiz mumkin.":
        "Создайте аккаунт для вашей компании. Затем в Настройках можно добавить сотрудников.",
    "Firma nomi": "Название компании",
    "Ismingiz": "Ваше имя",
    "Siz kimsiz?": "Кто вы?",
    "Hisobingiz bormi?": "Уже есть аккаунт?",
    "Hisobingiz yo'qmi?": "Нет аккаунта?",
    "Prorab / brigadir": "Прораб / бригадир",
    "PTO / smetachi": "ПТО / сметчик",
    "Rahbar (firma egasi)": "Руководитель (владелец)",
    "Ish narxini ShNK bo'yicha hisoblash, brigada narxini tekshirish":
        "Расчёт стоимости работ по ШНК, проверка цены бригады",
    "Smetani tekshirish va tuzatish, smeta va KP tayyorlash": "Проверка и исправление смет, подготовка смет и КП",
    "Barcha bo'limlar va xodimlarni boshqarish": "Все разделы и управление сотрудниками",
    "Firma nomini kiriting": "Укажите название компании",
    "Rol noto'g'ri tanlangan": "Роль выбрана неверно",
    "Bu login band, boshqasini tanlang": "Этот логин занят, выберите другой",
    "Xodimlar": "Сотрудники",
    "Xodim qo'shildi. Unga login va parolni yuboring.": "Сотрудник добавлен. Отправьте ему логин и пароль.",
    "Ismi": "Имя",
    "Rol": "Роль",
    "O'chirilsinmi?": "Удалить?",
    "O'chirish": "Удалить",
    "Yangi xodim": "Новый сотрудник",
    "Qo'shish": "Добавить",
    # Tuzatilgan smeta
    "Tuzatilgan smetani yuklab olish": "Скачать исправленную смету",
    "Tuzatilgan faylda xato kataklarga to'g'ri formula yoziladi va ular sariq rangda belgilanadi, har biriga izoh qo'shiladi. Oxirida \"Tekshiruv natijasi\" varag'i bo'ladi. Faylni Excel'da oching — yakuniy summalar avtomatik qayta hisoblanadi.":
        "В исправленном файле в ошибочные ячейки записываются правильные формулы, они выделяются жёлтым "
        "и снабжаются примечанием. В конце добавляется лист «Результат проверки». Откройте файл в Excel — "
        "итоги пересчитаются автоматически.",
    "Oxirgi tekshiruvlar": "Последние проверки",
    "Fayl": "Файл",
    "Tuzatildi. Avval: {old}": "Исправлено. Было: {old}",
    "Daraja": "Уровень",
    "Xato": "Ошибка",
    "Diqqat: yakuniy qatorlar formulasiz yozilgan ({rows}-qatorlar). Ularni qo'lda qayta hisoblang.":
        "Внимание: итоговые строки записаны без формул (строки {rows}). Пересчитайте их вручную.",
    # Tariflar va boshqaruv
    "Tariflar": "Тарифы",
    "Boshqaruv": "Управление",
    "Bepul": "Бесплатно",
    "Firma": "Компания",
    "PTO": "ПТО",
    "Bitta smeta": "Одна смета",
    "PTO, 1 oy": "ПТО, 1 месяц",
    "Firma, 1 oy": "Компания, 1 месяц",
    "Xatolar qaysi qatorlarda?": "В каких строках ошибки?",
    "To'liq ro'yxat va tuzatilgan Excel fayl shu smeta uchun {p} so'm.": "Полный список и исправленный файл Excel для этой сметы: {p} сум.",
    "So'rovingiz qabul qilindi. To'lovdan keyin natija shu sahifada ochiladi.": "Запрос принят. После оплаты результат откроется на этой странице.",
    "Ochishni so'rash": "Запросить доступ",
    "Ko'p smeta tekshirasizmi?": "Проверяете много смет?",
    "Oylik tariflarni ko'ring": "Посмотрите месячные тарифы",
    "Bu bo'lim PTO va Firma tariflarida ochiq.": "Этот раздел доступен на тарифах «ПТО» и «Компания».",
    "Tariflarni ko'rish": "Посмотреть тарифы",
    "O'zgartirish va KP uchun tarif tanlang": "Для изменений и КП выберите тариф",
    "Tayyor smetangiz bormi?": "Есть готовая смета?",
    "Excel faylni yuklang: nechta xato va necha so'm farq borligini bepul ko'rasiz.": "Загрузите файл Excel и бесплатно узнайте, сколько в нём ошибок и какова разница в сумах.",
    "So'rov yuborish": "Отправить запрос",
    "Kalkulyator bepul. Smeta tekshirish va KP uchun ishingizga mos tarifni tanlang.": "Калькулятор бесплатный. Для проверки смет и КП выберите подходящий тариф.",
    "Bu amal PTO yoki Firma tarifida ochiladi.": "Это действие доступно на тарифе «ПТО» или «Компания».",
    "So'rovingiz qabul qilindi. Siz bilan bog'lanamiz, to'lovdan keyin tarif ochiladi.": "Запрос принят. Мы свяжемся с вами, тариф откроется после оплаты.",
    "Telefon raqamini to'liq kiriting": "Введите номер телефона полностью",
    "Tarifingiz": "Ваш тариф",
    "amal qilish muddati": "действует до",
    "ShNK kalkulyator, ro'yxatdan o'tmasdan": "Калькулятор ШНК без регистрации",
    "Brigada narxini ShNK bilan solishtirish": "Сравнение цены бригады с ШНК",
    "Smetada nechta xato va qancha farq borligi": "Количество ошибок в смете и сумма разницы",
    "Kalkulyatorni ochish": "Открыть калькулятор",
    "Har bir xato: qatori, sababi va farqi": "Каждая ошибка: строка, причина и разница",
    "Tuzatilgan Excel fayl": "Исправленный файл Excel",
    "Smetani yuklash": "Загрузить смету",
    "oy": "месяц",
    "hafta": "неделя",
    "yoki": "или",
    "Cheklovsiz smeta tekshirish va tuzatish": "Проверка и исправление смет без ограничений",
    "Narx bazasi va smeta tuzish": "База цен и составление смет",
    "Tijorat taklifi (KP)": "Коммерческое предложение (КП)",
    "PTO tarifidagi hamma narsa": "Всё из тарифа «ПТО»",
    "{n} tagacha foydalanuvchi": "До {n} пользователей",
    "Xodimlarga rol berish": "Роли для сотрудников",
    "Prorab uchun: Brigada hisobi": "Для прораба: расчёт с бригадой",
    "Tez orada": "Скоро",
    "Tabel, avans va haftalik to'lov.": "Табель, авансы и недельная оплата.",
    "Savol va to'lov uchun": "Вопросы и оплата",
    "Yangi so'rovlar": "Новые запросы",
    "Pul kelib tushgach \"Ochish\" tugmasini bosing. Oylik tarif 30 kunga ochiladi.": "После поступления оплаты нажмите «Открыть». Месячный тариф открывается на 30 дней.",
    "Nima so'ralgan": "Что запрошено",
    "farq": "разница",
    "Ochish": "Открыть",
    "Rad etish": "Отклонить",
    "Hozircha so'rov yo'q.": "Пока запросов нет.",
    "Firmalar": "Компании",
    "Tarifni qo'lda belgilash: muddat bugundan hisoblanadi.": "Ручная установка тарифа: срок считается с сегодняшнего дня.",
    "Ro'yxatdan o'tgan": "Регистрация",
    "Tekshiruvlar": "Проверки",
    "Tarif": "Тариф",
    "O'zgartirish": "Изменить",
    "tugagan": "истёк",
    "kun": "дней",
    "Xodim qo'shish Firma tarifida ochiladi": "Добавление сотрудников доступно на тарифе «Компания»",
    "Firma tarifida 5 tagacha foydalanuvchi bo'ladi": "На тарифе «Компания» до 5 пользователей",
    # Xato xabarlari (dastur)
    "Maydon m² da kiritilganda qalinlikni (mm) yozing": "При вводе площади в м² укажите толщину (мм)",
    "Brigadir ustamasi 0 dan 500 gacha foiz bo'lishi kerak": "Наценка бригадира должна быть от 0 до 500%",
    "Taklif qilingan narx musbat son bo'lishi kerak": "Предложенная цена должна быть положительным числом",
    "Ish turi topilmadi": "Вид работ не найден",
    "Hudud topilmadi": "Регион не найден",
    "Hajm noldan katta son bo'lishi kerak": "Объём должен быть числом больше нуля",
    "Hajm juda kichik": "Объём слишком мал",
    "Beton narxi son bo'lishi kerak": "Цена бетона должна быть числом",
    "Armatura narxi son bo'lishi kerak": "Цена арматуры должна быть числом",
    "Po'lat narxi son bo'lishi kerak": "Цена стали должна быть числом",
    "Transport foizi 0 dan 100 gacha son bo'lishi kerak": "Процент транспорта должен быть числом от 0 до 100",
    "Ustama foizi 0 dan 100 gacha son bo'lishi kerak": "Процент наценки должен быть числом от 0 до 100",
    "QQS foizi 0 dan 100 gacha son bo'lishi kerak": "Процент НДС должен быть числом от 0 до 100",
    # Xato xabarlari (Excel fayl)
    "Fayl 5 MB dan katta.": "Файл больше 5 МБ.",
    "Faylni o'qib bo'lmadi. Faqat .xlsx formatdagi Excel fayl yuklang.":
        "Не удалось прочитать файл. Загрузите Excel-файл в формате .xlsx.",
    "Faylda birorta ham material topilmadi (2-qatordan boshlab to'ldiring).":
        "В файле не найдено ни одного материала (заполняйте со 2-й строки).",
    "Narx ro'yxatida birorta ham qator topilmadi.": "В прайс-листе не найдено ни одной строки.",
    "material nomi bo'sh": "не указано наименование материала",
    "o'lchov birligi bo'sh": "не указана единица измерения",
    "miqdor son emas yoki bo'sh": "количество не число или пусто",
    "miqdor noldan katta bo'lishi kerak": "количество должно быть больше нуля",
    "narx son emas yoki manfiy": "цена не число или отрицательная",
}

# O'zgaruvchan qismli xabarlar (Excel xatolari)
_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^Faylda (\d+) tadan ko'p qator bor\.$"), "В файле больше {0} строк."),
    (re.compile(r"^o'lchov birligi \"(.*)\" ruxsat etilmagan \((.*)\)$"), "единица измерения «{0}» не допускается ({1})"),
    (re.compile(r"^o'lchov birligi \"(.*)\" ruxsat etilmagan$"), "единица измерения «{0}» не допускается"),
]
_ROW = re.compile(r"^(\d+)-qator: (.*)$")


def tr(text: str, lang: str) -> str:
    if lang != "ru" or not text:
        return text
    if text in RU:
        return RU[text]
    m = _ROW.match(text)
    if m:
        parts = "; ".join(tr(p, lang) for p in m.group(2).split("; "))
        return f"Строка {m.group(1)}: {parts}"
    for pattern, template in _PATTERNS:
        m = pattern.match(text)
        if m:
            return template.format(*m.groups())
    return text


def lang_of(request) -> str:
    value = request.cookies.get(COOKIE, DEFAULT_LANG)
    return value if value in LANGS else DEFAULT_LANG
