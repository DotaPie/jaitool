---
icon: app/lucide/assembly
---

# Assemblies

An assembly is one build of an [assembly blueprint](assembly-blueprints.md): items put together into one product, for a customer, kept at a location or with a user.
Open it from the sidebar: **Assemblies**, tab **Assemblies**.
You need the **Assemblies** permission area: **View only** to see assemblies, **Create/Edit** to create, edit, fill, assign and import them, **Create/Edit/Delete** to delete them.
Whatever creates new items also needs **Create/Edit** on **Items**: **Auto create missing items**, the **Create & assign automatically everything above.** switch when creating or duplicating, and the **Add items - Create missing items** import. Without it those are greyed out, or refused on import with "Creating new items needs Create/Edit on Items."; adding items you already have still works.

[![The Assemblies list with its status filter bar](../assets/screenshots/assemblies.png)](../assets/screenshots/assemblies.png)

## How an assembly works { #how }

- Every assembly is built from one assembly blueprint, which you pick when you create it and can't change afterwards.
- The blueprint lists the item blueprints one build needs and how much of each; the assembly's **Add items** tab compares what is inside with that list.
- An assembly holds individual items, which move into it, and amounts of lot items, which are taken off the lot's quantity on hand.
- An individual item can be in only one assembly at a time; one lot can supply several assemblies.
- Items inside an assembly take its **Assigned to** and **Customer**: when you move the assembly, everything in it moves too.
- You set the **Status** yourself; JAI Tool never changes it on its own.

The **Assemblies** page has three tabs: **Assemblies** (this page), **Blueprints** (see [Assembly blueprints](assembly-blueprints.md)) and **Order list** (what to buy for your builds, see [Order list](order-list.md#assemblies)).
The **Order list** tab needs **View only** on **Items - Blueprints**.

## Statuses { #statuses }

| Status | Meaning |
|---|---|
| **Not started** | Every new assembly starts here, including copies and imported ones. |
| **In progress** | The build is under way. |
| **Halted** | The build is paused on purpose. |
| **Completed** | The build is finished. You can pick it only when every item blueprint on the **Add items** tab is complete. |

You change the status on the **Edit** tab or with **Edit multiple**.
While items are still missing, **Completed** is greyed out in the **Status** list.
An assembly whose blueprint lists no item blueprints can never be completed.
An assembly that is already completed keeps its status if you later remove items from it.

**Not started** and **In progress** assemblies are open builds: the items they still miss count on the [Order list](order-list.md#assemblies).
**Halted** and **Completed** assemblies don't.

A **Completed** assembly can be sold on a [sale invoice](invoices.md#sales): it then takes the sale's customer and moves to the sale's **Assign to**, its History says "Sold on invoice ...", and its Overview shows a **Sale** row.

### Overdue { #overdue }

An assembly is **Overdue** when its **Due date** is before today and it is assigned to a user or to a location that isn't a warehouse location.
Only those placements hold a due date: the **Due date** field appears only for them, and assigning the assembly to a warehouse location clears it.
**Overdue** isn't a status: it is a count in the status filter bar and an option of the **Due date** group in **Filter rows**, next to **Not overdue** and **Not set**.

## The list { #list }

The table works like every list in JAI Tool: see [Tables](../basics/tables.md) for search, **Filter rows**, **Show columns**, sorting, paging, selecting rows and **Export filtered rows**.

The status filter bar counts:

| Count | Rows |
|---|---|
| **Assemblies** | All assemblies. |
| **Warehouse location** | Assigned to a warehouse location. |
| **Other location** | Assigned to a location that isn't a warehouse location. |
| **User** | Assigned to a user. |
| **Overdue** | See [Overdue](#overdue). |
| **Not started**, **In progress**, **Halted**, **Completed** | One count per [status](#statuses). |

**Filter rows** has the groups **Status**, **Assigned to** and **Due date**, the dates **Assigned on**, **Created on** and **Edited on**, and the custom fields you pick.

Columns:

| Column | Shows |
|---|---|
| **ID** | The assembly's number. |
| **Thumbnail** | Its picture. |
| **Name** | Its name. |
| **Blueprint** | The assembly blueprint it is built from. |
| **Customer** | Its customer. |
| **Manufacturer** | Its manufacturer. |
| **Assigned to** | The location or user it is assigned to. |
| **Items assigned** | How many of the blueprint's item blueprints are complete, out of how many it lists, for example `4/10`. **N/A** when the blueprint lists none. |
| **Assigned on** | When the assembly reached its current place. |
| **Due date** | The due date, in a pill coloured overdue or not overdue. |
| **Assigned by** | Who put the assembly in its current place. |
| **Created on**, **Created by**, **Edited on**, **Edited by** | Record dates and users. |
| **Status** | Its [status](#statuses). |

Under **Show columns** you can also add the custom fields of every assembly blueprint (see [Custom fields](custom-fields.md)).

The search box looks in the name, the blueprint's name and note, the customer, the manufacturer, the assigned location or user, the note, custom field values, the status and the `#ID`.

Row actions:

| Button | Does |
|---|---|
| :app-lucide-wrench: **Maintenance** | Opens the [Maintenance](#maintenance) tab. |
| :app-lucide-item_plus: **Add items** | Opens the [Add items](#items) tab. |
| :app-lucide-move: **Assign** | [Assigns](#move) this assembly elsewhere. |
| :app-lucide-copy: **Duplicate** | [Copies](#copy) the assembly. |
| :app-lucide-trash: **Delete** | [Deletes](#delete) the assembly. |

The toolbar holds **Import**, **Export filtered rows**, the bulk actions **Assign multiple** (:app-lucide-move:), **Edit multiple** (:app-lucide-pencil:), **Delete multiple** (:app-lucide-trash:) and **Generate labels** (:app-lucide-qr:), and **New assembly** (:app-lucide-plus:).
When space is short, these buttons show only their icons.

## Creating an assembly { #new }

1. Click **New assembly** (:app-lucide-plus:).
2. Pick the **Blueprint**.
   The form adds the blueprint's custom fields, prefills **Name** and offers the blueprint's picture as **Thumbnail**.
3. Fill in the other fields (see the table below) and click **Save**.
4. If the blueprint lists item blueprints, the **New assembly** dialog asks "Do you want to create 1 assembly?" and lists them with the amount each build needs; a long list scrolls.
   Switch on **Create & assign automatically everything above.** to fill the assembly now, or leave it off to create it empty and fill it later on the [Add items](#items) tab.
5. Click **Create**.

One new assembly opens on its **Overview**; several take you back to the list.

[![The New assembly form](../assets/screenshots/assembly-new.png)](../assets/screenshots/assembly-new.png)

| Field | What it does |
|---|---|
| **Create multiple at once** | Creates several assemblies with the same values. Switch it on and enter an **Amount** from 1 to 100. Each one gets a generated name, so **Name** is disabled. |
| **Blueprint** * | The assembly blueprint to build. Fixed once saved. |
| **Name** :app-lucide-unique: | Optional, up to 200 characters. Leave it blank, or as prefilled, to get the generated name `<blueprint name> #<ID>`. A name you type must not be used by another assembly or item (capitals don't count), can't be an email address, and can't end in `#` and a number. |
| **Thumbnail** | The picture shown in lists and on the **Overview**. A new assembly takes the blueprint's picture; empty the picker to have none. |
| **Customer** | Optional. A [partner](partners.md) with the Customer role. Items inside the assembly show this customer. |
| **Manufacturer** | Optional. A [partner](partners.md) with the Manufacturer role. |
| **Assigned to** * | **Location** or **User**. A new assembly starts at the **Warehouse location for new items** set in [System settings](../system-settings.md). The user list holds active accounts. Items inside the assembly follow it. |
| **Due date** | Shown only when **Assigned to** is a user or a location that isn't a warehouse location. Makes the assembly [Overdue](#overdue) once it has passed. |
| **Note** | Free text. The list's search reads it. |
| Custom fields | One field per custom field defined on the blueprint's [Custom fields](assembly-blueprints.md#custom-fields) tab, below **Note**. |

### Filling it at creation { #fill }

[![The Create assembly dialog listing the blueprint's item blueprints](../assets/screenshots/assembly-create-confirm.png)](../assets/screenshots/assembly-create-confirm.png)

**Create & assign automatically everything above.** in the **New assembly** dialog does this:

- For each individual item blueprint it creates new items right inside the assembly; it doesn't take existing items from stock.
- For each lot item blueprint it takes the amount from lots in stock at warehouse locations.
- If the lots in stock can't cover the amounts for every assembly you are creating, nothing is created and the form lists each shortage as "*name* needs *x*, but only *y* is on hand."
  Add stock, create fewer at once, or create the assembly empty and fill it later.

!!! tip
    To use individual items you already have in stock, leave the switch off and use [Auto add all from stock](#assign-from-stock) on the **Add items** tab.

## The assembly record { #overview }

Click a row to open the assembly.
Its tabs are **Overview**, **Edit**, **History**, **Gallery** and **Files** (see [Records](../basics/records.md)), then **Maintenance** and **Add items**.
The **Maintenance** tab shows how many maintenance records the assembly has; the **Add items** tab shows its progress, for example **(4/10)**.

[![An assembly's Overview tab](../assets/screenshots/assembly.png)](../assets/screenshots/assembly.png)

The **Overview** shows **Name**, **Blueprint**, **Customer**, **Manufacturer**, **Status**, **Assigned to**, **Assigned on**, **Assigned by**, **Due date** (when set), **Sale** (when sold), **Created on**, **Created by**, **Edited on**, **Edited by**, **Note** and the custom fields, with the picture beside them.
Its buttons are **Generate label** (see [Labels](#labels)), **Delete** (see [Deleting](#delete)) and **Duplicate** (see [Duplicating](#copy)).

The **History** tab records, among other changes, every item added to or removed from the assembly.

### Editing { #edit }

The **Edit** tab has the fields of the new assembly form, without **Create multiple at once** and with **Status**.
**Blueprint** is locked (:app-lucide-lock:).
Clear **Name** to get the generated name back.
Changing **Assigned to** moves everything inside the assembly with it.

## Add items { #items }

The **Add items** tab is where you fill the assembly.
Its count, for example **(4/10)**, is the number of complete item blueprints out of the number the blueprint lists; the list's **Items assigned** column shows the same figure.
It counts item blueprints, not units: twelve screws of one item blueprint make one line.

[![The Add items tab of an assembly that still misses items](../assets/screenshots/assembly-items-missing.png)](../assets/screenshots/assembly-items-missing.png)

### Required item blueprints { #required }

The upper table lists the item blueprints the assembly's blueprint asks for.

| Column | Shows |
|---|---|
| **Needed** | The amount one build needs, from the blueprint. |
| **Remaining** | The amount still missing from this assembly. |
| **Available** | How much you could add right now (see [What counts as available](#available)). |

The **Remaining** pill, and the **Remaining** group of **Filter rows**, sort each line into one of three states:

| State | Meaning |
|---|---|
| **Already added** | Nothing is missing. |
| **Ready to add** | **Available** covers what is missing. |
| **Not enough available** | **Available** is less than what is missing. |

Click a row to pick that item blueprint: the **Items** table below then shows only its items, and the auto buttons act on it alone.
Click the row again to go back to all missing item blueprints.

### What counts as available { #available }

An item counts as available when all of these hold:

- It sits at a warehouse location, not with a user or at another location.
- It isn't in any assembly.
- For a lot: it has some quantity on hand.
- It isn't faulty, reserved or retired (see [below](#allow)).

The **Available** column adds these up per item blueprint.
The **Available** list under **Items** shows them for the item blueprints the assembly still misses, or for the row you picked.

### Adding items { #add-item }

Under **Items**, switch to **Available** to see the items you can add.
Its columns are **ID**, **Thumbnail**, **Item**, **Item blueprint**, **Quantity** (a lot's quantity on hand), **Category**, **Customer** and **Assigned to**.
**Item** carries :app-lucide-item: for an individual item or :app-lucide-lot: for a lot.

1. For a lot, type the amount in the row's **Amount** box.
   It is prefilled with what is missing or what is on hand, whichever is less.
2. Click :app-lucide-item_plus: (**Add**) in the row, or tick several rows and click **Add selected items**.

- An individual item moves into the assembly, and JAI Tool remembers the warehouse location it came from.
- A lot amount is taken off the lot's quantity on hand.
- An amount must be more than zero, no more than is missing and no more than is on hand.
- Amounts are whole numbers, except in a unit that takes decimals (see [Units of measure](items/index.md#units)).

JAI Tool refuses an item it can't add and says why, for example **Already complete**, **In another assembly**, **Not at a warehouse location**, **Marked faulty**, **Reserved** or **Retired**.

**Add items on phone** (:app-lucide-phone:) shows a QR code that opens this assembly's **Add items** page in the phone app, where you scan item labels to add them (see [Phone app](../phone.md)).

### Auto add from stock { #assign-from-stock }

**Auto add all from stock** fills every missing item blueprint from available stock; with a row picked, **Auto add from stock** fills that one only.

1. Click the button.
   A dialog says for how many blueprints, such as "Do you want to add the items of 3 blueprints from stock?", and lists the amount of each; a long list scrolls.
2. Click the button in the dialog to confirm.

It takes items at the **Warehouse location for new items** first, then the oldest items.
For lots, those at the **Warehouse location for new items** come first, then the rest, each largest first; it goes on to the next lot when one isn't enough.
Faulty, reserved and retired items are never taken (see [Faulty, reserved and retired items](#allow)).
If stock runs out, it adds what there is and reports how many parts are still short.
The button is greyed out while no missing item blueprint has anything available.

### Auto create missing items { #create-missing }

**Auto create all missing items** creates new stock for everything still missing; with a row picked, **Auto create missing items** does it for that one only.

1. Click the button.
   A dialog says for how many blueprints, such as "Do you want to create the missing items of 3 blueprints?", and lists the amount of each; a long list scrolls.
2. Pick the **Warehouse location** the new stock belongs to.
   It starts at the **Warehouse location for new items**.
3. Click the button in the dialog to confirm.

- For an individual item blueprint it creates the missing number of new items inside the assembly.
  If you remove one later, it goes to the warehouse location you picked.
- For a lot item blueprint it adds the missing amount to the assembly from the lot at that warehouse location, creating an empty lot there if there is none.
  The lot's quantity on hand doesn't change.

!!! note
    Auto create adds stock that JAI Tool didn't know about.
    Use it for parts you have but never recorded; for recorded stock use [Auto add from stock](#assign-from-stock), or the same parts count twice.

### Added items { #added }

Switch to **Added** to see what the assembly holds: individual items, and lot amounts (marked :app-lucide-lot: :app-lucide-split:).
Each individual item has its own row.
A lot has one row per assembly: adding more from the same lot raises that row's **Quantity**, while amounts from other lots of the same blueprint get rows of their own.

| Column | Shows |
|---|---|
| **Quantity** | The amount of a lot in this assembly. **N/A** for an individual item. |
| **Item blueprint**, **Category** | The item's item blueprint and its category. |
| **Customer**, **Assigned to** | The assembly's, which items inside take over. |
| **On blueprint** | **Yes** when the item's item blueprint is on the assembly blueprint's list, **No** when it isn't (for example after it was removed from the blueprint). |

**Filter rows** has the groups **Type** (**Individual item**, **Lot item**) and **On blueprint** (**Yes**, **No**).
The search also looks in the items' notes and custom field values, where serial numbers often live.
The toolbar holds **Generate labels** (see [Labels](#labels)) and **Remove selected items**.

### Removing items { #remove-item }

1. Click :app-lucide-close: (**Remove from assembly**) in a row, or tick several rows and click **Remove selected items**.
2. Confirm with **Remove**.

- An individual item goes back to the warehouse location it came from, or was created for.
  If that location is deleted or no longer a warehouse location, it goes to the **Warehouse location for new items**.
  Its customer is cleared.
- A lot amount goes back onto its lot's quantity on hand.

The assembly's status doesn't change.

### Faulty, reserved and retired items { #allow }

Faulty, reserved and retired items can't go into an assembly.
They don't count in **Available**, aren't offered under **Available**, and adding one by hand, on the phone or by import is refused with "Marked faulty", "Reserved" or "Retired".
To use a reserved item, untick **Reserved** on the item first.
The same rule gives the blueprint's **Available to build** and **In stock** figures (see [Assembly blueprints](assembly-blueprints.md#available-to-build)), so they always agree with **Available**.
Items marked later, while already in an assembly, stay there.

## Maintenance { #maintenance }

The **Maintenance** tab lists the [maintenance records](maintenance.md) of this assembly, in a table like the one on the **Maintenance** page.
**New maintenance** opens a new record with this assembly already filled in.
The tab needs **View only** on **Maintenance**; without it, the tab is greyed out.

## Assigning { #move }

1. Click :app-lucide-move: (**Assign**) in a row, or tick several rows and click **Assign multiple** (:app-lucide-move:).
2. In the **Assign** dialog (**Assign multiple** for several rows), choose **Location** or **User** under **Assign to** and pick one.
3. For a user or a location that isn't a warehouse location, set a **Due date** if you want one; leaving it empty removes any due date.
   For a single assembly the box starts with its current due date.
4. Click **Apply**.

Everything inside the assemblies moves with them.

## Edit multiple { #edit-multiple }

Tick rows and click **Edit multiple** (:app-lucide-pencil:), tick the fields to change, fill them in and click **Apply** (see [Tables](../basics/tables.md)).
For assemblies you can change:

- **Name**, only when you ticked a single row.
- **Thumbnail**: a new picture for every ticked assembly, or **Remove** to clear them all; it shows the one they all have, or :app-lucide-gallery: when they differ (see [Edit multiple](../basics/tables.md#edit)).
- **Status**: JAI Tool refuses the whole change if it would complete an assembly that still misses items.
- **Customer** and **Manufacturer**.
- **Assigned to**, with a **Due date** box for a user or a location that isn't a warehouse location, as in [Assign multiple](#move): the date you give replaces each assembly's, and leaving it empty removes it.
- **Note**.
- Custom fields, only when every ticked assembly has the same blueprint; a **Unique** field only when you ticked a single row.

## Duplicating { #copy }

1. Click **Duplicate** on the **Overview**, or :app-lucide-copy: in a row.
   The **Duplicate** dialog asks "Do you want to duplicate *name*?" and lists what the assembly holds.
2. If it holds anything, switch on **Create & assign automatically everything above.** to copy the contents too.
3. Click **Continue**.
   The new assembly form opens, filled from the original.
4. Check the fields and click **Save**.

| Copied | Not copied |
|---|---|
| **Blueprint** (locked), **Thumbnail**, **Customer**, **Manufacturer**, **Assigned to**, **Note**, custom field values | **Status** (the copy starts **Not started**), **Due date**, gallery, files, history, maintenance records |

**Name** becomes *name* `(copy)`, or `(copy 2)` and so on when that name is taken.
If the original's name was generated, the copy gets a generated name of its own.
Change any unique custom field value first, or the save is refused.

With the contents switch on:

- Each individual item inside is created again as a new item, with the same item blueprint, custom field values (unique ones start empty), faulty, reserved and retired marks and picture.
- Each lot amount is taken again from the same lot.
- The form says how many items it will create when you save.
- If a lot hasn't enough on hand, the dialog lists the shortage and you can only continue without the contents.

**Create multiple at once** works for copies too.

## Deleting { #delete }

1. Click **Delete** on the **Overview**, or :app-lucide-trash: in a row.
   The **Delete** dialog asks "Do you want to delete *name*?" and lists what the assembly holds.
2. Decide on **Delete also items in this assembly?**
3. Click **Delete**.

| **Delete also items in this assembly?** | Individual items inside | Lot amounts inside |
|---|---|---|
| Off | Go back to stock, as when you [remove them](#remove-item). | Go back onto their lots. |
| On | Are deleted with the assembly. | Go back onto their lots. |

The switch is greyed out unless you also have **Create/Edit/Delete** on **Items**; pointing at it says so.

To delete several, tick them and click **Delete multiple** (:app-lucide-trash:).
The **Delete multiple** dialog asks "Do you want to delete N assemblies?" and lists the contents of each, with the switch **Delete also items in these assemblies?**

Deleted assemblies, and items deleted with them, go to [Restore deleted](trash.md), where an admin can bring an assembly back together with its contents.

## Labels { #labels }

| Where | Prints |
|---|---|
| **Generate labels** (:app-lucide-qr:) on the list | One label per ticked assembly. |
| **Generate label** on the **Overview** | This assembly's label. |
| **Generate labels** on **Add items**, **Added** | One label per individual item inside the assembly; lot amounts get none. Greyed out when the assembly holds no individual items. |

An assembly's QR code opens the assembly; scanned with a phone camera, it opens the assembly in the [phone app](../phone.md).
Printing item labels also needs **View only** on **Items**.
See [Labels](../labels.md) for the print options.

## Import { #import }

Click **Import** on the list, pick what to import under **Select template**, and drop a CSV file (see [Import](../basics/import.md) for the general rules).
Import needs **Create/Edit** on **Assemblies**.

### Assemblies

Each row creates a new assembly in status **Not started**; a name already in use is refused, so existing assemblies aren't changed.
Pick a blueprint under **Template for** to get its custom field columns in the template; one file can still mix blueprints.

| Column | Takes |
|---|---|
| `assembly_blueprint_name` * | An assembly blueprint name. |
| `name` | The name. Blank means `<blueprint name> #<ID>`. |
| `customer_name` | A partner name; the partner must have the Customer role. |
| `manufacturer_name` | A partner name; the partner must have the Manufacturer role. |
| `assigned_to` | A location name, or a user's email address. Blank means the **Warehouse location for new items**. |
| `due_date` | A date, only on a row assigned to a user or to a location that isn't a warehouse location. |
| `note` | Free text. |
| `cf_…` | One column per custom field of the blueprint picked under **Template for**. A row may fill only fields its own blueprint has. |

### Add items - Existing items

Each row puts an item you already have into an existing assembly, with the same checks as **Add**.

| Column | Takes |
|---|---|
| `assembly_name` * | An assembly name. |
| `item_name` * | An item name. |
| `quantity` * | How much of a lot, or `1` for an individual item. |

### Add items - Create missing items

Each row creates new stock inside an existing assembly, as [Auto create missing items](#create-missing) does, so it also needs **Create/Edit** on **Items**.

| Column | Takes |
|---|---|
| `assembly_name` * | An assembly name. |
| `item_blueprint_name` * | An item blueprint name that the assembly's blueprint asks for. |
| `quantity` * | How much of a lot, or how many new individual items. At most what the assembly still misses. |
| `warehouse_location_name` | Where the new stock belongs. Blank means the **Warehouse location for new items**. |
