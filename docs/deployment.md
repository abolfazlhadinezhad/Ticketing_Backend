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

برای پایگاه داده و رسانه، volumeهای `postgres_data` و `media_data` را در پشتیبان‌گیری و بازیابی با هم در نظر بگیرید. ساخت مجدد کانتینرها این داده‌ها را حفظ می‌کند. PostgreSQL، Django و اسکنر در حالت عادی پورت منتشرشده ندارند. برای توسعهٔ رابط، Vite می‌تواند به origin محلی Compose پروکسی کند. [راهنمای فرانت‌اند](../../Ticketing-Frontend/README.md)

## تولید

- از reverse proxy با TLS استفاده کنید. فقط پراکسی Nginx عمومی مجاز به اتصال به Django است. در صورت خاتمهٔ TLS در ingress جداگانه، تنظیم Nginx را طوری بسته‌بندی کنید که برای مسیر ورودی TLS، هدر `X-Forwarded-Proto` ثابت و معتبر `https` به Django برسد. از اعتماد به هدرهای ارسالی مرورگر خودداری کنید.
- `DJANGO_DEBUG=0`، `DJANGO_SECURE_COOKIES=1` و دامنهٔ واقعی را تنظیم کنید. آدرس واقعی ورود مدیر فقط در secret استقرار بماند. Swagger و Django Admin با کنترل دسترسی مدیر ارائه می‌شوند.
- قبل از ارتقا عملیات backup/restore و `python manage.py check --deploy` را با تنظیمات تولید بررسی کنید. TLS، HSTS و ریدایرکت HTTPS را در ingress مدیریت کنید.
- اسکن اختیاری را با تنظیم `CLAMAV_HOST=clamav` در فایل محیط Compose و اجرای `docker compose --profile scanner up -d --wait` فعال کنید. سرویس امضاها را در volume مستقل نگه می‌دارد. اتصال داخلی روی پورت ۳۳۱۰ است. خطا یا قطع اتصال اسکنر، فایل ورودی را رد می‌کند. حالت بدون اسکنر فقط اعتبارسنجی فرمت و محتوا را اعمال می‌کند. [پروتکل ClamD](https://docs.clamav.net/manual/Usage/ClamdProtocol.html)
