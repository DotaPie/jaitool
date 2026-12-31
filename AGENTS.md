# AGENTS.md - how to work on JAI Tool

Design philosophy: **as simple as the problem, not one feature more.** Prefer the lower-complexity option.

Stack: Django 6.1 (server-rendered) + PostgreSQL 18 (JSONB custom fields, `pg_trgm` search), HTMX for
in-place swaps, Alpine.js (CSP build) for small client state, Leaflet, django-simple-history, Pillow,
segno + reportlab (QR labels), django-storages (S3 / Azure stores), django-axes + pyotp (sign-in),
gunicorn + WhiteNoise, Docker Compose. htmx, Alpine, Leaflet and jsQR are
vendored into `src/static/` by `dev-tools/vendor.sh`: no CDN, no npm, no build step. `app.css` and
`app.js` are hand-written.

---

## 1. Design rules

- **The code is the specification.** Open the nearest existing example and match it: same partial, same
  class names, same shape.
- **Read the comment above code before changing what it governs.**
- **Ask rather than invent** when no example fits and the choice is user-visible.
- **Unified look.** Reuse components and styles, no one-off variants. A new control copies the controls
  beside it; if a variant is missing, add a modifier on the neighbour's class (`.icon-btn.wide`).
- **A label and its control share one centre line:** the control must be a block child of its `.field`.
  Never fix it with label padding. Only a multi-row field start-aligns, label at the top.
- **Simple over back-compat.** Delete the old thing outright: no redirects, shims or aliases.
- **No orphans.** When a change removes or stops using something, grep for what only it used (helpers,
  imports, templates, CSS classes, URL names, settings, strings) and delete whatever has no other user.
  A name built at runtime counts as a use: `"col-" + key`, `state-{{ x }}`, `f"email/{name}.txt"`.
- **Raise a schema decision first** (a field, a stored value, a bookmarkable URL) before building on it.
- **At most one new migration per app per release.** If the app already has one that the latest release tag lacks
  (`git ls-tree --name-only <tag> src/<app>/migrations/`), add the change to it, a data change as `RunPython`, rather
  than making another file. A dev database that already ran it needs `migrate <app> <previous>`, then `migrate`.
- **Any earlier release's backup must restore** (it loads as it was, then migrates): test it after a schema change.
- **Name code after the screen word:** a field, choice value or route uses the word its column heading and
  form label show.
- **Import names:** a CSV column `name` is only ever the row's own record; one naming another record is
  `<entity>_name` (`customer_name`, `item_blueprint_name`). A template beside the records one is named after
  the record tab it fills, plus the tab's word for its kind when the tab adds several ("Add items - Shipping").
- **One action, one icon and name, everywhere:** change it in every place it appears (row, toolbar, `/m`).
- **Icons are Lucide (`icons/lucide/`), copied verbatim** from the release named in `THIRD-PARTY-NOTICES.md`:
  its inner SVG inside the file's `<svg>` wrapper. A brand logo comes from Octicons (`icons/octicons/`). Never
  draw or tweak an icon; any other source needs an entry in `THIRD-PARTY-NOTICES.md` first.
- **Flags come from flag-icons, copied the same way** (`flags/4x3/<country>.svg`), one `icons/flags/<language>.html`
  per language plus its `ss-ico-flag-<language>` template in `base.html`. English uses the US flag.
- **A pickable "none" in a dropdown is `-`**, plain text. Only a `PromptSelect` prompt greys the trigger.
  A switch's None stays worded and italic.
- **A popup's heading is its action**, named as the button that opened it ("Delete multiple"), with one
  short grey sentence right under it (`.modal-sub`): "Do you want to delete 3 items?". One row is named in
  the sentence; two or more are counted in it and all listed under it (`.modal-list`, which scrolls past five).
  A popup listing amounts to create or add counts and lists even one, since its list carries the amounts.
- **Tooltips, never `title`:** a control that shows no text (an icon button, a compacted toolbar button)
  gets its name on hover from its `aria-label`; a greyed-out one gets `data-why`, a short reason such as
  "Part of an assembly" or `can.edit_why` ("Needs Create/Edit permission on Items"). `data-tip` is a hint.
  An icon that marks a kind or a state (a status, an entity type, Locked, Unique), text beside it or not, is a
  `<span role="img" aria-label="...">`, which names it the same way. An icon on a button or a heading is not.
- **Keep a field editable** unless a change would leave data inconsistent; then refuse only that case, with a
  field error. **A field that must stay locked is text, never a greyed-out control:** the lock icon in its label
  (`<span class="label-ico" role="img" aria-label="Locked">` around `icons/lucide/lock.html`) and the value as
  `.field-text`, a link when it names a record. On `entity_form.html` a field the form disables gets this by itself.
- **No helper text unless asked:** no hints, subtitles, counts or notes beside a label, except a
  popup's sentence.
- **Every user-facing string ships in all supported languages (`settings.LANGUAGES`) in the same
  change.** Mark it (`{% trans %}`, `_()`), run the first two commands, fill every new and fuzzy entry
  in each `.po`, then restart `web`, which compiles them:
  ```bash
  docker compose exec -T -w /app/src web python manage.py makemessages -a --add-location=file --no-obsolete
  docker compose exec -T web sh -c 'for f in src/locale/*/LC_MESSAGES/django.po; do msgcat --width=120 -o "$f" "$f"; done'
  docker compose restart web
  ```

### 1.1 Comments

- Only when necessary: security, data loss, a silent failure, an order that matters, a weird parse, a
  value that looks arbitrary, code that looks pointless without it. Never narration, rationale or history.
- One `#` line (`//` in JS) directly above what it governs. No docstrings. No backticks.
- An import kept only for its side effect ends in `# noqa: F401`, under the usual one-line comment saying
  why (CI's ruff check fails on an unused import otherwise).
- Multi-line only inside a banner, one sentence per line. Every real .py file opens with one; a section
  heading is the same banner around one or two words:
  ```python
  # ---------------------------------------------------------------------------
  # Backup and restore of the database and the media store.
  # ---------------------------------------------------------------------------
  ```
- **None in templates or CSS.**

### 1.2 No inline JavaScript (CSP `script-src 'self'`)

- No inline `<script>`, no `on*=` attributes: the CSP blocks them without an error. Page data via
  `json_script`, behaviour in `app.js`.
- Alpine CSP build: expressions only read/assign state and call methods. No functions, `;`, `+=`, `if`,
  template literals, `new`, globals, DOM-property assignment or `x-html`. Anything more is a method, and
  every `x-data` factory is registered in `FACTORIES` at the end of `app.js`.
- A new third-party origin needs adding to `settings.CONTENT_SECURITY_POLICY`.

---

## 2. Run and verify

- Run everything in the container from the repo root; `exec` needs `-T` (no TTY):
  ```bash
  docker compose exec -T web python src/manage.py check
  ```
- App on :8000; `./src` is bind-mounted. `docker compose down -v` resets the DB.
- **Verify** with Django's test client piped into `manage.py shell`: `force_login` a superuser, assert on
  the status code and on what the change produced. Roll back writes with `transaction.atomic()` + a raised
  exception. It cannot run browser JS: say in one clause what was JS-only and unproven.
- **`psql` to look, `manage.py shell` to change.** Raw SQL skips history rows, `search_text` and image
  derivatives.

---

## 3. Map of the code

```
src/
  config/         settings.py, urls.py
  core/           app-agnostic infrastructure, one module per concern
  accounts/       User model, auth, permissions
  inventory/      the domain
  templates/      base.html, _sidebar.html, per-app dirs; partials are _underscored
  static/         css/app.css, js/app.js, vendored libs
  locale/         sk translations
storage/          media/ + backups/, bind-mounted under /app/storage
deploy-examples/  prod/docker/postgres-bundled, prod/docker/postgres-external, dev/docker: compose + .env.example each
dev-tools/        init-dev-linux-debian.sh (dev's compose and .env into the root, then up), vendor.sh
docs/             jaitool.com: the docs (Zensical, pages/) and home/; pages.yml publishes them on a release, never in the image,
                  each release's docs as a version of their own (mike, on the gh-pages branch)
```

- `core/models.py`: `BaseModel` (soft delete, history, audit columns), `SystemSettings`, `FieldSchema`,
  the image and custom-field mixins, `objects` / `all_objects`.
- `core/custom_fields.py`: everything about custom fields.
- `accounts/perms.py`: the permission grid. **Deny by default:** a new route needs a rule in
  `ROUTE_PREFIXES` or an entry in `OPEN_ROUTES`.
- `inventory/models.py`: a flat schema, no self-FKs.
- `inventory/columns.py`: every table's columns. `inventory/forms.py`: one form per entity + shared mixins.
- `inventory/views.py`: one large module, navigated by its region banners (grep `# ---`).
- `inventory/api.py`: the JSON API under `/api/v1/`. It runs the forms, import rows and actions of `views.py`, so a rule
  belongs there, never here; a new field or tab of a record is added here too, and in `docs/pages/api/reference.md`.
- `static/js/app.js`: every Alpine factory, delegated listener and helper.
