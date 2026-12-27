# معماری سامانهٔ تیکتینگ دانشگاه صنعتی نوشیروانی بابل

## معماری نسخهٔ نهایی

دو مخزن مستقل روی `main` توسعه یافته‌اند و با Compose یک محصول یکپارچه تشکیل می‌دهند. Python 3.13، Django 5.2، PostgreSQL 17، Node 22، React 19، Vite 8 و Tailwind 4 مبنای نسخهٔ تحویل‌اند. نسخه‌های دقیق در `requirements.txt` و `package-lock.json` ثبت شده‌اند.

```mermaid
flowchart TD
    Browser[مرورگر دانشجو / پشتیبان / مدیر] -->|HTTP محلی یا HTTPS تولید| Ingress[Nginx / ورودی TLS در تولید]
    Ingress -->|SPA و assets| React[React + Vite + Tailwind]
    Ingress -->|REST / admin / static| API[Gunicorn + Django REST Framework]
    React -->|JSON / multipart + JWT| Ingress
    API --> Accounts[Accounts]
    API --> Directory[Directory]
    API --> Tickets[Tickets]
    API --> FAQ[FAQ]
    Tickets --> Notifications[Notifications]
    API --> Reporting[Reporting]
    API --> Audit[Audit]
    Accounts & Directory & Tickets & FAQ & Notifications & Reporting & Audit --> DB[(PostgreSQL 17)]
    FAQ & Tickets --> Media[(Private media volume)]
    FAQ & Tickets -. optional .-> Scanner[ClamAV]
```

## مرزهای معماری

بک‌اند یک Modular Monolith با یک پروژهٔ Django، یک PostgreSQL و یک REST API نسخه‌بندی‌شده است. Django Admin پنل مدیریت داده‌ها و React رابط عمومی، پنل کاربری و داشبورد تحلیلی است. قرارداد API در مخزن بک‌اند نگهداری می‌شود و فرانت‌اند از همان قرارداد استفاده می‌کند.

| Django app | مالکیت | وابستگی دامنه‌ای |
|---|---|---|
| `accounts` | سه نقش Student، Supporter و Admin، پروفایل دانشجو و پشتیبان، ورود، تغییر رمز و import فهرست مجاز | Django authentication |
| `directory` | سامانه، بخش، زیربخش، تیم، عضویت و تخصیص مسئولیت | `accounts` |
| `tickets` | تیکت، گردش وضعیت، گفتگو، فایل خصوصی، انتقال، تاریخچه و بازخورد | `accounts`، `directory` |
| `faq` | دسته و سؤال عمومی، بررسی پاسخ‌ها، رأی و دانلود فایل از مسیر کنترل‌شده | `accounts` |
| `notifications` | رکورد اعلان، شمارنده، خواندن و ارسال به کنسول | `accounts` |
| `reporting` | API فقط‌خواندنی آمار مدیر با query روی داده‌های واقعی | `tickets`، `directory` |
| `audit` | ثبت عملیات مدیریتی، فهرست فقط‌خواندنی مدیر | `accounts` |

ریشه شامل `manage.py`، `config/` برای settings و URLها، `apps/` برای ماژول‌ها و `docs/` برای مستندات است. هر حوزه مدل‌ها، migrationها و آزمون‌های مرتبط را کنار کد خودش نگه می‌دارد. پایگاه دانش در `apps/faq` پیاده‌سازی شده است و انتشار سؤال، بررسی پاسخ و کنترل دسترسی فایل را در همان ماژول نگه می‌دارد. queryset محدودشده، کنترل شیء و اعتبارسنجی عملیات به‌ترتیب از افشای فهرست، دسترسی مستقیم با شناسه و تغییر غیرمجاز جلوگیری می‌کنند. [مجوزهای DRF](https://www.django-rest-framework.org/api-guide/permissions/)

بستهٔ مشترک `apps/attachments` دو مسئولیت دارد. `validation.py` محتوای فایل را با سقف حجم تعیین‌شده توسط فراخواننده بررسی می‌کند و `downloads.py` پاسخ دانلود را می‌سازد. مجوز دسترسی، مسیر ذخیره و قواعد اختصاصی هر نوع فایل در ماژول تیکت یا پرسش‌های متداول باقی می‌ماند. این بسته مدل یا migration ندارد.

در `apps/tickets/filters.py` ابتدا پارامترها اعتبارسنجی می‌شوند. فیلترها و مرتب‌سازی فقط روی تیکت‌های قابل مشاهده برای کاربر اعمال می‌شوند. جست‌وجوی شماره تیکت ارقام فارسی، عربی و لاتین را می‌پذیرد و جست‌وجوی عنوان از متن اصلی استفاده می‌کند.

صفحه‌بندی عادی در `config/pagination.py` متمرکز است. `apps/faq/pagination.py` از همان کلاس برای linkهای نسبی استفاده می‌کند و قواعد اعتبارسنجی سخت‌گیرانه FAQ و پاسخ‌های خطای آن را در subclass نگه می‌دارد. viewهای سؤال و پاسخ از این subclass مشترک استفاده می‌کنند.

رکورد اعلان همراه تغییر دامنه ثبت می‌شود. سرویس اعلان در توسعه پس از commit نوع رخداد و تعداد دریافت‌کنندگان را روی کنسول می‌نویسد. افزودن SMS می‌تواند در همان مرز سرویس انجام شود. عملیات مدیریتی با Audit Log و تغییرات تیکت با TicketEvent ردیابی می‌شوند. [استقرار](deployment.md) · [کنترل‌های امنیتی](security.md)

فرانت‌اند یک SPA با JavaScript، React و Tailwind است. فرم، جدول، مدیریت وضعیت session و مسیرها در کد فرانت‌اند قرار دارند و مجوز نهایی همیشه در بک‌اند تعیین می‌شود. JSON، فایل محافظت‌شده و صفحهٔ Django Admin در محیط نهایی از یک origin مرورگر ارائه می‌شوند.

پشتیبان در محدودهٔ تیم و تخصیص فعال پاسخ‌گوست. قواعد عضویت، پاسخ‌گویی و انتقال تیکت در ماژول‌های کاتالوگ و تیکت دنبال می‌شوند. نقش Admin صلاحیت مدیریت سراسری و تنظیم ساختار، تیم و عضویت را دارد.

## راهبرد Docker و مستند اصلی

```text
Ticketing/
├── Ticketing-Backend/
│   ├── compose.yaml        # اجرای محلی و یکپارچه
│   ├── compose.production.yaml # ورودی TLS آینده
│   ├── Dockerfile          # تصویر بک‌اند
│   └── README.md           # راهنمای یکپارچهٔ اجرا، دادهٔ اولیه و API
└── Ticketing-Frontend/
    ├── Dockerfile          # تصویر فرانت‌اند
    └── README.md           # توسعهٔ محلی رابط و مهارت‌ها
```

Compose در ریشهٔ بک‌اند قرار دارد. build context بک‌اند `.` و پیش‌فرض فرانت‌اند `../Ticketing-Frontend` است. برای cloneهایی با نام متفاوت می‌توان `TICKETING_FRONTEND_CONTEXT` را در محیط تنظیم کرد. [مستند Compose](https://docs.docker.com/reference/compose-file/build/)

| سرویس یا volume | مسئولیت |
|---|---|
| `db` و `postgres_data` | PostgreSQL روی شبکهٔ داخلی Compose با healthcheck و دادهٔ پایدار |
| `backend` و `media_data` | Django، API و فایل‌های تحت کنترل دسترسی؛ volume مدیا فقط در اختیار بک‌اند |
| `frontend` | build با `npm ci` و `npm run build` در stage ساخت؛ سرو کردن SPA و reverse proxy مسیرهای `/api/`، `/admin/` و `/static/` به بک‌اند، بدون SPA fallback روی آن مسیرها |

Compose پس از سالم‌شدن DB سرویس یک‌بارمصرف migration را اجرا می‌کند. سپس readiness بک‌اند و پاسخ SPA کنترل می‌شوند. فایل‌های admin static از خروجی `collectstatic` سرو می‌شوند. فایل‌های media از مسیر عمومی وب‌سرور سرو نمی‌شوند. رمز دیتابیس، کلید Django و کلید JWT از محیط خوانده می‌شوند و `.env.example` فقط نام متغیرها و مقادیر نمونه دارد. PostgreSQL و پورت داخلی Django روی میزبان منتشر نمی‌شوند. در توسعه Vite همان مسیرهای API را پروکسی می‌کند.

## وابستگی‌ها و منابع قرارداد

- بک‌اند از Django REST Framework، `psycopg`، Simple JWT با blacklist، drf-spectacular، Gunicorn، WhiteNoise و Django Daisy استفاده می‌کند. Pillow، pypdf و FFmpeg در اعتبارسنجی فایل نقش دارند.
- فرانت‌اند از React Router، Fetch، FormData، XMLHttpRequest برای پیشرفت آپلود و یک store نشست با `useSyncExternalStore` استفاده می‌کند. آزمون واحد Node و Playwright رفتار رابط را بررسی می‌کنند.
- [طرح دیتابیس و ERD](database-design.md)، [قرارداد API](api-contract.md)، [راهبرد کش](caching.md) و [گزارش اسپرینت](sprint-3.md) جزئیات نسخهٔ نهایی را مشخص می‌کنند. schema تولیدی [drf-spectacular](https://drf-spectacular.readthedocs.io/en/latest/readme.html) قرارداد اجرایی است.
