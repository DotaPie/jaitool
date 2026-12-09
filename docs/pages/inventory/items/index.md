---
icon: app/lucide/item
---

# Items

An item is one thing you keep track of: a laptop, a sensor board, a reel of cable, a bin of screws.
Items are under **Items** in the sidebar, on the **Individual items** and **Lot items** tabs.
You need **View only** on the **Items** area to see them, **Create/Edit** to create, edit, assign and adjust them, and **Create/Edit/Delete** to delete them.

This page explains items in general and the item record.
The lists themselves are on [Individual items](individual.md) and [Lot items](lots.md).

[![An individual item's Overview tab](../../assets/screenshots/item.png)](../../assets/screenshots/item.png)

## Individual and lot items { #kinds }

Every item is made from an [item blueprint](../item-blueprints/index.md), and the blueprint decides which kind of item it is.

- An **individual item** is one physical unit with its own ID and QR label, such as a laptop or a sensor board.
  It has no quantity.
  It can be marked faulty, reserved or retired, given to a user with a due date, built into an assembly, and serviced on its own **Maintenance** tab.
- A **lot item** is an amount of one blueprint kept together at one warehouse location, such as 200 screws in one bin.
  It has a **Quantity** in its blueprint's unit and one QR label for the whole lot.
  It is placed at a warehouse location and can't be given to a user.
  It has no state, due date or **Maintenance** tab.

Individual items use **Individual blueprints**, lots use **Lot blueprints**.
The kind is chosen when the blueprint is created and never changes.

### Units of measure { #units }

A lot counts its **Quantity** in its blueprint's **Unit**.
The units a blueprint can pick depend on **Unit system** in [System settings](../../system-settings.md#general):

| Unit system | Units |
| --- | --- |
| **Metric** (default) | Pieces (pcs), Metres (m), Centimetres (cm), Millimetres (mm), Kilograms (kg), Grams (g), Litres (l), Millilitres (ml), Rolls, Sets |
| **Imperial** | Pieces (pcs), Feet (ft), Inches (in), Yards (yd), Pounds (lb), Ounces (oz), Gallons (gal), Fluid ounces (fl oz), Rolls, Sets |

Switching the unit system converts nothing: a blueprint keeps its unit, and its form still offers it.

Every unit except pieces, rolls and sets takes decimals, up to three places.
Pieces, rolls and sets take whole numbers only.

Individual items have no unit: each item is one unit.

## How an item relates to its blueprint { #blueprint }

The blueprint holds what all its items share: the name, category, manufacturer, thumbnail, unit, min. stock, suppliers and prices, and the list of custom fields.

The item holds what is its own: its name and ID, state, quantity, customer, where it is, due date, note, its values for the blueprint's custom fields, and its own history, gallery and files (and maintenance, for individual items).

- The **Category** and **Manufacturer** columns of the item lists show the blueprint's.
- An item's blueprint is fixed once the item is saved: on **Edit**, **Blueprint** shows :app-lucide-lock: and a link to the blueprint instead of a dropdown.
- A new item takes the blueprint's thumbnail, unless you choose another picture or clear it on the form.
- When you rename a blueprint, every item that still carries the generated name takes the new name.
  When you change a blueprint's thumbnail, every item still showing the old blueprint picture shows the new one.
- The blueprint's custom fields appear on each item's **Edit** form, and each item has its own values.
  A unique custom field must not repeat among the items of the same blueprint.
  See [Custom fields](../custom-fields.md).

## Names and IDs { #names }

Every item gets a number, its ID, shown as **#ID** (for example #143) in the **ID** column and in the page title.

If you leave **Name** blank, the item is named after its blueprint and ID, such as "Sensor hub board v2 #143".
When you pick a blueprint on a new item form, **Name** is prefilled in that pattern; leave it as it is to get the generated name.
You can type a name of your own instead, such as "Laptop LT-01".
The page title then shows the ID in grey beside the name.
To go back to the generated name later, clear **Name** on **Edit** and save.

A name:

- must be unique, ignoring capitals, across all items and assemblies (the :app-lucide-unique: icon beside **Name** marks this);
- can't end in `#` and a number, which is kept for generated names;
- can't be an email address;
- can be up to 200 characters long.

## Where an item is { #placement }

An individual item is always in exactly one place, shown in **Assigned to**:

- a location (:app-lucide-location:), either a warehouse location or any other location;
- a user (:app-lucide-user:), who holds the item;
- an assembly, which the item is built into.

A warehouse location is a location with its **Warehouse** option on, see [Locations](../locations.md).
Only items at a warehouse location can count as **In stock** on their blueprint.

When an individual item is added to an assembly, it leaves its location and remembers it as the place to return to.
While it is in the assembly, its **Assigned to** and **Customer** are the assembly's, shown with :app-lucide-link: and the assembly's name, and you can't change them on the item.
When it is removed from the assembly, it goes back to the warehouse location it came from, or to the **Warehouse location for new items** set in [System settings](../../system-settings.md) if that location is deleted or no longer a warehouse.
Its customer is cleared at the same time.

A lot sits at one warehouse location.
Adding part of a lot to an assembly moves that amount out of the lot's **Quantity** and into the assembly, see [Lot items](lots.md#assemblies).

An individual item can also name a customer, a [partner](../partners.md) with the Customer role, in its **Customer** field; a lot has none.
This is separate from where the item is.

Selling stock on a [sale invoice](../invoices.md#sales) moves it out: a sold individual item takes the sale's customer and goes to the sale's **Assign to**, and an amount sold from a lot comes off its **Quantity**.
The History says "Sold on invoice ...", and a sold individual item shows a **Sale** row on its Overview.

**Assigned on** and **Assigned by** show when the item reached its current place and who put it there.
For an item in an assembly, that is when it was added to the assembly.

## Statuses { #statuses }

Individual items have three state switches, shown as icons before the name in the list and under **State** on the Overview.
Lot items have none.

| Status | How it is set |
| --- | --- |
| :app-lucide-faulty: **Faulty** | A switch under **State** on the item's form, or in **Edit multiple**. |
| :app-lucide-reserved: **Reserved** | The same, under **State**. |
| :app-lucide-retired: **Retired** | The same, under **State**. |
| **Overdue** | Worked out by the app: the item's **Due date** is before today, and the item is with a user or at a location that is not a warehouse. |

The app attaches no other meaning to the three switches; use them as your team agrees (for example, Faulty for broken units awaiting repair).
What they do:

- A faulty, reserved or retired item doesn't count as **In stock** on its blueprint, on the [Order list](../order-list.md), or in an assembly blueprint's **Available to build**.
- It can't be added to an assembly (see [Assemblies](../assemblies.md#allow)).
- The [Overview](../../overview.md) page can list faulty, reserved, retired and overdue items.

A due date belongs to a loan, so only an item with a user or at a non-warehouse location can have one.
Assigning an item to a warehouse location clears its due date.
An item in an assembly has no due date of its own.

The [Individual items](individual.md#status-bar) list counts each status in its status filter bar.

## The item record { #record }

Click a row in either list to open the item.
The title shows "Items", the item's name and #ID, and **(individual item)** or **(lot item)**.

The tabs are **Overview**, **Edit**, **History**, **Gallery** and **Files**, plus **Maintenance** for individual items.
Tab mechanics are explained in [Records](../../basics/records.md).

## Overview { #overview }

The Overview shows the item read-only, with its thumbnail on the right.

The buttons at the top are **Generate label** (:app-lucide-qr:, see [Labels](../../labels.md)), **Delete** (see [Deleting an item](#delete)) and **Duplicate** (see [Duplicating an item](#duplicate)).

| Fact | What it shows |
| --- | --- |
| **Name** | The item's name. |
| **Blueprint** | The blueprint, as a link. |
| **State** | Individual items: the icons and names of the statuses that are on, or `-`. |
| **Quantity** | Lot items: the amount on hand at the lot's location, with the unit. Amounts added to assemblies are not included. |
| **Customer** | Individual items: the item's customer. For an item in an assembly, the assembly's customer followed by :app-lucide-link: and the assembly. |
| **Assigned to** | The location or user. For an item in an assembly, the assembly's location or user followed by :app-lucide-link: and the assembly. |
| **Assigned on** | When the item reached its current place. |
| **Assigned by** | Who put it there. |
| **Due date** | Only when one is set. For an item in an assembly, the assembly's due date. |
| **Sale** | Only when sold: the sale invoice, as a link. For an item in an assembly, the assembly's sale followed by :app-lucide-link: and the assembly. |
| **Created on**, **Created by** | When and by whom the item was created. |
| **Edited on**, **Edited by** | When and by whom it was last changed. |
| **Note** | The item's note. |
| Custom fields | One row per custom field of the blueprint, with this item's value. A checkbox field shows Yes or No. |

Names are links when you are allowed to open that record.

## Editing an item { #edit }

The **Edit** tab has the same fields as the new item form, without **Create multiple at once**; see [creating an individual item](individual.md#new) and [creating a lot item](lots.md#new).
The differences:

- **Blueprint** can't be changed.
- On a lot, **Quantity** shows the amount on hand with an **Amount** box and :app-lucide-plus: / :app-lucide-minus: buttons instead of a typed value, see [Adjusting a lot's quantity](#adjust).
- On an item in an assembly, **Customer** and **Assigned to** show the assembly's values with :app-lucide-lock: and can't be changed.

Click **Save** to keep your changes or **Discard changes** to drop them.
To change several items at once, use **Edit multiple** on the list, see [Individual items](individual.md#edit-multiple).

## Adjusting a lot's quantity { #adjust }

A lot's quantity changes only by adding or removing an amount, never by typing a new total.
This keeps every change in the lot's **History**.

1. On the **Lot items** list, find the lot's row; or open the lot's **Edit** tab.
2. Type the amount in the **Amount** box.
3. Click :app-lucide-plus: to add it to the lot, or :app-lucide-minus: to remove it.

The change is saved straight away.
On the **Edit** tab, these buttons don't save the rest of the form, so save other changes first.

The amount must be above zero, and a whole number unless the unit takes decimals (see [Units of measure](#units)).
You can't remove more than the lot holds on hand.

The quantity also changes when part of the lot is added to an assembly or removed from it, see [Lot items](lots.md#assemblies), when an invoice creates stock into the lot, see [Several lots of one blueprint](lots.md#several), and when a sale takes an amount from it.

## Assigning items { #move }

Assigning moves items to another place.

1. On the list, click :app-lucide-move: **Assign** on a row, or tick several rows and click **Assign multiple**.
2. In the dialog, choose where the items go:
    - Individual items: pick **Location** or **User** under **Assign to**, then the location or the user (users are listed by email address).
      For a user or a non-warehouse location, a **Due date** box appears.
    - Lot items: pick a **Warehouse location**.
3. Click **Apply**.

The location list starts at the **Warehouse location for new items**, marked :app-lucide-star:.
Warehouse locations are marked :app-lucide-warehouse:.

The rules:

- An item in an assembly can't be assigned on its own: its place is the assembly's.
  Its :app-lucide-move: button is greyed, and it is skipped when you assign several rows.
- A lot can only go to a warehouse location.
- The due date you enter replaces the item's due date; leaving the box empty removes it.
  Assigning one item starts the box with its current due date, so changing only the holder keeps it.
- An item already at that place with the same due date is left as it is; if no item moves, the message says "Already there".

When you assign several rows, the dialog first says how many are in an assembly and will not be assigned.
When rows are skipped for any other reason, a second message tells you how many.
You can also change an item's place on its **Edit** tab, or for several items in **Edit multiple**.
Every move is recorded in the **History** of the item, the place it left and the place it reached.

## Maintenance tab { #maintenance }

Individual items only.
The **Maintenance** tab lists the maintenance records for this item, with the number of records in the tab label.

[![The Maintenance tab of an item](../../assets/screenshots/item-maintenance.png)](../../assets/screenshots/item-maintenance.png)

The table works like the [Maintenance](../maintenance.md) list, without the **Serviced** column.
**New maintenance** opens a new maintenance record with this item already filled in.
**Edit multiple** and **Delete multiple** work on the ticked records.

You need **View only** on the **Maintenance** area to open this tab; otherwise it is greyed out.
Creating, editing and deleting records need the **Maintenance** area's rungs.

## History { #history }

Every change to the item: edits, moves, quantity changes, being added to or removed from an assembly, the invoices that created it, and the sale that sold it.
See [History](../../basics/records.md#history).

## Gallery { #gallery }

Photos of this item.
See [Gallery](../../basics/records.md#gallery).

## Files { #files }

Documents attached to this item, such as a manual or a calibration certificate.
See [Files](../../basics/records.md#files).

## Duplicating an item { #duplicate }

Click :app-lucide-copy: on a row, or **Duplicate** on the Overview, to open a new item form filled in from this item.

The copy takes the blueprint, the thumbnail, the state, the quantity, the customer, the note and the custom field values.
A generated name is left blank, so the copy gets its own; a name you typed gets " (copy)" added.
**Assigned to** starts at the **Warehouse location for new items**.

Nothing is saved until you click **Save**.
Change any unique custom field value first, or the save is refused.

## Deleting an item { #delete }

Click :app-lucide-trash: on a row, **Delete** on the Overview, or tick rows and click **Delete multiple**, then confirm.

You can't delete:

- an individual item that is in an assembly;
- a lot that has amounts added to assemblies.

For these the delete button is greyed, and **Delete multiple** leaves them out of its list; if every ticked row is one of them, a red message says "Part of an assembly".
Remove the item from the assembly first, on the assembly's [Add items](../assemblies.md#items) tab.

Deleting moves the item to [Restore deleted](../trash.md), where an admin can bring it back.

## On a phone { #phone }

A phone that scans an item's QR label opens the item in the [phone app](../../phone.md).
It shows the same facts as the Overview, read-only.
