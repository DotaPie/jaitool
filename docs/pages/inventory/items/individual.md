---
icon: app/lucide/item
---

# Individual items

The list of every individual item: each row is one physical unit, such as a laptop or a sensor board.
It is under **Items** > **Individual items** in the sidebar.
You need **View only** on the **Items** area to see it, **Create/Edit** to create, edit, assign and import items, and **Create/Edit/Delete** to delete them.

For what an individual item is and its record, see [Items](index.md).
Search, filters, columns, sorting, paging and selecting rows work as described in [Tables](../../basics/tables.md).

[![The Individual items list](../../assets/screenshots/items-individual.png)](../../assets/screenshots/items-individual.png)

## Status filter bar { #status-bar }

The bar above the table counts the items by status.
Click a count to show only those items; click it again, or **Items**, to show all.

| Count | Items it counts |
| --- | --- |
| **Items** | Every individual item. This is the default view. |
| **Warehouse location** | Items at a warehouse location, including items in an assembly that is at one. |
| **Other location** | Items at a location that is not a warehouse, including items in an assembly that is at one. |
| **User** | Items held by a user, including items in an assembly held by a user. |
| **Overdue** | Items whose **Due date** is before today while they are with a user or at a non-warehouse location. |
| **In assembly** | Items built into an assembly. |
| **Faulty (not retired)** | Items marked faulty and not also retired. |
| **Reserved** | Items marked reserved. |
| **Retired** | Items marked retired. |
| **Filtered** | The rows the table shows with the current search and filters. |

Except **Items**, the counts follow the search box and the other filters, but not the status boxes in **Filter rows**, so each count is what clicking it shows.
See [Statuses](index.md#statuses).

## Columns { #columns }

| Column | What it shows |
| --- | --- |
| **ID** | The item's number, #ID. Always shown. |
| **Thumbnail** | The item's picture. |
| **Name** | The item's name, after :app-lucide-faulty:, :app-lucide-reserved: or :app-lucide-retired: when that status is on. |
| **Blueprint** | The blueprint, as a link. |
| **Category** | The blueprint's category. |
| **Manufacturer** | The blueprint's manufacturer. |
| **In assembly** | The assembly the item is built into, as a link. |
| **Customer** | The item's customer; for an item in an assembly, the assembly's customer after :app-lucide-link:. |
| **Assigned to** | The location (:app-lucide-location:) or user (:app-lucide-user:), in a coloured pill: warehouse location, other location or user. For an item in an assembly, the assembly's place after :app-lucide-link:. |
| **Assigned on** | When the item reached its current place. |
| **Due date** | The due date, in a pill coloured overdue or not overdue. |
| **Assigned by** | Who put the item in its current place. |
| **Created on**, **Created by** | When and by whom the item was created. |
| **Edited on**, **Edited by** | When and by whom it was last changed. |

**Show columns** also offers the custom fields of the individual blueprints, see [Custom fields](../custom-fields.md).

## Search and filters { #filters }

The search box finds items by name, #ID, blueprint, category, manufacturer, customer, location, user name or email, note, the blueprint's note, custom field values, and the assembly's name, location, customer and user.

**Filter rows** has these groups:

- **Assigned to**: **Warehouse location**, **Other location**, **User**.
- **Due date**: **Not overdue**, **Overdue**, **Not set**.
- **In assembly**: **Yes**, **No**.
- **Faulty**, **Reserved**, **Retired**: a switch for each, with a box for the status on and one for it off (for example **Faulty** and **Not faulty**).
- Dates: **Assigned on**, **Created on**, **Edited on**, each with **From** and **To**.
- **Custom fields**: values of the blueprints' custom fields.

All status boxes are ticked by default.

## Row actions { #row-actions }

| Button | What it does |
| --- | --- |
| :app-lucide-wrench: **Maintenance** | Opens the item's [Maintenance](index.md#maintenance) tab. |
| :app-lucide-move: **Assign** | Moves the item to a location or user, see [Assigning items](index.md#move). Greyed for an item in an assembly. |
| :app-lucide-copy: **Duplicate** | Opens a new item form filled in from this item, see [Duplicating an item](index.md#duplicate). |
| :app-lucide-trash: **Delete** | Deletes the item after you confirm. Greyed for an item in an assembly, see [Deleting an item](index.md#delete). |

Click anywhere else on a row to open the item.

## Creating an individual item { #new }

1. Click **New individual item**.
2. Choose the **Blueprint**.
   The blueprint's custom fields appear.
   **Name** is prefilled with the generated name.
3. Type a **Name** of your own, or leave the prefilled one to get `<blueprint name> #<ID>`.
4. Fill in the other fields.
5. Click **Save**.

The new item's Overview opens.
**Clear form** empties the form.

[![The New individual item form](../../assets/screenshots/item-new.png)](../../assets/screenshots/item-new.png)

| Field | What it does |
| --- | --- |
| **Create multiple at once** | Creates several items in one save, with the same values. Switch it on and enter the **Amount** (1 to 500, starts at 2). **Name** is then disabled and each item gets its generated name. After saving you return to the list. New items only. |
| **Blueprint** * | An individual item blueprint. Can't be changed after the item is saved. |
| **Name** | Optional, unique across items and assemblies (:app-lucide-unique:). Blank, or the prefilled pattern, gives the generated name. See [Names and IDs](index.md#names). |
| **Thumbnail** | Starts with the blueprint's picture. Click it to choose another picture or to clear it. |
| **State** | The switches :app-lucide-faulty: **Faulty**, :app-lucide-reserved: **Reserved** and :app-lucide-retired: **Retired**. All off by default. See [Statuses](index.md#statuses). |
| **Customer** | Optional. A [partner](../partners.md) with the Customer role. |
| **Assigned to** * | **Location** or **User**. The location list starts at the **Warehouse location for new items** (:app-lucide-star:); warehouse locations show :app-lucide-warehouse:. The user list shows active users by email address. |
| **Due date** | Shown only for a user or a non-warehouse location. Optional. The item is overdue once this date has passed. |
| **Note** | Free text. The list search finds it. |
| Custom fields | The blueprint's custom fields. A unique one must not repeat among the items of this blueprint. |

The **Edit** tab uses the same form, see [Editing an item](index.md#edit).

## Bulk actions { #bulk-actions }

Tick rows, then click a button above the table.
**Assign multiple** and **Edit multiple** need **Create/Edit**, **Delete multiple** needs **Create/Edit/Delete**.

### Assign multiple { #assign-multiple }

:app-lucide-move: **Assign multiple** moves the ticked items to one location or user, with an optional due date.
Items in an assembly are skipped.
See [Assigning items](index.md#move).

[![The Assign dialog](../../assets/screenshots/table-assign-multiple.png)](../../assets/screenshots/table-assign-multiple.png)

### Edit multiple { #edit-multiple }

:app-lucide-pencil: **Edit multiple** changes chosen fields on every ticked item.

1. Tick the rows and click **Edit multiple**.
2. In the dialog, tick the box before each field you want to change, then set its value.
   Fields you don't tick stay as they are on every item.
3. Click **Apply**.

[![Edit multiple for three items in assemblies](../../assets/screenshots/table-edit-multiple.png)](../../assets/screenshots/table-edit-multiple.png)

| Field | Notes |
| --- | --- |
| **Name** | Only when one row is ticked. Blank gives the generated name. |
| **Thumbnail** | Shows the picture every ticked item has, or :app-lucide-gallery: when they differ. Click it to choose a new picture for every item, or **Remove** to clear them all; left as it is, each item keeps its own. See [Edit multiple](../../basics/tables.md#edit). |
| **Faulty**, **Reserved**, **Retired** | Sets the status on or off. |
| **Customer** | `-` removes the customer. Hidden when any ticked item is in an assembly. |
| **Assigned to** * | **Location** or **User**, then the place. Hidden when any ticked item is in an assembly. For a user or a non-warehouse location a **Due date** box appears; the date you give replaces each item's, and leaving it empty removes it. |
| **Note** | Replaces the note. |
| Custom fields | Only when every ticked item uses the same blueprint. A unique field can be set only when one row is ticked. |

The message tells you how many rows were saved, or "Nothing changed".

### Delete multiple { #delete-multiple }

:app-lucide-trash: **Delete multiple** asks you to confirm, listing the items, then deletes them.
Items in an assembly are left out of the list; if every ticked item is in one, a red message says "Part of an assembly".
Deleted items go to [Restore deleted](../trash.md).

### Generate labels { #labels }

:app-lucide-qr: **Generate labels** makes QR labels for the ticked items, see [Labels](../../labels.md).
Anyone who can see the list can use it.

## Import { #import }

:app-lucide-upload: **Import** creates new individual items from a CSV file.
It needs **Create/Edit** on **Items**.
How importing works in general is explained in [Import from CSV](../../basics/import.md).

**Template for** picks a blueprint: the guide and the downloaded template then include that blueprint's custom fields.
A file may still mix blueprints; each row is checked against its own blueprint's custom fields.

| CSV column | What to put in it |
| --- | --- |
| `item_blueprint_name` * | The name of an individual item blueprint. |
| `name` | Unique. Blank means `<blueprint name> #<ID>`. |
| `faulty` | true/false. |
| `reserved` | true/false. |
| `retired` | true/false. |
| `customer_name` | A partner name; the partner must have the Customer role. |
| `assigned_to` | A location name, or a user's email address. Blank means the **Warehouse location for new items**. |
| `due_date` | A date in the app's date format. Only with a user or a non-warehouse location in `assigned_to`. |
| `note` | Free text. |
| `cf_...` | One column per custom field of the template's blueprint, such as `cf_serial_number`. A checkbox field takes true/false, a date field a date, a radio or dropdown field one of its options. A unique field must not repeat among the blueprint's items. A value for a field the row's blueprint doesn't have is refused. |

The import only creates items: a name already in use is refused.
