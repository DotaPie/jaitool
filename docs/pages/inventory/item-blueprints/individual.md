---
icon: app/lucide/template
---

# Individual blueprints

The list of blueprints for individual items, with how many of each you have in stock.
It is under **Items** > **Individual blueprints** in the sidebar.
You need **View only** on the **Items - Blueprints** area to see it, **Create/Edit** to create, edit and import blueprints, and **Create/Edit/Delete** to delete them.

For what a blueprint is, its record and its form, see [Item blueprints](index.md).
Search, filters, columns, sorting and paging work as described in [Tables](../../basics/tables.md).
This list has no checkboxes or bulk actions.

[![The Individual blueprints list](../../assets/screenshots/item-blueprints-individual.png)](../../assets/screenshots/item-blueprints-individual.png)

## Status filter bar { #status-bar }

The bar above the table counts the blueprints by status.
Click a count to show only those blueprints; click it again, or **Blueprints**, to show all.

| Count | Blueprints it counts |
| --- | --- |
| **Blueprints** | Every individual blueprint. This is the default view. |
| **Enough in stock** | **In stock** is above 0 and at least **Min. stock**. |
| **Not enough in stock** | **In stock** is above 0 but below **Min. stock**. |
| **None in stock** | **In stock** is 0 and a **Min. stock** is set. |
| **Min. stock not set** | **Low stock alarm** is off. |
| **No supplier** | No supplier on the **Suppliers & Pricing** tab. |
| **Filtered** | The rows the table shows with the current search and filters. |

**In stock** counts only items at a warehouse location, not in an assembly, and not faulty, reserved or retired.
See [Stock and min. stock](index.md#stock).

## Columns { #columns }

| Column | What it shows |
| --- | --- |
| **ID** | The blueprint's number, #ID. Always shown. |
| **Thumbnail** | The blueprint's picture. |
| **Name** | The blueprint's name. |
| **Category** | The category, as a link. |
| **Manufacturer** | The manufacturer, as a link. |
| **Supplier** | The preferred supplier, as a link, followed by "+1", "+2" when the blueprint has more suppliers. |
| **Used by** | How many items are made from this blueprint, wherever they are. |
| **In stock** | How many of its items are free in stock, in a pill coloured by its status. |
| **Min. stock** | The minimum you want in stock, or empty when **Low stock alarm** is off. |
| **Custom fields** | How many custom fields the blueprint defines for its items. |
| **Created on**, **Created by** | When and by whom the blueprint was created. |
| **Edited on**, **Edited by** | When and by whom it was last changed. |

## Search and filters { #filters }

The search box finds blueprints by name, #ID, note, category, manufacturer and supplier name.

**Filter rows** has these groups:

- **In stock**: **Enough**, **Not enough**, **None**, **Min. not set**, with the colours of the **In stock** pills.
- **Supplier**: **Has a supplier**, **No supplier**.
- Dates: **Created on**, **Edited on**.

All boxes are ticked by default.

## Row actions { #row-actions }

| Button | What it does |
| --- | --- |
| :app-lucide-partner: **Suppliers & Pricing** | Opens the blueprint's [Suppliers & Pricing](index.md#suppliers) tab. |
| :app-lucide-fields: **Custom fields** | Opens the blueprint's [Custom fields](index.md#custom-fields) tab. |
| :app-lucide-copy: **Duplicate** | Opens a new blueprint form filled in from this one, see [Duplicating a blueprint](index.md#duplicate). |
| :app-lucide-trash: **Delete** | Deletes the blueprint after you confirm. Greyed while it is in use, see [Deleting a blueprint](index.md#delete). |

Click anywhere else on a row to open the blueprint.

## Creating a blueprint { #create }

Click **New individual item blueprint** to open the blueprint form.
The fields are explained in [Creating a blueprint](index.md#new).

## Import { #import }

:app-lucide-upload: **Import** adds blueprints, supplier prices or custom fields from a CSV file.
It needs **Create/Edit** on **Items - Blueprints**.
How importing works in general is explained in [Import from CSV](../../basics/import.md).

**Select template** chooses what the file holds: **Blueprints**, **Suppliers & Pricing** or **Custom fields**.

### Blueprints { #import-blueprints }

Creates new individual blueprints.
A name already in use is refused.

| CSV column | What to put in it |
| --- | --- |
| `name` * | Unique across item and assembly blueprints. |
| `category_name` | A category name. |
| `manufacturer_name` | A partner name; the partner must have the Manufacturer role. |
| `min_stock` | A whole number above 0, or blank for no low stock alarm. |
| `note` | Free text. |

### Suppliers & Pricing { #import-prices }

Adds suppliers and price tiers to existing blueprints, or updates them, as on the [Suppliers & Pricing](index.md#suppliers) tab.
One row is one price tier.

| CSV column | What to put in it |
| --- | --- |
| `item_blueprint_name` * | The name of an individual blueprint. |
| `supplier_name` * | A partner name; the partner must have the Supplier role. A supplier new to the blueprint is added last in its order, and also gets a tier at 1. |
| `lead_time_days` | A whole number. It belongs to the supplier, not the tier, so rows for one supplier must agree. Blank keeps it, or means 0 for a new supplier. |
| `supplier_code` | It belongs to the supplier, not the tier, so rows for one supplier must agree. Blank keeps it. |
| `min_qty` | The tier's quantity, 1 or more. Blank means 1. A tier the blueprint already has from this supplier at this quantity gets the new price. |
| `unit_price` | The price of one unit. Blank keeps the tier's price, or leaves a new tier unpriced. |

A file may not repeat a blueprint, supplier and `min_qty` combination.

### Custom fields { #import-fields }

Adds custom fields to existing blueprints, or changes them.
One row is one field.
**Template for** picks a field type, which decides the template's columns.

| CSV column | What to put in it |
| --- | --- |
| `item_blueprint_name` * | The name of an individual blueprint. |
| `label` * | The field's label. For a label the blueprint already has, the row changes that field, and blank cells keep its current settings. Fields the file leaves out are kept. |
| `type` | text, checkbox, radio, dropdown or date. Blank means text. |
| `options` | For radio and dropdown only: the options, separated by a vertical bar (&#124;). |
| `unique` | true/false. For text only. |

See [Custom fields](../custom-fields.md) for what each type does.

When an import would change rows that already exist, the dialog asks you to confirm before anything is saved.
