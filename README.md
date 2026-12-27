# سامانهٔ تیکتینگ دانشگاه صنعتی نوشیروانی بابل

[![Backend CI](https://github.com/abolfazlhadinezhad/Ticketing_Backend/actions/workflows/ci.yml/badge.svg)](https://github.com/abolfazlhadinezhad/Ticketing_Backend/actions/workflows/ci.yml) [![Frontend CI](https://github.com/abolfazlhadinezhad/Ticketing_frontend/actions/workflows/ci.yml/badge.svg)](https://github.com/abolfazlhadinezhad/Ticketing_frontend/actions/workflows/ci.yml)

![نمای سامانهٔ تیکتینگ](https://raw.githubusercontent.com/abolfazlhadinezhad/Ticketing_frontend/main/docs/assets/readme/banner.jpg)

این سامانه پایگاه دانش عمومی و گردش تیکت دانشگاه را در سه نقش دانشجو، پشتیبان و مدیر ارائه می‌کند. پاسخ آماده، رسید مشاهده، اعلان، ارزیابی چرخهٔ رسیدگی و داشبورد مدیریتی روی دادهٔ واقعی در دسترس‌اند. بک‌اند از Django، DRF، PostgreSQL و JWT استفاده می‌کند. رابط در مخزن مجاور با React، Vite، Tailwind و فونت Yekan Bakh ساخته می‌شود. [راهنمای مدیریت تیکت](docs/ticketing.md)

پیش‌نیاز اجرای یکپارچه Docker و Compose نسخهٔ ۲٫۲۴٫۴ به بالا است. اسکریپت راه‌اندازی مسیر خصوصی به Python 3 روی میزبان نیاز دارد و توسعهٔ مستقل رابط به Node.js مطابق `package.json` نیاز دارد. محیط کانتینری شامل Python 3.13، PostgreSQL 17 و Node 22 است. [استقرار و تنظیمات محیط](docs/deployment.md) · [بررسی امنیت](docs/security.md)

## نسخهٔ نهایی و ارائه

| عضو تیم | مسئولیت |
| --- | --- |
| حسین مفیدی | بک‌اند |
| ابوالفضل هادی نژاد کریمی | فرانت‌اند |
| یاسین واحدیان | فرانت‌اند |
| امیرحسین حمیدی | فرانت‌اند |

[گزارش جامع اسپرینت سوم (PDF)](docs/sprint-3-report-fa.pdf) · [گزارش فعالیت و معیارهای پذیرش](docs/sprint-3.md) · [گزارش آزمون](docs/testing.md) · [نمای تصویری و مسیر دمو](https://github.com/abolfazlhadinezhad/Ticketing_frontend)

| ساختار | قابلیت |
| --- | --- |
| حساب‌ها و کاتالوگ | ورود بر اساس فهرست مجاز، انتخاب مقصد و تیم، تغییر رمز |
| تیکت | ثبت دانشجو، پاسخ، پیوست، وضعیت، انتقال، تاریخچه، رسید، بازخورد |
| پایگاه دانش | آرشیو عمومی، جست‌وجو، مشارکت، تأیید و رأی |
| مدیریت | اعلان‌ها، آمار واقعی، گزارش عملیات و Django Admin |

## مستندات فنی

[نمودار معماری](docs/architecture.md) · [ERD و فرهنگ داده](docs/database-design.md) · [API](docs/api-contract.md) · [Caching](docs/caching.md) · [امنیت](docs/security.md) · [آماده‌سازی VPS](docs/deployment.md)

اجرای محلی مسیر اصلی تحویل است. برای استقرار آینده، Compose تولید و ورودی Caddy با HTTPS آماده شده‌اند. نشانی عمومی پس از خرید VPS و تنظیم DNS مشخص می‌شود.

## پایان رسیدگی و اعلان‌ها

- بستن تیکت قطعی است. دانشجو نمی‌تواند تیکت بسته را باز کند، چه خودش آن را بسته باشد و چه پشتیبان.
- دانشجوی ثبت‌کننده تنها پس از بسته‌شدن توسط دانشجو یا پشتیبان، یک بار می‌تواند بازخورد بدهد. ثبت دوم یا ویرایش با پاسخ `409` رد می‌شود. سوابق قدیمی حفظ می‌شوند.
- پس از بارگذاری موفق جزئیات، رابط درخواست `POST /api/v1/notifications/tickets/{ticket_id}/opened/` را می‌فرستد. فقط اعلان‌های خوانده‌نشدهٔ همان کاربر و تیکت به‌روز می‌شوند. مسیرهای دستی خواندن تکی و همگانی حذف شده‌اند.

[قرارداد API](docs/api-contract.md) و [گردش تیکت](docs/ticketing.md) رفتار نسخهٔ جاری را توضیح می‌دهند. گزارش اسپرینت سوم مربوط به نسخهٔ قبلی است.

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
| `/app/tickets` و `/app/notifications` | صندوق تیکت‌ها و اعلان‌ها پس از ورود |
| `/admin/` | Django Admin با پوستهٔ Django Daisy و امکان انتخاب حالت روشن یا تیره، پس از ورود خصوصی مدیر |
| `/api/v1/health/` | وضعیت اتصال PostgreSQL |
| `/api/v1/docs/` | Swagger |
| `/api/v1/schema/` | OpenAPI |

Swagger و schema در حالت توسعه باز هستند. با `DJANGO_DEBUG=0` ابتدا ورود خصوصی مدیر را انجام دهید. اجرای دوبارهٔ `docker compose up --build -d --wait`، طرح جدید را اعمال می‌کند و volumeها را حفظ می‌کند. مسیر ورود مدیر و روش چرخش آن در [راهنمای احراز هویت](docs/authentication.md) توضیح داده شده است.

### دستورهای روزمره با Make

بعد از تنظیم `.env`، اگر GNU Make نصب است، این دستورها را از پوشهٔ بک‌اند اجرا کنید. از پوشهٔ والد هم می‌توانید از `make -C Ticketing-Backend up` استفاده کنید.

```powershell
make help
make up
make ps
make logs SERVICE=backend TAIL=50
make check
make test ARGS=apps.tickets
make down
```

`make up` ایمیج‌ها را می‌سازد و تا آماده‌شدن سرویس‌ها منتظر می‌ماند. برای اعمال تغییرات کد یا تنظیمات دوباره همین دستور را اجرا کنید. `make stop` کانتینرها را متوقف می‌کند و `make down` کانتینرها و شبکه را حذف می‌کند. هر دو داده‌های دیتابیس و فایل‌های بارگذاری‌شده را حفظ می‌کنند.

وقتی بک‌اند در حال اجراست، `make superuser` مدیر می‌سازد، `make seed-faq` پایگاه دانش را مقداردهی می‌کند و `make manage ARGS=showmigrations` وضعیت migrationها را نشان می‌دهد. برای ساخت حساب‌ها و داده‌های دمو از `make seed-demo` در حالت `DJANGO_DEBUG=1` استفاده کنید.

## مدیر و حساب‌های آزمایشی

```powershell
docker compose exec backend python manage.py createsuperuser
docker compose exec backend python manage.py seed_demo_data
```

دستور اول یک مدیر می‌سازد. دستور دوم در حالت `DJANGO_DEBUG=1` پنج حساب ساختگی همراه کاتالوگ، تیکت، بازخورد، اعلان و FAQ نمونه می‌سازد. هر دستور رمز را تعاملی می‌گیرد. اجرای دوبارهٔ seed رمز حساب موجود را حفظ می‌کند.

| نوع حساب | شناسهٔ آزمایشی |
|---|---|
| دانشجو | `0000000001`، `0000000002` |
| پشتیبان فناوری اطلاعات | `DEMO-IT` |
| پشتیبان آموزش | `DEMO-EDU` |
| مدیر سامانه | `demo-admin` در seed یا نام کاربری انتخاب‌شده در `createsuperuser` |

رمز حساب‌های ایجادشده توسط seed همان رمزی است که هنگام seed وارد می‌کنید. برای seed غیرتعاملی، `TICKETING_DEMO_PASSWORD` را به فرآیند بدهید. [جزئیات Seed و Import](docs/seed-and-import.md)

## ورود فهرست مجاز دانشگاه

فایل CSV را خارج از هر دو مخزن نگه دارید. برای دانشجو `student_id`، برای پشتیبان `supporter_code` و برای هر دو `national_id` و نام و نام خانوادگی را وارد کنید. قالب پیشنهادی نام `first_name,last_name` است. ابتدا dry run بگیرید. [قالب CSV و ستون‌های اختیاری](docs/seed-and-import.md#واردکردن-csv)

```powershell
$rosterPath = (Resolve-Path 'PATH_TO_PRIVATE_ROSTER.csv').Path
docker compose run --rm --no-deps --volume "${rosterPath}:/run/roster.csv:ro" backend python manage.py import_students --file /run/roster.csv --dry-run
```

پس از بررسی نتیجه، همان دستور را بدون `--dry-run` اجرا کنید. برای فایل پشتیبانان از `import_supporters --file /run/roster.csv` استفاده کنید. سطر معیوب کل import را بازمی‌گرداند و گزارش خطا شامل شمارهٔ ردیف است.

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

نتایج اسپرینت سوم و روش اجرای مجدد در [گزارش آزمون](docs/testing.md) آمده‌اند. برای بازیابی مهارت‌های اختیاری Playwright و Context7 در همین مخزن، دستور `npx --yes skills install --agent codex --frozen-lockfile` را اجرا کنید. CI هر push و Pull Request را بررسی می‌کند.
