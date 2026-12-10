---
icon: app/lucide/template
---

# Lot blueprints

The list of blueprints for lot items, with how much of each you have in stock.
It is under **Items** > **Lot blueprints** in the sidebar.
You need **View only** on the **Items - Blueprints** area to see it, **Create/Edit** to create, edit and import blueprints, and **Create/Edit/Delete** to delete them.

It works like [Individual blueprints](individual.md); this page covers what is different for lots.
For what a blueprint is, its record and its form, see [Item blueprints](index.md).

[![The Lot blueprints list](../../assets/screenshots/item-blueprints-lots.png)](../../assets/screenshots/item-blueprints-lots.png)

## What is different for lots { #lot-rules }

- A lot blueprint has a **Unit**, chosen on its form from the units of your unit system.
  See [Units of measure](../items/index.md#units).
- **In stock** is the sum of the amounts on hand of the blueprint's lots at warehouse locations, in its unit.
  Amounts held by assemblies don't count.
- **Min. stock** is in the same unit, and takes decimals when the unit does.
- **Used by** counts the lots made from the blueprint, not the amount in them.
- The new blueprint button is **New lot item blueprint**.

## Status filter bar { #status-bar }

The counts are the same as on [Individual blueprints](individual.md#status-bar): **Blueprints**, **Enough in stock**, **Not enough in stock**, **None in stock**, **Min. stock not set**, **No supplier** and **Filtered**.
See [Stock and min. stock](index.md#stock) for what each status means.

## Columns { #columns }

The columns are those of [Individual blueprints](individual.md#columns), with **Unit** added after **Manufacturer**:

| Column | What it shows |
| --- | --- |
| **ID** | The blueprint's number, #ID. Always shown. |
| **Thumbnail** | The blueprint's picture. |
| **Name** | The blueprint's name. |
| **Category** | The category, as a link. |
| **Manufacturer** | The manufacturer, as a link. |
| **Unit** | The unit, such as pcs or m. |
| **Supplier** | The preferred supplier, followed by "+1", "+2" when there are more. |
| **Used by** | How many lots are made from this blueprint. |
| **In stock** | The amount free in stock, in a pill coloured by its status. |
| **Min. stock** | The minimum you want in stock, or empty when **Low stock alarm** is off. |
| **Custom fields** | How many custom fields the blueprint defines for its lots. |
| **Created on**, **Created by**, **Edited on**, **Edited by** | When and by whom the blueprint was created and last changed. |

## Search, filters and row actions { #filters }

Search, **Filter rows** and the row actions (:app-lucide-partner: **Suppliers & Pricing**, :app-lucide-fields: **Custom fields**, :app-lucide-copy: **Duplicate**, :app-lucide-trash: **Delete**) work as on [Individual blueprints](individual.md#filters).

## Import { #import }

:app-lucide-upload: **Import** adds lot blueprints, supplier prices or custom fields from a CSV file.
It needs **Create/Edit** on **Items - Blueprints**.
**Select template** chooses **Blueprints**, **Suppliers & Pricing** or **Custom fields**.

The **Blueprints** template has a `unit` column:

| CSV column | What to put in it |
| --- | --- |
| `name` * | Unique across item and assembly blueprints. |
| `category_name` | A category name. |
| `manufacturer_name` | A partner name; the partner must have the Manufacturer role. |
| `unit` | pcs, roll or set, or a unit of your unit system: m, cm, mm, kg, g, l, ml (Metric) or ft, in, yd, lb, oz, gal, fl oz (Imperial). Blank means pcs. |
| `min_stock` | A number above 0, or blank for no low stock alarm. Whole for pcs, roll and set. |
| `note` | Free text. |

**Suppliers & Pricing** and **Custom fields** take the same columns as on [Individual blueprints](individual.md#import-prices), naming lot blueprints in `item_blueprint_name`.
For a lot whose unit takes decimals, `min_qty` may have decimals too.

How importing works in general is explained in [Import from CSV](../../basics/import.md).
