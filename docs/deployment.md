# اجرا و استقرار

دو مخزن `Ticketing-Backend` و `Ticketing-Frontend` را کنار هم قرار دهید. Compose از ریشهٔ بک‌اند اجرا می‌شود. در صورت نام متفاوت پوشهٔ رابط، `TICKETING_FRONTEND_CONTEXT` را تنظیم کنید.

## توسعه

۱. از `.env.example` یک `.env` محلی بسازید و رمز پایگاه داده، کلید Django و کلید JWT را با مقادیر مستقل و تصادفی تنظیم کنید. مسیر ورود خصوصی مدیر را طبق [راهنمای احراز هویت](authentication.md) یک بار تولید کنید و در `ADMIN_ENTRY_PATH` فقط در محیط بک‌اند نگه دارید.
۲. `docker compose up --build -d --wait` را اجرا کنید. ابتدا PostgreSQL سالم می‌شود، سپس سرویس یک‌بارمصرف `migrate` طرح را اعمال می‌کند و سرویس‌های بک‌اند و فرانت‌اند آماده می‌شوند.
۳. آدرس پیش‌فرض رابط `http://127.0.0.1:8080` است. API از همان origin زیر `/api/v1/` و سلامت از `/api/v1/health/` ارائه می‌شود. پورت داخلی Django در شبکهٔ Compose برابر ۸۰۰۰ است.

| متغیر | کاربرد |
|---|---|
| `POSTGRES_DB`، `POSTGRES_USER`، `POSTGRES_PASSWORD` | نام، حساب و رمز پایگاه داده |
| `DJANGO_SECRET_KEY`، `DJANGO_JWT_SECRET` | کلیدهای مستقل Django و JWT |
| `DJANGO_DEBUG`، `DJANGO_SECURE_COOKIES` | حالت توسعه و الزام HTTPS برای کوکی |
| `DJANGO_ALLOWED_HOSTS`، `DJANGO_CSRF_TRUSTED_ORIGINS` | میزبان‌های مجاز و originهای معتبر برای CSRF |
| `ADMIN_ENTRY_PATH` | مسیر خصوصی سرور، مستقل از bundle فرانت‌اند |
| `TICKETING_HTTP_PORT`، `TICKETING_FRONTEND_CONTEXT` | پورت میزبان و مسیر checkout فرانت‌اند |
| `FAQ_MAX_ATTACHMENT_BYTES`، `FAQ_MAX_ATTACHMENTS` | سقف آپلود FAQ |
| `CLAMAV_HOST`، `CLAMAV_PORT` | سرویس اختیاری اسکن |

برای پایگاه داده و رسانه، volumeهای `postgres_data` و `media_data` را در پشتیبان‌گیری و بازیابی با هم در نظر بگیرید. ساخت مجدد کانتینرها این داده‌ها را حفظ می‌کند. PostgreSQL، Django و اسکنر در حالت عادی پورت منتشرشده ندارند. برای توسعهٔ رابط، Vite می‌تواند به origin محلی Compose پروکسی کند. [راهنمای فرانت‌اند](https://github.com/abolfazlhadinezhad/Ticketing_frontend)

## آماده‌سازی VPS و تولید

در تحویل اسپرینت سوم هنوز VPS یا دامنهٔ فعال وجود ندارد. فایل `compose.production.yaml` و `deploy/Caddyfile` ورودی HTTPS آینده را آماده می‌کنند. Caddy روی شبکهٔ ingress فقط به Nginx دسترسی دارد و تنها سرویس با پورت عمومی است. Nginx در محیط تولید طرح `https` را به Django می‌دهد و IP را از هدر بازنویسی‌شده توسط Caddy می‌خواند. در Compose محلی Nginx مستقیماً IP و scheme درخواست را تعیین می‌کند.

### زیرساخت و راه‌اندازی

1. یک سرور Linux به‌روز با Docker Engine و Compose نسخهٔ ۲٫۲۴٫۴ یا بالاتر آماده کنید. برای شروع و دمو، ۲ vCPU، ۴ GB RAM و ۳۰ GB فضای دیسک برآورد اولیه است؛ ظرفیت واقعی به همزمانی کاربران، نگهداری پیوست‌ها و فعال‌بودن ClamAV وابسته است.
2. کلید SSH، کاربر محدود، به‌روزرسانی سیستم، فایروال و قوانین شبکه را تنظیم کنید. فقط SSH موردنیاز، TCP 80/443 و UDP 443 برای HTTP/3 در ورودی لازم‌اند. DNS دامنه را به سرور متصل کنید.
3. هر دو مخزن را در کنار هم clone و نسخه‌های تحویلی را checkout کنید. `.env.production.example` را یک بار در محیط جدید به `.env` کپی کنید و `chmod 600 .env` را اجرا کنید. رمز و کلیدهای مستقل را با مولد امن تولید کنید و `TLS_EMAIL`، `TICKETING_DOMAIN`، `DJANGO_ALLOWED_HOSTS` و `DJANGO_CSRF_TRUSTED_ORIGINS` را با دامنه واقعی تنظیم کنید.
4. از ریشهٔ بک‌اند مسیر خصوصی مدیر را تولید و سپس stack را راه‌اندازی کنید.

```bash
python3 scripts/configure_admin_entry.py
docker compose -f compose.yaml -f compose.production.yaml config --quiet
docker compose -f compose.yaml -f compose.production.yaml up --build -d --wait
docker compose -f compose.yaml -f compose.production.yaml ps --all
docker compose -f compose.yaml -f compose.production.yaml exec backend python manage.py check --deploy
docker compose -f compose.yaml -f compose.production.yaml exec backend python manage.py createsuperuser
```

توصیه‌های `check --deploy` مربوط به HSTS و ریدایرکت SSL را همراه پیکربندی ورودی Caddy بررسی کنید. Caddy گواهی TLS را پس از اتصال DNS و دسترسی پورت‌ها دریافت و تمدید می‌کند. کلیدهای آن در `caddy_data` نگه‌داری می‌شوند. در تولید `DJANGO_DEBUG=0` و `DJANGO_SECURE_COOKIES=1` باشند. حساب‌های واقعی فقط با فهرست مجاز تأییدشدهٔ دانشگاه وارد شوند. [Caddy Automatic HTTPS](https://caddyserver.com/docs/automatic-https)

### پشتیبان‌گیری و بازگشت

از PostgreSQL و فایل‌های رسانه با هم نسخه‌ پشتیبان بگیرید. برای snapshot سازگار در پنجرهٔ نگهداری، ورودی Caddy و backend را توقف دهید. دستورهای زیر روی سرور Linux و در پوشهٔ بک‌اند اجرا می‌شوند. نسخهٔ پشتیبان حساس است و باید در محل جداگانه با دسترسی محدود نگهداری شود.

```bash
umask 077
mkdir -p backups
docker compose -f compose.yaml -f compose.production.yaml stop caddy backend
docker compose -f compose.yaml -f compose.production.yaml exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > backups/ticketing.dump
docker compose -f compose.yaml -f compose.production.yaml run --rm --no-deps backend tar -C /app/media -cf - . > backups/media.tar
docker compose -f compose.yaml -f compose.production.yaml up -d --wait
```

پیش از ارتقا، commit هر دو مخزن و نام backup را ثبت کنید. ابتدا بازیابی dump و media را در یک Compose project جداگانه تمرین کنید. در صورت شکست migration یا نیاز به rollback، دو نسخهٔ ثبت‌شدهٔ کد را با backup سازگار بازیابی کنید. مسیرهای خصوصی، secrets و فایل‌های پشتیبان را در Git یا لاگ CI قرار ندهید. `docker compose down --volumes` داده‌های محیط جاری را حذف می‌کند.

### بررسی پس از خرید VPS

- از شبکه‌ای خارج از VPS، دامنه و HTTPS، ریدایرکت HTTP و گواهی معتبر را بررسی کنید.
- `/api/v1/health/` باید `200` بدهد. ورود، ثبت تیکت، پیوست، پاسخ، انتقال، FAQ و دسترسی مدیر را با دادهٔ آزمایشی در محیط جداگانه مرور کنید.
- اتصال مستقیم به پورت‌های PostgreSQL، Gunicorn و Nginx داخلی از اینترنت نباید ممکن باشد. کوکی‌های نشست با `Secure` و API خصوصی با `no-store` بررسی شوند.
- اندازهٔ فایل‌ها، ظرفیت دیسک، وضعیت کانتینرها و انقضای گواهی را پایش کنید. روی محیط نمونه، تغییر رمز اولیه و سیاست نگهداری پیوست‌ها را با دانشگاه نهایی کنید.
- اسکن اختیاری را با `CLAMAV_HOST=clamav` و گزینهٔ `--profile scanner` در همان فرمان Compose فعال کنید. خطا یا قطع اتصال اسکنر به رد فایل ورودی منجر می‌شود. بدون اسکنر، اعتبارسنجی فرمت و محتوا فعال است. [پروتکل ClamD](https://docs.clamav.net/manual/Usage/ClamdProtocol.html)

CI ساخت و تست هر مخزن را خودکار می‌کند. انتشار روی سرور پس از تأمین VPS، دامنه و secrets، ابتدا با نسخهٔ مشخص و تأیید آزمون پس از استقرار انجام خواهد شد.
