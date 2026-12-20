Usta Bor

Qurilish ustalari va mijozlarni bogʻlovchi Telegram Mini App. Mijoz tizimi va usta tizimi alohida akkaunt (bitta odam ikkalasida ham alohida profil ochishi mumkin). Hammasi umumiy ma’lumotlar bazasi bilan ishlaydi: mijoz e’lon bersa, usta uni oʻz telefonida koʻradi, taklif kelsa bot xabar beradi.

Tuzilma

Joy	Vazifasi
web/index.html	Ilova (bitta fayl)
server/app.py	Server: API + SQLite + Telegram bot (bitta jarayon)
render.yaml	Render.com’ga joylash sozlamasi

Mahalliy sinash (Telegramsiz)

pip install -r requirements.txt
DEV=1 ADMIN_IDS=dev-admin uvicorn server.app:app --reload

Uch xil brauzer oynasida oching (mijoz va usta tizimlari alohida akkaunt):

• http://localhost:8000/?dev=ali&role=client — mijoz tizimi
• http://localhost:8000/?dev=vali&role=usta — usta tizimi
• http://localhost:8000/?dev=admin&role=usta — admin (ustalarni tasdiqlaydi; ADMIN_IDS=dev-admin)

Bir oynadagi oʻzgarish ikkinchisida 4 soniyada koʻrinadi.

Telegramga joylash

1. @BotFather → /newbot → token oling.
2. Repo’ni GitHub’ga yuklang, Render.com’da New → Blueprint orqali ulang (render.yaml oʻqiladi).
3. Render’da muhit oʻzgaruvchilarini kiriting: BOT_TOKEN, ADMIN_IDS.
Telegram ID’ingizni bilish uchun bot ishga tushgach unga /id yozing, soʻng ADMIN_IDS ni yangilang.
4. Botga /start yozing va tugmani bosing.

Muhim: ma’lumotlar SQLite faylida (DB_PATH). Doimiy diskli xizmatda ishlating (Render’da pullik disk, Railway/Fly’da volume). Diskisiz tekin tarifda server qayta ishga tushganda ma’lumotlar yoʻqoladi.

Admin panel

/admin.html — barcha ma’lumotlarni koʻrish va boshqarish: statistika, foydalanuvchilar (ustani tasdiqlash/rad etish, bloklash, CSV), e’lonlar va takliflar, mahsulotlar, sharhlar (oʻchirish).

Kirish usullari:

• Telegram: botga /admin yozing (faqat ADMIN_IDS dagilar uchun tugma chiqadi).
• Brauzer: https://sizning-manzil/admin.html va ADMIN_KEY qiymatini kiriting.
• Mahalliy sinov: http://localhost:8000/admin.html?dev=admin (DEV=1 ADMIN_IDS=dev-admin).

Admin shaxsiy yozishmalar mazmunini koʻrmaydi, faqat ularning sonini.

Xavfsizlik

• Foydalanuvchi Telegram initData imzosi orqali serverda tekshiriladi.
• Har bir amal serverda ruxsat bilan tekshiriladi (faqat egasi oʻz e’lonini boshqaradi, takliflarni faqat e’lon egasi va taklif bergan usta koʻradi, xabarlar faqat ikki tomonga ochiq).
• DEV=1 ni productionda yoqmang.

Keyingi qadamlar

• ☐ SQLite o‘rniga Postgres (koʻp foydalanuvchi uchun)
• ☐ Rasmlar (portfolio, e’lon)
• ☐ Toʻlov
