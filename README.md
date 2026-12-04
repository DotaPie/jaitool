<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="logo/jai-tool-logo-on-dark.svg">
    <img src="logo/jai-tool-logo-on-light.svg" alt="JAI Tool" width="420">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/DotaPie/jaitool/releases/latest"><img src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.github.com%2Frepos%2FDotaPie%2Fjaitool%2Freleases%2Flatest&query=%24.tag_name&label=release&color=orange" alt="Latest release"></a>
  <a href="https://github.com/DotaPie/jaitool/releases/latest"><img src="https://img.shields.io/github/release-date/DotaPie/jaitool" alt="Release date"></a>
  <a href="https://github.com/DotaPie/jaitool/actions/workflows/build.yml"><img src="https://img.shields.io/github/actions/workflow/status/DotaPie/jaitool/build.yml?branch=dev&label=dev%20build" alt="dev build"></a>
  <a href="https://github.com/DotaPie/jaitool/pkgs/container/jaitool"><img src="https://img.shields.io/badge/image-ghcr.io%2Fdotapie%2Fjaitool-2496ED?logo=docker&logoColor=white" alt="Docker image"></a>
  <img src="https://img.shields.io/badge/platforms-amd64%20%7C%20arm64-lightgrey" alt="Platforms: amd64, arm64">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Elastic%202.0-blue" alt="License: Elastic 2.0"></a>
  <a href="https://ko-fi.com/dotapie"><img src="https://img.shields.io/badge/Ko--fi-support-FF5E5B?logo=ko-fi&logoColor=white" alt="Support on Ko-fi"></a>
</p>

<p align="center">
  <strong>🔗 <a href="https://jaitool.com">https://jaitool.com</a></strong> ·
  <a href="https://jaitool.com/documentation/">Documentation</a> ·
  <a href="https://jaitool.com/demo/">Demo</a>
</p>

<p align="center">
  <a href="https://github.com/DotaPie/jaitool"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DotaPie/jaitool-web/main/readme/github-mark-on-dark.svg"><img src="https://raw.githubusercontent.com/DotaPie/jaitool-web/main/readme/github-mark-on-light.svg" alt="" width="14" height="14"></picture> App repo</a> ·
  <a href="https://github.com/DotaPie/jaitool-web"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DotaPie/jaitool-web/main/readme/github-mark-on-dark.svg"><img src="https://raw.githubusercontent.com/DotaPie/jaitool-web/main/readme/github-mark-on-light.svg" alt="" width="14" height="14"></picture> Web repo</a> ·
  <a href="https://github.com/DotaPie/jaitool-demo"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DotaPie/jaitool-web/main/readme/github-mark-on-dark.svg"><img src="https://raw.githubusercontent.com/DotaPie/jaitool-web/main/readme/github-mark-on-light.svg" alt="" width="14" height="14"></picture> Demo repo</a>
</p>

JustAnotherInventoryTool (JAI Tool) is a simple, self-hosted inventory app for small teams.
Plenty of features without the complexity of ERP software.

**Why does it exist?**
I used [Snipe-IT](https://github.com/grokability/snipe-it), [InvenTree](https://github.com/inventree/InvenTree)
and a bit of [ERPNext](https://github.com/frappe/erpnext) before.
ERPNext was too complicated for everyday use, and Snipe-IT and InvenTree were easier but missed features I needed.
So I started tinkering: the plan was to build it in a week, then use it in my day-to-day work, at least as a pilot.
It took four months instead, and I learned a TON of new stuff along the way.
The focus stays on simplicity, without giving up the features a small team needs.

JAI Tool is still in beta while I pilot it in my own day-to-day work; 1.0.0 will be the first stable release.

## Features

- **Individual items**: every unit tracked on its own, at a location, with a person or in an assembly
- **Lot items**: stock counted by quantity
- **Item blueprints**: the catalog behind every item, with suppliers, price tiers and a minimum stock level
- **Assemblies**: built from a blueprint's bill of materials, with missing materials, build status and cost
- **Order lists**: what to buy, by supplier, for minimum stock and for assemblies
- **Invoices**: incoming stock, with payment and delivery status
- **Maintenance** of assemblies and items, by your team or a partner
- **Categories, partners, locations** and **customers**
- **QR labels**: designed once, printed as PDF, scanned with a phone's camera
- **A limited phone view**, mainly for quickly pairing existing stock with assemblies and invoices
- **Custom fields**, photo galleries, file attachments, CSV import and export
- **History** of every change, and deleted records you can restore
- **Users** with roles, per-area permissions and two-factor sign-in
- **Backups**: automatic and encrypted, restored from the app
- **Supported languages**: English and Slovak, the ones whose translations I could verify while using the app

## Documentation

**🔗 [https://jaitool.com/documentation](https://jaitool.com/documentation)**

## Demo

**🔗 [https://jaitool.com/demo](https://jaitool.com/demo)**

## Quickstart

You need Docker with the Compose plugin. The image runs on amd64 and arm64.

1. Pick an example in [deploy-examples/prod/docker](deploy-examples/prod/docker):
   - `postgres-bundled`: Postgres runs next to the app
   - `postgres-external`: the app uses a Postgres 18 server you already have
2. Copy its `docker-compose.yml` and `.env.example` to your server, and rename `.env.example` to `.env`.
3. Replace every `change-me` in `.env`; the comment above each value says what it needs. You may use the bundled
   keygen to generate all secrets at once:
   ```bash
   docker run --rm ghcr.io/dotapie/jaitool keygen
   ```
4. Start it with the command below, then open `PUBLIC_URL`. The setup wizard asks for `SETUP_TOKEN` from `.env`
   and creates the first admin.
   ```bash
   docker compose up -d
   ```
5. **HTTPS:** phones need it for the camera scanner. Either set `HTTPS_ENABLED=true` and put `fullchain.pem` and
   `privkey.pem` into `certs/`, or run JAI Tool behind a reverse proxy and set `TRUSTED_PROXY` to its address.

## Development

On Ubuntu or Debian (WSL2 supported):

1. Clone the repo:
   ```bash
   git clone https://github.com/DotaPie/jaitool.git && cd jaitool
   ```
2. Run the init script. It installs Docker if it is missing, copies the
   [dev compose file and settings](deploy-examples/dev/docker) into the repo root with fresh secrets, builds the
   image and starts the stack. It is safe to run again at any time: it refreshes `docker-compose.yml` and leaves an
   existing `.env` alone.
   ```bash
   bash dev-tools/init-dev-linux-debian.sh
   ```
3. Open http://localhost:8000 and use `SETUP_TOKEN` from `.env`.
4. `./src` is mounted into the container: templates, CSS and JS show their changes right away. Python changes need
   a restart:
   ```bash
   docker compose restart web
   ```
5. Run the tests with:
   ```bash
   docker compose exec -T -w /app/src web python manage.py test
   ```

## Conventions

The project's conventions are in [AGENTS.md](AGENTS.md).

## Security

Report a vulnerability as described in [SECURITY.md](SECURITY.md), not in a public issue.

## License

[Elastic License 2.0](LICENSE): you may use, modify and self-host JAI Tool, but not offer it to others as a hosted
or managed service.
