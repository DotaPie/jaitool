---
icon: app/lucide/template
---

# Assembly blueprints

An assembly blueprint is the recipe for an [assembly](assemblies.md): its bill of materials, a list of item blueprints with the amount one build needs.
Open it from the sidebar: **Assemblies**, tab **Blueprints**; its pages are headed **Assemblies**, and a blueprint's own page adds **(blueprint)** after its name.
You need the **Assemblies - Blueprints** permission area: **View only** to see blueprints, costs and what you can build, **Create/Edit** to create and change them, **Create/Edit/Delete** to delete them.

[![The assembly blueprints list](../assets/screenshots/assembly-blueprints.png)](../assets/screenshots/assembly-blueprints.png)

## What a blueprint decides { #how }

- Which item blueprints, and how much of each, every assembly built from it needs.
  An assembly's **Add items** tab measures its progress against this list.
- The custom fields every assembly built from it carries.
- The picture and the generated name (`<blueprint name> #<ID>`) of new assemblies.
- Optionally, how many builds you want to be able to make from stock at any time.

The list is read live: when you add, remove or change an item blueprint on it, the progress of every assembly built from it changes at once, completed ones included.
Their status doesn't change.

## The list { #list }

The table works like every list in JAI Tool: see [Tables](../basics/tables.md).
It has no bulk actions.

The status filter bar counts:

| Count | Blueprints |
|---|---|
| **Blueprints** | All assembly blueprints. |
| **Enough available to build** | **Available to build** is at least **Min. available to build**. |
| **Not enough available to build** | **Available to build** is above 0 but below **Min. available to build**. |
| **None available to build** | **Available to build** is 0 and a **Min. available to build** is set. |
| **Min. available to build not set** | The **Availability alarm** is off, whatever the stock. |

**Filter rows** offers the same four as the **Available to build** group (**Enough**, **Not enough**, **None**, **Min. not set**), and the dates **Created on** and **Edited on**.
The search box looks in the name, the note and the `#ID`.

Columns:

| Column | Shows |
|---|---|
| **ID**, **Thumbnail**, **Name** | The blueprint's number, picture and name. |
| **Used by** | How many assemblies are built from it. |
| **Available to build** | How many builds the stock covers right now (see [below](#available-to-build)). The pill's colour follows the four counts above. **N/A** when the blueprint lists nothing. |
| **Min. available to build** | The minimum you set. Empty when the alarm is off. |
| **Item blueprints** | How many item blueprints its list holds. |
| **Suppliers needed** | How many different suppliers you buy one build from: the first supplier of each item blueprint, whether or not it has a price. |
| **Price per one** | The [Cost per build](#bom), in the currency set in System settings. :app-lucide-noprice: before the cost means it leaves out item blueprints without a price. |
| **Created on**, **Created by**, **Edited on**, **Edited by** | Record dates and users. |

Row actions:

| Button | Does |
|---|---|
| :app-lucide-template_plus: **Add blueprints** | Opens the [Add blueprints](#items) tab. |
| :app-lucide-hammer: **Available to build** | Opens the [Available to build](#bom) tab. |
| :app-lucide-fields: **Custom fields** | Opens the [Custom fields](#custom-fields) tab. |
| :app-lucide-copy: **Duplicate** | [Copies](#copy) the blueprint. |
| :app-lucide-trash: **Delete** | [Deletes](#delete) the blueprint. Greyed out while assemblies use it. |

The toolbar holds **Import**, **Export filtered rows** and **New assembly blueprint**.

## How Available to build is counted { #available-to-build }

**Available to build** is how many complete assemblies you could build right now from stock that is free to use.
For each item blueprint on the list, JAI Tool divides its **In stock** by the amount one build needs and rounds down; the smallest result is the answer.

**In stock** counts only free stock:

- Items at a warehouse location, not with a user or at another location.
- Items that aren't inside any assembly.
- Items that aren't faulty, reserved or retired, which also can't go into an assembly.
- For an individual item blueprint, the number of items; for a lot item blueprint, the quantity on hand in its lots.

It doesn't hold back the item blueprints' **Min. stock**, and it doesn't subtract what open assemblies still need.

Example: one build needs 4 cable glands and 1 enclosure.
With 84 glands and 3 enclosures in stock, glands cover 21 builds and enclosures 3, so **Available to build** is 3.

## Creating a blueprint { #new }

1. Click **New assembly blueprint**.
2. Fill in the fields below and click **Save**.
3. On the [Add blueprints](#items) tab, add the item blueprints one build needs.
4. If assemblies need extra fields, define them on the [Custom fields](#custom-fields) tab.

| Field | What it does |
|---|---|
| **Name** * :app-lucide-unique: | Up to 200 characters. No other assembly blueprint or item blueprint may use it (capitals don't count), and it can't be an email address. When you rename the blueprint, its assemblies that still carry the generated name are renamed with it. |
| **Thumbnail** | New assemblies take this picture. When you change it, assemblies still showing the old picture get the new one. |
| **Availability alarm** | Switch it on to watch how many builds the stock covers. Off by default. |
| **Min. available to build** * | Shown when the alarm is on. A whole number, 1 or more. When **Available to build** drops below it, the blueprint counts as **Not enough** or **None available to build**, and the [Order list](order-list.md#assemblies) asks for what is missing to build this many. |
| **Note** | Free text. The list's search reads it. |

## The blueprint record { #overview }

Click a row to open the blueprint.
Its tabs are **Overview**, **Edit**, **History**, **Gallery** and **Files** (see [Records](../basics/records.md)), then **Add blueprints**, **Available to build** and **Custom fields**.
**Add blueprints** shows how many item blueprints the list holds, **Available to build** how many builds the stock covers, and **Custom fields** how many fields are defined.

[![An assembly blueprint's Overview tab](../assets/screenshots/assembly-blueprint.png)](../assets/screenshots/assembly-blueprint.png)

The **Overview** shows **Name**, **Min. available to build**, **Created on**, **Created by**, **Edited on**, **Edited by** and **Note**, with the picture beside them.
Its buttons are **Delete** and **Duplicate**.
The **Edit** tab has the same fields as the new blueprint form.

## Add blueprints { #items }

The **Add blueprints** tab holds the bill of materials.
The upper table, **Available blueprints**, lists the item blueprints not on the list yet; the lower one, **Added blueprints**, lists those on it.
Both have the columns **ID**, **Thumbnail**, **Item blueprint**, **Category** and **Unit**; **Added blueprints** also has **Amount**.
**Item blueprint** carries :app-lucide-item: for an individual item blueprint or :app-lucide-lot: for a lot item blueprint; **Unit** is **N/A** for individual ones.

[![The Add blueprints tab](../assets/screenshots/assembly-blueprint-items.png)](../assets/screenshots/assembly-blueprint-items.png)

### Adding item blueprints { #add-material }

1. In **Available blueprints**, type the amount one build needs in the row's **Amount** box.
   Left blank, it is 1.
2. Click :app-lucide-template_plus: (**Add**) in the row, or tick several rows and click **Add selected blueprints**.

The amount must be more than zero.
For an individual item blueprint it is a number of items; for a lot item blueprint it is in the blueprint's unit.
It must be a whole number, except for a lot in a unit that takes decimals (see [Units of measure](items/index.md#units)).
Each item blueprint can be on the list once.

### Changing an amount { #update-material }

Type the new amount in the **Amount** box in **Added blueprints** and leave the box.
It saves at once.

### Removing item blueprints { #remove-material }

1. Click :app-lucide-close: (**Remove from assembly blueprint**) in a row, or tick several rows and click **Remove selected blueprints**.
2. Confirm with **Remove**.

Assemblies that already hold items of a removed item blueprint keep them; on their **Add items** tab those items show **On blueprint** **No**.

## Available to build { #bom }

The **Available to build** tab shows whether stock covers a number of builds, what they cost and what to order.
While the list is empty it says **Add items to see buildability and cost.**

[![The Available to build tab with its costing table](../assets/screenshots/assembly-blueprint-bom.png)](../assets/screenshots/assembly-blueprint-bom.png)

The bar above the table:

| Figure | Means |
|---|---|
| **Build quantity** | How many builds to plan for, from 1 to 100,000. The table, the totals and both downloads follow it. |
| **Available to build** | How many builds the stock covers now (see [above](#available-to-build)). It doesn't depend on **Build quantity**. |
| **Cost per build** | The price of one build. |
| **Total cost** | The price of **Build quantity** builds. **(some items have no price)** means lines without a price are left out of both costs. |
| **Lead time** | The longest supplier lead time among the item blueprints you must buy for this **Build quantity**. **0 days** when stock covers everything; **Unknown** when something must be bought but none of those item blueprints has a supplier with a lead time. |

Both costs use the price tier that fits the amount: **Cost per build** prices one build's amounts, **Total cost** the amounts for **Build quantity** builds.
So with volume discounts, **Total cost** can be less than **Build quantity** times **Cost per build**.

### The costing table { #costing }

One row per item blueprint on the list:

| Column | Shows |
|---|---|
| **Unit** | The lot item blueprint's unit. **N/A** for an individual one. |
| **Needed** | The amount one build needs times **Build quantity**. The pill shows whether **In stock** covers it. |
| **In stock** | Free stock, counted as for [Available to build](#available-to-build). |
| **Supplier** | The first supplier on the item blueprint's **Suppliers & Pricing** tab (see [Item blueprints](item-blueprints/index.md)). |
| **Supplier code** | That supplier's code for the item blueprint. |
| **Unit price** | That supplier's price per unit for the **Needed** amount: the price tier with the highest **Min. qty** that the amount reaches. |
| **Total price** | **Unit price** times **Needed**. |
| **Lead time (d)** | That supplier's lead time in days. |

**Unit price** and **Total price** are blank when the item blueprint has no supplier or no price.

**Filter rows** has the groups **Type** (**Individual item**, **Lot item**) and **Needed** (**In stock**, **Not enough in stock**).
**In stock** means **In stock** covers **Needed**; **Not enough in stock** means it doesn't.
The search box looks in the name, the supplier, the supplier code and the `#ID`.
**Show columns** and **Export filtered rows** work as on any table.

### Download filtered suppliers { #suppliers-csv }

**Download filtered suppliers** downloads `<blueprint>-suppliers.csv` for the rows the table shows, after search and **Filter rows**.
It has one row per supplier, with **Supplier**, the partner's custom fields, **Note**, and **Item blueprints**: the item blueprints you buy from it, separated by `;`.
Without **View only** on **Partners**, the button reads **Download filtered suppliers (restricted)** and the file holds only supplier names and their item blueprints.

### Download filtered orders { #orders-zip }

1. Click **Download filtered orders**.
2. Under **Items**, choose **Missing only** or **All**.
3. Click **Download**.

| Choice | Amount to order per row |
|---|---|
| **Missing only** | **Needed** minus the stock above the item blueprint's **Min. stock**, so **Min. stock** stays in reserve. |
| **All** | The whole **Needed** amount. |

You get `<blueprint>-orders.zip` with one CSV file per supplier, named after it, and `no-supplier.csv` for item blueprints without a supplier.
Each file has the columns **Supplier code**, **Name**, **Unit**, **To order**, **Unit price**, **Total price** (both with your currency) and **Lead time (d)**, priced at the tier for the amount ordered.
Only the rows the table shows count, and rows with nothing to order are left out; if nothing is left, JAI Tool says **Nothing to download**.

## Custom fields { #custom-fields }

The **Custom fields** tab defines the extra fields every assembly built from this blueprint carries.
The editor works as described in [Custom fields](custom-fields.md).

- Each assembly of this blueprint shows the fields on its new and **Edit** forms, below **Note**, and on its **Overview**.
- On the Assemblies list you can add them as columns under **Show columns**, and all but text fields as filters under **Filter rows**.
- **Edit multiple** offers them when every ticked assembly has this blueprint.
- An assembly import takes them as `cf_…` columns.
- A **Unique** text field's values are compared among this blueprint's assemblies only.

When you change the fields of a blueprint that assemblies already use, **Save** first asks **Apply to N assemblies?**
Removing a field deletes its values from those assemblies, and turning a field into a date clears the values that don't read as dates; **Continue** is then shown in red.

## Duplicating { #copy }

Click **Duplicate** on the **Overview**, or :app-lucide-copy: in a row.
The new blueprint form opens with:

- **Name** set to *name* `(copy)`, or `(copy 2)` and so on when that is taken.
- The same **Thumbnail**, **Availability alarm**, **Min. available to build** and **Note**.

When you save, the copy also gets the original's **Added blueprints** list with its amounts and its custom field definitions.
Assemblies, gallery, files and history aren't copied.

## Deleting { #delete }

You can delete an assembly blueprint only while no assembly is built from it; until then **Delete** is greyed out.
An assembly's blueprint can't be changed, so delete those assemblies first if you really want the blueprint gone.
Click **Delete** on the **Overview**, or :app-lucide-trash: in a row, and confirm.
A deleted blueprint goes to [Restore deleted](trash.md).

## Import { #import }

Click **Import** on the list, pick what to import under **Select template**, and drop a CSV file (see [Import](../basics/import.md) for the general rules).
Import needs **Create/Edit** on **Assemblies - Blueprints**.

### Blueprints

Each row creates a new assembly blueprint; a name already in use is refused.

| Column | Takes |
|---|---|
| `name` * | The name. |
| `min_buildable` | **Min. available to build**, a whole number. Blank leaves the alarm off. |
| `note` | Free text. |

### Custom fields

Each row defines one custom field on an assembly blueprint, as on the [Custom fields](#custom-fields) tab.

| Column | Takes |
|---|---|
| `assembly_blueprint_name` * | An assembly blueprint name. |
| `label` * | The field's label. A label the blueprint already has changes that field. |
| `type` | `text`, `checkbox`, `radio`, `dropdown` or `date`. |
| `options` | For `radio` and `dropdown`: the options, separated by a vertical bar (&#124;). |
| `unique` | `true` or `false`, for `text` fields only. |

Fields the file leaves out are kept.

### Add blueprints

Each row puts an item blueprint on an assembly blueprint's **Added blueprints** list, on its [Add blueprints](#items) tab.

| Column | Takes |
|---|---|
| `assembly_blueprint_name` * | An assembly blueprint name. |
| `item_blueprint_name` * | An item blueprint name. |
| `amount` * | The amount one build needs, more than zero. |

An item blueprint already on the list gets the new amount; item blueprints the file leaves out are kept.
