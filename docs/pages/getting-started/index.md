---
icon: app/lucide/book
---

# How JAI Tool fits together

This page gives you the picture of JAI Tool you need before anything else: what each part is for and how the parts connect.
Each section is short and links to the page that covers it in detail.

[![The JAI Tool window: the sidebar on the left, the Individual items table on the right](../assets/screenshots/app.png)](../assets/screenshots/app.png)

The sidebar holds every part of the app, from **Overview** down to **Locations**.
Admins also see **User management**, **Restore deleted**, **Label design**, **System settings** and **Backup & Restore** below a divider.
Your name at the bottom opens your own [User settings](../profile.md).

## Items: individual and lot { #items }

An item is stock you hold.
JAI Tool tracks it in one of two ways, set by the item's blueprint:

- An **individual item** is one physical unit, such as a laptop or a sensor, with its own ID and QR label and no quantity.
  You can mark it **Reserved**, **Faulty** or **Retired**, and keep maintenance records for it.
- A **lot item** is a pile counted in a unit, such as 1764 screws or 76 m of cable.
  It always sits in a warehouse location.

Both live under **Items**, on the **Individual items** and **Lot items** tabs.
Each item gets a name from its blueprint and its ID, such as "M3 x 8 stainless screw #10", unless you type your own.
See [Items](../inventory/items/index.md), [Individual items](../inventory/items/individual.md) and [Lot items](../inventory/items/lots.md).

## Item blueprints: the catalog { #item-blueprints }

Every item is made from an item blueprint, the catalog entry for that kind of thing.
The blueprint holds what its items share: name, category, manufacturer, picture, and for lots the unit (pieces, metres, grams and so on).
Its **Custom fields** tab defines extra fields every item of that blueprint carries, such as a serial number.
Its **Suppliers & Pricing** tab lists who sells it, with supplier code, lead time and price tiers by quantity.
Its **Min. stock** is the least you want on hand.
Below it, the blueprint counts as **Not enough in stock**, or **None in stock** at zero, and the Overview's **Attention** tab says so.

Blueprints live under **Items**, on the **Individual blueprints** and **Lot blueprints** tabs.
See [Item blueprints](../inventory/item-blueprints/index.md).

## Assemblies and assembly blueprints { #assemblies }

An assembly is something you build from items, such as a weather station.
It is made from an assembly blueprint, whose bill of materials (its **Add blueprints** tab) lists the item blueprints and amounts one build needs.
On the assembly's **Add items** tab you put real items into it; the tab counts how many materials are in, such as 19/19.
An assembly's status is **Not started**, **In progress**, **Halted** or **Completed**, and **Completed** is only possible once every material is in.

The assembly blueprint's **Available to build** tab shows how many complete assemblies your free stock covers.
Set its **Min. available to build** to be warned when that number drops below it.
See [Assemblies](../inventory/assemblies.md) and [Assembly blueprints](../inventory/assembly-blueprints.md).

## Invoices: stock in and out { #invoices }

An invoice is a **Purchase** from a supplier or a **Sale** to a customer, with its date, whether it is **Paid**, and its delivery: **Ordered**, **In transit** or **Delivered**.
Its **Add items** tab holds the lines: stock, non-stock items, shipping and VAT.
On a purchase, new stock stays pending until you click **Create pending items**, which creates the items in the warehouse each line names.
On a sale, linking an item or a completed assembly sends it to the sale's **Assign to** and gives it the sale's customer.
See [Invoices](../inventory/invoices.md).

## Maintenance { #maintenance }

A maintenance record logs service work on one assembly or one individual item; lots have none.
It names who did the work (users, a partner, or someone else), has a status (**Planned**, **In progress** or **Completed**) and a checklist.
An assembly or individual item lists its records on its own **Maintenance** tab.
See [Maintenance](../inventory/maintenance.md).

## Categories, partners and locations { #reference }

These are the lists the rest of the app picks from.

- **Categories** group item blueprints, such as Electronics or Consumables.
  A blueprint's category is optional.
  See [Categories](../inventory/categories.md).
- **Partners** are the companies and people you work with.
  Each one has one or more roles: **Supplier**, **Manufacturer** and **Customer**.
  Purchases and a blueprint's suppliers pick from the suppliers, item blueprints and assemblies pick their manufacturer from the manufacturers, and sales, items and assemblies pick their customer from the customers.
  See [Partners](../inventory/partners.md).
- **Locations** are the places stock can be.
  A location marked **Warehouse location** holds lot items and the stock that can be picked for assemblies.
  Any other location is a place stock goes to, such as a customer site.
  One warehouse is the default for new items.
  See [Locations](../inventory/locations.md).

## Where an item can be { #placement }

An individual item is always in exactly one place: at a location, with a user, or in an assembly.
An item in an assembly goes wherever the assembly goes, and takes the assembly's customer.
An assembly is at a location or with a user.
A lot item stays in a warehouse location, and amounts from it go into assemblies.

An item or assembly that is with a user, or at a location that is not a warehouse, can have a due date.
Once that date has passed, it counts as **Overdue**.

## The order list { #order-list }

**Items** > **Order list** works out what to buy, with the supplier, price and lead time from each blueprint's **Suppliers & Pricing** tab.
It counts what brings a blueprint back to its **Min. stock**.
**Assemblies** > **Order list** counts what open assemblies (**Not started** or **In progress**) are still missing, and what an assembly blueprint below its **Min. available to build** needs; tick both boxes under **Source** to see all three needs in one list.
You need at least **View only** on **Items - Blueprints** to open it.
See [Order list](../inventory/order-list.md).

## History and restoring deleted records { #history }

Every record has a **History** tab with each change, who made it and when; see [Records](../basics/records.md#history).
For admins, the [Overview](../overview.md) has a **History** tab with the activity across the app.

Deleting a record does not destroy it: it moves to **Restore deleted**, where an admin can bring it back.
**Automatic cleanup** in System settings removes deleted records for good once they are older than the age you set, 30 days unless you change it.
User accounts are the exception: deleting a user is permanent.
See [Restore deleted](../inventory/trash.md).

## Users and permissions { #users }

Everyone signs in with their own account; see [Signing in](../login.md).
An **Admin** can do everything, and only admins see the admin entries in the sidebar.
A **User** gets one level per area: **None**, **View only**, **Create/Edit** or **Create/Edit/Delete**.
The areas follow the sidebar: Items, Items - Blueprints, Assemblies, Assemblies - Blueprints, Invoices, Maintenance, Categories, Partners and Locations.
Individual and lot items share one area.
**None** keeps you out of an area (its sidebar entry is greyed out); the other levels show every record in it and only limit what you may change.
An admin can disable an account, which then cannot sign in.
See [User management](../inventory/users.md).

## First steps { #first-steps }

On a fresh install, set things up in this order, so each form finds what it needs:

1. **Install and run the setup wizard.**
   [Install with Docker](install.md), then the [First-run setup](../setup.md) creates the first admin, sets dates, currency and VAT, and names your first warehouse.
2. **Review System settings.**
   The wizard does not ask about the **Attention & Ongoing** tab, which starts with its defaults.
   See [System settings](../system-settings.md).
3. **Add locations.**
   Every item needs a place, and lot items need a warehouse location.
   Add your other warehouses, and the places stock goes to.
   See [Locations](../inventory/locations.md).
4. **Add categories.**
   They are optional on a blueprint, but easiest to set when you create it.
   See [Categories](../inventory/categories.md).
5. **Add partners.**
   A purchase requires a supplier and a sale a customer, a blueprint's **Suppliers & Pricing** tab picks from suppliers, blueprints and assemblies pick from manufacturers, and items and assemblies can name a customer.
   See [Partners](../inventory/partners.md).
6. **Create item blueprints.**
   Every item needs one.
   Add their suppliers, prices and **Min. stock**.
   See [Item blueprints](../inventory/item-blueprints/index.md).
7. **Create assembly blueprints**, if you build things.
   Their bill of materials lists item blueprints, so those come first.
   See [Assembly blueprints](../inventory/assembly-blueprints.md).
8. **Bring in stock.**
   Record purchases as [invoices](../inventory/invoices.md) and create the items from their lines, add items by hand, or [import them from CSV](../basics/import.md).
9. **Add your team.**
   Create accounts and set permissions in [User management](../inventory/users.md).
   Do it before you hand items or assemblies to people, as only an account can hold them.
10. **Print labels.**
    Design them once in [Label design](../label-design.md), then [print and scan QR labels](../labels.md), for example with the [phone app](../phone.md).

### Recommended setup { #recommended }

- Keep **Enable automatic backups** on, with a daily **Schedule**, on the **Backups** tab of [System settings](../system-settings.md).
- Keep a copy of `BACKUP_KEY` off the server; see [Install with Docker](install.md#env-secrets).
- Now and then, **Download** a backup in [Backup & Restore](../system-settings/backups.md) and keep it off the server.
- Turn on **Enable email** on the **Email** tab of [System settings](../system-settings.md), for **Forgot password?**, password links and the summary email.
- Have each user turn on **Enable email summary** in their [User settings](../profile.md).
- Set **Two-factor authentication** to **Optional** or **Required** on the **Security** tab of [System settings](../system-settings.md); with **Optional**, each user clicks **Add 2FA** in their [User settings](../profile.md).
- Use HTTPS, so phones can scan labels with the camera; see [HTTPS](install.md#https).
- Before you add records, click **Edit default thumbnail** on the Categories, Partners, Locations, Invoices, Maintenance and User management lists: new records created without a picture get that one; see [Records](../basics/records.md).
