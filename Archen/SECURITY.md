# سیاست دسترسی و امنیت در Archen

این سند خلاصه‌ای از سیاست دسترسی (Access Control)، مسیرهای عمومی و
قواعد امنیتی پروژه است تا در توسعه‌های بعدی ناخواسته حفره‌ای ایجاد نشود.

> **هشدار:** کلیدهای خصوصی SSL که قبلاً در همین مخزن (که عمومی است) commit شده
> بودند باید **باطل و جایگزین** شوند. مراحل دقیق در `DEPLOYMENT.md` بخش ۱ آمده
> است. حذف فایل از working tree کافی نیست.

## ۱. احراز هویت و نقش‌ها

- احراز هویت بر پایه‌ی Django و مدل `users.CustomUser` است.
- ورود: `GET/POST /users/login/`
- خروج: `POST /users/logout/`
- نقش کاربر در فیلد `role` نگهداری می‌شود و با تابع
  `production_line.utils.get_user_role` به slug استاندارد تبدیل می‌شود
  (مقادیر فارسی و slug هر دو پشتیبانی می‌شوند).

### قواعد نقش‌ها

| بخش | نقش‌های مجاز |
| --- | --- |
| `orders` (سفارش‌ها، شامل جستجو و خروجی اکسل) | `manager`، `accountant` |
| `accounting` | `manager`، `accountant` |
| `inventory` | `manager` |
| `jobs` | `manager`، `accountant` |
| `reports` | هر کاربر وارد‌شده |
| `production_line` (صفحات کار) | هر کاربر وارد‌شده؛ عملیات مدیریتی: `manager`/`accountant` |
| `users` (مدیریت کاربران) | `manager` |
| `maintenance` | `manager` یا `superuser`؛ عملیات مخرب فقط `superuser` |

> توجه: نقش `admin` در مدل فقط برای حساب Administrator است، اما
> `get_user_role()` آن را به `manager` نگاشت می‌کند. بنابراین بررسی
> `role == "manager"` دسترسی ادمین را هم پوشش می‌دهد. برای عملیات
> بسیار حساس (restore) از `is_superuser` استفاده می‌شود.

### دکوراتور مشترک

برای جلوگیری از تکرار و فراموش‌شدن بررسی نقش، از `users/permissions.py`
استفاده کنید:

```python
from django.contrib.auth.decorators import login_required
from users.permissions import role_required, MANAGER_ONLY

@login_required
@role_required(MANAGER_ONLY)
def my_view(request): ...
```

برای CBVها از `LoginRequiredMixin` به‌همراه یک mixin نقش‌محور استفاده کنید؛
نمونه‌ی مرجع: `orders.views.OrdersStaffRequiredMixin`.

## ۲. مسیرهای عمومی (بدون لاگین)

فقط این مسیرها عمداً عمومی هستند:

- `GET /users/login/` — صفحه ورود
- `GET /orders/public/<serial>/` — خلاصه وضعیت سفارش برای دارنده QR
- `GET /orders/qr/<code>.svg` — تصویر QR (فقط خواندنی، ورودی escape می‌شود)
- `/manifest.json`، `/serviceworker.js`، `/offline/` — PWA

هر مسیر عمومی جدیدی باید در همین بخش ثبت شود و در
`Archen/tests/test_authorization.py` پوشش داده شود.

## ۳. قواعد امنیتی اجباری

1. **هر ویو به‌صورت پیش‌فرض نیازمند لاگین است.** اگر عمداً عمومی است، در
   بخش ۲ ثبت شود.
2. **بررسی نقش جدا از احراز هویت است.** «فقط لاگین» برای داده‌های مشتری
   (نام، تلفن، شهر) یا عملیات مخرب کافی نیست.
3. **درخواست GET نباید داده بنویسد.** نوشتن در GET باعث قفل‌شدن ردیف‌ها و
   تغییر داده با خزشگرها می‌شود. `Archen/tests/test_read_only_requests.py`
   این قاعده را تضمین می‌کند.
4. **ورودی کاربر هرگز بدون escape در HTML/SVG قرار نگیرد.**
   `mark_safe` و f-string در پاسخ HTML ممنوع است؛ از `escape`/`format_html`
   استفاده کنید.
5. **رمز عبور:** `AUTH_PASSWORD_VALIDATORS` فعال است؛ رمز کوتاه یا رایج رد
   می‌شود.
6. **صفحه ورود نباید فهرست کاربران را نمایش دهد.** نام کاربری یک input
   متنی ساده است.
7. **عملیات مخرب (حذف گروهی، restore، purge) فقط با POST و فقط برای نقش
   مجاز.**

## ۴. گزارش آسیب‌پذیری

مسائل امنیتی را به‌صورت خصوصی به مالک مخزن گزارش دهید؛ issue عمومی باز
نکنید.
