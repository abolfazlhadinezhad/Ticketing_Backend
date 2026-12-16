# سامانهٔ تیکتینگ دانشگاه صنعتی نوشیروانی بابل

این مخزن شامل Django، API و پیکربندی اجرای یکپارچهٔ دو مخزن است. ورود و نشست، پایگاه دانش عمومی و گردش تیکت با تیم، مکالمه، پیوست خصوصی و تاریخچه در دسترس‌اند. [راهنمای مدیریت تیکت](docs/ticketing.md)

## راه‌اندازی پایگاه دانش

پس از اجرای Compose، `docker compose exec backend python manage.py seed_faq` سه راهنمای منتخب فارسی را برای صفحهٔ اصلی ایجاد می‌کند. اجرای دوباره، نوشته‌های موجود را بازنویسی نمی‌کند. مدیر از Django Admin دسته و سؤال را ویرایش یا منتشر می‌کند و پاسخ دانشجو را تأیید، رد یا مخفی می‌کند. [راهنمای مدیریت و فایل‌ها](docs/knowledge-base.md) و [قرارداد API](docs/api-contract.md#faq-عمومی) جزئیات را توضیح می‌دهند.

## اجرای محلی با Docker Compose

دو checkout باید کنار یکدیگر باشند. برای clone روی سیستم جدید، از پوشهٔ والد اجرا کنید.

```powershell
git clone https://github.com/abolfazlhadinezhad/Ticketing_Backend.git Ticketing-Backend
git clone https://github.com/abolfazlhadinezhad/Ticketing_frontend.git Ticketing-Frontend
Set-Location Ticketing-Backend
```

از ریشهٔ بک‌اند، برای اولین اجرا `.env.example` را به `.env` کپی کنید و برای `POSTGRES_PASSWORD`، `DJANGO_SECRET_KEY` و `DJANGO_JWT_SECRET` مقدار تصادفی و مستقل قرار دهید. برای تولید مسیر خصوصی مدیریت، اسکریپت زیر را اجرا کنید. تنظیمات نمونه برای HTTP محلی است. برای استفاده روی دامنهٔ واقعی، حالت debug را خاموش کنید، HTTPS و cookie امن را فعال کنید و host و origin مورداعتماد را مطابق پروکسی استقرار تعیین کنید.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python scripts/configure_admin_entry.py
docker compose up --build -d --wait
docker compose ps --all
```

Compose پس از آماده‌شدن PostgreSQL، migrationها را با سرویس یک‌بارهٔ `migrate` اجرا می‌کند. Django با Gunicorn بالا می‌آید و Nginx از همان origin، SPA و مسیرهای `/api/`، `/admin/` و فایل‌های static را سرو می‌کند. پورت پیش‌فرض رابط `8080` روی loopback است. داده‌های DB و media در volumeهای جداگانه نگهداری می‌شوند.

| آدرس از origin محلی `http://127.0.0.1:8080` | کاربرد |
|---|---|
| `/` و `/login` | صفحهٔ عمومی و ورود دانشجو و پشتیبان |
| `/app/admin/analytics` | پنل اختصاصی React پس از احراز هویت مدیر |
| `/admin/` | Django Admin پس از ورود خصوصی مدیر |
| `/api/v1/health/` | وضعیت اتصال PostgreSQL |
| `/api/v1/docs/` | Swagger |
| `/api/v1/schema/` | OpenAPI |

Swagger و schema در حالت توسعه باز هستند. با `DJANGO_DEBUG=0` ابتدا ورود خصوصی مدیر را انجام دهید. اجرای دوبارهٔ `docker compose up --build -d --wait`، طرح جدید را اعمال می‌کند و volumeها را حفظ می‌کند. مسیر ورود مدیر و روش چرخش آن در [راهنمای احراز هویت](docs/authentication.md) توضیح داده شده است.

## مدیر و حساب‌های آزمایشی

```powershell
docker compose exec backend python manage.py createsuperuser
docker compose exec backend python manage.py seed_demo_accounts
```

دستور اول برای ساخت مدیر دلخواه است. دستور دوم با `DJANGO_DEBUG=1` چهار حساب ساختگی در سه نقش می‌سازد. هر دستور رمز را تعاملی می‌گیرد. اجرای دوبارهٔ seed رمز حساب موجود را حفظ می‌کند.

| نوع حساب | شناسهٔ آزمایشی |
|---|---|
| دانشجو | `0000000001` |
| پشتیبان فناوری اطلاعات | `DEMO-IT` |
| پشتیبان آموزش | `DEMO-EDU` |
| مدیر سامانه | `demo-admin` در seed یا نام کاربری انتخاب‌شده در `createsuperuser` |

رمز حساب‌های ایجادشده توسط seed همان رمزی است که هنگام seed وارد می‌کنید. برای seed غیرتعاملی، `TICKETING_DEMO_PASSWORD` را به فرآیند بدهید. پشتیبان‌های نمونه برای دو حوزهٔ کاری آماده‌اند. عضویت و مسئولیت تیمی در فاز کاتالوگ اضافه می‌شود.

## ورود فهرست مجاز دانشگاه

فایل CSV را خارج از هر دو مخزن نگه دارید. encoding باید UTF-8 باشد. ستون‌های دانشجو `student_number,display_name,national_id` و ستون‌های پشتیبان `supporter_code,display_name,national_id` هستند. import شماره و کد را رشته می‌خواند، صفرهای ابتدایی را نگه می‌دارد و رمز اولیه را با `set_password` هش می‌کند. اجرای دوباره رمز یا وضعیت فعال حساب موجود را تغییر نمی‌دهد. ایجاد مدیر از مسیر مستقل `createsuperuser` یا Django Admin انجام می‌شود.

```powershell
$rosterPath = (Resolve-Path 'PATH_TO_PRIVATE_ROSTER.csv').Path
docker compose run --rm --no-deps --volume "${rosterPath}:/run/roster.csv:ro" backend python manage.py import_academic_accounts /run/roster.csv --role student --dry-run
```

پس از بررسی نتیجه، همان دستور را بدون `--dry-run` اجرا کنید. برای فایل پشتیبانان `--role supporter` را بدهید. سطر معیوب کل import را rollback می‌کند و پیام خطا شمارهٔ سطر را بدون مقدار حساس نشان می‌دهد.

## ارتقای حساب‌های قبلی

پیش از ارتقای یک دیتابیس موجود، از PostgreSQL نسخهٔ پشتیبان بگیرید. migrationهای `0003` تا `0005` جدول و فیلد پروفایل قبلی را به `SupporterProfile.supporter_code` تبدیل می‌کنند و UUIDها، هش رمز، وضعیت فعال، کد ثبت‌شده و مجوزهای قبلی را حفظ می‌کنند. برای پشتیبان قدیمی بدون پروفایل، نام کاربری پیشین مبنای کد پشتیبان است. در تداخل، کد پروفایل مقدم است و حساب دیگر کد یکتای `LEGACY-…` می‌گیرد که در Django Admin قابل مشاهده است. حساب منتقل‌شده بدون پروفایل مجاز باید از مسیر import تأیید شود.

برای اعمال قرارداد جدید ورود، بک‌اند و فرانت‌اند را با هم به‌روز کنید. نشست حساب‌هایی که نقششان تغییر کرده است باید با ورود دوباره بازیابی شود. مهاجرت دادهٔ `0004` رو به جلو است و بازگشت کامل به نسخهٔ قبلی از طریق نسخهٔ پشتیبان انجام می‌شود.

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
