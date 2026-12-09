---
icon: app/lucide/template
---

# Item blueprints

An item blueprint describes one kind of item, such as "Field laptop 14"" or "M3 x 8 stainless screw".
Every item is made from a blueprint, which holds what all its items share: name, category, manufacturer, thumbnail, unit, minimum stock, suppliers and prices, and the custom fields its items carry.
Blueprints are under **Items** > **Individual blueprints** and **Items** > **Lot blueprints** in the sidebar.
You need **View only** on the **Items - Blueprints** area to see them, **Create/Edit** to create and edit them, and **Create/Edit/Delete** to delete them.

This page explains blueprints in general and the blueprint record.
The lists are on [Individual blueprints](individual.md) and [Lot blueprints](lots.md); the items themselves on [Items](../items/index.md).

[![A blueprint's Overview tab](../../assets/screenshots/item-blueprint.png)](../../assets/screenshots/item-blueprint.png)

## Individual and lot blueprints { #kinds }

A blueprint is either individual or lot:

- An **individual blueprint** makes individual items: one physical unit per item, each with its own ID and label.
  It has no unit.
- A **lot blueprint** makes lot items: an amount kept together at a warehouse location, counted in the blueprint's **Unit**.

You choose the kind by the list you create the blueprint from, and it can never change.
See [Individual and lot items](../items/index.md#kinds).

## Stock and min. stock { #stock }

A blueprint's **In stock** figure is what you have free to use:

- for an individual blueprint, the number of its items;
- for a lot blueprint, the sum of its lots' amounts on hand;

counting only items that are at a warehouse location, not in an assembly, and not faulty, reserved or retired.
Amounts of a lot held by assemblies don't count.

**Min. stock** is the least you want to keep in stock.
You set it by switching on **Low stock alarm** on the blueprint's form.
The lists then sort each blueprint into one of these statuses:

| Status | Meaning |
| --- | --- |
| **Enough in stock** | **In stock** is above 0 and at least **Min. stock**. |
| **Not enough in stock** | **In stock** is above 0 but below **Min. stock**. |
| **None in stock** | **In stock** is 0 and a **Min. stock** is set. |
| **Min. stock not set** | **Low stock alarm** is off, whatever the stock. |

A blueprint with **Not enough in stock** or **None in stock** appears on the [Order list](../order-list.md) with the difference to order.
Goods on a **Pending** invoice line count as stock there, so a blueprint they cover does not appear.
The [Overview](../../overview.md) page can list these blueprints too.

Separately, a blueprint with no supplier on its **Suppliers & Pricing** tab counts as **No supplier**.

## The blueprint record { #record }

Click a row in either list to open the blueprint.
The title shows "Items", the name, the #ID and **(blueprint)**.

The tabs are **Overview**, **Edit**, **History**, **Gallery**, **Files**, **Suppliers & Pricing** and **Custom fields**.
**Suppliers & Pricing** and **Custom fields** show their number of entries in the tab label.
Tab mechanics are explained in [Records](../../basics/records.md).

## Overview { #overview }

The Overview shows the blueprint read-only, with its thumbnail on the right.
The buttons at the top are **Delete** (see [Deleting a blueprint](#delete)) and **Duplicate** (see [Duplicating a blueprint](#duplicate)).

| Fact | What it shows |
| --- | --- |
| **Name** | The blueprint's name. |
| **Category** | The category, as a link. |
| **Manufacturer** | The manufacturer, as a link. |
| **Unit** | Lot blueprints only: the unit, such as "Pieces (pcs)". |
| **Min. stock** | The minimum, or `-` when **Low stock alarm** is off. |
| **Created on**, **Created by** | When and by whom the blueprint was created. |
| **Edited on**, **Edited by** | When and by whom it was last changed. |
| **Note** | The blueprint's note. |

The stock figures are on the [Individual blueprints](individual.md#columns) and [Lot blueprints](lots.md) lists.

## Creating a blueprint { #new }

1. On **Individual blueprints**, click **New individual item blueprint**; on **Lot blueprints**, click **New lot item blueprint**.
2. Type the **Name** and fill in the other fields.
3. To be warned when stock runs low, switch on **Low stock alarm** and enter the **Min. stock**.
4. Click **Save**.

The new blueprint's Overview opens.
Then add its suppliers on [Suppliers & Pricing](#suppliers) and, if its items need extra fields, define them on [Custom fields](#custom-fields).

[![The New blueprint form](../../assets/screenshots/item-blueprint-new.png)](../../assets/screenshots/item-blueprint-new.png)

| Field | What it does |
| --- | --- |
| **Name** * | Unique, ignoring capitals, across item blueprints and assembly blueprints (:app-lucide-unique:). Up to 200 characters. Can't be an email address. Generated item names are built from it. |
| **Category** | Optional. A category from [Categories](../categories.md). |
| **Manufacturer** | Optional. A partner from [Partners](../partners.md) with the Manufacturer role. |
| **Thumbnail** | Optional picture. New items made from this blueprint start with it. |
| **Unit** | Lot blueprints only. Pieces (pcs) by default; the other units depend on the unit system. See [Units of measure](../items/index.md#units). |
| **Low stock alarm** | Switch. On shows **Min. stock**. Off means no minimum: the blueprint counts as **Min. stock not set**. |
| **Min. stock** * | Shown and required while **Low stock alarm** is on. Must be above 0. A whole number for an individual blueprint and for a lot counted in pcs, rolls or sets. |
| **Note** | Free text. Searching the blueprint lists finds it, and so does searching the item lists. |

## Editing a blueprint { #edit }

The **Edit** tab has the same fields as the new blueprint form.

Whether a blueprint is individual or lot is fixed when it is created.
A lot blueprint's **Unit** can be changed, but amounts are never converted: a lot of 5 m becomes 5 ft, and so do its list amounts, price tiers and invoice lines.
Pieces, rolls and sets can't be picked while any of those amounts (deleted ones included) has decimals.
The other fields can be changed at any time too, even when items exist:

- Renaming the blueprint renames every item that still carries its generated name.
- Changing the **Thumbnail** changes it on every item still showing the old blueprint picture; items with a picture of their own keep it.
- Changing **Min. stock** or **Low stock alarm** changes the blueprint's status and the [Order list](../order-list.md) straight away.

## Suppliers & Pricing { #suppliers }

The **Suppliers & Pricing** tab lists who you can buy this blueprint from, and at what price.
Saving it needs **Create/Edit** on **Items - Blueprints**.

[![The Suppliers & Pricing tab](../../assets/screenshots/item-blueprint-suppliers.png)](../../assets/screenshots/item-blueprint-suppliers.png)

Each supplier is a block numbered **#1**, **#2** and so on.
**#1**, marked :app-lucide-star:, is the preferred supplier.

| Field | What it does |
| --- | --- |
| **Supplier** * | A partner from [Partners](../partners.md) with the Supplier role. Each supplier can be added once per blueprint; suppliers already used in another block are greyed out. |
| **Lead time (days)** | How many days an order from this supplier takes to arrive. A whole number, 0 or more; empty counts as 0. |
| **Supplier code** | The supplier's own code for this item, up to 100 characters. |
| **Min. qty** | The smallest order quantity a price applies from. The first tier is always at 1 and can't be changed or removed. Each further tier needs a different quantity above 1. Whole numbers, unless the lot's unit takes decimals. |
| **Unit price** | The price of one unit at that tier, in the currency shown in the column heading. Optional. Rounded to the **Price decimals** set in [System settings](../../system-settings.md). |

To edit the tab:

- **Add supplier** adds a block; :app-lucide-trash: at its top right removes it.
- :app-lucide-arrow_up: and :app-lucide-arrow_down: move a supplier up or down. Move a supplier to **#1** to make it the preferred one.
- **Add price tier** adds a quantity and price row; :app-lucide-trash: beside a tier removes it.
- **Save** stores everything; **Discard changes** drops your changes.

The price that applies to an amount is the one of the tier with the highest **Min. qty** that the amount reaches.
For example, with tiers at 1 (62.00) and 10 (57.50), an order of 12 costs 57.50 each.

The preferred supplier is used:

- in the **Supplier** column of the blueprint lists, with "+1", "+2" when there are more;
- on the [Order list](../order-list.md), for **Supplier**, **Supplier code**, **Unit price** and **Lead time (d)**;
- on an assembly blueprint's [Available to build](../assembly-blueprints.md#bom) tab, for its costs;
- as the starting unit price of a stock line on an [invoice](../invoices.md#lines), unless the invoice's own supplier is on this tab, whose price is used instead.

## Custom fields { #custom-fields }

The **Custom fields** tab defines the extra fields every item made from this blueprint carries, such as **Serial number** or **Firmware**.
You fill in the values on each item's **Edit** form.
Saving the tab needs **Create/Edit** on **Items - Blueprints**.

[![The Custom fields tab](../../assets/screenshots/item-blueprint-custom-fields.png)](../../assets/screenshots/item-blueprint-custom-fields.png)

When items of this blueprint exist, saving a change asks "Apply to N items?" first.
Removing a field deletes its values from those items.
How to add, order and configure fields is explained in [Custom fields](../custom-fields.md).

## History { #history }

Every change to the blueprint, including changes to its suppliers, prices and custom fields.
See [History](../../basics/records.md#history).

## Gallery { #gallery }

Photos of this kind of item.
See [Gallery](../../basics/records.md#gallery).

## Files { #files }

Documents for this kind of item, such as datasheets.
See [Files](../../basics/records.md#files).

## Duplicating a blueprint { #duplicate }

Click :app-lucide-copy: on a row, or **Duplicate** on the Overview, to open a new blueprint form filled in from this blueprint.

The form takes the name with " (copy)" added, the thumbnail, category, manufacturer, unit, min. stock and note.
When you save, the copy also gets the original's custom fields and its suppliers and prices.
Items are not copied.
The copy is the same kind, individual or lot, as the original.

## Deleting a blueprint { #delete }

Click :app-lucide-trash: on a row, or **Delete** on the Overview, then confirm.

You can't delete a blueprint that is in use:

- items are made from it,
- it is a material of an assembly blueprint (on that blueprint's **Add blueprints** tab), or
- an invoice has a **Pending** line for it, waiting for **Create pending items**.

For these the delete button is greyed out.
Delete its items and remove it from those assembly blueprints first.

Deleting moves the blueprint to [Restore deleted](../trash.md), where an admin can bring it back.
