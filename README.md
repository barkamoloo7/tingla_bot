# Tingla — Muhammadamin musiqa boti

Tingla Telegram’da qo‘shiq va ijrochini iTunes katalogidan qidiradi. Trekni tanlasangiz albom rasmi, mavjud bo‘lsa rasmiy qisqa preview va Apple Music / YouTube havolalari chiqadi.

> Katalog barcha qo‘shiqlarni qamramaydi va hudud bo‘yicha farq qilishi mumkin. Bot to‘liq treklarni yuklab bermaydi; tinglash uchun rasmiy manbalarga yo‘naltiradi.

## Imkoniyatlar

- Oddiy matn yoki `/search qo‘shiq nomi` orqali qidirish
- 10 tagacha mos qo‘shiqni tugmalar bilan tanlash
- Albom rasmi va trek haqidagi ma’lumot
- Mavjud bo‘lsa rasmiy preview, Apple Music va YouTube qidiruv havolalari
- Render uchun `/health` endpoint va Docker sozlamasi
- Ko‘rinimli o‘zbekcha xabarlar, emoji tugmalar, SVG logo

## Mahalliy ishga tushirish

1. Telegram’da [@BotFather](https://t.me/BotFather) orqali bot ochib token oling.
2. Python 3.12+ o‘rnating va dependency’larni o‘rnating:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. `.env.example` nusxasini `.env` qiling va `BOT_TOKEN` qiymatini kiriting.
4. Ishga tushiring:

   ```bash
   python main.py
   ```

Lokal health tekshiruvi: `http://localhost:10000/health`

## Render’ga joylash

1. Loyihani GitHub repozitoriyingizga push qiling. `.env` ni yuklamang.
2. Render’da **New → Blueprint** orqali repozitoriyni tanlang (`render.yaml` tayyor).
3. Render Environment’da `BOT_TOKEN` secret qiymatini kiriting.
4. Deploy tugagach, loglarda `Bot @... ishga tushdi` qatori borligini tekshiring.
5. `https://<render-service>.onrender.com/health` manzili JSON `status: ok` qaytarishi kerak.

Bepul Render xizmati uzoq vaqt murojaat bo‘lmasa uxlab qolishi mumkin; uzluksiz ishlash uchun doimiy ishlaydigan tarif kerak. Telegram bot token’ini hech qachon kodga yoki GitHub’ga qo‘shmang.

## BotFather профили

`assets/logo.svg` — Tingla uchun yorqin logotip. Telegram profiliga qo‘yish uchun uni PNG’ga eksport qilib, BotFather’da `/setuserpic` buyrug‘i bilan yuklang. SVG Telegram profiliga bevosita qo‘yilmaydi.
