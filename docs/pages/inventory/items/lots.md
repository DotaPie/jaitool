---
icon: app/lucide/lot
---

# Lot items

The list of every lot: each row is an amount of one blueprint kept together at one warehouse location, such as 200 screws in one bin or 76 m of cable on one reel.
It is under **Items** > **Lot items** in the sidebar.
You need **View only** on the **Items** area to see it, **Create/Edit** to create, edit, assign, adjust and import lots, and **Create/Edit/Delete** to delete them.

For what a lot is and its record, see [Items](index.md).
Search, filters, columns, sorting, paging and selecting rows work as described in [Tables](../../basics/tables.md).

[![The Lot items list](../../assets/screenshots/items-lots.png)](../../assets/screenshots/items-lots.png)

## What makes a lot different { #lot-rules }

- A lot has a **Quantity** in its blueprint's unit, see [Units of measure](index.md#units).
  You change it by adding or removing an amount, see [Adjusting a lot's quantity](index.md#adjust).
- A lot is placed at a warehouse location; it can't be given to a user or put at a non-warehouse location.
- A lot has no **Faulty**, **Reserved** or **Retired** state, no due date and no **Maintenance** tab.
- A lot has no **Customer**: it is stock, and who it ends up for is the **Customer** of the [assembly](../assemblies.md) it goes into.

## Lots in assemblies { #assemblies }

A lot can supply several assemblies at once.
When you add part of a lot to an assembly, that amount leaves the lot's **Quantity** and is held by the assembly instead.
The lot row keeps only what is still on hand at its location.
When the amount is removed from the assembly again, it returns to the lot's **Quantity**.

The list shows one row per lot with its amount on hand; amounts held by assemblies are not listed here.
You see and change them on each assembly's [Add items](../assemblies.md#items) tab.

A lot that has amounts in assemblies can't be deleted.

## Several lots of one blueprint { #several }

One blueprint can have many lots, at the same or at different warehouse locations.
Its **In stock** figure on [Lot blueprints](../item-blueprints/lots.md) adds up the amounts on hand of all its lots at warehouse locations.

When an invoice creates stock of a lot blueprint, the amount is added to the oldest lot of that blueprint at the chosen warehouse location, or a new lot is made if there is none.
Assemblies that create missing lot materials use that same lot.

## Status filter bar { #status-bar }

| Count | What it counts |
| --- | --- |
| **Lots** | Every lot item. |
| **Empty** | Lots with nothing on hand (quantity 0). A lot whose whole amount is in assemblies counts here too. |
| **Filtered** | The rows the table shows with the current search and filters. |

## Columns { #columns }

| Column | What it shows |
| --- | --- |
| **ID** | The lot's number, #ID. Always shown. |
| **Thumbnail** | The lot's picture. |
| **Name** | The lot's name. |
| **Quantity** | The amount on hand with its unit, in a pill coloured not empty or empty. |
| **Blueprint** | The blueprint, as a link. |
| **Category** | The blueprint's category. |
| **Manufacturer** | The blueprint's manufacturer. |
| **Assigned to** | The warehouse location. |
| **Assigned on**, **Assigned by** | When the lot reached its location, and who put it there. |
| **Created on**, **Created by** | When and by whom the lot was created. |
| **Edited on**, **Edited by** | When and by whom it was last changed. |

**Show columns** also offers the custom fields of the lot blueprints, see [Custom fields](../custom-fields.md).

## Search and filters { #filters }

The search box finds lots by name, #ID, blueprint, category, manufacturer, location, note, the blueprint's note and custom field values.

**Filter rows** has these groups:

- **Quantity**: **Not empty**, **Empty**.
- Dates: **Assigned on**, **Created on**, **Edited on**.
- **Custom fields**: values of the blueprints' custom fields.

## Row actions { #row-actions }

| Control | What it does |
| --- | --- |
| **Amount** with :app-lucide-plus: / :app-lucide-minus: | Adds the amount to the lot or removes it, straight away. See [Adjusting a lot's quantity](index.md#adjust). |
| :app-lucide-move: **Assign** | Moves the lot to another warehouse location, see [Assigning items](index.md#move). |
| :app-lucide-copy: **Duplicate** | Opens a new lot form filled in from this lot, see [Duplicating an item](index.md#duplicate). |
| :app-lucide-trash: **Delete** | Deletes the lot after you confirm. Greyed while assemblies hold part of it. |

Click anywhere else on a row to open the lot.

## Creating a lot item { #new }

1. Click **New lot item**.
2. Choose the **Blueprint**.
   **Name** is prefilled with the generated name, and the blueprint's custom fields appear.
3. Enter the **Quantity** and pick the warehouse location in **Assigned to**.
4. Fill in the other fields.
5. Click **Save**.

The new lot's Overview opens.

[![The New lot item form](../../assets/screenshots/item-lot-new.png)](../../assets/screenshots/item-lot-new.png)

| Field | What it does |
| --- | --- |
| **Create multiple at once** | Creates several lots in one save, with the same values. Switch it on and enter the **Amount** (1 to 500, starts at 2). **Name** is then disabled and each lot gets its generated name. New lots only. |
| **Blueprint** * | A lot item blueprint. Can't be changed after the lot is saved. |
| **Name** | Optional, unique across items and assemblies (:app-lucide-unique:). Blank, or the prefilled pattern, gives the generated name. See [Names and IDs](index.md#names). |
| **Thumbnail** | Starts with the blueprint's picture. Click it to choose another picture or to clear it. |
| **Quantity** * | The amount in the blueprint's unit, 0 or more. Whole numbers unless the unit takes decimals. On **Edit** it is changed with **Amount** and :app-lucide-plus: / :app-lucide-minus: instead. |
| **Assigned to** * | A warehouse location. Starts at the **Warehouse location for new items** (:app-lucide-star:). |
| **Note** | Free text. The list search finds it. |
| Custom fields | The blueprint's custom fields. A unique one must not repeat among the lots of this blueprint. |

## Bulk actions { #bulk-actions }

Tick rows, then click a button above the table.
They work as on [Individual items](individual.md#bulk-actions), with these differences:

- **Assign multiple** offers warehouse locations only, and no due date.
- **Edit multiple** offers **Name** (one row only), **Thumbnail**, **Assigned to** (warehouse locations only), **Note** and the custom fields; there are no status switches.
- **Delete multiple** skips lots that assemblies hold part of.

## Import { #import }

:app-lucide-upload: **Import** creates new lots from a CSV file.
It needs **Create/Edit** on **Items**.
How importing works in general is explained in [Import from CSV](../../basics/import.md).

**Template for** picks a blueprint: the guide and the downloaded template then include that blueprint's custom fields.
A file may still mix blueprints; each row is checked against its own blueprint's custom fields.

| CSV column | What to put in it |
| --- | --- |
| `item_blueprint_name` * | The name of a lot item blueprint. |
| `name` | Unique. Blank means `<blueprint name> #<ID>`. |
| `quantity` * | The amount. Whole for a blueprint counted in pcs, roll or set. |
| `assigned_to` | A warehouse location name. Blank means the **Warehouse location for new items**. A user's email address is refused. |
| `note` | Free text. |
| `cf_...` | One column per custom field of the template's blueprint, as on [Individual items](individual.md#import). |

The import only creates lots: a name already in use is refused.
