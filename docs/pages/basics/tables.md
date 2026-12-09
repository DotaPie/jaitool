---
icon: app/lucide/list
---

# Tables

Every section of JAI Tool lists its records in a table, and every table works the same way: search, a status filter bar, **Filter rows**, **Show columns**, sorting, paging, row buttons and, where the section has them, bulk actions.
This page explains these controls once, with **Items** > **Individual items** as the example.
Each section's page lists its own columns, filters and actions.

You need at least **View only** in a section's area to see its table.
Searching, filtering, sorting, exporting and generating labels never need more.
Buttons that change records are greyed out until you have the rung they need; see [Permissions](../inventory/users.md#permissions).
Point at a greyed-out button to see why, such as "Needs Create/Edit permission on Items"; rest on a button that shows only an icon for a second to see its name.
Icons that mark something, such as :app-lucide-faulty: or :app-lucide-link:, name it the same way, such as "Faulty" or "Inherited from an assembly".

[![Individual items table](../assets/screenshots/items-individual.png)](../assets/screenshots/items-individual.png)

Above the table you find, from top to bottom and left to right:

- The [status filter bar](#status-filter) with its counts.
- **Search rows...**, **Filter rows** (:app-lucide-filter:), **Show columns** (:app-lucide-columns:), **Import** (:app-lucide-upload:) and **Export filtered rows** (:app-lucide-download:).
- The section's bulk buttons, such as **Assign multiple** (:app-lucide-move:), **Edit multiple** (:app-lucide-pencil:), **Delete multiple** (:app-lucide-trash:) and **Generate labels** (:app-lucide-qr:).
- The button that creates a record, such as **New individual item** (:app-lucide-plus:).

When the window is too narrow for the whole toolbar on one line, its buttons show only their icons, as in the picture above.
Some sections add their own buttons, such as **Edit custom fields** (see [Custom fields](../inventory/custom-fields.md)) and **Edit default thumbnail** (see [Default thumbnails](records.md#default-thumbnail)).

When nothing matches, the table says "Nothing to show here."

## Search { #search }

Type in **Search rows...** and the table narrows as you type.

- The search ignores upper and lower case and matches any part of the text.
- It looks at the row's own name and note, and at the names it shows from other records.
  On **Individual items** that is the name, the blueprint and its note, the category, the manufacturer, the customer, the location or user the item is assigned to (first name, last name or email), the assembly it is in, and the item's custom field values.
- In most tables, a number, with or without `#` in front (`143` or `#143`), also finds the row with that ID.
- Checkbox custom fields are not searched.

Search works together with the filters: a row must match both.
Empty the box to stop searching.

## Status filter bar { #status-filter }

The bar above the toolbar counts rows by state, and each count is a one-click filter.
On **Individual items** it shows **Items**, **Warehouse location**, **Other location**, **User**, **Overdue**, **In assembly**, **Faulty (not retired)**, **Reserved** and **Retired**, and on the right **Filtered**.
Each section's page explains its own states.

- The first button (**Items** with the total) counts every record of the section, whatever the search and filters.
  Click it to see every row again: it clears the search, every filter and the sorting.
  It is highlighted while nothing narrows the table.
- Each other button counts the rows in that state among the rows your search, date ranges and custom field filters leave.
  Click it to show only those rows: it sets the state boxes of **Filter rows** to that state and keeps your search, sorting, date ranges and custom field filters.
  The button stays highlighted; click it again to go back to the default state boxes.
- **Filtered** is not a button.
  It is the number of rows the table lists right now, over all pages.

Some sections show more figures on the right, such as totals.
These are information only.

## Filter rows { #filter }

Click **Filter rows** (:app-lucide-filter:) to open its panel.
Every change applies at once; click outside the panel to close it.

[![Filter rows panel on Individual items](../assets/screenshots/table-filter.png)](../assets/screenshots/table-filter.png)

### States { #filter-states }

The state boxes come in groups, each under a heading such as **- Assigned to -**, **- Due date -** or **- In assembly -**.
A coloured dot beside a box is the colour that state has in the table.

- A row is shown when it matches at least one ticked box in every group.
- A group with every box ticked does not narrow the table.
- A group with no box ticked hides every row.
- Tick or untick a heading's box to tick or untick its whole group.

Every box starts ticked, unless a section's page says otherwise.

Some groups sit behind tabs, such as **Faulty**, **Reserved** and **Retired** on **Individual items**.
Click a tab to see its boxes, for example **Faulty** and **Not faulty**.
A tab's label is highlighted while its boxes narrow the table.

### Date ranges { #filter-dates }

Below the states, a row of tabs names the table's date columns; on **Individual items** they are **Assigned on**, **Created on** and **Edited on**.

1. Click the tab of the date to filter by.
2. Tick **From**, **To** or both, and pick a date in each.
3. The table shows rows whose date falls in the range, both days included.

Untick **From** or **To** to drop that end.
You can set a range on several tabs at once; a row must fall in all of them.
A tab's label is highlighted while it has a range.
Dates are typed in the date format set in [System settings](../system-settings.md#general).

### Custom fields { #filter-custom }

The **- Custom fields -** part filters by [custom fields](../inventory/custom-fields.md) of the types **Checkbox**, **Radio**, **Dropdown** and **Date**.
**Text** fields cannot be filtered here; search for their values instead.

In **Items** and **Assemblies**, where each blueprint has its own fields, you first add a field to the panel:

1. Type part of the field's name, or of its blueprint's name, in **Find a custom field...**.
2. Click the field in the list.
   Each field shows its blueprint in brackets, with "+2" and so on when more blueprints have a field of that name; point at it to see them all.

The field stays in the panel until you remove it with :app-lucide-close:.
In other sections, every field that can filter is listed already.

To filter by a field:

1. Tick the box before the field's name to turn its filter on.
2. Click the name to open its values.
3. Tick the values to keep.
   A **Checkbox** field offers **Yes** and **No**, a **Radio** or **Dropdown** field offers its options, and every field also offers **None** for rows with no value.
   A **Date** field offers **From** and **To** instead.

The figure beside the name, such as "1/3", counts the ticked values.
A row is shown when its value is one of the ticked values; with no value ticked, no row matches.
In **Items** and **Assemblies**, a custom field filter shows only rows whose blueprint has that field.
Tick the **- Custom fields -** heading to turn every listed field on or off.

### The button { #filter-button }

The **Filter rows** button is highlighted while a state box or a date range narrows the table.
Its icon is highlighted while a custom field filter is on.

## Show columns { #columns }

Click **Show columns** (:app-lucide-columns:) to choose which columns the table shows.
Every change applies at once.

[![Show columns panel on Individual items](../assets/screenshots/table-columns.png)](../assets/screenshots/table-columns.png)

- Columns are grouped under **- General -** and **- Custom fields -**.
  Tick a heading's box to show or hide its whole group.
- The **ID** column is always shown.
- Every column of **- General -** starts shown.
- Custom field columns start hidden.
  In **Items** and **Assemblies**, add one with **Find a custom field...** as in [Filter rows](#filter-custom), and remove it with :app-lucide-close:; elsewhere every custom field is listed.
- A custom field column shows **N/A** on rows whose blueprint does not have that field.

The **Show columns** button is highlighted while any column of **- General -** is hidden.
Its icon is highlighted while a custom field column is shown.

JAI Tool remembers your choice of columns for each table.
With **Sync shown columns** on in [User settings](../profile.md#tables) (the default), showing or hiding a column also shows or hides that column in every other table that has it.

The checkbox column and the **ID** column stay in place when you scroll a wide table sideways.
While more columns lie to one side, the rows fade out towards it: beside the row buttons on the right, and beside the **ID** column once you have scrolled.

## Sorting { #sort }

Click a column heading to sort by it.

- :app-lucide-sort: means the column can sort but does not.
- The first click sorts ascending (:app-lucide-sort_asc:), the next click descending (:app-lucide-sort_desc:), and so on.
- Tables start sorted by **ID**, newest first.
- Empty cells go last when ascending and first when descending.
- Custom field columns put numbers first, in number order, then text.
- Rows with the same value keep newest first.

Headings without the sort icon cannot sort.

## Rows per page and paging { #paging }

Below the table:

- The **Rows per page** box sets how many rows a page shows: 10 (default), 20, 50, 100, 200, 500 or 1000.
- Beside it, "1-10 of 127" says which rows you see out of how many.
- On the right, :app-lucide-chevron_left: and :app-lucide-chevron_right: move a page back and forward, and the numbered buttons jump to a page; "…" stands for pages in between.

JAI Tool remembers your rows per page.
With **Sync rows per page** on in [User settings](../profile.md#tables) (the default), one number applies to every table; off, each table keeps its own.

## Opening rows and row buttons { #row-actions }

Click anywhere on a row, except on a link or a button, to open the record.
Hold Ctrl (Cmd on a Mac) while clicking, or click with the middle mouse button, to open it in a new browser tab.
Underlined names in a row are links to those other records.

What a click opens is set by **Open rows in** in [User settings](../profile.md#general): the record's **Edit** tab (default) or its **Overview**.
In sections where you cannot edit, rows always open on **Overview**.
The record's tabs are explained in [Records](records.md).

The buttons at the right end of a row are shortcuts.
Which ones a table has depends on the section:

| Button | Name | What it does |
|---|---|---|
| :app-lucide-wrench: | **Maintenance** | Opens the record's **Maintenance** tab. |
| :app-lucide-partner: | **Suppliers & Pricing** | Opens the blueprint's **Suppliers & Pricing** tab. |
| :app-lucide-template_plus: | **Add blueprints** | Opens the assembly blueprint's **Add blueprints** tab. |
| :app-lucide-item_plus: | **Add items** | Opens the record's **Add items** tab. |
| :app-lucide-hammer: | **Available to build** | Opens the assembly blueprint's **Available to build** tab. |
| :app-lucide-fields: | **Custom fields** | Opens the blueprint's **Custom fields** tab. |
| :app-lucide-checklist: | **Checklist** | Opens the maintenance record's **Checklist** tab. |
| :app-lucide-lock: | **Permissions** | Opens the user's **Permissions** tab. |
| :app-lucide-bolt: | **Actions** | Opens the user's **Actions** tab. |
| :app-lucide-stock: | **Stock** | Opens the location's **Stock** tab. |
| :app-lucide-map: | **Map** | Opens the location's **Map** tab. |
| :app-lucide-download: | **Download** | Downloads the row's file, as the section's page explains. |
| :app-lucide-move: | **Assign** | Opens the **Assign** dialog for this row; see [Assign multiple](#assign). |
| :app-lucide-copy: | **Duplicate** | Starts a new record from this one; see [Duplicate](records.md#duplicate). |
| :app-lucide-trash: | **Delete** | Asks "Do you want to delete *name*?" and deletes the record; see [Delete](records.md#delete). |

**Lot items** rows also have an **Amount** box with :app-lucide-plus: and :app-lucide-minus: to add or remove stock; see [Lot items](../inventory/items/lots.md#row-actions).

A greyed-out button is not available for that row: either your rung is too low, or the action does not apply.
For example, an individual item that is part of an assembly cannot be assigned or deleted on its own: pointing at the button says "Part of an assembly".

## Selecting rows { #select }

Tables with bulk actions have a checkbox at the start of each row.

- Tick a row's box to select it.
- Tick the box in the heading (**Select all**) to select every row on the current page; untick it to clear them.

A selection covers the current page only.
Changing the page, the search, a filter, the sorting or the columns reloads the table and clears it.
To act on many rows at once, first narrow the table with the search and filters, then raise **Rows per page** so they all fit on one page.

## Bulk actions { #bulk }

The bulk buttons act on the selected rows.

- With nothing selected, a red message says "Nothing selected".
- Rows the action cannot apply to are left out.
  If none of the selected rows qualify, a red message says why, such as "Part of an assembly".
- **Assign multiple** and **Edit multiple** need **Create/Edit**, and **Delete multiple** needs **Create/Edit/Delete**; without them the buttons are greyed out.
- **Generate labels** is never greyed out.

**Individual items**, **Lot items** and **Assemblies** have all four buttons described below.
**Invoices** and **Maintenance** have **Edit multiple** and **Delete multiple**.
What each section's dialogs offer, and its extra buttons, are on the section's page.

### Assign multiple { #assign }

[![Assign dialog](../assets/screenshots/table-assign-multiple.png)](../assets/screenshots/table-assign-multiple.png)

1. Select the rows and click **Assign multiple** (:app-lucide-move:).
   The **Assign multiple** dialog asks where the rows that can move should go, such as "Where do you want to assign 2 items?", and lists them; a long list scrolls.
2. Under **Assign to**, click **Location** or **User**, then pick one in the list below.
   Locations list the default location first, marked with :app-lucide-star:; warehouse locations show :app-lucide-warehouse:.
   Users are listed by email.
3. **Due date** appears when you pick a user or a location that is not a warehouse.
   For a single row it starts with that row's current due date; for several it starts empty.
   Leave it empty for no due date.
4. Click **Apply**.

A green message says where the rows went, such as "3 items assigned to Main Warehouse".

- Items that are part of an assembly are left out: they are wherever their assembly is.
  The dialog says so first, such as "1 item is in an assembly and will not be assigned."
- Rows already at that place with that due date are left as they are; only if none move does a message say "Already there".
- When rows are skipped for any other reason, a red message counts them.
- On **Lot items** the dialog offers only a **Warehouse location**.

Each move is written to the [History](records.md#history) of the record, of the place it left and of the place it reached.
The :app-lucide-move: **Assign** button on a row opens the same dialog for that row alone.

### Edit multiple { #edit }

[![Edit multiple dialog](../assets/screenshots/table-edit-multiple.png)](../assets/screenshots/table-edit-multiple.png)

**Edit multiple** (:app-lucide-pencil:) sets the same value in one or more fields of every selected row.

1. Select the rows and click **Edit multiple**.
   Under the title **Edit multiple**, the dialog says how many rows the edit affects, such as "This edit affects 3 items."
2. Tick the box before each field you want to change, and set its value.
   Fields you leave unticked are not touched.
   A ticked field left empty is emptied on every row, except a required one (marked *), which is refused.
3. Click **Apply**.
   It stays grey until at least one field is ticked.

A green message counts the rows that changed, such as "3 rows saved", or says "Nothing changed".
Each changed row gets an entry in its [History](records.md#history).

What the dialog offers depends on the section.
On **Individual items** it has **Thumbnail**, **Faulty**, **Reserved**, **Retired**, **Customer**, **Assigned to**, **Note** and the custom fields; see [Individual items](../inventory/items/individual.md#edit-multiple).
Some rules hold everywhere:

- **Name** appears only when one row is selected, since names are unique.
- **Thumbnail** shows the picture every selected row has, or :app-lucide-gallery: when their pictures differ.
  Click it to choose a new picture for every row, or click **Remove** to clear them all.
  Ticked but left as it is, each row keeps its own picture.
- Custom fields appear only when every selected row uses the same blueprint; otherwise the dialog says "Custom fields can be changed when every selected row uses the same blueprint."
  A unique custom field appears only when one row is selected.
- **Customer** and **Assigned to** are hidden when a selected item is part of an assembly.

### Delete multiple { #delete }

1. Select the rows and click **Delete multiple** (:app-lucide-trash:).
2. The **Delete multiple** dialog asks, for example, "Do you want to delete 3 items?" and lists the names; a long list scrolls.
   Rows that cannot be deleted, such as items that are part of an assembly, are left out of the list.
3. Click **Delete**, or **Cancel** to keep them.

A green message counts the deleted rows, and a red one counts any that were skipped.
Deleted records go to [Restore deleted](../inventory/trash.md), where an admin can bring them back; see [Delete](records.md#delete).
Deleting assemblies asks what to do with their items; see [Assemblies](../inventory/assemblies.md#delete).

### Generate labels { #labels }

**Generate labels** (:app-lucide-qr:) opens the **Generate labels** dialog for the selected rows, one label per record.
It is on **Individual items**, **Lot items** and **Assemblies**; see [QR labels](../labels.md#print).

## Export filtered rows { #export }

**Export filtered rows** (:app-lucide-download:) downloads the table as a CSV file you can open in a spreadsheet.

- Rows: every row that matches your search and filters, on all pages, in the current sort order.
- Columns: the columns the table shows, in the same order.
  With **Export to CSV** set to **All columns** in [User settings](../profile.md#tables), every column **Show columns** offers is written, shown or not.
  The checkbox, **Thumbnail** and row button columns are never written.
- Cells: the text the table shows, dates in the system's date format.
  **Checkbox** custom fields are written as `true` or `false`.
- The file is named after the table and today's date, such as `items-individual-2026-12-04.csv`.
- It is UTF-8 with a byte-order mark and comma-separated, which Excel opens correctly.

A cell that starts with `=`, `+`, `-` or `@` gets an apostrophe in front, so a spreadsheet does not run it as a formula.
Plain numbers such as `-5` are left alone.
[Import from CSV](import.md) removes the apostrophe again.

## Thumbnails { #thumbnails }

The **Thumbnail** column shows each record's picture, or :app-lucide-image_off: when it has none.
With **Pop out thumbnails** on in [User settings](../profile.md#tables) (the default), pointing at a thumbnail shows it enlarged.
How pictures are added is explained in [Records](records.md#thumbnail).

## Your table settings { #preferences }

These settings in [User settings](../profile.md#tables) shape every table for you alone:

| Setting | Default | Effect |
|---|---|---|
| **Open rows in** (General tab) | **Edit** | What clicking a row opens: the **Edit** tab or the **Overview**. |
| **Sync rows per page** | On | One rows-per-page number for every table, or one per table. |
| **Different thumbnail corners** | Off | Gives thumbnails their own **Thumbnail corners**. |
| **Pop out thumbnails** | On | Enlarges a thumbnail while you point at it. |
| **Remember row filters** | Off | Keeps each table's search, sorting, **Filter rows** boxes and date ranges for your next visit. |
| **Row height** | **Compact** | **Comfortable** gives every row more space. |
| **Sync shown columns** | On | Showing or hiding a column does the same in every table that has it. |
| **Export to CSV** | **Shown columns** | What **Export filtered rows** writes: **Shown columns** or **All columns**. |

Whatever the settings, JAI Tool always remembers for you, per table:

- Which columns are shown.
- The rows per page.
- The custom fields you added to **Show columns** and **Filter rows**.

With **Remember row filters** off, a table keeps its search, sorting and filters while you page through it, and starts afresh the next time you open it.
Switching the setting off forgets what was remembered.
