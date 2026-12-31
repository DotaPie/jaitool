---
icon: app/lucide/invoice
---

# Invoices

An invoice records a purchase from a supplier or a sale to a customer: what went in or out, what it cost, whether it is paid, and whether it has been delivered.
Open it from **Invoices** in the sidebar.
Its **Add items** tab is where a purchase creates the stock it buys, or links stock you already have, and where a sale links the stock it sells.

You need **View only** on Invoices to see invoices, **Create/Edit** to create and change them and their items, and **Create/Edit/Delete** to delete them.

[![The Invoices list with its status filter bar and totals](../assets/screenshots/invoices.png)](../assets/screenshots/invoices.png)

## How invoices work { #about }

An invoice is a type, a partner, a date, two statuses and a list of lines.
Each line is something on the invoice document: stock, something you don't keep as stock, shipping, or VAT.
The invoice's total is always the sum of its lines, shipping and VAT included.
JAI Tool is not an accounting system: an invoice tracks what you bought, sold and spent, not bookkeeping.

## Purchases and sales { #types }

Every invoice has a **Type**, picked when you create it and fixed after that:

| Type | Partner | What its stock lines do |
|---|---|---|
| **Purchase** | A **Supplier**: a [partner](partners.md) with the Supplier role. | Bring stock in: **Create** adds stock you don't have yet, the Link tabs mark stock you already have as bought on this invoice. |
| **Sale** | A **Customer**: a [partner](partners.md) with the Customer role. | Send stock out: the Link tabs sell individual items, amounts of lot items and completed assemblies. A sale never creates stock. |

The list shows the type as a pill, **Purchase** in blue and **Sale** in green.

### Purchases { #purchases }

Stock lines tie a purchase to real items:

- **Create** adds stock you don't have yet.
  The line waits as **Pending** until you click **Create pending items**, which makes the items.
- **Link existing individual items** and **Link existing lot items** mark stock you already have as bought on this invoice.
  Nothing in stock changes.

Prices never flow back: a price you type on an invoice does not change the blueprint's supplier pricing.

### Sales { #sales }

[![A sale's Overview tab, with its customer and Assign to](../assets/screenshots/invoice-sale.png)](../assets/screenshots/invoice-sale.png)

A sale has an **Assign to**: a non-warehouse location or a user, where the stock it sells goes, such as the customer's site or the colleague who delivers it.
It is optional, but until it is set a sale can only take amounts from lots, which leave stock without going anywhere.

Linking stock to a sale moves it:

- An individual item or a completed assembly gets the sale's customer and moves to its **Assign to**, and its due date is cleared.
  The items inside an assembly follow it, as they always do.
- An amount of a lot item is taken off the lot.
- The History of what was sold says "Sold on invoice ...", and a sold item or assembly shows a **Sale** row on its Overview.

Each individual item and each assembly can be sold once.
An item inside an assembly is sold with its assembly, never on its own.
Selling also needs **Create/Edit** on Items, or on Assemblies for assemblies, as moving them would.

A sale's prices are typed: the blueprints' supplier prices are what you pay, not what you charge.

## Statuses { #statuses }

Every invoice has a payment status and a delivery status.
You set both by hand: on the **New invoice** form, on the **Edit** tab, with **Edit multiple**, or in an import.
Nothing changes them for you: creating the stock does not mark a purchase delivered.

| Status | Meaning |
|---|---|
| **Unpaid** | Not paid yet. Every new invoice starts unpaid: the **Paid** switch is off. |
| **Paid** | Paid. Switch **Paid** on. |
| **Ordered** | Ordered, not shipped yet. The default for a new invoice. |
| **In transit** | Shipped, on its way. |
| **Delivered** | Arrived. |

Whether you have the invoice document is read from the invoice itself: one with no file and no photo shows :app-lucide-nofile: before its name (see [Invoice documents](#download)).
The [Overview](../overview.md) can show cards for unpaid invoices, invoices with no file or image, and invoices in transit.

## The invoice list { #list }

The list shows every invoice, newest first.
Searching, filtering, sorting, choosing columns, selecting rows and exporting work as on every table: see [Tables](../basics/tables.md).

| Column | What it shows |
|---|---|
| **ID** | The invoice's number in JAI Tool. |
| **Thumbnail** | The invoice's picture. |
| **Name** | The invoice's name, or "Invoice #ID" when it has none. :app-lucide-nofile: before the name means the invoice has no file on its **Files** tab and no photo on its **Gallery** tab. |
| **Type** | **Purchase** or **Sale**. |
| **Partner** | A purchase's supplier or a sale's customer, as a link. |
| **Items** | How many lines the invoice has, shipping and VAT lines included. |
| **Total** | The sum of all lines, in your currency. A line without a unit price counts as nothing. |
| **Invoice date** | The invoice's **Date**. |
| **Created on**, **Created by**, **Edited on**, **Edited by** | When and by whom the invoice was created and last edited. |
| **Payment** | **Unpaid** or **Paid**. |
| **Delivery** | **Ordered**, **In transit** or **Delivered**. |

Columns for your [custom fields](custom-fields.md) follow these.

The status filter bar counts **Invoices**, each type, each payment and delivery status, and the invoices that have or lack a file.
Click a count to show only those invoices.
After the counts it sums every invoice that matches the current search and filters, on all pages:

- **Total purchased (filtered)**: all lines of the purchases.
- **Total sold (filtered)**: all lines of the sales.
- **Filtered**: how many invoices the table shows.

Search finds an invoice by its name, note, custom field values, partner, and the descriptions and blueprint names of its lines.
**Filter rows** has a **Type**, a **Payment**, a **Delivery** and a **Files** group (**Has a file or image**, **No file or image**), groups for your custom fields, and the dates **Invoice date**, **Created on** and **Edited on**.

Each row has these actions:

- :app-lucide-item_plus: **Add items** opens the invoice's [Add items](#lines) tab.
- :app-lucide-download: **Download** downloads the invoice's files, see [Invoice documents](#download).
- :app-lucide-copy: **Duplicate** starts a new invoice from this one, see [The invoice record](#overview).
- :app-lucide-trash: **Delete** deletes the invoice, see [Delete invoices](#delete).

Above the table, **Edit custom fields** sets the fields every invoice has, and **Edit default thumbnail** sets the picture new invoices start with.

### Edit multiple { #edit-multiple }

Select invoices, then click **Edit multiple**.
Tick each field to change on every selected invoice, fill it in, and click **Apply**.
You can change **Thumbnail**, **Supplier** (purchases only), **Customer** (sales only), **Date**, **Payment**, **Delivery**, **Note** and your custom fields, and the **Name** when only one invoice is selected.
**Thumbnail** shows the picture every selected invoice has, or :app-lucide-gallery: when they differ (see [Edit multiple](../basics/tables.md#edit)).
This is the quickest way to mark several invoices **Paid** at once.

### Delete invoices { #delete }

Delete one invoice with its row's :app-lucide-trash: or the **Delete** button on its Overview, or select several and click **Delete multiple**.
Deleting an invoice does not touch its stock.
The items it created, linked or sold stay where they are, and they can be put on another invoice.
An admin can bring a deleted invoice back in [Restore deleted](trash.md).

## Invoice documents { #download }

Keep the invoice document with the record: upload the PDF on the invoice's **Files** tab, or a photo of it on the **Gallery** tab (see [Records](../basics/records.md)).
An invoice with neither shows :app-lucide-nofile: before its name in the list, and **Filter rows** finds them under **No file or image**.

- A row's :app-lucide-download: **Download** downloads the invoice's file.
  When it has several files and photos, you get them all in one ZIP file.
  The button is greyed out when the invoice has none.
- **Download multiple** downloads the files of every selected invoice as one ZIP file, `invoices.zip`, with a folder per invoice.

## Create an invoice { #new }

[![The New invoice form](../assets/screenshots/invoice-new.png)](../assets/screenshots/invoice-new.png)

1. In **Invoices**, click **New invoice**.
2. Pick the **Type**: **Purchase** or **Sale**.
3. Choose the **Supplier** of a purchase, or the **Customer** of a sale.
   For a sale, set **Assign to** where what it sells goes.
4. Check the **Date**, and type the invoice number as the **Name** if you have it.
5. Leave **Paid** off and **Delivery** at **Ordered** until that changes.
6. Click **Save**.
   The invoice opens on its Overview.
7. Open the **Add items** tab to add what you bought or sold.

| Field | What it does |
|---|---|
| **Name** | The invoice number, or any name. Optional: an invoice without one shows as "Invoice #ID". Unique among invoices (:app-lucide-unique:), ignoring capitals. Up to 200 characters, and it can't be an email address. |
| **Thumbnail** | The invoice's picture. A new invoice starts with the list's default thumbnail. |
| **Type** | **Purchase** (the default) or **Sale**. Fixed once the invoice exists. |
| **Supplier** * | A purchase's partner. Lists the [partners](partners.md) with the Supplier role. Shown for a purchase only. |
| **Customer** * | A sale's partner. Lists the [partners](partners.md) with the Customer role. Shown for a sale only. |
| **Assign to** | A sale's only: a **Location** (non-warehouse locations only) or a **User**, where the items and assemblies it sells go. See [Sales](#sales). |
| **Date** * | The invoice date. Defaults to today. The list's **Invoice date** column and filter read it. |
| **Paid** | On when the invoice is paid. Off means **Unpaid**. |
| **Delivery** * | **Ordered** (the default), **In transit** or **Delivered**. See [Statuses](#statuses). |
| **Note** | Free text. |
| Custom fields | The fields set with **Edit custom fields** on the list. See [Custom fields](custom-fields.md). |

## The invoice record { #overview }

[![A purchase's Overview tab](../assets/screenshots/invoice.png)](../assets/screenshots/invoice.png)

An invoice has the record tabs **Overview**, **Edit**, **History**, **Gallery** and **Files** (see [Records](../basics/records.md)), and **Add items**, whose count is the number of lines.

The **Overview** shows the invoice's fields, with the partner's row named **Supplier** or **Customer** after the type, then its money:

- **Subtotal**: the stock and non-stock lines, shown only when the invoice has shipping or VAT.
- **Shipping** and **VAT**: shown only when the invoice has them.
- **Total**: all lines together.

**Edit** holds the same fields as the New invoice form, with **Type** locked (:app-lucide-lock:) and shown as text.
**History** also records every line added, changed or removed, and the stock created from the invoice.

**Duplicate** opens a new invoice with the name (followed by "(copy)"), thumbnail, type, partner, **Assign to**, note and custom field values filled in.
A unique custom field keeps its value too: change it before you save, or the save is refused.
Its lines, date and statuses are not copied.

## Add items { #lines }

The **Add items** tab lists what the invoice holds and adds more.
Its top half, the **Add menu**, adds stock lines.
Its bottom half, **Items on this invoice**, lists the lines and adds non-stock items, shipping and VAT.

[![A purchase's Add items tab: the Add menu above, the invoice's lines below](../assets/screenshots/invoice-lines.png)](../assets/screenshots/invoice-lines.png)

A purchase's Add menu has the tabs **Create**, **Link existing individual items** and **Link existing lot items**.
A sale's has **Link existing individual items**, **Link existing lot items** and **Link existing assemblies** (see [Selling stock](#add-sale)).

Changing lines needs **Create/Edit** on Invoices.
**Create pending items** makes new items, so it also needs **Create/Edit** on Items; without it the button is greyed out, and someone who has it creates the stock when the goods arrive.

### Create new stock { #add-create }

**Create** lists every item blueprint, individual and lot, so you can add stock you don't have yet.
Purchases only.

| Column | What it shows |
|---|---|
| **ID**, **Thumbnail** | The blueprint's number and picture. |
| **Item blueprint** | The blueprint's name, with :app-lucide-item: for an individual blueprint or :app-lucide-lot: for a lot blueprint. |
| **Category** | The blueprint's category. |
| **Unit price** | The price for one unit, from the supplier a new line would take it from (see [Unit prices](#prices)). Empty when there is none. |
| **Total** | Everything you have of the blueprint, items in assemblies included. |
| **In stock** | How much of it is in stock: in a warehouse location, not in an assembly, and not reserved, faulty or retired. See [Item blueprints](item-blueprints/index.md). |

1. Search for the blueprint.
2. Type how many you bought in its **Amount** box.
   An individual blueprint takes whole numbers; a lot blueprint takes an amount in its unit, also whole unless the unit takes decimals.
3. Click :app-lucide-plus: **Create**.
4. For an individual blueprint, the **Create** dialog asks "Do you want to create 3 items?"; for a lot, the **Add** dialog asks "Do you want to add 5 pcs?".
   Choose the **Warehouse location** the stock will go to, and click **Create** or **Add**.

[![The Create dialog with its Warehouse location](../assets/screenshots/invoice-create-confirm.png)](../assets/screenshots/invoice-create-confirm.png)

The **Warehouse location** lists your warehouse locations and starts at the **Warehouse location for new items** from [System settings](../system-settings.md).
The line appears under **Items on this invoice** as **Pending**: nothing is in stock yet.
When the goods arrive, click [Create pending items](#create).

Adding a blueprint that already has a pending line for the same warehouse location adds to that line instead of starting a new one.

### Link existing individual items { #add-individual }

On a purchase, **Link existing individual items** lists the individual items that are on no purchase yet, so you can record which invoice paid for them.
Each individual item can be on one purchase only.
Its columns are **ID**, **Thumbnail**, **Name**, **Item blueprint**, **Category**, **Unit price** (the price for one, see [Unit prices](#prices)), **In assembly** and **Assigned to**.

- Click a row's :app-lucide-item_plus: **Add** to link that item.
- Or tick several items of one blueprint and click **Add selected items**.
  Items of different blueprints are refused with "Pick stock of one blueprint".

Linked items of one blueprint share a line, whose quantity is how many are linked.
Linking to a purchase does not move or change the items.

### Link existing lot items { #add-lot }

On a purchase, **Link existing lot items** lists the lot items that still have some amount no purchase accounts for.

| Column | What it shows |
|---|---|
| **ID**, **Thumbnail**, **Name** | The lot item. |
| **Item blueprint**, **Category** | Its blueprint and that blueprint's category. |
| **Unit price** | The price for one unit, see [Unit prices](#prices). |
| **Total** | The lot's quantity on hand plus what of it sits in assemblies. |
| **In stock** | The quantity on hand when the lot counts as in stock, otherwise 0. |
| **In invoices** | How much of the lot purchases already account for, stock that purchases created in it included. |

Type an amount in the row's **Amount** box and click :app-lucide-item_plus: **Add**.
The amount can't be more than **Total** minus **In invoices**; a larger one is refused with "Only ... left to invoice".
Linking to a purchase does not change the lot's quantity.

### Selling stock { #add-sale }

A sale's Add menu links what it sells, and each link moves the stock as described in [Sales](#sales).

[![A sale's Add items tab: its Link tabs above, the sold lines below](../assets/screenshots/invoice-sale-lines.png)](../assets/screenshots/invoice-sale-lines.png)

- **Link existing individual items** lists the individual items not yet sold and not inside an assembly.
  Click a row's **Add**, or tick several items of one blueprint and click **Add selected items**.
- **Link existing lot items** lists the lots with stock on hand.
  Type an amount and click **Add**; more than the lot holds is refused with "Only ... on hand".
- **Link existing assemblies** lists the **Completed** assemblies not yet sold.
  Assemblies of one assembly blueprint share one line, named after the blueprint.

Until **Assign to** is set, the individual item and assembly tabs refuse with "Set Assign to on the Edit tab first".
A sold line starts without a price: type it in the **Unit price** cell.
Removing a sold line takes it off the sale only: what was sold stays where it went, with its customer.

### Add items on phone { #phone }

The Link tabs have **Add items on phone** (:app-lucide-phone:), which shows a QR code that opens this invoice in the phone app.
There you scan item and assembly labels to link them, and add shipping and VAT.
See [Phone app](../phone.md).

### Items on this invoice { #items }

The lines table lists every line of the invoice, newest first.

| Column | What it shows |
|---|---|
| **Order** | The line's position on the invoice. |
| **Thumbnail** | The blueprint's picture, for a stock line. |
| **Item blueprint** | A stock line shows its blueprint (with :app-lucide-item: or :app-lucide-lot:) as a link, or the assembly blueprint of sold assemblies. A non-stock line shows its description with :app-lucide-nonstock:, shipping shows :app-lucide-shipping:, and VAT shows :app-lucide-vat: with its rate when it is calculated, as in "VAT 23 %". |
| **Stock** | **Pending**, **Created**, **Linked** or **Other**, as below. |
| **Quantity** | How many, with the unit for a lot. |
| **Unit price** | The price for one. |
| **Total** | **Quantity** times **Unit price**. Empty when the line has no price. |

| Stock | Meaning |
|---|---|
| **Pending** | A **Create** line whose items don't exist yet. |
| **Created** | A **Create** line whose items this invoice created. |
| **Linked** | Stock you already had, linked to this purchase, or stock this sale sold. |
| **Other** | A non-stock, shipping or VAT line. |

**Filter rows** narrows the table by **Stock**, and the search box finds a line by its item's name.

You can edit some cells straight in the table, and each change saves when you leave the box:

- **Unit price**: on every line except a calculated VAT line.
- **Quantity**: on **Pending** and non-stock lines only.
  A **Created** or **Linked** line's quantity is what stock holds, so it is fixed.
  Shipping and VAT are always 1.

The bar above the table sums the lines:

- **Stock item value**: the **Pending**, **Created** and **Linked** lines.
- **Non-stock item value**: the non-stock lines.
- **Shipping** and **VAT**: those lines.
- **Total**: all lines, the same total as the list and the Overview.

### Unit prices { #prices }

On a purchase, a stock line takes its unit price from the invoice's supplier, when that supplier is on the blueprint's [Suppliers & Pricing](item-blueprints/index.md#suppliers) tab.
Otherwise it takes the blueprint's preferred supplier, the first one on that tab.
It uses the price tier that fits the line's quantity, so quantity discounts apply.
A blueprint without supplier prices gives an empty price, and so does an invoice supplier listed there without one.
A sale's lines take no price from the catalog: you type them.

Check every line against the invoice document, and type the price where it differs.
Once you have typed a price, the line keeps it.
Until then, the price is looked up again whenever the line's quantity changes.

### Non-stock items, shipping and VAT { #extras }

These buttons above the lines table add lines that are not stock:

- :app-lucide-plus: **Add non-stock item**: for things you don't track as stock, such as screws, cable ties or an hour of service.
  Fill in a **Description**, an **Amount** and a **Unit price**, all required, then click **Add**.
- :app-lucide-plus: **Add shipping**: fill in the **Shipping price** and click **Add**.
  An invoice has one shipping line at most, so the button is greyed out once it has one.
- :app-lucide-plus: **Add VAT**: an invoice has one VAT line at most, so this button too is greyed out once it has one.
  Either type the **VAT amount**, or tick **Calculate from price** and give a **VAT rate (%)**.
  The rate starts at the **Default VAT rate (%)** from [System settings](../system-settings.md).

A calculated VAT line is the rate applied to all other lines, shipping and non-stock included.
It is recalculated whenever a line is added, changed or removed, and its price can't be typed.
It keeps the rate it was added with, even if the default VAT rate changes later.
To use another rate, remove the VAT line and add it again.

### Create pending items { #create }

**Create pending items** (:app-lucide-plus:) makes the stock for every **Pending** line.
It is greyed out when no line is pending.
Its dialog counts the lines, such as "Do you want to create the items of 3 invoice lines?", and lists the amount each will create; a long list scrolls.
Click **Create pending items** to go ahead.

- An individual blueprint gets one new item per unit, each at the line's warehouse location, with a generated name such as "GNSS receiver module #57".
- A lot blueprint's amount is added to that blueprint's oldest lot item at the line's warehouse location.
  When there is none, a new lot item is created there.
- If the line's warehouse location has been deleted since, the stock goes to the **Warehouse location for new items** instead.

Each line is created once and turns **Created**.
The History of each new or topped-up item names the invoice.
When individual items were created, the **Generate labels** dialog opens for them, so you can print their labels right away.

### Remove items { #remove }

To take lines off the invoice, tick them and click **Remove selected items** (:app-lucide-close:), or click a row's :app-lucide-close: **Remove from invoice**.
Confirm with **Remove**.

Removing a line only takes it off the invoice.
Stock a **Created** or **Linked** line stands for stays where it is, and it can be put on another invoice.
A **Pending** line has no stock yet, so removing it simply drops it.

### Labels { #labels }

**Generate labels** (:app-lucide-qr:) opens the **Generate labels** dialog for every individual item this purchase created or linked.
Lot items are not included.
The button is greyed out while the invoice has no such items, and always on a sale.
See [Labels](../labels.md) for printing.

## Receive a delivery { #receive }

1. When you order, create a purchase: [Create an invoice](#new) with **Delivery** at **Ordered**.
2. On its **Add items** tab, add each thing you ordered with [Create](#add-create), choosing the warehouse location it will go to.
   The lines wait as **Pending**.
3. Add the non-stock items, shipping and VAT that are on the supplier's invoice.
4. Compare each **Unit price** and the **Total** with the supplier's invoice, and type the prices you paid.
5. When the supplier ships, set **Delivery** to **In transit** on the **Edit** tab.
6. When the goods arrive, check them against the lines and click **Create pending items**.
7. Print the labels in the dialog that opens, and stick them on the new items.
8. Set **Delivery** to **Delivered**.
9. Upload the invoice document on the **Files** tab, or a photo of it on **Gallery**.
10. When you have paid, switch **Paid** on.

If you entered the stock by hand before the invoice, link it with [Link existing individual items](#add-individual) or [Link existing lot items](#add-lot) instead of creating it again.

## Record a sale { #sell }

1. Create a sale: [Create an invoice](#new) with **Type** at **Sale**, the **Customer**, and **Assign to** set to the customer's site or the user who takes the goods there.
2. On its **Add items** tab, link what you sell with [Selling stock](#add-sale): it moves to **Assign to** and takes the customer.
3. Type each line's **Unit price**, then add the non-stock items, shipping and VAT you charge.
4. Set **Delivery** as the goods travel, and **Paid** when the customer has paid.
5. Upload the invoice you sent on the **Files** tab.

## Import from CSV { #import }

**Import** above the list reads invoices, their lines or their custom fields from a CSV file.
It needs **Create/Edit** on Invoices.
How importing works, the template, and the checks before anything is saved are on [Import from CSV](../basics/import.md).
In the dialog, **Select template** picks what the file holds: **Invoices**, one of the **Add items** templates, or **Custom fields**.

### Invoices

One row is one new invoice.

| Column | What to put in it |
|---|---|
| `name` | The invoice's name. Must not be in use. Blank leaves it unnamed. |
| `type` | `purchase` or `sale`. Blank means `purchase`. |
| `supplier_name` | A purchase's supplier: the name of a partner with the Supplier role. Required on a purchase row, refused on a sale row. |
| `customer_name` | A sale's customer: the name of a partner with the Customer role. Required on a sale row, refused on a purchase row. |
| `assigned_to` | A sale's **Assign to**: a non-warehouse location's name or a user's email address. Refused on a purchase row. |
| `date` | The invoice date, in the app's date format. Blank means today. |
| `payment` | `unpaid` or `paid`. Blank means `unpaid`. |
| `delivery` | `ordered`, `transit` or `delivered`. Blank means `ordered`. |
| `note` | Free text. |
| `cf_...` | One column per custom field. |

### Add items

Each **Add items** template adds one kind of line, as the [Add items](#lines) tab would.
Every row names its invoice in `invoice_name` *: the invoice's name, or "Invoice #ID" for an unnamed one.
All the other columns are required too, except `warehouse_location_name` and the two of **Add items - VAT/Shipping**.

| Template | Its other columns |
|---|---|
| **Add items - Create** | `item_blueprint_name` (the item blueprint to create stock from), `quantity`, `unit_price`, and `warehouse_location_name`, the warehouse location the stock will go to (blank means the **Warehouse location for new items**). Purchases only. The line is **Pending** until you click **Create pending items**. |
| **Add items - Link existing individual items** | `item_name` of an individual item that is on no purchase, or for a sale one not yet sold, and `unit_price`. |
| **Add items - Link existing lot items** | `item_name` of a lot item, `quantity` and `unit_price`. On a purchase, the quantity is at most what of the lot no purchase accounts for yet; on a sale, at most what the lot holds. |
| **Add items - Link existing assemblies** | `assembly_name` of a completed assembly not yet sold, and `unit_price`. Sales only. |
| **Add items - Non-stock** | `description`, `quantity` and `unit_price`. |
| **Add items - VAT/Shipping** | `shipping`: the shipping price. `vat`: the VAT amount, or a rate when the number ends with %, with or without a space (`20%` or `20 %`), which calculates the VAT from the goods and shipping. A row gives one or both. An invoice has one shipping line and one VAT line at most. |

The price always comes from the file, never from the blueprint's supplier prices.
A row that adds to a line the invoice already has must give that line's price.

### Custom fields

Adds to the fields every invoice has, as **Edit custom fields** does.
A label already in use is refused.
See [Custom fields](custom-fields.md).
