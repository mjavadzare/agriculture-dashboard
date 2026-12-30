# باغستان کلاسیک — سامانه تجاری و چندمستاجری مدیریت باغداری

[English README](README.md) · **فارسی**

**باغستان کلاسیک (Classic Orchard)** یک سامانه تجاری، چندمستاجری و مدرن مدیریت باغداری بر پایه‌ی **Django 5.2 LTS** و **Django Ninja (OpenAPI 3.1)** است که با طراحی اصیل کلاسیک دوجهته (`RTL`/`LTR`)، فونت‌های نرم متن‌باز (SIL OFL 1.1)، دفتر کل مالی دقیق و پشتیبانی کامل از ۹ زبان دنیا ساخته شده است.

## ویژگی‌های کلیدی
- **چندمستاجری و کنترل دسترسی (Multi-Tenancy & RBAC):** پشتیبانی از چندین فضای باغ مستقل (`Farm`) با نقش‌های مالک (`Owner`)، مدیر اجرایی (`Manager`)، کارشناس کشاورزی (`Agronomist`)، حسابدار (`Accountant`) و کارگر (`Worker`) همراه با ایزوله‌سازی کامل داده‌ها.
- **رصدخانه IoT و کشاورزی دقیق (`/iot/`):** ثبت سنسورهای میدانی و شیرهای هوشمند با احراز هویت هش‌شده `X-Device-Key` (پشتیبانی از HTTP Webhook، پل ارتباطی `scripts/mqtt_bridge.py` و LoRaWAN)، محاسبه فیزیک کشاورزی **FAO-56** ($ET_0$ / $ET_c$)، کمبود فشار بخار (`VPD`)، شاخص ریسک قارچی، سلامت شوری/اسیدیته (`EC/pH`) و قوانین اتوماسیون ایمن با قفل سرمازدگی (`≤ 1.5 °C`).
- **دستیار هوش مصنوعی عامل‌گرا (Agentic AI Copilot — `/copilot/`):** موتور ترکیبی ReAct با پشتیبانی از **Google Gemini**، مدل‌های سازگار با **OpenAI / Ollama محلی** و موتور داخلی کشاورزی دقیق (بدون نیاز به کلید API با قابلیت بازگشت خودکار در خطا)، همراه با صف تایید انسانی (**Human-in-the-Loop**) و ممیزی کامل گام‌های فراخوانی ابزار.
- **مدل دامنه‌ی واقعی کشاورزی:** مدیریت قطعات زمین (`Parcel`)، نیروی کار (`Worker`)، عملیات و پروژه‌ها (`Project`)، محصولات (`Product`)، انبار ابزارآلات (`Tools`)، هشدارها (`OrchardAlert`) و وقایع‌نگار ممیزی (`ActivityLog`).
- **دفتر کل مالی دقیق:** محاسبات عددی دقیق با `DecimalField`، تراکنش‌های اتمی درآمد و هزینه با تراز خودکار موجودی حساب‌ها، نگهداری امن شماره‌کارت‌ها به‌صورت ماسک‌شده (`•••• •••• •••• 7852`)، پشتیبانی از چند ارز (`IRT`، `IRR`، `USD`، `EUR`) و خروجی CSV سازگار با Excel.
- **رصدخانه اقلیمی باغ:** دریافت کش‌شده‌ی هواشناسی بر اساس مختصات هر باغ (همراه با حالت جایگزین آفلاین)، محاسبه درجه-روز رشد روزانه (`GDD`)، وضعیت ریسک سرمازدگی و توصیه هوشمند پنجره سم‌پاشی بر اساس سرعت باد.
- **لایه REST API استاندارد (`/api/v1/*`):** احراز هویت با توکن‌های هش‌شده `Bearer APIToken`، کلید سخت‌افزاری `X-Device-Key`، هدر `X-Farm-ID` برای انتخاب باغ و مستندات تعاملی Swagger در `/api/docs`.
- **پشتیبانی کامل از ۹ زبان و تایپوگرافی اصیل متن‌باز (SIL OFL 1.1):** فارسی (`fa`)، انگلیسی (`en`)، عربی (`ar`)، آلمانی (`de`)، فرانسوی (`fr`)، هلندی (`nl`)، چینی ساده‌شده (`zh-hans`)، ژاپنی (`ja`) و کره‌ای (`ko`) با فونت‌های محلی **امیری (`Amiri`)** و **پرستو (`Parastoo VF`)** برای فارسی، **امیری + میخک (`Mikhak VF`)** برای عربی (بدون وابستگی به CDN) و **`Cormorant Garamond` + `Source Sans 3`** برای زبان‌های لاتین.

## تصاویر محیط سامانه

نمایی از بخش‌های کلیدی **باغستان کلاسیک (Classic Orchard)** با تایپوگرافی اصیل فارسی و لاتین، پوسته شب، تله‌متری IoT و دستیار هوشمند کشاورزی:

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/dashboard-fa-rtl.png" alt="داشبورد مدیریتی فارسی راست‌به‌چپ" /><br />
      <strong>داشبورد اجرایی — فارسی (RTL) و دفتر کل مالی</strong><br />
      <sub>فونت محلی امیری و پرستو VF · شاخص‌های کلیدی چندباغی و نمودارهای تحلیلی</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/dashboard-en-dark.png" alt="داشبورد انگلیسی با پوسته شب باغستان" /><br />
      <strong>داشبورد اجرایی — انگلیسی (LTR) و پوسته «شب باغستان»</strong><br />
      <sub>فونت Cormorant Garamond و Source Sans 3 · چیدمان دوجهته آنی</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/iot-observatory-fa.png" alt="رصدخانه IoT و کشاورزی دقیق" /><br />
      <strong>رصدخانه IoT و کشاورزی دقیق (<code>/iot/</code>)</strong><br />
      <sub>شاخص‌های FAO-56 ET0/ETc، کسری فشار بخار (VPD)، منحنی رطوبت خاک و صف شیرهای هوشمند</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/ai-copilot-fa.png" alt="دستیار هوش مصنوعی عامل‌گرای باغبانی" /><br />
      <strong>دستیار عامل‌گرای باغبانی (<code>/copilot/</code>)</strong><br />
      <sub>ردپای ابزارهای ReAct و کارت تایید انسانی (HITL) پیش از اجرای عملیات میدانی</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/weather-qanat-fa.png" alt="رصدخانه اقلیمی با بنر قنات ایرانی" /><br />
      <strong>رصدخانه اقلیمی و هشدار سرمازدگی (<code>/weather/</code>)</strong><br />
      <sub>طراحی الهام‌گرفته از قنات ایران باستان · درجه-روز رشد (GDD) و پنجره ایمن سم‌پاشی</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/login-chaharbagh-fa.png" alt="درگاه ورود با معماری چهارباغ ایرانی" /><br />
      <strong>درگاه ورود با معماری چهارباغ ایرانی</strong><br />
      <sub>نگارگری باغ ایرانی با تایپوگرافی نسخ امیری و احراز هویت چندنقشی</sub>
    </td>
  </tr>
</table>

<details>
<summary><strong>پنل مدیریت جنگو با تایپوگرافی اصیل فارسی (Admin RTL)</strong></summary>
<br />
<p align="center">
  <img src="docs/screenshots/admin-heritage-fa.png" alt="پنل مدیریت جنگو با فونت‌های اصیل فارسی" width="90%" /><br />
  <sub>یکپارچگی کامل فونت‌های امیری و پرستو VF در بخش مدیریت جنگو با حذف مشکل فاصله‌گذاری حروف فارسی.</sub>
</p>
</details>

## اجرای سریع در محیط توسعه

**پیش‌نیازها:** Python 3.12+ *(فایل‌های ترجمه‌ی کامپایل‌شده `.mo` برای هر ۹ زبان داخل مخزن قرار دارند و بدون نیاز به نصب `gettext` بلافاصله فعال می‌شوند. نصب GNU `gettext` فقط در صورت ویرایش یا افزودن ترجمه جدید لازم است:)*
- **لینوکس (Ubuntu/Debian):** `sudo apt-get install gettext`
- **مک (macOS):** `brew install gettext`
- **ویندوز:** نصب نسخه ۶۴ بیتی static از [gettext & iconv for Windows](https://mlocati.github.io/articles/gettext-iconv-windows.html) یا دستور `winget install -e --id mlocati.gettext-iconv`.

### لینوکس و macOS (Bash / Zsh)
```bash
git clone https://github.com/mjavadzare/agriculture-dashboard.git
cd agriculture-dashboard

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py migrate
# اختیاری (فقط در صورت ویرایش فایل‌های .po): python manage.py compilemessages --ignore=.venv
python manage.py createsuperuser
python manage.py runserver
```

### ویندوز (PowerShell)
```powershell
git clone https://github.com/mjavadzare/agriculture-dashboard.git
cd agriculture-dashboard

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
# اگر PowerShell اجازه اجرای اسکریپت را نداد، یک بار دستور زیر را اجرا کنید:
# Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
$env:PYTHONUTF8 = "1"
python manage.py migrate
# اختیاری (فقط در صورت ویرایش فایل‌های .po): python manage.py compilemessages --ignore=.venv
python manage.py createsuperuser
python manage.py runserver
```

> **در Command Prompt ویندوز (`cmd.exe`):** به جای فعال‌سازی PowerShell از `.venv\Scripts\activate.bat`، به جای `Copy-Item` از `copy .env.example .env` و به جای تنظیم UTF-8 از `set PYTHONUTF8=1` استفاده کنید.

## اجرای با Docker Compose (PostgreSQL 16 + Redis 7 — لینوکس، مک و ویندوز)
در ویندوز با **Docker Desktop** (بدون نیاز به نصب جداگانه Python یا `gettext`):
```powershell
Copy-Item .env.example .env   # در لینوکس/مک: cp .env.example .env
docker compose up --build
```

## اجرای تست‌های خودکار
```bash
pytest -v
python manage.py check
python manage.py makemigrations --check --dry-run
```

## مستندات فنی کامل (انگلیسی)
- [معماری سیستم و ماتریس دسترسی‌ها (docs/architecture.md)](docs/architecture.md)
- [راهنمای IoT، کشاورزی دقیق FAO-56 و پل MQTT (docs/iot.md)](docs/iot.md)
- [راهنمای دستیار هوش مصنوعی عامل‌گرا و HITL (docs/agentic-ai.md)](docs/agentic-ai.md)
- [مرجع کامل REST API نسخه ۱ (docs/api.md)](docs/api.md)
- [راهنمای استقرار تجاری و Docker (docs/deployment.md)](docs/deployment.md)
- [راهنمای ۹ زبان و تایپوگرافی (docs/i18n.md)](docs/i18n.md)
- [راهنمای مشارکت (CONTRIBUTING.md)](CONTRIBUTING.md) و [سیاست امنیت (SECURITY.md)](SECURITY.md)
