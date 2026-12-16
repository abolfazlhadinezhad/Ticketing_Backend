# قرارداد REST API

مخزن بک‌اند مالک قرارداد است و OpenAPI تولیدشده از view و serializerهای DRF مرجع اجرایی است. مسیرهای احراز هویت، سلامت، مستندات و FAQ پیاده‌سازی شده‌اند. بخش‌های کاتالوگ، تیکت، اعلان و آمار، قرارداد طراحی فازهای بعد هستند. تغییر ناسازگار در نسخهٔ API جدید انجام می‌شود و تغییر قرارداد همراه تست و راهنمای مهاجرت فرانت‌اند ثبت می‌شود.

## قواعد مشترک

- مسیر پایه `/api/v1/` و همهٔ مسیرهای نمونه با اسلش انتهایی هستند. `GET /api/v1/schema/` سند OpenAPI و `GET /api/v1/docs/` رابط Swagger را ارائه می‌کنند. هر دو در توسعه فعال‌اند و در استقرار عمومی به مدیر محدود می‌شوند. Django Admin روی `/admin/` قرار دارد و session مستقل Django دارد.
- JSON با UTF-8 و `snake_case`، شناسهٔ UUID به‌صورت رشته و زمان با ISO 8601 در UTC است. مقدار غایب در فیلد nullable با `null` و مجموعهٔ خالی با `[]` نمایش داده می‌شود. کلاینت با `code`، نوع و enum تصمیم می‌گیرد و تاریخ را در رابط فارسی نمایش می‌دهد.
- جزئیات و نتایج عملیات، شیء JSON مستقیم هستند. پاسخ `204` بدنه ندارد. فهرست خالی به شکل `{"count":0,"next":null,"previous":null,"results":[]}` است. در فهرست دارای داده، `count` شمار کل رکوردهای منطبق و `results` رکوردهای صفحهٔ جاری است. `page` از ۱، `page_size` پیش‌فرض ۲۰ و حداکثر ۱۰۰ است. گزینه‌های صفحه‌بندی و ترتیب نامعتبر با `400` پاسخ داده می‌شوند. لینک صفحه نسبی است و فیلترها را حفظ می‌کند. ترتیب با شناسه به‌عنوان معیار نهایی پایدار می‌ماند.
- فیلترهای جدول‌ها فقط فیلدهای مستندشده را می‌پذیرند. پیش‌فرض رکوردهای تازه‌تر است، جز کاتالوگ، گفتگو، تاریخچه و پاسخ FAQ که پایین مشخص شده‌اند.
- خطای JSON به شکل `{"code":"validation_error","detail":"Invalid request.","fields":{"section_id":[{"code":"invalid_parent","message":"The section does not belong to the selected system."}]}}` است. در خطاهای عمومی `fields` شیء خالی است. خطاهای سراسری اعتبارسنجی در `fields.non_field_errors` قرار می‌گیرند. متن پیام ممکن است تغییر کند.

| HTTP | کدهای نمونه و رفتار |
|---|---|
| 400 | `validation_error` برای فیلد، فیلتر یا رابطهٔ نامعتبر؛ `invalid_page` برای شمارهٔ صفحهٔ نامعتبر |
| 401 | `invalid_credentials` بدون مشخص‌کردن علت رد ورود؛ `not_authenticated`، `token_expired`، `invalid_token` یا `invalid_refresh` |
| 403 | `permission_denied` برای منع عملیات روی منبع قابل مشاهده یا منع دسترسی به مسیر مدیریتی؛ `csrf_failed` برای درخواست cookie بدون CSRF معتبر |
| 404 | `not_found` برای منبع غایب یا خصوصی خارج از دامنهٔ خواندن؛ هر دو پاسخ یکسان دارند |
| 409 | `invalid_transition`، `ticket_closed`، `no_support_team` یا `assignment_changed` هنگامی که وضعیت دامنه امکان انجام عملیات را نمی‌دهد |
| 413 / 415 | `payload_too_large` برای بدنهٔ بیش از سقف؛ `unsupported_media_type` برای نوع درخواست پشتیبانی‌نشده. نوع فایل یا تعداد نامعتبر در بدنهٔ معتبر با `400` و خطای فیلد `attachments` گزارش می‌شود. |
| 429 | `rate_limited` با `Retry-After` در صورت محدودیت تلاش یا درخواست |
| 500 | `internal_error` بدون traceback یا اطلاعات خصوصی |

## احراز هویت

`Authorization: Bearer <access>` برای مسیرهای محافظت‌شده لازم است. access کوتاه‌عمر، با مقدار اولیهٔ پیشنهادی پنج دقیقه، در حافظهٔ کلاینت می‌ماند. refresh با عمر اولیهٔ پیشنهادی یک روز داخل cookie با `HttpOnly`، `SameSite=Lax` و مسیر `/api/v1/auth/` است. cookie در استقرار HTTPS، `Secure` است. پاسخ‌های session با `Cache-Control: no-store` ارسال می‌شوند. هر refresh موفق cookie را می‌چرخاند و توکن قدیمی را باطل می‌کند. اعتبارسنجی refresh در رقابت روی همان JTI اتمیک است. پیش‌فرض‌های مورد نیاز باید در [تنظیمات Simple JWT](https://django-rest-framework-simplejwt.readthedocs.io/en/latest/settings.html) و تست‌ها صریح باشند.

ورود، refresh، خروج و تغییر رمز با کنترل صریح CSRF، origin و cookie بررسی می‌شوند. درخواست‌های POST مربوطه هدر `X-CSRFToken` را از خروجی bootstrap یا ورود می‌گیرند. کلید throttling ورود بر مبنای IP و شناسهٔ نرمال‌شدهٔ محافظت‌شده است. شناسهٔ حساب دانشگاهی به رقم ASCII تبدیل می‌شود و صفر ابتدایی حفظ می‌شود. رمز دقیقاً با مقدار واردشده مقایسه می‌شود. کد ملی اولیه باید با ارقام لاتین وارد شود. وضعیت فعال حساب، نسخهٔ احراز هویت و مجوزها از دادهٔ فعلی بک‌اند کنترل می‌شوند.

| روش و مسیر | ورودی | خروجی و شرایط |
|---|---|---|
| `GET /auth/csrf/` | — | `200 {csrf_token}` و cookie مربوط به CSRF |
| `POST /auth/login/` | یکی از دو قالب ورود عمومی زیر، بر اساس `login_type` | `200 {access, expires_in, user, csrf_token}` و cookie refresh؛ CSRF پس از ورود چرخانده می‌شود |
| `POST /auth/refresh/` | cookie refresh، هدر CSRF و بدنهٔ خالی | `200 {access, expires_in, user}` و cookie refresh جدید؛ refresh قدیمیِ ردشده cookie جاری را بازنویسی نمی‌کند |
| `POST /auth/logout/` | cookie در صورت وجود و هدر CSRF | `204`، ابطال refresh موجود و پاک‌کردن cookie؛ access صادرشده تا انقضا معتبر است مگر نسخهٔ احراز هویت یا وضعیت حساب عوض شده باشد |
| `GET /auth/me/` | Bearer | `200` با `UserSelf` |
| `GET /auth/admin-access/` | Bearer مدیر و نشست معتبر متصل | `204` برای مدیر؛ `401` برای توکن نامعتبر و `403` برای نقش غیرمدیر |
| `POST /auth/password/change/` | Bearer، CSRF و `{current_password,new_password}` | `204`، افزایش `auth_version` برای ابطال توکن‌های قبلی، پاک‌کردن cookie و ورود دوباره |

| `login_type` | بدنهٔ درخواست | شرط ورود |
|---|---|---|
| `STUDENT` | `{login_type, student_id, password}` | شمارهٔ رشته‌ای ۱۰ رقمی در فهرست مجاز دانشجویان |
| `SUPPORTER` | `{login_type, supporter_code, password}` | شناسهٔ رشته‌ای ثبت‌شده در پروفایل پشتیبان |

رمز اولیهٔ دانشجو و پشتیبان در import از کد ملی ساخته و هش می‌شود. رمز مدیر هنگام ایجاد حساب تعیین می‌شود و برای ورود از فرم خصوصی سمت سرور استفاده می‌کند. درخواست نقش مدیر یا فیلد شناسهٔ نقش دیگر روی API عمومی با `400 validation_error` رد می‌شود. فرم خصوصی در OpenAPI منتشر نمی‌شود. پس از موفقیت، با همان سازوکار JWT، access از طریق refresh نشست فعال به React می‌رسد.

`UserSelf` شامل `id, display_name, role, capabilities` است. قابلیت‌های سطح رابط `can_create_ticket`، `can_support_tickets`، `can_post_faq_answer` و `can_view_admin_dashboard` هستند و جای مجوز شیء را نمی‌گیرند. عملیات پشتیبان روی تیم و بخش در فاز کاتالوگ به تخصیص و مجوز همان محدوده وابسته است. `expires_in` بر حسب ثانیه است. مسیرهای عمومی FAQ از Bearer اختیاری برای فیلد رأی کاربر استفاده می‌کنند.

## کاتالوگ مسیریابی

| روش و مسیر | پرس‌وجو و پاسخ `200` | دسترسی |
|---|---|---|
| `GET /catalog/systems/` | فهرست صفحه‌دار `{id,name,slug}` | کاربر مجاز به ایجاد، انتقال یا مدیریت تیکت |
| `GET /catalog/sections/?system_id=…` | فهرست صفحه‌دار `{id,name,slug,system_id}` | همان |
| `GET /catalog/subsections/?section_id=…` | فهرست صفحه‌دار `{id,name,slug,section_id,is_routable}` | همان |
| `GET /catalog/assignees/?system_id=…&section_id=…` | فهرست صفحه‌دار `{id,display_name}` از اعضای فعال تیم‌های مؤثر. `subsection_id` اختیاری است. | همان |

کاتالوگ فقط مسیرهای فعال را با ترتیب نام و شناسه برمی‌گرداند. سرور در ایجاد، انتقال و تخصیص دوباره رابطهٔ والدها و عضویت فرد را بررسی می‌کند. فهرست افراد اطلاعات ورود، از جمله شمارهٔ دانشجویی و شناسهٔ پشتیبان، را برنمی‌گرداند.

## عملیات تیکت

| روش و مسیر | ورودی و فیلتر | پاسخ موفق |
|---|---|---|
| `GET /tickets/` | `scope`، `status`، `closed`، `priority`، شناسهٔ سامانه، بخش، زیربخش، تیم و مسئول، `date_from,date_to`، `q` روی عنوان و شماره. `ordering` زمان ایجاد، تغییر یا اولویت را می‌پذیرد. | `200`، فهرست صفحه‌دار `TicketSummary`؛ پیش‌فرض ترتیب `-updated_at` |
| `POST /tickets/` | `system_id,section_id,subject,body` الزامی‌اند. `subsection_id,assignee_id,priority` اختیاری‌اند. JSON برای متن یا multipart با کلید تکرارشوندهٔ `attachments`. | `201 TicketDetail`؛ درخواست‌کننده از JWT و تیم از مسیر تعیین می‌شود |
| `GET /tickets/overview/` | — | شمارش تیکت‌های قابل دسترسی برای نمای کلی |
| `GET /tickets/filter-options/` | — | گزینه‌های فیلتر استخراج‌شده از تیکت‌های قابل دسترسی |
| `GET /tickets/upload-options/` | — | حداکثر تعداد فایل و سقف بایت هر پسوند |
| `GET /tickets/{ticket_id}/` | — | `200 TicketDetail` |
| `GET /tickets/{ticket_id}/messages/` | صفحه‌بندی | `200`، فهرست `TicketMessage` به ترتیب صعودی؛ رابط می‌تواند با `count` به صفحهٔ آخر برود |
| `POST /tickets/{ticket_id}/messages/` | `{body}` یا multipart با `body` و `attachments` تکرارشونده | `201 TicketMessage` |
| `GET /tickets/{ticket_id}/history/` | صفحه‌بندی | `200`، فهرست صعودی `TicketEvent` |
| `POST /tickets/{ticket_id}/status/` | `{status}` | `200 TicketDetail` |
| `POST /tickets/{ticket_id}/priority/` | `{priority}` | `200 TicketDetail`؛ پشتیبان مجاز یا مدیر |
| `POST /tickets/{ticket_id}/assignment/` | `{assignee_id}`؛ `null` برای تخصیص گروهی تیم جاری | `200 TicketDetail`؛ مدیر |
| `POST /tickets/{ticket_id}/transfer/` | `{system_id,section_id,subsection_id,assignee_id?,reason}`؛ دلیل کوتاه و اجباری | `204`؛ مجوز فرستنده ممکن است با انتقال پایان یابد |
| `GET /tickets/{ticket_id}/attachments/{attachment_id}/download/` | Bearer؛ فایل باید متعلق به یکی از پیام‌های همان تیکت باشد | `200` stream باینری؛ `Content-Disposition: attachment`، `X-Content-Type-Options: nosniff` و `Cache-Control: private, no-store` |
| `GET /tickets/{ticket_id}/feedback/` | دانشجوی ثبت‌کننده یا مدیر | `200 TicketFeedback` یا `404` برای رکورد غایب |
| `PUT /tickets/{ticket_id}/feedback/` | `{rating,comment,tags}`؛ دانشجوی مالک، پس از بسته‌شدن | `201` برای ثبت اول یا `200` برای ویرایش، با `TicketFeedback` |

`scope` پیش‌فرض برای دانشجو `mine`، برای پشتیبان `queue` و برای مدیر `all` است. `mine` تیکت‌های ثبت‌شدهٔ کاربر برای خودش، `queue` تیکت‌های دیگران در محدودهٔ تخصیص پشتیبان و `all` فقط برای مدیر است. قبل از فیلتر یا صفحه‌بندی، queryset به دامنهٔ مجاز محدود می‌شود.

| نوع | فیلدهای پاسخ |
|---|---|
| `PersonSummary` | `id, display_name` |
| `TicketSummary` | `id, ticket_number, subject, status, priority, created_at, updated_at, created_by, route, assigned_team, assignee, closed_at` |
| `TicketDetail` | فیلدهای `TicketSummary` به‌همراه `created_by_me` و `allowed_actions` شامل موارد مجاز از `REPLY,CLOSE,CHANGE_STATUS,CHANGE_PRIORITY,TRANSFER,ASSIGN,FEEDBACK`؛ پیام‌ها و رخدادها جداگانه صفحه‌بندی می‌شوند |
| `TicketMessage` | `id, author, author_kind, body, attachments, created_at` |
| `Attachment` | `id, original_name, content_type, size_bytes, download_url`؛ URL نسبی و تحت کنترل API |
| `TicketEvent` | `id, kind, actor, data, created_at`؛ عامل می‌تواند null باشد. دادهٔ تغییر وضعیت یا اولویت شامل `from,to`، انتقال شامل `from,to,reason` با snapshot مسیر، تیم و مسئول، و تغییر تخصیص شامل شناسه و برچسب مسئول قبلی و جدید است. پیام و پیوست فقط با شناسه مرجع ثبت می‌شوند. |
| `TicketFeedback` | `ticket_id,rating,comment,tags,submitted_at,updated_at`؛ انتساب داخلی مبنای API تحلیلی است |

`route` شامل `system,section,subsection` و هر جزء از نوع `{id,name}` است. `assigned_team` از نوع `{id,name}` و `assignee` از نوع `PersonSummary` یا null است. enum اولویت `LOW`، `NORMAL`، `HIGH` و `URGENT` است. مقادیر `author_kind` پیام در [طرح دیتابیس](database-design.md) آمده‌اند. رخدادهای ایجاد و بستن snapshot مسیر، تیم و مسئول همان لحظه را نگه می‌دارند تا گزارش پس از تغییر مسیریابی نیز قابل محاسبه بماند.

گذارهای پشتیبان مجاز یا مدیر شامل `OPEN → IN_PROGRESS, WAITING_FOR_STUDENT, RESOLVED`، `IN_PROGRESS → WAITING_FOR_STUDENT, RESOLVED`، `WAITING_FOR_STUDENT → IN_PROGRESS, RESOLVED` و `RESOLVED → IN_PROGRESS, CLOSED` هستند. ثبت‌کننده می‌تواند از هر وضعیت غیربسته به `CLOSED` برود. گفتگو در `OPEN`، `IN_PROGRESS` و `WAITING_FOR_STUDENT` باز است. پاسخ ثبت‌کننده در وضعیت انتظار، تیکت را به `IN_PROGRESS` می‌برد. تیکت بسته نهایی است و فقط یک بازخورد قابل ویرایش دارد. تکرار درخواست بستن از ثبت‌کنندهٔ مجاز پاسخی موفق با همان وضعیت می‌دهد و رخداد تکراری تولید نمی‌کند. انتقال، تخصیص و تغییر اولویت روی تیکت غیربسته انجام می‌شوند.

عنوان تیکت پس از trim باید ۱ تا ۲۰۰ کاراکتر، متن پیام ۱ تا ۱۰٬۰۰۰ و دلیل انتقال ۱ تا ۵۰۰ کاراکتر باشد. در ایجاد تیکت حذف `assignee_id` به معنای ارسال گروهی و حذف `priority` به معنای `NORMAL` است. در multipart، فیلد مسئول اختیاری در صورت انتخاب‌نشدن ارسال نمی‌شود.

برچسب‌های بازخورد `FAST_RESPONSE`، `SLOW_RESPONSE`، `ACCURATE_RESPONSE`، `ISSUE_RESOLVED`، `ISSUE_UNRESOLVED` و `COURTEOUS` هستند. `rating` عدد صحیح ۱ تا ۵، `comment` رشتهٔ حداکثر ۲۰۰۰ کاراکتر و `tags` آرایه‌ای از برچسب‌های یکتا است. رشته و آرایهٔ خالی پذیرفته می‌شوند.

## FAQ عمومی

| روش و مسیر | ورودی | پاسخ و دسترسی |
|---|---|---|
| `GET /faq/categories/` | عمومی | آرایهٔ `{slug,name}` برای دسته‌های دارای سؤال منتشرشده |
| `GET /faq/posts/` | `q` روی سؤال و متن، `category` با slug دسته، `featured` با مقدار true یا false، صفحه‌بندی | فهرست سؤال منتشرشده به ترتیب جدیدترین؛ در حالت منتخب ابتدا `featured_order` |
| `GET /faq/posts/featured/` | همان فیلترها و صفحه‌بندی | معادل فهرست با `featured=true` |
| `GET /faq/posts/{slug}/` | عمومی | فیلدهای فهرست به همراه `body` |
| `GET /faq/posts/{slug}/answers/` | JWT اختیاری، صفحه‌بندی | پاسخ‌های تأییدشده؛ رسمی ابتدا، سپس رأی بیشتر و در تساوی پاسخ جدیدتر |
| `POST /faq/posts/{slug}/answers/` | دانشجو یا پشتیبان؛ JSON با `{body}` یا multipart با `body` و فیلد تکرارشوندهٔ `attachments` | `201 FAQAnswer`؛ دانشجو `PENDING`، پشتیبان `APPROVED` |
| `GET /faq/posts/{slug}/my-answers/` | JWT، صفحه‌بندی | پاسخ‌های منتشرنشدهٔ همان کاربر در همین سؤال، با وضعیت بررسی |
| `GET /faq/answers/{id}/` | JWT اختیاری | یک پاسخ منتشرشده |
| `PUT` یا `POST /faq/answers/{id}/vote/` | JWT یا کوکی مهمان و CSRF، بدون بدنه | `200 {viewer_has_voted:true,vote_count}`؛ تکرار درخواست با همان هویت رأی دوم ایجاد نمی‌کند |
| `DELETE /faq/answers/{id}/vote/` | JWT یا کوکی مهمان و CSRF | `200 {viewer_has_voted:false,vote_count}`؛ حذف تکرارپذیر |
| `GET /faq/upload-options/` | عمومی | `{max_bytes,max_files,extensions}` برای اعتبارسنجی اولیهٔ رابط |
| `GET /faq/posts/{slug}/cover/` | عمومی | تصویر سؤال منتشرشده؛ بدون تصویر یا پس از لغو انتشار `404` |
| `GET /faq/attachments/{id}/download/` | عمومی برای پاسخ منتشرشده | دانلود فایل؛ پس از مخفی‌سازی سؤال یا پاسخ `404` |

شیء سؤال شامل `id,slug,question,excerpt,category,published_at,is_featured,answer_count,has_official_answer,cover_image` است. تعداد پاسخ فقط موارد تأییدشده را حساب می‌کند. `cover_image` یک مسیر نسبی یا `null` است.

`FAQAnswer` شامل `id,author_display_name,author_kind,is_official,body,moderation_status,attachments,vote_count,viewer_has_voted,viewer_is_author,created_at,updated_at` است. نقش و وضعیت از حساب و قواعد بک‌اند تعیین می‌شوند. هر پیوست شامل `id,file_name,mime_type,size,download_url` است. مسیر دانلود برای پاسخ منتشرنشده `null` است. وضعیت رأی از حساب یا کوکی مهمان خوانده می‌شود. متن پاسخ پس از حذف فاصله‌های ابتدا و انتها باید ۱ تا ۱۰٬۰۰۰ نویسه باشد. رأی حساب به پاسخ خودش با `403 self_vote` رد می‌شود. پست و پاسخ غیرعمومی در مسیرهای عمومی `404` دارند. عملیات مدیریتی در Django Admin اجرا می‌شود.

خواندن پاسخ منتشرشده برای مهمان کوکی امضاشدهٔ `ticketing_faq_voter` را تنظیم می‌کند. مرورگر آن را به درخواست‌های FAQ اضافه می‌کند. برای تغییر رأی مهمان، `GET /auth/csrf/` مقدار `csrf_token` را برمی‌گرداند که باید در هدر `X-CSRFToken` فرستاده شود. رأی مهمان به هویت همان مرورگر و رأی کاربر واردشده به حساب او متصل است.

## اعلان، داشبورد و سلامت

| روش و مسیر | ورودی | پاسخ |
|---|---|---|
| `GET /notifications/` | `unread=true\|false` اختیاری و صفحه‌بندی | `200`، فهرست `{id,kind,title,body,link,created_at,read_at}` برای کاربر جاری |
| `GET /notifications/unread-count/` | — | `200 {unread_count}` |
| `POST /notifications/{notification_id}/read/` | بدون بدنه | `200 {id,read_at}`؛ زمان اولین خواندن حفظ می‌شود |
| `GET /admin/analytics/overview/` | `from` و `to` اختیاری به‌صورت timestamp UTC و با هر دو مقدار؛ `system_id` و `team_id` اختیاری | `200 {period,tickets_created,tickets_closed,status_counts,feedback_count,average_rating}`؛ فقط مدیر |
| `GET /admin/analytics/teams/` | همان فیلترها و صفحه‌بندی | `200` فهرست `{team_id,name,tickets_closed,feedback_count,average_rating}` |
| `GET /admin/analytics/responders/` | همان فیلترها و صفحه‌بندی | `200` فهرست `{user_id,display_name,feedback_count,average_rating}`؛ فقط انتساب فردی |
| `GET /health/` | — | `200 {status:"ok"}` برای readiness سالم و `503 {status:"unavailable"}` در قطع DB؛ بدون جزئیات زیرساخت |

بازهٔ آماری `[from,to)` است و در صورت حذف هر دو، ۳۰ روز منتهی به درخواست را پوشش می‌دهد. شمار ایجاد با `created_at` و وضعیت‌ها از وضعیت جاری تیکت‌های همان cohort گرفته می‌شوند. شمار بسته‌شده از snapshot رخداد بستن و `closed_at` استفاده می‌کند. بازخورد بر اساس زمان اولین ثبت و انتساب محفوظ گزارش می‌شود. فیلتر سازمانی در گزارش ایجاد و cohort از snapshot ایجاد، در گزارش بستن و بازخورد از snapshot بستن استفاده می‌کند. `average_rating` برای مجموعهٔ خالی null است. `link` اعلان مسیر نسبی داخلی، مانند `/app/tickets/{id}` یا null است.

## اعتبارسنجی پیوست

سقف پیشنهادی فاز اجرا، ۵ فایل در هر پیام یا پاسخ، ۱۰ MiB برای هر فایل و ۵۰ MiB مجموع فایل‌ها در هر درخواست است. برنامه فهرست PDF، PNG و JPEG را می‌پذیرد. سرور نام و پسوند، سقف تعداد و حجم، نوع اعلامی و نوع واقعی از طریق اعتبارسنجی ساختار PDF یا decode تصویر را بررسی می‌کند. محدودیت بدنه در لایهٔ پراکسی کمی بیش از سقف فایل‌ها تنظیم می‌شود تا سربار multipart جا شود. کلاینت کنترل اولیهٔ تعداد، پسوند و حجم و در صورت دسترس MIME را انجام می‌دهد؛ تصمیم نهایی با سرور است. فایل با نام تصادفی خارج از webroot ذخیره می‌شود و فقط از endpoint مجاز تحویل داده می‌شود. [راهنمای OWASP برای بارگذاری فایل](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
