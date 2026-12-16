# معماری سامانهٔ تیکتینگ دانشگاه صنعتی نوشیروانی بابل

## وضعیت مخزن‌ها در آغاز فاز صفر

| مورد | بک‌اند | فرانت‌اند |
|---|---|---|
| پوشهٔ محلی | `E:/PROJECTS/Ticketing/Ticketing-Backend` | `E:/PROJECTS/Ticketing/Ticketing_Frontend` |
| Git | `main` بدون کامیت، مبدأ `Ticketing_Backend.git` | `main` همگام با `origin/main` در `0303005`، درخت کاری تمیز |
| فایل‌ها | فقط `.git/` | `src/`، `fonts/`، `index.html`، README، راهنمای مهارت‌ها، تنظیمات Vite و ESLint و فایل‌های قفل |
| وابستگی‌ها | فایل وابستگی و محیط اجرایی پروژه وجود ندارد | React و React DOM ۱۹، Vite ۸، Tailwind ۴ و ESLint ۱۰؛ نسخه‌های دقیق در `package-lock.json` |
| پیاده‌سازی فعلی | Django، مدل، migration، API و تست وجود ندارند | پوستهٔ فارسی RTL با Yekan Bakh FaNum در دو وزن؛ مسیریابی، احراز هویت، کلاینت API و تست خودکار رابط موجود نیستند |
| تنظیمات و فایل‌های محلی | فایل محیطی یا Docker در پروژه وجود ندارد | پلاگین‌های React و Tailwind در Vite؛ `node_modules/`، `dist/` و پنج مهارت در `.agents/skills/` محلی و نادیده‌گرفته‌شده توسط Git |

ابزارهای موجود در Workspace شامل Python 3.13، Node 22، npm 10، Docker CLI و Compose هستند. موتور Docker هنگام ممیزی در دسترس نبود و `psql` در PATH پیدا نشد. بررسی پایهٔ فرانت‌اند با `npm run lint` و `npm run build` موفق بود.

## مرزهای معماری

بک‌اند یک Modular Monolith با یک پروژهٔ Django، یک PostgreSQL و یک REST API نسخه‌بندی‌شده است. Django Admin پنل مدیریت داده‌ها و React رابط عمومی، پنل کاربری و داشبورد تحلیلی است. قرارداد API در مخزن بک‌اند نگهداری می‌شود و فرانت‌اند از همان قرارداد استفاده می‌کند.

| Django app | مالکیت | وابستگی دامنه‌ای |
|---|---|---|
| `accounts` | سه نقش Student، Supporter و Admin، پروفایل دانشجو و پشتیبان، ورود، تغییر رمز و import فهرست مجاز | Django authentication |
| `directory` | سامانه، بخش، زیربخش، تیم، عضویت و تخصیص مسئولیت | `accounts` |
| `tickets` | تیکت، گردش وضعیت، گفتگو، فایل خصوصی، انتقال، تاریخچه و بازخورد | `accounts`، `directory` |
| `faq` | سؤال عمومی، پاسخ، رأی، فایل عمومی و مدیریت انتشار | `accounts` |
| `notifications` | رکورد اعلان، شمارنده، خواندن و ارسال به کنسول | `accounts` |
| `reporting` | API فقط‌خواندنی آمار مدیر با query روی داده‌های واقعی | `tickets`، `directory` |

ریشهٔ پیشنهادی شامل `manage.py`، `config/` برای settings و URLها، `apps/` برای ماژول‌ها و `docs/` برای مستندات است. هر app مدل، migration، admin و تست خودش را دارد. API از view و serializer استفاده می‌کند. عملیات چندمدلی مانند انتقال و بستن تیکت در service همان دامنه انجام می‌شوند. queryset محدودشده، کنترل شیء و اعتبارسنجی عملیات به‌ترتیب از افشای فهرست، دسترسی مستقیم با شناسه و تغییر غیرمجاز جلوگیری می‌کنند. استفاده از serializer و view سبک با الگوی [مجوزهای DRF](https://www.django-rest-framework.org/api-guide/permissions/) هماهنگ است.

اسکریپت اطلاع‌رسانی فقط از مسیر سرویس صریح اعلان فراخوانی می‌شود. رکورد اعلان همراه تغییر دامنه ثبت می‌شود و خروجی کنسول پس از commit دیتابیس منتشر می‌شود. خروجی کنسول شامل نوع رخداد و شناسهٔ غیرحساس است. افزودن مقصد SMS در آینده به یک پیاده‌سازی جدید برای ارسال نیاز دارد. تغییرات Django Admin که به وضعیت، تخصیص یا انتشار مربوط‌اند از همان service و کنترل‌های دامنه می‌گذرند.

فرانت‌اند یک SPA با JavaScript، React و Tailwind است. فرم، جدول، مدیریت وضعیت session و مسیرها در کد فرانت‌اند قرار دارند و مجوز نهایی همیشه در بک‌اند تعیین می‌شود. JSON، فایل محافظت‌شده و صفحهٔ Django Admin در محیط نهایی از یک origin مرورگر ارائه می‌شوند.

مسئول بخش یا مدیر تیم، پشتیبان دارای مجوز در محدودهٔ تخصیص‌یافته است. اجرای قواعد عضویت، مدیریت تیم، پاسخ‌گویی و انتقال تیکت در ماژول‌های کاتالوگ و تیکت دنبال می‌شود. نقش Admin صلاحیت مدیریت سراسری دارد.

## راهبرد Docker و مستند اصلی

```text
Ticketing/
├── Ticketing-Backend/
│   ├── compose.yaml        # محل پیشنهادی در فاز زیرساخت
│   ├── Dockerfile          # تصویر بک‌اند
│   └── README.md           # راهنمای یکپارچهٔ اجرا، دادهٔ اولیه و API
└── Ticketing_Frontend/
    ├── Dockerfile          # تصویر فرانت‌اند
    └── README.md           # توسعهٔ محلی رابط و مهارت‌ها
```

Compose در ریشهٔ بک‌اند قرار می‌گیرد. build context بک‌اند `.` و context فرانت‌اند `../Ticketing_Frontend` خواهد بود. این نام و مسیر نسبی مطابق Workspace فعلی است. دستورهای clone در README اصلی باید نام پوشهٔ مقصد را صریحاً تعیین کنند. سازوکار resolve مسیر build در [مستند Compose](https://docs.docker.com/reference/compose-file/build/) آمده است.

| سرویس یا volume | مسئولیت |
|---|---|
| `db` و `postgres_data` | PostgreSQL روی شبکهٔ داخلی Compose با healthcheck و دادهٔ پایدار |
| `backend` و `media_data` | Django، API و فایل‌های تحت کنترل دسترسی؛ volume مدیا فقط در اختیار بک‌اند |
| `frontend` | build با `npm ci` و `npm run build` در stage ساخت؛ سرو کردن SPA و reverse proxy مسیرهای `/api/`، `/admin/` و `/static/` به بک‌اند، بدون SPA fallback روی آن مسیرها |

پیشنهاد اجرا این است که migration پس از سالم‌شدن DB در یک مرحلهٔ یک‌باره اجرا شود. پس از آن readiness بک‌اند و پاسخ SPA کنترل می‌شوند. فایل‌های admin static از خروجی `collectstatic` سرو می‌شوند. فایل‌های media از مسیر عمومی وب‌سرور سرو نمی‌شوند. رمز دیتابیس، کلید Django و کلید JWT از محیط خوانده می‌شوند و یک `.env.example` فقط نام متغیرها و مقادیر نمونه خواهد داشت. PostgreSQL و پورت داخلی Django در اجرای عادی روی میزبان منتشر نمی‌شوند. برای توسعهٔ محلی نیز Vite می‌تواند همان مسیرهای API را به Django پروکسی کند.

## وابستگی‌ها و منابع قرارداد

- بک‌اند پیشنهادی شامل Python 3.13، Django 5.2 LTS، Django REST Framework، PostgreSQL با درایور `psycopg`، Simple JWT با blacklist و drf-spectacular است. اعتبارسنجی PDF با parser و تصاویر با Pillow، سرور WSGI و شیوهٔ سرو admin static در فاز مربوط انتخاب و پین می‌شوند. Django Admin جزو Django است. سازگاری و بسته‌های دقیق با نصب و تست در فاز پایه تعیین می‌شوند.
- فرانت‌اند وابستگی‌های فعلی را حفظ می‌کند. React Router برای مسیرها در فاز مربوط اضافه می‌شود. Fetch، FormData و React Context برای کلاینت API، ارسال فایل و session کافی‌اند. ابزار تست در مرحلهٔ افزودن تست‌ها انتخاب و پین می‌شود.
- [طرح دیتابیس](database-design.md)، [قرارداد API](api-contract.md) و [برنامهٔ اجرا](implementation-plan.md) جزئیات دامنه و تحویل‌ها را مشخص می‌کنند. پس از پیاده‌سازی، schema تولیدی [drf-spectacular](https://drf-spectacular.readthedocs.io/en/latest/readme.html) قرارداد اجرایی خواهد بود.
