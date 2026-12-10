---
icon: app/lucide/wrench
---

# Maintenance

A maintenance record logs a service of one assembly or one individual item: what was done, who did it, and when it was finished.
The work can be done by your own users, by a partner, or by anyone else.
Open the records from **Maintenance** in the sidebar, or from the **Maintenance** tab of the assembly or item.

You need **View only** on Maintenance to see records, **Create/Edit** to create and change them and their checklists, and **Create/Edit/Delete** to delete them.

[![The Maintenance list with its status filter bar](../assets/screenshots/maintenance.png)](../assets/screenshots/maintenance.png)

## How maintenance works { #about }

Each record services exactly one unit: an assembly or an individual item.
Lot items can't be serviced, as a lot is a pile of stock rather than one unit.

A record has a status you set by hand, and an optional checklist of tasks you tick off as the work goes.
The two are independent: ticking every task does not complete the record, and completing it does not tick its tasks.
The list points out records where they disagree, see [Statuses](#statuses).

What happens to a record also shows on its unit: the History of the assembly or item notes when one of its records is created, edited, deleted or restored, and when a record is moved to another unit.

## Statuses { #statuses }

| Status | Meaning |
|---|---|
| **Planned** | The work is planned, not started. Every new record starts here. |
| **In progress** | The work has started. |
| **Completed** | The work is done. A completed record has a **Completed on** date. |

The status filter bar also counts two combinations of status and checklist, so you can spot records to tidy up:

| Count | Meaning |
|---|---|
| **Ready to close** | **In progress** records whose checklist has tasks and all of them are ticked: the work looks done, but nobody has set the record to **Completed**. |
| **Completed with open tasks** | **Completed** records whose checklist still has unticked tasks. |

A record with no checklist never counts in either.
The [Overview](../overview.md) can show cards for both, and for records in progress and planned.

## The maintenance list { #list }

The list shows every maintenance record, newest first.
Searching, filtering, sorting, choosing columns, selecting rows and exporting work as on every table: see [Tables](../basics/tables.md).

| Column | What it shows |
|---|---|
| **ID** | The record's number in JAI Tool. |
| **Thumbnail** | The record's picture. |
| **Name** | The record's name, or "Maintenance #ID" when it has none. |
| **Serviced** | The assembly (:app-lucide-assembly:) or individual item (:app-lucide-item:) serviced, as a link. A unit that has been deleted shows its name without a link. |
| **Maintainer** | Who does the work: the first user (:app-lucide-user:) and "+N" for the others, a partner (:app-lucide-partner:), or the text typed as **Other**. |
| **Checklist** | Ticked tasks out of all tasks, such as "2/5". The pill is green when all are ticked, yellow when some are open, and red at "0/0", when there is no checklist. |
| **Completed on** | The day a completed record was finished. |
| **Created on**, **Created by**, **Edited on**, **Edited by** | When and by whom the record was created and last edited. |
| **Status** | **Planned**, **In progress** or **Completed**. |

Columns for your [custom fields](custom-fields.md) follow these.

The status filter bar counts **Maintenance**, each status, **Ready to close** and **Completed with open tasks**.
Click a count to show only those records.
**Filtered** is how many records the table shows.

Search finds a record by its name, note, custom field values, the unit it services (and that assembly's blueprint), its maintainer and its tasks.
Searching for "maintenance" also finds records without a name.
**Filter rows** has a **Status** group, a **Checklist** group (**All done**, **Open tasks**, **No checklist**), groups for your custom fields, and the dates **Completed on**, **Created on** and **Edited on**.

Each row has these actions:

- :app-lucide-checklist: **Checklist** opens the record's [Checklist](#checklist) tab.
- :app-lucide-copy: **Duplicate** starts a new record from this one, see [The maintenance record](#overview).
- :app-lucide-trash: **Delete** deletes the record.

Above the table, **Edit custom fields** sets the fields every record has, and **Edit default thumbnail** sets the picture new records start with.

### Edit multiple { #edit-multiple }

Select records, then click **Edit multiple**.
Tick each field to change on every selected record, fill it in, and click **Apply**.
You can change **Thumbnail**, **Serviced**, **Status**, **Completed on**, **Maintainer**, **Note** and your custom fields, and the **Name** when only one record is selected.

- **Thumbnail** shows the picture every selected record has, or :app-lucide-gallery: when they differ (see [Edit multiple](../basics/tables.md#edit)).
- **Completed on** can be set only when every selected record is, or is being set to, **Completed**.
- Setting **Completed** without a date keeps each record's date, or gives it today.
- Setting **Planned** or **In progress** clears the date.

### Delete records { #delete }

Delete one record with its row's :app-lucide-trash: or the **Delete** button on its Overview, or select several and click **Delete multiple**.
An admin can bring a deleted record back in [Restore deleted](trash.md).

## Create a maintenance record { #new }

[![The New maintenance form](../assets/screenshots/maintenance-new.png)](../assets/screenshots/maintenance-new.png)

1. Open the assembly or individual item and its **Maintenance** tab, and click **New maintenance**.
   **Serviced** is filled in for you.
   Or click **New maintenance** in the **Maintenance** list and choose what is serviced.
2. Give the record a **Name**, such as "Annual calibration".
3. Choose the **Maintainer**.
4. Click **Save**.
   The record opens on its Overview.
5. Open the **Checklist** tab to list the tasks.

| Field | What it does |
|---|---|
| **Name** | Optional: a record without one shows as "Maintenance #ID". Unique among maintenance records (:app-lucide-unique:), ignoring capitals. Up to 200 characters, and it can't be an email address. |
| **Thumbnail** | The record's picture. A new record starts with the list's default thumbnail. |
| **Serviced** * | Choose **Assembly** or **Individual item**, then pick it from the list below. The item list holds individual items only. |
| **Status** | **Planned** (the default), **In progress** or **Completed**. |
| **Completed on** * | Shown only when **Status** is **Completed**: the day the work was finished. Starts at today. Any other status clears it. |
| **Maintainer** * | Who does the work. **Users**: click **Add user** and pick an account, once per person; the list includes disabled accounts, so old records keep who did the work. **Partner**: pick any [partner](partners.md). **Other**: type who did it, such as a repair shop that isn't a partner. |
| **Note** | Free text. |
| Custom fields | The fields set with **Edit custom fields** on the list. See [Custom fields](custom-fields.md). |

When a user account is deleted, a record that user maintained alone switches to **Other** with their email address as the text.
A record they shared with others just drops them.

## The maintenance record { #overview }

[![A maintenance record's Overview tab](../assets/screenshots/maintenance-record.png)](../assets/screenshots/maintenance-record.png)

A record has the record tabs **Overview**, **Edit**, **History**, **Gallery** and **Files** (see [Records](../basics/records.md)), and **Checklist**, whose count is ticked tasks out of all tasks.
Use **Gallery** for photos of the work and **Files** for reports and certificates.

The **Overview** shows **Name**, **Serviced**, **Status**, **Completed on** (for a completed record), **Maintainer**, who created and last edited the record and when, **Note**, and your custom fields.
**Edit** holds the same fields as the New maintenance form.
Changing **Serviced** moves the record to another unit, and both units' History notes the move.

**Duplicate** opens a new record with the name (followed by "(copy)"), thumbnail, **Serviced**, **Maintainer**, note and custom field values filled in.
A unique custom field keeps its value too: change it before you save, or the save is refused.
When you save it, it also gets the original's checklist, with every task unticked.
Its status and date are not copied.
This makes a recurring service quick: duplicate last time's record and adjust it.

## Checklist { #checklist }

The **Checklist** tab lists the tasks of the service, each with a switch for done.

[![A maintenance record's Checklist tab](../assets/screenshots/maintenance-checklist.png)](../assets/screenshots/maintenance-checklist.png)

- **Add task** adds an empty task at the end; type what has to be done, up to 300 characters.
- The switch at the start of a task marks it done.
- :app-lucide-arrow_up: **Move up** and :app-lucide-arrow_down: **Move down** change the order.
- :app-lucide-trash: **Remove task** removes the task.

Nothing is kept until you click **Save**; **Discard changes** goes back to the last saved checklist.
A task left empty is dropped when you save.
Saving needs **Create/Edit** on Maintenance.

The tab's count, the list's **Checklist** column and the **Ready to close** and **Completed with open tasks** counts all read the ticks you saved.

## On an assembly or item { #unit }

Every assembly and every individual item has a **Maintenance** tab, whose count is the number of its records.
Lot items have none.
See [Assemblies](assemblies.md#maintenance) and [Items](items/index.md#maintenance).

[![The Maintenance tab of an individual item](../assets/screenshots/item-maintenance.png)](../assets/screenshots/item-maintenance.png)

The tab lists that unit's records with the same columns as the list, without **Serviced**.
It has search, **Filter rows**, **Show columns**, **Export filtered rows**, **Edit multiple** and **Delete multiple**, but no status filter bar and no import.
**New maintenance** opens the form with **Serviced** already set to this unit.

The tab needs **View only** on Maintenance as well as on the unit's own area.
Without it, the tab is greyed out.

## Import from CSV { #import }

**Import** above the list reads maintenance records, their checklists or their custom fields from a CSV file.
It needs **Create/Edit** on Maintenance.
How importing works, the template, and the checks before anything is saved are on [Import from CSV](../basics/import.md).
In the dialog, **Select template** picks what the file holds: **Maintenance records**, **Checklist** or **Custom fields**.

### Maintenance records

One row is one new record.

| Column | What to put in it |
|---|---|
| `name` | The record's name. Must not be in use. Blank leaves it unnamed. |
| `serviced` * | The name of an assembly or an individual item. |
| `status` | `planned`, `in_progress` or `done`. Blank means `planned`. |
| `completed_on` | The day the work was finished, in the app's date format. Required on a `done` row, and only there. |
| `maintainer` * | One or more user email addresses, a partner's name, or any other text. |
| `note` | Free text. |
| `cf_...` | One column per custom field. |

In `maintainer`, separate several email addresses with a vertical bar, as in `ana@example.com|ben@example.com`.
Each must belong to an existing account.
Text that is not email addresses and names no partner is saved as an **Other** maintainer, a misspelt partner name included, so check the names in your file.

### Checklist

One row is one task of a record.

| Column | What to put in it |
|---|---|
| `maintenance_name` * | The record's name, or "Maintenance #ID" for an unnamed one. |
| `text` * | The task, up to 300 characters. Text the checklist already has, ignoring capitals, updates that task. |
| `done` | `true` or `false`. Blank means `false` for a new task, and leaves an existing task as it is. |

A new task is added at the end of the checklist.
Tasks the file doesn't mention are kept.

### Custom fields

Defines the fields every maintenance record has, as **Edit custom fields** does.
See [Custom fields](custom-fields.md).
