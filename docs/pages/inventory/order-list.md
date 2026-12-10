---
icon: app/lucide/order_list
---

# Order list

The order list shows which item blueprints you need to buy, how many, from which supplier and at what price.
It is under **Items** > **Order list**, and the same list is under **Assemblies** > **Order list**.
You need **View only** on the **Items - Blueprints** area to see it; otherwise both tabs are greyed out.

The app works the list out from your current stock every time you open it.
There is nothing to fill in: you keep it right by keeping each blueprint's **Min. stock** and **Suppliers & Pricing** up to date.

[![The Order list](../assets/screenshots/order-list.png)](../assets/screenshots/order-list.png)

## What goes on the list { #sources }

For each item blueprint, the list adds up two kinds of need.

**Min. stock**: when a blueprint's **In stock** is below its **Min. stock**, the difference is to be ordered.
Only blueprints with **Low stock alarm** on have a min. stock, see [Stock and min. stock](item-blueprints/index.md#stock).

**Assemblies**: what assemblies still need, from two sources:

- every assembly that is **Not started** or **In progress** needs each material it is still missing: the amount its blueprint asks for, less what the assembly already holds;
- every assembly blueprint whose **Available to build** is below its **Min. available to build** needs the materials to build that many assemblies.

**Halted** and **Completed** assemblies add nothing.

Stock up to **Min. stock** is kept as a reserve and is not used for assemblies.
Only the stock above it covers the assembly needs, open assemblies first and then the build minimums; what it can't cover is to be ordered.

For example, a blueprint has **Min. stock** 5, 3 in stock, and an open assembly missing 2.
The list orders 2 for min. stock and 2 for assemblies: 4 in all.

**In stock** means the same here as on the blueprint lists: items at a warehouse location, not in an assembly, and not faulty, reserved or retired.

Goods already ordered count too: the quantity on **Pending** invoice lines, which [Create pending items](invoices.md#create) has not turned into stock yet, is added to **In stock** before working out what to order.
For example, with **Min. stock** 100, 20 in stock and 80 on a pending invoice line, nothing is to be ordered.

## Min. stock only, Assemblies only, or both { #views }

The status filter bar picks which needs to show:

| Button | Shows |
| --- | --- |
| **Min. stock only** | Only min. stock needs. The default view under **Items** > **Order list**. |
| **Assemblies only** | Only assembly needs. The default view under **Assemblies** > **Order list**, in place of **Min. stock only**. |
| **Min. stock & Assemblies** | Both added together. On both tabs. |

The bar also shows **Total price**, the sum of **Total price** over every row the table shows on all pages, and **Filtered**, the number of rows.

**Filter rows** has the same choices as boxes:

- **Type**: :app-lucide-item: **Individual item**, :app-lucide-lot: **Lot item**.
- **Source**: **Min. stock**, **Assemblies**.

The search box finds rows by blueprint name, #ID, supplier and supplier code.

## Columns { #columns }

Each row is one item blueprint; click it to open the blueprint.
The rows are sorted by **Supplier** at first, so one supplier's rows are together.

| Column | What it shows |
| --- | --- |
| **ID** | The blueprint's #ID. |
| **Thumbnail** | The blueprint's picture. |
| **Name** | The blueprint's name, after :app-lucide-item: for individual or :app-lucide-lot: for lot. |
| **Unit** | The lot blueprint's unit, or N/A for an individual blueprint. |
| **Supplier** | The blueprint's preferred supplier, as a link. Empty when it has none. |
| **Supplier code** | That supplier's code for the item. |
| **In stock** | How much is free in stock now. |
| **On order** | How much is on **Pending** invoice lines, bought but not yet in stock. |
| **To order** | How much to buy, after **In stock** and **On order**. |
| **Unit price** | The preferred supplier's price per unit for the **To order** amount, from its price tiers. Empty when there is no supplier or no price. |
| **Total price** | **Unit price** times **To order**. |
| **Lead time (d)** | The preferred supplier's lead time in days. |
| **Source** | **Min. stock**, **Assemblies**, or both. When both are shown, each is followed by its share of **To order** in brackets, such as "Min. stock (2) & Assemblies (2)". |

The price columns show the currency set in [System settings](../system-settings.md).

## Choosing the supplier { #supplier }

The order list always uses each blueprint's preferred supplier: the one at **#1** on its [Suppliers & Pricing](item-blueprints/index.md#suppliers) tab.
To order from another supplier, move that supplier to **#1** there.
The unit price is the price of the tier with the highest **Min. qty** that the **To order** amount reaches, so a larger order can get a lower price.

## Downloads { #downloads }

Both downloads hold exactly the rows the table shows with the current view, filters and search, across all pages.

**Download filtered orders** gives a ZIP file with one CSV file per supplier, named after the supplier, plus `no-supplier.csv` for rows without one.
Each file lists **Supplier code**, **Name**, **Unit**, **To order**, **Unit price**, **Total price** and **Lead time (d)**, ready to send to the supplier.

**Download filtered suppliers** gives one CSV file with a row per supplier: its name, its custom fields and **Note** from [Partners](partners.md), and the **Item blueprints** you buy from it.
Keep a supplier's contact details in its partner record, and this file becomes your call list.
Without **View only** on **Partners**, the button reads **Download filtered suppliers (restricted)** and the file holds only supplier names and blueprints.

## Ordering and receiving stock { #ordering }

1. Open **Items** > **Order list** and pick the view, for example **Min. stock & Assemblies**.
2. Check the **Supplier** of each row; change the preferred supplier on the blueprint where needed.
3. To order from one supplier, type its name in the search box.
4. Click **Download filtered orders** and send each supplier its file, or use it to fill in the supplier's order form.
5. When the delivery arrives, create an [invoice](invoices.md) for the supplier.
   On its [Add items](invoices.md#lines) tab, add a **Create** line for each blueprint and amount received, then click **Create pending items** to create the stock.
6. Open the order list again: the rows you received are gone or smaller.

The order list never changes stock itself.

## Under Assemblies { #assemblies }

**Assemblies** > **Order list** is the same list, opened on **Assemblies only**.
Use it to see what to buy for the assemblies you are building.
**Min. stock & Assemblies** shows the full list there as well.

The two tabs keep their own filter settings.
For one assembly blueprint's materials and costs, see its [Available to build](assembly-blueprints.md#bom) tab.
