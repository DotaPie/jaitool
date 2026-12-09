---
icon: app/lucide/fields
---

# Custom fields

Custom fields add fields of your own to records, such as a serial number, an asset tag, a firmware version or a calibration date.
They come in two kinds:

- **For a whole section.** **Categories**, **Partners**, **Locations**, **Invoices**, **Maintenance** and **User management** each have one set of fields that every record of the section gets.
  You edit it with **Edit custom fields** in the section's table.
- **Per blueprint.** Items and assemblies take their fields from their blueprint, so a laptop blueprint can ask for a serial number while a cable blueprint asks for nothing.
  You edit them on the blueprint's **Custom fields** tab.

Saving changes to the fields needs **Create/Edit** in the section's area: **Items - Blueprints** for item blueprints, **Assemblies - Blueprints** for assembly blueprints, and only admins for **User management**.
Without that rung, **Edit custom fields** in a section's table is greyed out.
A blueprint's **Custom fields** tab still opens for anyone who can view the blueprint, with **Save** greyed out.
Filling in the values is part of editing a record, with the rung that takes; see [Records](../basics/records.md#edit).

## Fields for a whole section { #section }

1. Open the section's table, such as **Categories**.
2. Click **Edit custom fields** (:app-lucide-fields:).
3. Click **Add field** (:app-lucide-plus:) for each new field, and set its type and label; see [Field types](#types).
4. Order the fields with :app-lucide-arrow_up: and :app-lucide-arrow_down:; forms and the Overview show them in this order.
   Remove a field with :app-lucide-trash:.
5. Click **Save**.
   If the section already has records and you changed something, confirm in the dialog; see [Changing fields](#changes).

A green message says "Custom fields saved", and you return to the table.
**Discard changes** (:app-lucide-undo:) goes back to the saved fields; leaving with unsaved changes asks first (see [Unsaved changes](../basics/records.md#unsaved)).

[![Edit custom fields for Categories, with no fields yet](../assets/screenshots/custom-fields.png)](../assets/screenshots/custom-fields.png)

## Fields per blueprint { #blueprint }

Every item blueprint and assembly blueprint has a **Custom fields** tab (:app-lucide-fields:).
Its count, such as **Custom fields (2)**, is the number of fields.
The editor works as for a section; **Save** keeps you on the tab.

[![Custom fields tab of an item blueprint](../assets/screenshots/item-blueprint-custom-fields.png)](../assets/screenshots/item-blueprint-custom-fields.png)

- Every item made from the blueprint gets these fields, and so does every assembly made from an assembly blueprint.
- Different blueprints may have different fields.
  In tables, such fields are found by name with **Find a custom field...**; see [Tables](../basics/tables.md#filter-custom).
- Duplicating a blueprint copies its custom fields.
- The blueprint tables have a :app-lucide-fields: row button that opens the tab, and the item blueprint tables a **Custom fields** column counting the fields.
- Saving a change writes "Changed Custom fields." to the blueprint's [History](../basics/records.md#history).

See [Item blueprints](item-blueprints/index.md) and [Assembly blueprints](assembly-blueprints.md#custom-fields).

## Field types { #types }

Each field has a type, picked in the list at the start of its row, and a label, typed in **Field label**.
Every field needs a label.

| Type | In the record's form | Options | Unique |
|---|---|---|---|
| **Text** | A text box. | | Can be unique. |
| **Checkbox** | A checkbox, shown as **Yes** or **No**. | | |
| **Radio** | A row of buttons: **None** and the options. | Yes | |
| **Dropdown** | A list: **-** and the options. | Yes | |
| **Date** | A date picker, in the system's date format. | | |

### Options { #options }

A **Radio** or **Dropdown** field needs options.

- Type them in **Options, comma-separated**, such as `Windows, Linux, macOS`.
- Or click :app-lucide-expand: (**Edit options as a list**) to edit them in the dialog of that name, one per line, then click **Save**.

An option cannot contain a comma, because commas separate them, and no option may be called "None".
Empty options are dropped.

### Unique { #unique }

A **Text** field has a **Unique** switch.
With it on, no two records may have the same value, ignoring upper and lower case:

- For a section's field, among all records of the section.
- For a blueprint's field, among the items, or assemblies, of that blueprint.

Empty values don't count.
A form refuses a value that is taken, such as "Serial number already used".
**Create multiple at once** refuses a filled unique field, such as "Serial number must be unique", because every new record would get the same value; leave it empty and fill it in on each record.
In forms, a unique field is marked with :app-lucide-unique:.
Use it for serial numbers and asset tags, so a typo cannot give two units the same one.

## Changing fields { #changes }

When you save changed fields and the section, or the blueprint, already has records, a dialog asks to confirm, such as "Apply to 12 categories?" or "Apply to 40 items?".
Click **Continue** to save, or **Cancel** to go back to the editor.
**Continue** is red when the change deletes stored values.

What happens to the values already stored:

| Change | Effect on stored values |
|---|---|
| Rename a label | Kept. The field keeps its identity, and its CSV column keeps its name. |
| Reorder fields | Kept. |
| Add a field | Existing records start with it empty. |
| Remove a field | Its value is deleted from every record, deleted ones in [Restore deleted](trash.md) included. Adding a field with the same label later starts empty. |
| Change a field to **Date** | Values that read as dates are kept; the others are cleared. |

!!! warning
    Removing a field deletes its values from every record.
    To stop using a field but keep its data, leave it in place.

Other changes keep the stored values until the record is next saved in its form, which can then lose a value that no longer fits.
For example, text in a field turned into a **Dropdown** whose options do not include it is cleared on that save.
Check a few records after changing a field's type or options.

## Where custom fields appear { #where }

| Place | What you get |
|---|---|
| **Edit** and **New** forms | The fields after **Note**. On items and assemblies they appear once a blueprint is picked. See [Records](../basics/records.md#edit). |
| **Overview** | The values, last; on an invoice only the totals follow them. |
| Tables | Columns under **Show columns** > **- Custom fields -**, hidden until you show them. See [Show columns](../basics/tables.md#columns). |
| **Filter rows** | Filters for **Checkbox**, **Radio**, **Dropdown** and **Date** fields. See [Filter rows](../basics/tables.md#filter-custom). |
| **Search rows...** | Text and option values are searched, and dates as `YYYY-MM-DD`; checkboxes are not. |
| **Export filtered rows** | The custom field columns the table shows; checkboxes as `true` or `false`. See [Export](../basics/tables.md#export). |
| **Edit multiple** | The fields, on **Invoices** and **Maintenance**, and on items and assemblies when every selected row uses the same blueprint. Unique fields only when one row is selected. See [Edit multiple](../basics/tables.md#edit). |
| **History** | Edits name the fields that changed, by label. |
| Import from CSV | A `cf_` column per field, and a **Custom fields** template to create or change the fields themselves. See [Import from CSV](../basics/import.md#custom-fields). |

QR labels do not show custom fields; they carry only the code and the ID.
