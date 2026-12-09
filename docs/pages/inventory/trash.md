---
icon: app/lucide/restore
status: admin
---

# Restore deleted

Restore deleted lists the inventory records that were deleted, and brings them back.
Open it from **Restore deleted** in the sidebar.

!!! note "Admin only"
    Only admins see **Restore deleted** in the sidebar.

[![Restore deleted list](../assets/screenshots/trash.png)](../assets/screenshots/trash.png)

## What lands here { #what }

Deleting a record does not remove it at once.
It disappears from its list and from every picker, and waits here until you restore it or [automatic cleanup](#cleanup) removes it for good.

These record types are listed: items, item blueprints, assemblies, assembly blueprints, invoices, maintenance records, categories, partners and locations.

Deleted user accounts never land here: [User management](users.md#delete) deletes them for good.

## The list { #list }

Search, **Filter rows**, **Show columns**, sorting, paging, selecting rows and **Export filtered rows** work as in every list; see [Tables](../basics/tables.md).
The search matches the record's name, its type, its ID (such as `#144`), and the email or name of whoever created or deleted it.

The status filter bar shows **Deleted rows** and how many rows the filters leave (**Filtered**).
Its filter groups are **Type** (one entry per record type) and **Delete method**.
**Filter rows** narrows by **Deleted on** and **Created on** dates.

| Column | What it shows |
|---|---|
| **Deleted on** | When the record was deleted. Newest first by default. |
| **Entity** | The record's type icon, name and ID. |
| **Deleted by** | Who deleted it. |
| **Delete method** | **Delete single** for a record deleted on its own, **Delete multiple** for one deleted with others in one bulk delete, **With assembly** for an item deleted together with its assembly. |
| **Created on** | When the record was first created. |
| **Created by** | Who created it. |

## Restoring a record { #restore }

1. Click :app-lucide-restore: at the end of the row.
2. The **Restore** dialog asks "Do you want to restore *name*?"; click **Restore**.

The record goes back to its list with its fields as they were.
A toast confirms "*name* restored".

## Restoring several { #restore-multiple }

1. Tick the rows you want back.
2. Click **Restore multiple**.
3. The **Restore multiple** dialog asks "Do you want to restore N rows?" and lists them (a long list scrolls); click **Restore**.

The toast says how many rows were restored, and how many were not.
You can tick a record together with the record it belongs to, such as an item and its blueprint: parents are restored first.

## What restore brings back { #brings-back }

When the dialog includes a deleted assembly that had items in it, it shows those items and asks **Restore also items in this assembly?**, switched on by default.
With it on, restoring the assembly also puts back:

- Its items that were deleted together with it, restored and back in the assembly.
- Its items that were taken out when it was deleted and still sit unused in a warehouse location, back in the assembly.
- The amounts of lot items it held, back in the assembly, where the lot still has that much on hand.

With it off, only the assembly comes back, empty.

A restored item or assembly whose location was removed for good, or is itself still deleted, moves to the **Warehouse location for new items** set in [System settings](../system-settings.md#general).

A restored record whose category, manufacturer or customer is still deleted comes back with that field empty, and its history says "Changed Category." (or Manufacturer, Customer).
Pick a new one on its **Edit** tab.

## What blocks a restore { #blocked }

The :app-lucide-restore: button is greyed out when a record can't come back yet.
Point at it to see why; ticking only that row and clicking **Restore multiple**, then **Restore**, also shows why in a toast:

- **"*name*" is taken**: another live record now uses the same name.
  Rename that record first.
- **Restore *name* first**: something the record belongs to is still deleted.
  Restore that first, or tick both and use **Restore multiple**.

A record belongs to:

| Record | Needs these restored first |
|---|---|
| Item | Its blueprint, and the assembly it was in. |
| Assembly | Its blueprint. |
| Invoice | Its supplier. |
| Maintenance record | The assembly or item it serviced, and the partner who maintained it. |

## Automatic cleanup { #cleanup }

Deleted records don't stay here forever.
When **Purge deleted items** is on in [System settings > Automatic cleanup](../system-settings.md#cleanup), each cleanup run removes for good every record deleted longer ago than **Purge after**, together with its gallery pictures and files.
A deleted record that a live record still points to is kept until nothing does.

!!! warning
    A record removed by cleanup is gone from the app.
    Only a [backup](../system-settings/backups.md) taken while it still existed can bring it back, and restoring a backup replaces everything else too.

With automatic cleanup off, deleted records stay here until you restore them.
