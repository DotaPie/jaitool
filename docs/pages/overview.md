---
icon: app/lucide/overview
---

# Overview

The Overview is the app's home page: a count for every list, what needs attention, what is in progress and, for admins, every change made in the app.
It is the first entry in the sidebar, and the app opens it after you sign in.
Every signed-in user can open it, but each card only appears for lists you can view (**View only** or higher).

[![The Overview's Summary tab, with one card per list and the System card](assets/screenshots/overview.png)](assets/screenshots/overview.png)

The page has four tabs:

| Tab | What it shows |
| --- | --- |
| **Summary** | One card per list with its counts, plus the System card for admins. |
| **Attention** | Cards for things someone should act on, such as items out of stock or unpaid invoices. The number beside the tab is the total of all its cards. |
| **Ongoing** | Cards for work in progress, such as assemblies being built or goods in transit. The number beside the tab is the total of all its cards. |
| **History** | Every change made in the app. Admins only. |

## Summary { #summary }

The Summary tab has one card per list, in sidebar order.
Each line of a card is a fact: a label and a count.
Click a fact to open its list with the filters set to show exactly those rows.
The first fact of each card opens the whole list.
A count of 0 is greyed out.

| Card | Facts |
| --- | --- |
| **Individual items** | **Items** (all), **Warehouse location**, **Other location**, **User** (where they are assigned, directly or through the assembly they are in), **Overdue**, **In assembly**, **Faulty (not retired)**, **Reserved**, **Retired**. |
| **Individual items - Blueprints** | **Blueprints** (all), **Enough in stock**, **Not enough in stock**, **None in stock**, **Min. stock not set**, **No supplier**. |
| **Lot items** | **Lots** (all), **Empty**. |
| **Lot items - Blueprints** | The same facts as **Individual items - Blueprints**. |
| **Assemblies** | **Assemblies** (all), **Warehouse location**, **Other location**, **User**, **Overdue**, then one fact per status: **Not started**, **In progress**, **Halted**, **Completed**. |
| **Assemblies - Blueprints** | **Blueprints** (all), **Enough available to build**, **Not enough available to build**, **None available to build**, **Min. available to build not set**. |
| **Order list** | How many blueprints the [Order list](inventory/order-list.md) shows for each source: **Min. stock only** (the Order list under Items), **Assemblies only** (the Order list under Assemblies), **Min. stock & Assemblies** (both sources). |
| **Invoices** | **Invoices** (all), **Purchase**, **Sale**, **Unpaid**, **Paid**, **Ordered**, **In transit**, **Delivered**, **Has a file or image**, **No file or image**. |
| **Maintenance** | **Maintenance** (all), **Planned**, **In progress**, **Completed**, **Ready to close**, **Completed with open tasks**. |
| **Categories** | **Categories** (all). |
| **Partners** | **Partners** (all), **Supplier**, **Manufacturer**, **Customer**: a partner with two roles counts under both. |
| **Locations** | **Locations** (all), **Warehouse** (warehouse locations). |
| **User management** | **Users** (all), **Active**, **Locked out**, **Disabled**, **Admins**. Admins only. |
| **Restore deleted** | **Deleted rows**: everything waiting in Restore deleted. Admins only. |

The stock, status and other states behind these facts are explained on each list's page, for example [Item blueprints](inventory/item-blueprints/index.md) and [Assemblies](inventory/assemblies.md).

### System card { #system }

Admins also see a **System** card about the server itself.
Its facts are not links.

| Fact | What it shows |
| --- | --- |
| **Version** | The JAI Tool version this server runs. |
| **Latest release** | The newest JAI Tool release, linked to its release page, with an **Update available** tag when it is newer than yours. It reads **Checking...** while the server asks GitHub, and **Unreachable** when GitHub cannot be reached. Only shown while **Enable update check** is on in [System settings](system-settings.md#general). |
| **Last backup** | When the newest backup was taken, or **None yet**. |
| **Next backup** | When the next automatic backup is due, or **Disabled** when automatic backups are off. |
| **Backups kept** | How many backups are listed on [Backup & Restore](system-settings/backups.md). |
| **Database size** | How much space the database takes on the server. |

The server remembers GitHub's answer for 12 hours, or for an hour when GitHub could not be reached.
With **Enable update check** off, it never asks.

## Attention { #attention }

The Attention tab collects cards for things someone should act on.
When there is nothing, it reads **Nothing requires your attention**.

[![The Attention tab, with high priority cards in red first and low priority cards in amber after them](assets/screenshots/overview-attention.png)](assets/screenshots/overview-attention.png)

Each card shows:

- the list it comes from, above its title,
- a count of the rows it covers,
- the first 5 rows, each with one detail (a blueprint, a place, a stock level or a total), then **... and N more** when there are more.

Click a card to open its list filtered to exactly those rows.

High priority cards have a red edge and come first.
Low priority cards have an amber edge.
Within each priority, cards follow the order of the table below.

Which events land here, and at what priority, is set in [System settings > Attention & Ongoing](system-settings.md#attention-ongoing).

## Ongoing { #ongoing }

The Ongoing tab works like Attention, for things that are going on rather than wrong.
Its cards have a blue edge.
When there is nothing, it reads **Nothing is going on**.

[![The Ongoing tab, with cards for completed and in-progress assemblies, invoices in transit and maintenance in progress](assets/screenshots/overview-ongoing.png)](assets/screenshots/overview-ongoing.png)

## Events and levels { #levels }

Every card on Attention and Ongoing is an event.
An admin sets each event's level in [System settings > Attention & Ongoing](system-settings.md#attention-ongoing):

| Level | Where the card goes |
| --- | --- |
| **None** | Nowhere: the event is hidden. |
| **Info** | The **Ongoing** tab. |
| **Low priority** | The **Attention** tab, with an amber edge. |
| **High priority** | The **Attention** tab, with a red edge, before the low priority cards. |

A card appears only when its event has at least one row, and only for lists you can view.
The level applies to everyone.

!!! tip
    Keep Attention for things someone must act on, and set the rest to **Info** or **None**.
    Attention also feeds the email summary, and a crowded tab gets ignored.

| List | Event | Default level | What it counts | Each row shows | Clicking opens |
| --- | --- | --- | --- | --- | --- |
| Individual items | **Faulty** | Low priority | Items marked Faulty and not Retired. | Item, blueprint | Individual items |
| Individual items | **Reserved** | None | Items marked Reserved. | Item, blueprint | Individual items |
| Individual items | **Retired** | None | Items marked Retired. | Item, blueprint | Individual items |
| Individual items | **Assigned to non-warehouse location** | None | Items not in an assembly that sit at a location that is not a warehouse location. | Item, location | Individual items |
| Individual items | **Assigned to user** | None | Items not in an assembly that are assigned to a user. | Item, user | Individual items |
| Individual items | **Overdue** | Low priority | Items whose due date has passed (see below). Oldest due date first. | Item, user or location | Individual items |
| Individual items - Blueprints | **None in stock** | High priority | Blueprints with a **Min. stock** that have nothing in stock. | Blueprint, in stock / min. stock | Order list |
| Individual items - Blueprints | **Not enough in stock** | Low priority | Blueprints with some stock, but less than their **Min. stock**. The emptiest come first. | Blueprint, in stock / min. stock | Order list |
| Individual items - Blueprints | **No supplier** | Low priority | Blueprints with no supplier on their **Suppliers & Pricing** tab. | Blueprint, in stock | Individual blueprints |
| Lot items | **Empty** | None | Lots with a quantity of 0. | Lot, blueprint | Lot items |
| Lot items - Blueprints | **None in stock** | High priority | As for individual blueprints, with units. | Blueprint, in stock / min. stock | Order list |
| Lot items - Blueprints | **Not enough in stock** | Low priority | As for individual blueprints, with units. | Blueprint, in stock / min. stock | Order list |
| Lot items - Blueprints | **No supplier** | Low priority | As for individual blueprints. | Blueprint, in stock | Lot blueprints |
| Assemblies | **Halted** | High priority | Assemblies with status Halted. | Assembly, blueprint | Assemblies |
| Assemblies | **Pending complete** | Low priority | Assemblies In progress that already hold everything their blueprint asks for, so they can be marked Completed. | Assembly, blueprint | Assemblies |
| Assemblies | **Completed** | Info | Assemblies with status Completed. | Assembly, blueprint | Assemblies |
| Assemblies | **In progress** | Info | Assemblies with status In progress. | Assembly, blueprint | Assemblies |
| Assemblies | **Not started** | None | Assemblies with status Not started. | Assembly, blueprint | Assemblies |
| Assemblies | **Assigned to user** | None | Assemblies assigned to a user. | Assembly, user | Assemblies |
| Assemblies | **Overdue** | Low priority | Assemblies whose due date has passed. Oldest due date first. | Assembly, user or location | Assemblies |
| Assemblies - Blueprints | **None available to build** | High priority | Blueprints with a **Min. available to build** that cannot be built even once from stock. | Blueprint, available / minimum | Assembly blueprints |
| Assemblies - Blueprints | **Not enough available to build** | Low priority | Blueprints that can be built, but fewer times than their **Min. available to build**. The furthest below come first. | Blueprint, available / minimum | Assembly blueprints |
| Invoices | **Unpaid** | Low priority | Invoices with payment Unpaid. Oldest invoice date first. | Invoice, total | Invoices |
| Invoices | **No file or image** | Low priority | Invoices with no file on their **Files** tab and no photo on their **Gallery** tab. | Invoice, supplier or customer | Invoices |
| Invoices | **In transit** | Info | Invoices whose goods are on the way. | Invoice, supplier or customer | Invoices |
| Maintenance | **Ready to close** | Low priority | Records In progress whose checklist is all done. | Record, done / total tasks | Maintenance |
| Maintenance | **Completed with open tasks** | Low priority | Completed records with checklist tasks still open. | Record, done / total tasks | Maintenance |
| Maintenance | **In progress** | Info | Records with status In progress. | Record, serviced item or assembly | Maintenance |
| Maintenance | **Planned** | None | Records with status Planned. | Record, serviced item or assembly | Maintenance |
| System | **No recent backup** | High priority | Problems with backups (see below). Admins only. | The problem | Backup & Restore |
| System | **Scheduler not running** | High priority | The background scheduler has stopped (see below). Admins only. | The problem | Backup & Restore |
| System | **Update available** | Low priority | A newer JAI Tool release is out. Admins only. | "<new> is out. This server runs <yours>." | The release page, in a new tab |

Unless the table says otherwise, item, assembly and maintenance cards list the most recently edited rows first, and blueprint cards list them A to Z.

**Overdue** means the due date is before today and the item or assembly is assigned to a user or to a location that is not a warehouse location.
Items and assemblies at a warehouse location have no due date.

**In stock** counts the items at a warehouse location that are not in an assembly and not reserved, faulty or retired.
**Available to build** is how many times the blueprint could be built from that stock.

The **No recent backup** card lists each problem it finds:

- **No backup has been created yet.**
- **The automatic backup due ... has not run. Check that the scheduler is running.**
  It appears once an automatic backup is more than an hour late.
- **The newest backup is N days old, and automatic backups are off.**
  It appears when automatic backups are off and the newest backup is more than 7 days old.

The **Scheduler not running** card appears when the scheduler, which runs every minute, has not run for 10 minutes:

- **The scheduler has never run, so no automatic backup or cleanup has either.**
- **The scheduler last ran ..., so no automatic backup or cleanup has run since. Restart the app to start it again.**

The **Update available** card may appear a moment after the rest of the page, while the server asks GitHub.

### Email summary { #email-summary }

The Attention tab can also come by email.
When an admin has set up email, each user can turn on **Enable email summary** in [User settings](profile.md#email-summary) and untick the events they don't want.
The email holds the cards of your Attention tab, under the same permissions, without the events you unticked, and links back to the Overview.
Its subject is **JAI Tool: Attention (N)**.
When none of your events has a row, no email is sent.
How often it goes out is set on the [Email](system-settings.md#email) tab of System settings.

## History { #history }

!!! note "Admin only"
    Only admins see the History tab.

The History tab lists every change made in the app, newest first: records created, edited, deleted, restored and assigned, sign-ins and sign-outs, and backup actions.
Each record's own [History](basics/records.md#history) tab shows the same rows for that record only.
A user's History tab also shows what that user did anywhere in the app (see [User management](inventory/users.md#overview)).

[![The History tab, with sign-ins, edits and assignments, newest first](assets/screenshots/overview-history.png)](assets/screenshots/overview-history.png)

| Column | What it shows |
| --- | --- |
| **Date & time** | When it happened. |
| **Entity** | The record, user or **System** the row is about, with its icon. Always shown. |
| **Action** | **Created**, **Edited**, **Deleted**, **Restored**, **Assigned**, **QR Auth**, **Signed in**, **Signed out** or **Downloaded**. |
| **Description** | What happened, for example "Changed Status, Completed on, Note." or "Oscilloscope OS-01 was assigned to ... from Assembly Lab, due 2026-12-15." |
| **By** | The email of the user who did it, linked to their account while it exists. |

Names in **Entity** and **Description** link to their record while it exists.
A deleted record's name is plain text.

Some actions need a word of explanation:

- **Assigned**: an item or assembly moved to a location, a user or an assembly.
  One move is listed once for each thing it names: what moved, the place it left and the place it reached.
- **QR Auth**: someone signed in on a phone by scanning a QR code.
- **Downloaded**: someone downloaded a backup.
- **System**: backups created, uploaded, downloaded, restored, re-encrypted or deleted on [Backup & Restore](system-settings/backups.md).

The tab has the usual table controls (see [Tables](basics/tables.md)):

- **Search rows...** finds rows by any name in them, the action, the user's name or email, or the date and time.
- **Filter rows** narrows by **Type** (Items, Item blueprints, Assemblies, Assembly blueprints, Categories, Partners, Locations, Invoices, Maintenance, Users, System), by **Action**, by a **Date** range and by a **Time** of day range.
- **Show columns** hides or shows **Date & time**, **Action**, **Description** and **By**.
- **Export filtered rows** downloads the rows that match as a CSV file.
