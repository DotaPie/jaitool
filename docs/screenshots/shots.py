# ---------------------------------------------------------------------------
# The docs' screenshots, each a page of the demo data cropped to what its docs page talks about.
# Run by shoot.sh inside the Playwright image, twice: with --setup on the empty app, then on the demo data.
# Names on the command line retake only those shots.
# The record ids are the demo backup's: after replacing it, check that every shot still shows what its name says.
# A shot whose page or control is missing is reported and skipped, so one changed screen never stops the rest.
# ---------------------------------------------------------------------------
import os
import sys

from playwright.sync_api import sync_playwright

BASE = "http://web:8000"
OUT = "/out"
EMAIL = os.environ["SHOT_EMAIL"]
PASSWORD = os.environ["SHOT_PASSWORD"]

# Lists get the room their columns need; record pages are narrower, so their centred card fills the picture.
WIDE = {"width": 1440, "height": 900}
NARROW = {"width": 1180, "height": 820}
PHONE = {"width": 390, "height": 844}


def click(text):
    def act(page):
        page.locator("button, a", has_text=text).first.click()
        page.wait_for_timeout(500)
    return act


def tick_rows(n):
    def act(page):
        boxes = page.locator("#table-region tbody input[type=checkbox]")
        for i in range(n):
            boxes.nth(i).check()
    return act


def press(selector):
    def act(page):
        page.locator(selector).first.click()
        page.wait_for_timeout(500)
    return act


# Typed key by key: the table search reacts to keyup, which fill() never sends.
def search(text):
    def act(page):
        page.locator("input.table-filter").first.press_sequentially(text, delay=40)
        page.wait_for_timeout(800)
        page.wait_for_load_state("networkidle")
    return act


# A native select set by its option's text, as picking it in the searchable dropdown would.
def choose(name, label):
    def act(page):
        page.locator(f"select[name={name}]").evaluate(
            """(s, label) => {
              s.value = [...s.options].find(o => o.textContent.trim() === label).value;
              s.dispatchEvent(new Event("change", {bubbles: true}));
            }""", label)
    return act


def add_amount(row_text, amount):
    def act(page):
        row = page.locator("tr", has_text=row_text).first
        row.locator("input[placeholder=Amount]").fill(amount)
        row.locator("button").last.click()
        page.wait_for_timeout(500)
    return act


def then(*acts):
    def act(page):
        for a in acts:
            a(page)
    return act


# name, path, viewport, what to crop: main (the page without the sidebar), window, or a CSS selector.
SHOTS = [
    ("app", "/inventory/items/individual/", WIDE, "window", None),
    ("overview", "/", WIDE, "main", None),
    ("overview-attention", "/", WIDE, "main", click("Attention")),
    ("overview-ongoing", "/", WIDE, "main", click("Ongoing")),
    ("overview-history", "/", WIDE, "main", click("History")),

    ("items-individual", "/inventory/items/individual/", WIDE, "main", None),
    ("items-lots", "/inventory/items/lots/", WIDE, "main", None),
    ("item","/inventory/items/1/", NARROW, "main", None),
    ("item-new", "/inventory/items/individual/new/", NARROW, "main", None),
    ("item-lot-new", "/inventory/items/lots/new/", NARROW, "main", None),
    ("item-maintenance", "/inventory/items/1/maintenance/", WIDE, "main", None),
    ("item-blueprints-individual", "/inventory/item-blueprints/individual/", WIDE, "main", None),
    ("item-blueprints-lots", "/inventory/item-blueprints/lots/", WIDE, "main", None),
    ("item-blueprint", "/inventory/item-blueprints/1/", NARROW, "main", None),
    ("item-blueprint-new", "/inventory/item-blueprints/new/", NARROW, "main", None),
    ("item-blueprint-suppliers", "/inventory/item-blueprints/1/suppliers/", WIDE, "main", None),
    ("item-blueprint-custom-fields", "/inventory/item-blueprints/1/custom-fields/", NARROW, "main", None),
    ("order-list", "/inventory/order-list/", WIDE, "main", None),

    ("assemblies", "/inventory/assemblies/", WIDE, "main", None),
    ("assembly", "/inventory/assemblies/1/", NARROW, "main", None),
    ("assembly-new", "/inventory/assemblies/new/", NARROW, "main", None),
    ("assembly-items-missing", "/inventory/assemblies/13/items/", WIDE, "main", None),
    ("assembly-create-confirm", "/inventory/assemblies/new/", WIDE, ".modal-card:visible",
     then(choose("blueprint", "Radio Gateway GW-1"), click("Save"))),
    ("assembly-blueprints", "/inventory/assembly-blueprints/", WIDE, "main", None),
    ("assembly-blueprint", "/inventory/assembly-blueprints/1/", NARROW, "main", None),
    ("assembly-blueprint-items", "/inventory/assembly-blueprints/1/items/", WIDE, "main", None),
    ("assembly-blueprint-bom", "/inventory/assembly-blueprints/1/bom/", WIDE, "main", None),

    ("invoices", "/inventory/invoices/", WIDE, "main", None),
    ("invoice", "/inventory/invoices/1/", NARROW, "main", None),
    ("invoice-new", "/inventory/invoices/new/", NARROW, "main", None),
    ("invoice-lines", "/inventory/invoices/1/lines/", WIDE, "main", None),
    ("invoice-sale", "/inventory/invoices/15/", NARROW, "main", None),
    ("invoice-sale-lines", "/inventory/invoices/16/lines/", WIDE, "main", None),
    ("invoice-create-confirm", "/inventory/invoices/14/lines/", WIDE, "#row-delete-modal .modal-card",
     then(search("GNSS"), add_amount("GNSS receiver module", "2"))),

    ("maintenance", "/inventory/maintenance/", WIDE, "main", None),
    ("maintenance-record", "/inventory/maintenance/1/", NARROW, "main", None),
    ("maintenance-new", "/inventory/maintenance/new/", NARROW, "main", None),
    ("maintenance-checklist", "/inventory/maintenance/1/checklist/", WIDE, "main", None),

    ("categories", "/inventory/categories/", WIDE, "main", None),
    ("partners", "/inventory/partners/", WIDE, "main", None),
    ("partner", "/inventory/partners/8/", NARROW, "main", None),
    ("locations", "/inventory/locations/", WIDE, "main", None),
    ("location-stock", "/inventory/locations/1/stock/", WIDE, "main", None),
    ("location-map", "/inventory/locations/1/map/", WIDE, "main", None),

    ("users", "/inventory/users/", WIDE, "main", None),
    ("user-new", "/inventory/users/new/", NARROW, "main", None),
    ("user-permissions", "/inventory/users/2/permissions/", NARROW, "main", None),
    ("user-actions", "/inventory/users/2/actions/", NARROW, "main", None),
    ("trash", "/inventory/trash/", WIDE, "main", None),
    ("label-design", "/label-design/", WIDE, "main", None),
    ("system-settings", "/system-settings/", NARROW, "main", None),
    ("system-settings-alerts", "/system-settings/?tab=alerts", WIDE, "main", None),
    ("backups", "/system-settings/backups/", WIDE, "main", None),
    ("backup-restore", "/system-settings/backups/", WIDE, "#backup-restore-modal .modal-card",
     then(press("button[data-backup-dialog=backup-restore]"), press("#backup-restore-arm"))),
    ("profile", "/profile/", NARROW, "main", None),

    ("record-history", "/inventory/assemblies/1/history/", WIDE, "main", None),
    ("record-gallery", "/inventory/assemblies/1/gallery/", WIDE, "main", None),
    ("record-files", "/inventory/assemblies/1/files/", WIDE, "main", None),
    ("custom-fields", "/inventory/custom-fields/category/", NARROW, "main", None),

    ("table-columns", "/inventory/items/individual/", WIDE, ".table-controls .dropdown-panel:visible",
     click("Show columns")),
    ("table-filter", "/inventory/items/individual/", WIDE, ".table-controls .dropdown-panel:visible",
     click("Filter rows")),
    ("table-import", "/inventory/items/individual/", WIDE, "#tree-modal .modal-card", click("Import")),
    ("table-edit-multiple", "/inventory/items/individual/", WIDE, ".modal-card:visible",
     then(tick_rows(3), click("Edit multiple"))),
    ("table-assign-multiple", "/inventory/items/individual/", WIDE, ".modal-card:visible",
     then(tick_rows(3), click("Assign multiple"))),
    ("labels-print", "/inventory/items/individual/", WIDE, ".modal-card:visible",
     then(tick_rows(3), click("Generate labels"))),
]

PHONE_SHOTS = [
    ("phone-home", "/m/"),
    ("phone-item", "/m/items/1/"),
    ("phone-assign", "/m/assemblies/1/assign/"),
    ("phone-invoice", "/m/invoices/1/"),
]

SIGNED_OUT = [
    ("login", "/login/"),
]

# Taken before the demo data goes in, while the app still waits for its first-run setup.
# The wizard always draws itself in a light theme, so these get SHOT_THEME put on by hand.
SETUP_SHOTS = [
    ("setup-general", "/setup/general/"),
]


# The page without the sidebar, down to its lowest visible element: main itself is at least a window tall.
MAIN_CLIP = """main => {
  const box = main.getBoundingClientRect();
  let bottom = box.top;
  for (const el of main.querySelectorAll("*")) {
    const r = el.getBoundingClientRect();
    if (r.width && r.height) bottom = Math.max(bottom, r.bottom);
  }
  return {x: box.left + scrollX, y: box.top + scrollY, width: box.width,
          height: Math.min(box.height, bottom - box.top + 24)};
}"""


def sign_in(page, path):
    page.goto(BASE + path)
    page.fill("#id_username", EMAIL)
    page.fill("#id_password", PASSWORD)
    page.click("button[type=submit]")
    page.wait_for_load_state("networkidle")


def save(page, name, path, crop, act=None):
    try:
        page.goto(BASE + path, wait_until="networkidle")
        if act:
            act(page)
            page.wait_for_load_state("networkidle")
        page.wait_for_timeout(300)
        file = f"{OUT}/{name}.png"
        if crop == "window":
            page.screenshot(path=file)
        elif crop == "page":
            page.screenshot(path=file, full_page=True)
        elif crop == "main":
            page.screenshot(path=file, full_page=True,
                            clip=page.locator("main.content-main").evaluate(MAIN_CLIP))
        else:
            page.locator(crop).first.screenshot(path=file)
        print("shot", name, flush=True)
        return True
    except Exception as exc:
        print("FAILED", name, path, str(exc).splitlines()[0], file=sys.stderr, flush=True)
        return False


def own_theme(page):
    page.evaluate("t => document.documentElement.setAttribute('data-theme', t)", os.environ["SHOT_THEME"])
    page.wait_for_timeout(300)


# Through the token and first-admin steps, so the setup step's own page opens.
def through_setup(page):
    page.goto(BASE + "/setup/")
    page.fill("#setup-token", os.environ["SETUP_TOKEN"])
    page.click("button[type=submit]")
    page.wait_for_load_state("networkidle")
    for field, value in [("email", "admin@example.com"), ("first_name", "Morgan"), ("last_name", "Hale"),
                         ("password", PASSWORD), ("password2", PASSWORD)]:
        page.fill(f"input[name={field}]", value)
    page.click("button[type=submit]")
    page.wait_for_load_state("networkidle")


def main():
    setup_phase = sys.argv[1:2] == ["--setup"]
    wanted = set(sys.argv[2:] if setup_phase else sys.argv[1:])
    known = {s[0] for s in SHOTS + PHONE_SHOTS + SIGNED_OUT + SETUP_SHOTS}
    unknown = wanted - known
    if unknown:
        sys.exit("No such shot: " + ", ".join(sorted(unknown)))

    def picked(name):
        return not wanted or name in wanted

    failed = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        if setup_phase:
            if any(picked(name) for name, _path in SETUP_SHOTS):
                page = browser.new_context(viewport=NARROW, locale="en-US").new_page()
                through_setup(page)
                for name, path in SETUP_SHOTS:
                    if picked(name):
                        failed += not save(page, name, path, "page", own_theme)
            browser.close()
            sys.exit(f"{failed} shot(s) failed." if failed else 0)

        desk = browser.new_context(viewport=WIDE, locale="en-US")
        page = desk.new_page()
        sign_in(page, "/login/")
        for name, path, size, crop, act in SHOTS:
            if picked(name):
                page.set_viewport_size(size)
                failed += not save(page, name, path, crop, act)

        phone = browser.new_context(viewport=PHONE, device_scale_factor=2, is_mobile=True, has_touch=True,
                                    locale="en-US")
        ppage = phone.new_page()
        sign_in(ppage, "/m/login/")
        for name, path in PHONE_SHOTS:
            if picked(name):
                failed += not save(ppage, name, path, "window")

        # After signing out in the same browser, which then remembers the user's theme for the sign-in page.
        if any(picked(name) for name, _path in SIGNED_OUT):
            page.set_viewport_size(NARROW)
            page.goto(BASE + "/")
            page.locator("form[action$='/logout/']").evaluate("f => f.submit()")
            page.wait_for_load_state("networkidle")
            for name, path in SIGNED_OUT:
                if picked(name):
                    failed += not save(page, name, path, ".auth-card")
        browser.close()
    if failed:
        sys.exit(f"{failed} shot(s) failed.")


main()
