---
icon: app/lucide/overview
---

# Records

A record is one row of a section: an item, a blueprint, an assembly, an invoice, a category, and so on.
Click a row in a [table](tables.md#row-actions) to open the record's page.
This page explains what every record page shares: the tabs **Overview**, **Edit**, **History**, **Gallery** and **Files**, and creating, duplicating and deleting records.
Each section's page explains its own fields and extra tabs.

**View only** in a section's area lets you open its records and every tab except **Edit**, which needs **Create/Edit**.
The **Maintenance** tab of an item or assembly also needs **View only** on **Maintenance**.
Saving changes, uploading and deleting need the rungs given below; see [Permissions](../inventory/users.md#permissions).
User accounts are records too, but only admins can open them; see [User management](../inventory/users.md).

[![An individual item's Overview](../assets/screenshots/item.png)](../assets/screenshots/item.png)

## The record page { #page }

The title names the section and the record, such as "Items > Laptop LT-01 #1 (individual item)".
Items and blueprints add their kind in brackets: **(individual item)**, **(lot item)** or **(blueprint)**.

- :app-lucide-info: at the right end of the title row opens these docs at the part about the tab you are on.
- The grey number after the name is the record's ID.
  It is left out when the name already ends in it, as with an unnamed item called "Sensor hub board v2 #143" after its blueprint; see [Names and IDs](../inventory/items/index.md#names).
- The ID is what search finds with `#143`, what QR labels print, and what the phone app's ID box takes.
- To return to wherever you opened the record from, use the browser's back button; the sidebar opens the section's table.

The tabs are **Overview**, **Edit**, **History**, **Gallery** and **Files**.
After a thin line come the section's own tabs, such as **Maintenance** on an individual item; their pages explain them.
A number in brackets after a tab counts what it holds, such as **Gallery (3)**.
**Edit** is greyed out when you cannot edit in the section.

## Overview { #overview }

**Overview** shows the record read-only, with its picture on the right (:app-lucide-image_off: when it has none).

- **Name** comes first, then the record's fields in the order of the **Edit** form.
- **Created on**, **Created by**, **Edited on** and **Edited by** come before **Note**: when the record was made and last saved, and by whom.
- On items and assemblies, **Assigned on** and **Assigned by** follow **Assigned to**: when the record was put where it is now, and by whom.
- Custom fields come last; on an invoice only the totals follow them.
  A **Checkbox** field reads **Yes** or **No**.
- An empty field shows "-".

Names of other records, such as the blueprint or the customer, are links when you may open that record.
People are shown by email address; the email is a link only for admins.

**Assigned to** shows :app-lucide-location: and a location, or :app-lucide-user: and a user.
An item that is part of an assembly takes its customer, place and due date from the assembly; those fields then end with :app-lucide-link: and the assembly's name.
Tables show the same :app-lucide-link: in the **Customer** and **Assigned to** cells of such items.

The buttons at the top:

| Button | What it does |
|---|---|
| **Generate label** (:app-lucide-qr:) | Items and assemblies only. Opens the **Generate labels** dialog for this record; see [QR labels](../labels.md#print). |
| **Delete** (:app-lucide-trash:) | Deletes the record after you confirm; see [Delete](#delete). |
| **Duplicate** (:app-lucide-copy:) | Starts a new record filled in from this one; see [Duplicate](#duplicate). |

## Edit { #edit }

**Edit** shows the record's form.
It needs **Create/Edit** in the section's area.

- A red **\*** marks a required field.
- :app-lucide-unique: marks a field whose value no other record may share, such as most names and unique custom fields.
- :app-lucide-lock: marks a field you can't change here, such as an item's blueprint.
  Rest on either icon for a second to see its name, "Unique" or "Locked".

1. Change the fields.
2. Click **Save** (:app-lucide-save:).

A green message says "*name* saved", or "Nothing changed" when nothing was different.
If a value is refused, a red message says "Check the form", the reason shows under the field, and nothing is saved until you fix it.
Every saved change is written to the record's [History](#history), naming the fields that changed.

**Discard changes** (:app-lucide-undo:) throws away what you typed and shows the saved values again.
It is greyed out until you change something.

### Unsaved changes { #unsaved }

If you click a link that leaves a form with unsaved changes, such as another tab of the record or the sidebar, a dialog titled **Unsaved changes** asks what to do:

- **Cancel** stays on the form.
- **Discard changes** follows the link without saving.
- **Save** saves, then follows the link.
  If a value is refused, you stay on the form.

This applies to every form: new records, a record's **Edit** tab, the subpages such as **Custom fields**, **Suppliers & Pricing**, **Checklist**, **Permissions** and **Actions**, User settings and System settings.
In User settings and System settings, switching to another of the page's tabs asks the same: **Save** saves and opens that tab, **Discard changes** opens it with the saved values.

Closing the browser tab, reloading the page or the browser's own back button show the browser's "Leave site?" prompt instead, which can only stay or leave.

### Thumbnail { #thumbnail }

The **Thumbnail** field on the **Edit** and **New** forms holds the record's picture, shown in tables and on **Overview**.

1. Click the picture (or :app-lucide-image_off:) in **Thumbnail**.
2. The **Edit thumbnail** dialog shows the **Current** picture beside **New**.
   Drag an image onto **New**, or click it to choose a file.
3. Click **Save** to put it in the form, **Remove** (:app-lucide-trash:) to leave the record without a picture, or **Cancel**.
4. Click **Save** on the form to store the change.

The picture can be JPEG, PNG, GIF, WebP, BMP or TIFF, up to 50 MB.
JAI Tool crops it to a square from the middle and keeps a copy at most 1024 pixels wide, plus a small one for tables.
The file you uploaded is not kept; put pictures you want to keep whole in the [Gallery](#gallery).

### Default thumbnails { #default-thumbnail }

**Categories**, **Partners**, **Locations**, **Invoices**, **Maintenance** and **User management** can have a default thumbnail: the picture a new record gets when you don't pick one.

1. In the section's table, click **Edit default thumbnail** (:app-lucide-image:).
2. The **Edit default thumbnail** dialog opens.
   Drop or choose an image and click **Save**, or click **Remove** to have no default.
   Both apply at once; a green message says "Default thumbnail saved".

The button needs **Create/Edit** in the section's area; in **User management** it is for admins.

- The **New** form shows the default in **Thumbnail**.
  Remove it there to create the record without a picture.
- Changing the default changes the picture of every record that still shows the old default.
  Records with a picture of their own keep it.
- Setting a default where there was none gives it to every record that has no picture.
- Removing the default removes it from every record that showed it.
- Deleted records follow too, so a restored record matches the rest.

Items and assemblies have no default thumbnail.
A new item or assembly starts with its blueprint's picture, unless you pick another one or remove it in the form.

!!! tip
    Set a default thumbnail for each section, and a picture on each blueprint, so rows without a photo of their own still show one.

## History { #history }

**History** lists everything that happened to the record, newest first.
Nobody can change or delete these entries.

[![History tab of an assembly](../assets/screenshots/record-history.png)](../assets/screenshots/record-history.png)

| Column | What it shows |
|---|---|
| **Date & time** | When it happened. |
| **Action** | The kind of event, with its icon: **Created** (:app-lucide-plus:), **Edited** (:app-lucide-pencil:), **Deleted** (:app-lucide-trash:), **Restored** (:app-lucide-restore:), **Assigned** (:app-lucide-move:) and others. |
| **Description** | What happened, in a sentence. Names of records that still exist are links. |
| **By** | The email of the person who did it; a link only for admins. Empty for what the system did on its own. |

What is written:

- Creating, deleting and restoring the record.
- Every saved edit, naming the fields that changed, such as "Changed Customer, Note."; switches read "Marked as faulty." or "No longer reserved."
- Every move, such as "Laptop LT-01 was assigned to Assembly Lab from Main Warehouse."
- Pictures added to or removed from the **Gallery**, files attached or removed on **Files**.
- Changes made from elsewhere, such as stock added from an invoice; each section's page names its events.

Some events show on more than one record.
A move appears in the History of what moved, of the place it left and of the place it reached.
Changes to a maintenance record also appear in the History of the item or assembly it services.

The History table works like every [table](tables.md): **Search rows...**, **Filter rows** with an **Action** group and **Date** and **Time** ranges (a time range matches that time of day on any date), **Show columns**, sorting, paging and **Export filtered rows**.

Admins also see every event of the whole app, with a **Type** filter, on the **History** tab of the [Overview](../overview.md#history).
Entries stay there after their record is deleted.

## Gallery { #gallery }

**Gallery** holds pictures of the record beyond its thumbnail, such as photos of a unit, its installation or its damage.

[![Gallery tab of an assembly](../assets/screenshots/record-gallery.png)](../assets/screenshots/record-gallery.png)

To add pictures, click the **Add images** tile (:app-lucide-plus:), or drag images from your computer anywhere onto the page.

- They upload at once; the page shows "Uploading" and a percentage.
- Up to 20 images at once, 50 MB each.
- JPEG, PNG, GIF, WebP, BMP or TIFF.
  SVG and HEIC are refused.
- A refused file gets a red message, such as "*name* is not an image" or "*name* is over 50 MB"; the others still upload.
- The picture is kept as you uploaded it, and new pictures are added at the end.

To look at pictures, click one.
The viewer shows it large with its name and its place, such as "2 / 3".
Use :app-lucide-chevron_left: and :app-lucide-chevron_right:, or the arrow keys, to move through them; :app-lucide-download: downloads the one shown; :app-lucide-close: or Escape closes the viewer.

To download or delete several:

1. Tick the box on each picture, or **Select all**.
2. Click **Download multiple** (:app-lucide-download:) to get them in one ZIP file named after the record, or **Delete multiple** (:app-lucide-trash:) and confirm.

The :app-lucide-trash: on a picture deletes that one after you confirm.

Viewing and downloading need **View only**, adding needs **Create/Edit**, and deleting needs **Create/Edit/Delete** in the section's area.

!!! warning
    Pictures and files deleted on these tabs are gone at once, with their files; the confirm dialog says "This can't be undone."
    They do not go to [Restore deleted](../inventory/trash.md); only a [backup](../system-settings/backups.md) taken before can bring them back.

## Files { #files }

**Files** holds documents for the record, such as manuals, reports, certificates or datasheets.

[![Files tab of an assembly](../assets/screenshots/record-files.png)](../assets/screenshots/record-files.png)

To upload:

1. Drop files on the box "Drop files here, or click to choose", or click it to choose them.
   They are listed below with their size; :app-lucide-trash: takes one off the list, and the same file added twice is listed once.
2. Optionally type a note in **Note (applied to every file)**.
3. Click **Upload**.

- Up to 20 files at once, 50 MB each.
- Any type except `.exe`, `.bat` and `.msi`.
- A refused file gets a red message, such as "*name* is not allowed"; the others still upload.

The table lists **Date & time**, **Name** (with an icon for the kind of file), **Note**, **Size** and **Uploaded by**, and works like every [table](tables.md): search, sorting, paging and **Export filtered rows**.

- :app-lucide-download: on a row downloads that file.
  Files are always downloaded, never opened in the browser.
- Tick rows and click **Download multiple** to get them in one ZIP file named after the record.
- :app-lucide-trash: on a row, or **Delete multiple** with rows ticked, deletes them after you confirm.

The rungs are the same as for the [Gallery](#gallery).

## Creating a record { #new }

1. Open the section's table.
2. Click the create button at the right of the toolbar (:app-lucide-plus:), such as **New individual item**.
   It is greyed out without **Create/Edit** in the section's area.
3. Fill in at least the fields marked **\***.
   Pick a [thumbnail](#thumbnail) if you like.
4. Click **Save**.

The new record opens on its **Overview**, and a green message says "*name* created".
**Clear form** (:app-lucide-undo:) empties the form; it is greyed out until you change something.

[![New individual item form](../assets/screenshots/item-new.png)](../assets/screenshots/item-new.png)

Items and assemblies can be made several at a time with **Create multiple at once** and **Amount**; see [Individual items](../inventory/items/individual.md#new) and [Assemblies](../inventory/assemblies.md#new).
To add many records from a spreadsheet, see [Import from CSV](import.md).

## Duplicate { #duplicate }

**Duplicate** (:app-lucide-copy:), on the **Overview** or as a row button, starts a new record from an existing one.

1. Click **Duplicate**.
2. The **New** form opens, filled in from the record.
   The name gets " (copy)" added, or " (copy 2)" and so on when that name is taken.
   A record without a name of its own stays unnamed, so the copy gets its own generated name.
   The thumbnail and the custom field values are copied too.
   A unique custom field keeps its value, so change it before you save, or the save is refused.
3. Change what differs and click **Save**.

Nothing is created until you click **Save**.
**Clear form** empties the form instead of copying.
Which fields are copied depends on the section; see its page.
Assemblies are duplicated through a dialog instead; see [Assemblies](../inventory/assemblies.md#copy).

## Delete { #delete }

To delete one record, click **Delete** (:app-lucide-trash:) on its **Overview** or as a row button, check the name in "Do you want to delete *name*?" and click **Delete**.
To delete several, use [Delete multiple](tables.md#delete).
A green message says "*name* deleted", and you return to the table.

Deleting needs **Create/Edit/Delete** in the section's area.
The button is also greyed out while something still uses the record, for example:

- A category, partner or location that other records refer to.
- A blueprint with items or assemblies made from it.
- An item that is part of an assembly.
- The location set as the default for new items.

Each section's page lists what blocks its deletes.

Deleting inventory records is a soft delete.
The record disappears from tables, searches and pickers, but JAI Tool keeps it, with its History, pictures and files.
An admin can bring it back in [Restore deleted](../inventory/trash.md), until [automatic cleanup](../inventory/trash.md#cleanup) removes it for good.
While a record is deleted its name is free; if another record takes it, the restore waits until one of them is renamed.

User accounts are the exception: deleting a user removes it for good; see [User management](../inventory/users.md#delete).
