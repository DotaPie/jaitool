---
icon: app/lucide/settings
status: admin
---

# System settings

System settings hold the choices that apply to the whole installation and to everyone: formats, sign-in security, automatic backups and cleanup, email and the Overview's events.
Open it from **System settings** in the sidebar.

!!! note "Admin only"
    Only admins see **System settings** in the sidebar.

[![System settings, General tab](assets/screenshots/system-settings.png)](assets/screenshots/system-settings.png)

The first-run [setup wizard](setup.md) asks for most of these; this page is where you change them later.

## Saving { #saving }

The page has six tabs: **General**, **Security**, **Backups**, **Automatic cleanup**, **Email** and **Attention & Ongoing**.
Change the fields on a tab, then click **Save**.
**Discard changes** throws away everything not yet saved.
Switching to another tab with unsaved changes asks first, as leaving the page does (see [Unsaved changes](basics/records.md#unsaved)).

A toast says "Settings saved", or "Nothing changed" if no value moved.
If a field is wrong, the toast says "Check the form" and the form shows the error under the field.
Changes apply at once, with no restart.

## Schedules { #schedule }

Automatic backups, automatic cleanup and the summary email each run on a schedule.
Their **Schedule** field shows it as text, such as "Every day at 03:00" or "Every Mon, Thu at 07:00".
Click it to change it:

| Field | What it does |
|---|---|
| **Repeat** | **Run on** picked weekdays, or **Run every** so many days, weeks or months. |
| **On days*** | With **Run on**: tick one or more weekdays. Ticking all seven reads "Every day". |
| **Run every*** | With **Run every**: a number from 1 to 365 and **day(s)**, **week(s)** or **month(s)**, counted from the last run. |
| **Time*** | The time of day it runs, in the **Time zone** set on the **General** tab. |

**Save** in the dialog only closes it; click **Save** on the page to store the schedule.
**Cancel** puts back what the dialog showed when you opened it.

A job runs at most once a day.
The jobs are run by a scheduler inside the app that checks every minute; if it stops, the Overview shows a **Scheduler not running** event (see [Attention & Ongoing](#attention-ongoing)).

## General { #general }

| Field | What it does |
|---|---|
| **Time zone** | The zone every date and time is shown in, and the schedules run in. Searchable, with each zone's current offset from UTC. |
| **Date format** | How dates are shown and typed, CSV imports included: 2026-12-31 (default), 2026-31-12, 31.12.2026, 31/12/2026, 12.31.2026, 12/31/2026 or 31 Dec 2026. |
| **Time format** | 14:30 (default), 14:30:15, 2:30 PM or 2:30:15 PM. |
| **Decimal separator** | 0.5 (default) or 0,5: how decimal numbers are shown. |
| **Unit system** | Metric (default) or Imperial: which units a lot blueprint's **Unit** offers. Switching converts nothing. See [Units of measure](inventory/items/index.md#units). |
| **Price decimals** | 1, 1.1, 1.12 (default), 1.123 or 1.1234: how many decimals prices have. Prices are rounded half up to it. |
| **Currency symbol*** | Shown with every price. Up to 8 characters. Default €. |
| **Default VAT rate (%)** | From 0 to 100. Default 23. Filled in when you add a VAT line to an invoice. |
| **Warehouse location for new items** | Required, warehouse locations only. New items start there unless you pick another location, and it is listed first in location pickers. Items also go there when their place is gone, such as when the [user](inventory/users.md#delete) they were assigned to is deleted. It can't be deleted while it is chosen here. |
| **Enable location maps** | On by default. Shows each location's **Map** tab and the **Map** button in the Locations list; off, both are gone. |
| **Enable update check** | On by default. Asks GitHub for the newest JAI Tool release, so the Overview can show **Update available**. Off, nothing is fetched. |

## Security { #security }

| Field | What it does |
|---|---|
| **Limit QR sign-in session** | Off by default. Off, a phone signed in with [Open on phone](phone.md#open-on-phone) stays signed in as with **Remember me**. On, it is signed out after a fixed time. |
| **Sign out after*** | With the limit on: from 1 to 365 **hours** or **days**. Default 24 hours. The time runs from the QR sign-in; using the phone does not extend it. |
| **Two-factor authentication** | **Off** (default), **Optional** or **Required**. See below. |
| **Enable API** | Off by default. On, everyone can create [API tokens](profile.md#api-tokens) in their User settings, and programs holding one can use the [API](api/index.md). Switching it off stops every token at once; they work again when it is back on. |

Two-factor authentication asks for a six-digit code from an authenticator app after the password.

- **Off**: nobody is asked for a code.
  Authenticators people already set up are kept, and count again if you switch back to **Optional**.
- **Optional**: each person can add it, or remove it, under **Security** in their [User settings](profile.md#two-factor).
  Those who added it are asked for a code at every sign-in.
- **Required**: everyone is asked for a code.
  Anyone who has not set it up does so at their next sign-in, by scanning the QR code shown there with an authenticator app.
  Nobody can remove their own.
  Saving the switch to **Required** signs everyone else out, phones included, so every next sign-in asks for a code; you stay signed in.

Each code works once, and wrong codes count toward the sign-in [lockout](inventory/users.md#unlock) like wrong passwords.
An admin can remove a person's authenticator on the [Actions](inventory/users.md#two-factor-remove) tab of their account.
Signing a phone in with [Open on phone](phone.md#open-on-phone) asks for no code: the QR code comes from a session that is already signed in.

## Backups { #backups }

| Field | What it does |
|---|---|
| **Enable automatic backups** | On by default. |
| **Schedule*** | When automatic backups run. Default every day at 03:00. See [Schedules](#schedule). |
| **Max automatic backups*** | From 1 to 1000. Default 30. How many automatic backups to keep. |

When you switch automatic backups on and no backup exists yet, the first one is taken within a minute; otherwise the first one runs at the next scheduled time.
After each automatic backup, the oldest automatic backups beyond **Max automatic backups** are deleted.
Only automatic backups count: manual, uploaded, restore point and before-migration backups are never deleted this way.

The backups themselves are on the [Backup & Restore](system-settings/backups.md) page.

## Automatic cleanup { #cleanup }

| Field | What it does |
|---|---|
| **Schedule*** | When cleanup runs, whether **Purge deleted items** is on or off. Default every day at 03:00. See [Schedules](#schedule). |
| **Purge deleted items** | On by default. Turns on removing deleted records; unused files are cleaned up either way. |
| **Purge after*** | From 1 to 365 **days**, **weeks** or **months**. Default 30 days. |

Each run removes for good every record that was deleted longer ago than **Purge after**, together with its gallery pictures and files; until then it can be brought back in [Restore deleted](inventory/trash.md).
A deleted record that a live record still points to is kept until nothing does.
The run also deletes every file in the media folder that no record uses and that is more than an hour old, files put there by hand included.
Cleanup never runs while a backup or restore is running; it waits for it to finish.

With cleanup off, deleted records stay in Restore deleted until someone restores them, and each run only deletes unused uploaded files.

## Email { #email }

JAI Tool sends email through your own mail server (SMTP).
It sends three kinds:

- The set password link for a [new account](inventory/users.md#password).
- The **Forgot password?** link from the sign-in page, which appears only while email is on.
- The summary email: each subscriber's Overview **Attention** cards, on a schedule.

| Field | What it does |
|---|---|
| **Enable email** | Off by default. Off, nothing is sent, and the fields below are folded away. |
| **Schedule*** | When the summary email goes out. Default every day at 07:00. See [Schedules](#schedule). |
| **SMTP host*** | Your mail server's address. |
| **SMTP port*** | From 1 to 65535. |
| **Security** | **SSL/TLS** (default), **STARTTLS**, or **-** for none. Use what your mail provider asks for with that port. |
| **Username** | The mail server login, if it needs one. Leaving it empty also clears the password. |
| **Password** | Never shown back: dots mean one is saved, and leaving the box empty keeps it. If you change **SMTP host**, type the password again: "Enter the password again for the new host." |
| **From address*** | The sender address. Emails come from "JAI Tool" at this address. |
| **Send email** | **Test email** and **Summary**; see below. |

**Test email** opens **Send test email**: pick a user in **Send to** (you, by default) and click **Send**.
It uses the values typed on the page, even unsaved ones, and saves nothing.
The toast says "Test email sent to *address*", or "Test email failed:" with a short reason such as "wrong username or password" or "host not found".
With **SMTP host**, **SMTP port** or **From address** still empty it says "Email provider not configured"; another wrong field is named, such as "From address: Enter a valid email address."

**Summary** opens **Send summary**, to send the real summary now instead of waiting for the schedule.
Pick one subscriber in **Send to**, or switch on **Everyone with summary on**.
The next scheduled summary still goes out.
**Summary** is greyed out while nobody has the summary switched on.

The summary goes only to active accounts that switched on **Enable email summary** in their [User settings](profile.md#email-summary).
Each person gets the Attention cards they would see on the Overview, minus the events they muted, in their own language.
Someone with nothing to report gets no email.

## Attention & Ongoing { #attention-ongoing }

This tab sets where each Overview event appears, with one level per event:

[![Attention & Ongoing tab](assets/screenshots/system-settings-alerts.png)](assets/screenshots/system-settings-alerts.png)

| Level | Where the event appears |
|---|---|
| **None** | Hidden. |
| **Info** | On the Overview's **Ongoing** tab. |
| **Low priority** | On the **Attention** tab, and in the summary email. |
| **High priority** | On the **Attention** tab, and in the summary email. |

Each person only sees the events of the areas they can view; the **System** events go to admins only.
What each event means is described in [Overview](overview.md).

| Group | Events and their default level |
|---|---|
| **Individual items** | **Faulty** (Low priority), **Reserved** (None), **Retired** (None), **Assigned to non-warehouse location** (None), **Assigned to user** (None), **Overdue** (Low priority) |
| **Individual items - Blueprints** | **None in stock** (High priority), **Not enough in stock** (Low priority), **No supplier** (Low priority) |
| **Lot items** | **Empty** (None) |
| **Lot items - Blueprints** | **None in stock** (High priority), **Not enough in stock** (Low priority), **No supplier** (Low priority) |
| **Assemblies** | **Halted** (High priority), **Pending complete** (Low priority), **Completed** (Info), **In progress** (Info), **Not started** (None), **Assigned to user** (None), **Overdue** (Low priority) |
| **Assemblies - Blueprints** | **None available to build** (High priority), **Not enough available to build** (Low priority) |
| **Invoices** | **Unpaid** (Low priority), **No file or image** (Low priority), **In transit** (Info) |
| **Maintenance** | **Ready to close** (Low priority), **Completed with open tasks** (Low priority), **In progress** (Info), **Planned** (None) |
| **System (admin only)** | **No recent backup** (High priority), **Scheduler not running** (High priority), **Update available** (Low priority) |

The **System** events warn about the app itself:

- **No recent backup**: no backup has been created yet; or an automatic backup is more than an hour overdue; or automatic backups are off and the newest backup is more than 7 days old.
- **Scheduler not running**: the scheduler has not run for 10 minutes, so no automatic backup, cleanup or summary runs.
  Restarting the app starts it again.
- **Update available**: a newer JAI Tool release exists.
  Needs **Enable update check**; while that is off, the row is hidden here, and its level comes back when you switch the check on again.

## Tips { #tips }

- After filling in the **Email** tab, click **Test email** before you save: it shows at once whether the mail server accepts the settings.
- Turn email on if you can: new accounts then get their password link by email, and people can reset a forgotten password themselves.
- Leave the **No recent backup** and **Scheduler not running** events at **High priority**, so a stopped backup gets noticed.
- If phones are shared, switch on **Limit QR sign-in session**, so a phone signed in by QR code does not stay signed in for weeks.
