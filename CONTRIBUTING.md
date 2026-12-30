# Contributing to Classic Orchard

Thank you for your interest in contributing to **Classic Orchard**! Contributions that strengthen multi-tenant security, agronomic intelligence, localization quality, accessibility, or test coverage are warmly welcomed.

---

## Development Setup

### Linux / macOS

```bash
git clone https://github.com/mjavadzare/agriculture-dashboard.git
cd agriculture-dashboard

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env
python manage.py migrate
# Required only when modifying .po files: python manage.py compilemessages --ignore=.venv
python manage.py runserver
```

### Windows (PowerShell)

```powershell
git clone https://github.com/mjavadzare/agriculture-dashboard.git
cd agriculture-dashboard

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

Copy-Item .env.example .env
$env:PYTHONUTF8 = "1"
python manage.py migrate
# Required only when modifying .po files: python manage.py compilemessages --ignore=.venv
python manage.py runserver
```

> GNU `gettext` (`msgfmt`, `xgettext`) is required to extract and compile translation catalogs. On Windows, install the static build from [gettext & iconv for Windows](https://mlocati.github.io/articles/gettext-iconv-windows.html) or run `winget install -e --id mlocati.gettext-iconv`.

---

## Engineering Standards

1. **Strict Tenant Isolation**: Every new model or query touching orchard data must scope explicitly to `farm=active_farm` (web) or `farm` from `_resolve_api_tenant(request)` (API). Include a cross-tenant isolation test for every new feature.
2. **Exact Monetary Math**: Always use `DecimalField` / `Decimal` for financial quantities, budgets, wages, and yields — never `float`.
3. **Internationalization**: Wrap all user-facing Python strings in `gettext` / `gettext_lazy` and template strings in `{% trans %}` / `{% blocktrans %}` using English as the canonical `msgid`. Whenever you modify a `.po` catalog, recompile and commit its matching `locale/*/LC_MESSAGES/django.mo` binary so all 9 languages continue to work out of the box without requiring GNU `gettext` locally.
4. **Design System Consistency**: Follow the Heritage Botanical Vanilla CSS system in `statics/css/classic-orchard.css` using CSS logical properties so RTL and LTR render symmetrically without external CSS frameworks.
5. **No Personal or Hardcoded Tenant Defaults**: Keep all models, templates, and test fixtures globally generalized and white-label friendly.

---

## Pre-PR Verification Checklist

Before opening a pull request, ensure every check passes cleanly with zero warnings:

```bash
# 1. Compile and validate translation catalogs
for po in locale/*/LC_MESSAGES/django.po; do
  msgfmt --check --statistics -o /dev/null "$po"
done
python manage.py compilemessages --ignore=.venv

# 2. Run Django system checks and migration drift check
python manage.py check
python manage.py makemigrations --check --dry-run

# 3. Run the full automated test suite
pytest -v
```

---

## Commit Message Convention

We follow [Conventional Commits](https://www.conventionalcommits.org/):

- `feat(scope):` New user-facing or API capability
- `fix(scope):` Bug or security fix
- `refactor(scope):` Structural improvement with no breaking behavior change
- `docs(scope):` Documentation updates
- `test(scope):` Automated tests
- `chore(scope):` Tooling, dependency, Docker, or CI maintenance

Keep commits small, atomic, and focused on a single logical change.
