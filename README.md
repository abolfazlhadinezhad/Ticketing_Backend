# سامانهٔ تیکتینگ دانشگاه صنعتی نوشیروانی بابل

این مخزن شامل Django، API و پیکربندی اجرای یکپارچهٔ دو مخزن است. فاز اول پایگاه داده، مدیریت حساب، ورود و نشست، تغییر رمز، پنل اولیهٔ نقش‌ها و مستندات API را فراهم می‌کند. گردش تیکت، FAQ و گزارش‌های تحلیلی در فازهای بعدی اضافه می‌شوند.

## اجرای محلی با Docker Compose

دو checkout باید کنار یکدیگر باشند. برای clone روی سیستم جدید، از پوشهٔ والد اجرا کنید.

```powershell
git clone https://github.com/abolfazlhadinezhad/Ticketing_Backend.git Ticketing-Backend
git clone https://github.com/abolfazlhadinezhad/Ticketing_frontend.git Ticketing_Frontend
Set-Location Ticketing-Backend
```

از ریشهٔ بک‌اند، برای اولین اجرا `.env.example` را به `.env` کپی کنید و برای `POSTGRES_PASSWORD`، `DJANGO_SECRET_KEY` و `DJANGO_JWT_SECRET` مقدار تصادفی و مستقل قرار دهید. تنظیمات نمونه برای HTTP محلی است. برای استفاده روی دامنهٔ واقعی، حالت debug را خاموش کنید، HTTPS و cookie امن را فعال کنید و host و origin مورداعتماد را مطابق پروکسی استقرار تعیین کنید.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build -d --wait
docker compose ps --all
```

Compose پس از آماده‌شدن PostgreSQL، migrationها را با سرویس یک‌بارهٔ `migrate` اجرا می‌کند. Django با Gunicorn بالا می‌آید و Nginx از همان origin، SPA و مسیرهای `/api/`، `/admin/` و فایل‌های static را سرو می‌کند. پورت پیش‌فرض رابط `8080` روی loopback است. داده‌های DB و media در volumeهای جداگانه نگهداری می‌شوند.

| آدرس از origin محلی `http://127.0.0.1:8080` | کاربرد |
|---|---|
| `/` و `/login` | صفحهٔ عمومی و ورود |
| `/admin/` | Django Admin، با ورود مستقل مدیر |
| `/api/v1/health/` | وضعیت اتصال PostgreSQL |
| `/api/v1/docs/` | Swagger |
| `/api/v1/schema/` | OpenAPI |

Swagger و schema در حالت توسعه باز هستند. با `DJANGO_DEBUG=0` برای نمایش Swagger، ابتدا با حساب مدیر وارد Django Admin شوید. اجرای دوبارهٔ `docker compose up --build -d --wait`، طرح جدید را اعمال می‌کند و volumeها را حفظ می‌کند.

## مدیر و حساب‌های آزمایشی

```powershell
docker compose exec backend python manage.py createsuperuser
docker compose exec backend python manage.py seed_demo_accounts
```

هر دستور رمز را تعاملی می‌گیرد. دستور دوم با `DJANGO_DEBUG=1` سه حساب ساختگی می‌سازد و اجرای مجدد آن رمز موجود را حفظ می‌کند.

| نوع حساب | شناسهٔ آزمایشی |
|---|---|
| دانشجو | `0000000001` |
| استاد | `DEMO-01` |
| پشتیبان | `demo-support` |
| مدیر | نام کاربری انتخاب‌شده در `createsuperuser` |

رمز حساب‌های آزمایشی همان رمزی است که هنگام seed وارد می‌کنید. برای seed غیرتعاملی در محیط تست می‌توانید `TICKETING_DEMO_PASSWORD` را به فرآیند فرمان بدهید. رمز مدیر از فرآیند مستقل ایجاد مدیر می‌آید.

## ورود فهرست مجاز دانشگاه

فایل CSV را خارج از هر دو مخزن نگه دارید. encoding باید UTF-8 باشد. ستون‌های دانشجو `student_number,display_name,national_id` و ستون‌های استاد `professor_code,display_name,national_id` هستند. import شماره و کد را رشته می‌خواند، صفرهای ابتدایی را نگه می‌دارد و رمز اولیه را با `set_password` هش می‌کند. اجرای دوباره رمز یا وضعیت فعال حساب موجود را تغییر نمی‌دهد.

```powershell
$rosterPath = (Resolve-Path 'PATH_TO_PRIVATE_ROSTER.csv').Path
docker compose run --rm --no-deps --volume "${rosterPath}:/run/roster.csv:ro" backend python manage.py import_academic_accounts /run/roster.csv --role student --dry-run
```

پس از بررسی نتیجه، همان دستور را بدون `--dry-run` اجرا کنید. برای استاد `--role professor` را بدهید. سطر معیوب کل import را rollback می‌کند و پیام خطا شمارهٔ سطر را بدون مقدار حساس نشان می‌دهد.

## آزمون و نگهداری

```powershell
docker compose exec -T backend python manage.py check
docker compose exec -T backend python manage.py makemigrations --check --dry-run
docker compose exec -T backend python manage.py test
docker compose exec -T backend python manage.py spectacular --validate --fail-on-warn --file /tmp/openapi.yaml
docker compose exec -T backend python manage.py prune_auth_state
```

تست‌ها یک دیتابیس موقت PostgreSQL ایجاد می‌کنند. در محیط اختصاصی تست، کاربر DB باید مجوز ایجاد دیتابیس داشته باشد. دستور پاک‌سازی برای حذف دوره‌ای refreshهای منقضی و شمارنده‌های قدیمی ورود است.

جزئیات طراحی و بخش‌های برنامه‌ریزی‌شده در [معماری](docs/architecture.md)، [طرح دیتابیس](docs/database-design.md) و [قرارداد API](docs/api-contract.md) آمده‌اند.
