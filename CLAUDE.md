# CLAUDE.md - how to work on JAI Tool

Design philosophy: **as simple as the problem, not one feature more.** Prefer the lower-complexity option.

Stack: Django 6.1 (server-rendered) + PostgreSQL 16 (JSONB custom fields, `pg_trgm` search), HTMX for
in-place swaps, Alpine.js (CSP build) for small client state, Leaflet, django-simple-history, Pillow,
segno + reportlab (QR labels), django-storages (S3 / Azure stores), django-axes + pyotp (sign-in),
gunicorn + WhiteNoise, Docker Compose. htmx, Alpine, Leaflet and jsQR are
vendored into `src/static/` by `dev-tools/vendor.sh`: no CDN, no npm, no build step. `app.css` and
`app.js` are hand-written.

---

## 1. Autonomy and safety

- Work autonomously on routine development inside the repo: inspect, run, create, edit, delete task files.
- **Never without explicit intent:** destructive ops outside the repo, broad recursive deletes, deleting
  user data, host permissions or credentials, destructive git, prod deploys, secrets or external systems.
- Delete with explicit resolved paths, never variables or broad globs.
- **Never write to this file or any project doc unless the user asks.** Say what you did in the reply.
- **No auto-memory.** Propose exact CLAUDE.md lines in the reply instead; write them only on a yes.
- Work with git only when the user asks for it.

---

## 2. Design rules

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
- **Name code after the screen word:** a field, choice value or route uses the word its column heading and
  form label show.
- **One action, one icon and name, everywhere:** change it in every place it appears (row, toolbar, `/m`).
- **Icons are Lucide, copied verbatim** from the release named in `THIRD-PARTY-NOTICES.md`: its inner SVG
  inside the file's `<svg>` wrapper. A brand logo comes from Octicons. Never draw or tweak an icon; any other
  source needs an entry in `THIRD-PARTY-NOTICES.md` first.
- **Flags come from flag-icons, copied the same way** (`flags/4x3/<country>.svg`), one `icons/flag_<language>.html`
  per language plus its `ss-ico-flag-<language>` template in `base.html`. English uses the US flag.
- **A pickable "none" in a dropdown is `-`**, plain text. Only a `PromptSelect` prompt greys the trigger.
  A switch's None stays worded and italic.
- **A popup lists at most 5 things**, then one `...` line (`_POPUP_SHOWN` / `POPUP_SHOWN`).
- **No helper text unless asked:** no hints, subtitles, counts or notes beside a label.
- **Every user-facing string ships in all supported languages (`settings.LANGUAGES`) in the same
  change.** Mark it (`{% trans %}`, `_()`), run the first two commands, fill every new and fuzzy entry
  in each `.po`, then restart `web`, which compiles them:
  ```bash
  docker compose exec -T -w /app/src web python manage.py makemessages -a --add-location=file --no-obsolete
  docker compose exec -T web sh -c 'for f in src/locale/*/LC_MESSAGES/django.po; do msgcat --width=120 -o "$f" "$f"; done'
  docker compose restart web
  ```

### 2.1 Comments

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

### 2.2 No inline JavaScript (CSP `script-src 'self'`)

- No inline `<script>`, no `on*=` attributes. Page data via `json_script`; behaviour in `app.js`.
- Wire events with a `data-` attribute + one delegated listener in `app.js`, or an Alpine `@event`.
- Alpine CSP build: expressions only read/assign state and call methods. No functions, `;`, `+=`, `if`,
  template literals, `new`, globals, DOM-property assignment or `x-html`. Anything more is a method.
- Every `x-data` factory is registered in `FACTORIES` at the end of `app.js`.
- A new third-party origin needs adding to `settings.CONTENT_SECURITY_POLICY`.

---

## 3. Run and verify

- Run everything in the container from the repo root; `exec` needs `-T` (no TTY):
  ```bash
  docker compose exec -T web python src/manage.py check
  ```
- On Windows with Docker inside WSL, prefix it: `wsl -e bash -lc "<command>"` (WSL starts in the current
  directory). Anything non-trivial goes in a `.sh` file run that way.
- App on :8000; `./src` is bind-mounted. `docker compose down -v` resets the DB.
- **Verify** with Django's test client piped into `manage.py shell`: `force_login` a superuser, assert on
  the status code and on what the change produced. Roll back writes with `transaction.atomic()` + a raised
  exception. It cannot run browser JS: say in one clause what was JS-only and unproven.
- **`psql` to look, `manage.py shell` to change.** Raw SQL skips history rows, `search_text` and image
  derivatives.

---

## 4. Map of the code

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
deploy-examples/  prod/postgres-bundled, prod/postgres-external, dev: a docker-compose.yml + .env.example each
dev-tools/        init-dev-linux-debian.sh (dev's compose and .env into the root, then up), vendor.sh
```

- `core/models.py`: `BaseModel` (soft delete, history, audit columns), `SystemSettings`, `FieldSchema`,
  the image and custom-field mixins, `objects` / `all_objects`.
- `core/custom_fields.py`: everything about custom fields.
- `accounts/perms.py`: the permission grid. **Deny by default:** a new route needs a rule in
  `ROUTE_PREFIXES` or an entry in `OPEN_ROUTES`.
- `inventory/models.py`: a flat schema, no self-FKs.
- `inventory/columns.py`: every table's columns. `inventory/forms.py`: one form per entity + shared mixins.
- `inventory/views.py`: one large module, navigated by its region banners (grep `# ---`).
- `static/js/app.js`: every Alpine factory, delegated listener and helper.
