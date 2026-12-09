---
icon: app/lucide/upload
---

# Import from CSV

Most sections can add many records at once from a CSV file, a spreadsheet saved as CSV.
Click **Import** (:app-lucide-upload:) in the section's table toolbar.
You need **Create/Edit** in the section's area; the import of **User management** is for admins only.
Without the rung the button is greyed out.

This page explains what every import shares.
Each section's page explains its own columns in detail.

[![Import dialog on Individual items](../assets/screenshots/table-import.png)](../assets/screenshots/table-import.png)

## Importing step by step { #steps }

1. Open the section's table and click **Import**.
2. If the dialog shows **Select template**, pick what the file holds: the records themselves, or what goes on one of their tabs, such as supplier prices or checklist entries.
3. If it shows **Template for**, pick the blueprint, or the field type, whose columns you want to see.
4. Click **Download template** (:app-lucide-download:) and fill the file in a spreadsheet, one record per row, under the header row.
5. Save it as CSV.
6. Drag the file onto the dialog's drop area, or click the area to choose it.
7. Click **Import** (:app-lucide-upload:).
   It stays greyed out until a file is chosen.

If every row is fine, a green message says how many rows were imported, such as "12 rows imported", and the table reloads.
If not, nothing is imported and the dialog lists the problems; see [Errors](#errors).

!!! tip
    Try a file with two or three rows first.
    Once they come out right, import the rest.

## The template { #template }

The dialog's guide table has two columns:

- **CSV column**: the name to put in the header row.
  A red **\*** marks a required column, and :app-lucide-unique: a column whose value no other record may share.
- **Note**: what goes in the cell, what a blank cell means ("Blank means ..."), and any rules.

**Download template** gives a CSV file with just the header row.

The header row follows these rules:

- Every required column must be there.
- Optional columns may be left out, and columns may come in any order.
- Upper and lower case in the names don't matter.
- A column the import does not know is refused, and so is a name used twice.

The column names are the same in every language, such as `name`, `item_blueprint_name` or `assigned_to`.
`name` is always the row's own name; a column naming another record is named after its kind, such as `category_name` or `assembly_blueprint_name`.

A template other than the records one is named after the record tab it fills, such as **Suppliers & Pricing** or **Checklist**.
Where a tab adds several kinds of rows, each kind has its own template, such as **Add items - Non-stock** on **Invoices**.

**Template for** changes only the guide and the downloaded template:

- On **Individual items**, **Lot items** and **Assemblies** it picks a blueprint, and the guide adds that blueprint's custom field columns.
  One file may still mix blueprints: each row reads the custom fields of its own blueprint.
- On a **Custom fields** template it picks a field type, and the guide then lists only the columns that type reads.
  One file may still mix types.

## File rules { #rules }

| Rule | What JAI Tool accepts |
|---|---|
| Encoding | UTF-8, with or without the byte-order mark Excel adds to "CSV UTF-8", or Windows-1250. |
| Separator | Comma, semicolon or tab. JAI Tool picks the one used most in the header row. |
| Size | At most 5 MB and 2000 rows. Blank rows are skipped and don't count. |
| Rows | No row may have more cells than the header has columns, and no value may sit in a column without a name. |
| Spaces | Spaces at the start and end of a cell are ignored. |

Cells:

| Kind of cell | How to write it |
|---|---|
| Yes or no | `true` or `false`, in any case. A blank cell means false, unless the Note says otherwise. |
| Number | Digits, with a dot or a comma as decimal mark: `12.5` or `12,5`. Spaces are ignored, so `1 234,50` works; `1,234.50` does not. |
| Whole number | Digits only. |
| Date | The date format set in [System settings](../system-settings.md#general), shown in the Note, such as `YYYY-MM-DD`. Leading zeros and spaces may be left out, so `6. 10. 2026` reads in the `DD.MM.YYYY` format. Month names are the English three-letter ones. |
| A choice | One of the values the Note lists, written exactly as shown, such as `unpaid` or `paid`. |
| Several values | Separated by a vertical bar; see below. |
| Another record | Its name; see [Referring to other records](#references). |

A cell with several values separates them with a vertical bar, such as `ann@example.com|bob@example.com`.
Names may contain spaces and commas, so the bar is the only separator.

A cell exported by JAI Tool may start with an apostrophe before `=`, `+`, `-` or `@`; see [Export filtered rows](tables.md#export).
The import removes that apostrophe, so exported values come back as they were.

## Referring to other records { #references }

A cell that names another record, such as a blueprint, partner or location, takes that record's name.
Its column is named after the kind, such as `item_blueprint_name` or `location_name`, and the Note says it too, such as "Item blueprint name" or "Location name".
A column naming a partner is named after the role it needs, such as `supplier_name` or `customer_name`.

- Upper and lower case don't matter.
- Users are named by email address.
- A record without a name of its own is named as the app shows it, such as `Sensor hub board v2 #143`.
- The record must exist, or the row is refused: "There is no partner "Acme"."
- It must also be allowed in that place, as the Note says, such as "Partner name (must be supplier)" or "Partner name (must be customer)".
  A partner without that role is refused, such as "This partner is not a supplier." or "This partner is not a customer."; so is a location that isn't a warehouse location where the Note asks for one.

Some columns take more than one kind of record:

| Column | What it takes |
|---|---|
| `assigned_to` | An email address means a user; anything else is a location name. No record name may be an email address, so the two never mix. On **Lot items** only a warehouse location. |
| `serviced` | The name of an assembly or of an individual item (**Maintenance**). |
| `maintainer` | User emails separated by a vertical bar, a partner name, or any other text, which is saved as written (**Maintenance**). |

## Custom field columns { #custom-fields }

Each [custom field](../inventory/custom-fields.md) is a column named `cf_` followed by the field's key, such as `cf_serial_number` for a field labelled "Serial number".
The key comes from the label the field had when it was created, and renaming the field keeps it, so take the names from the template.

- In **Categories**, **Partners**, **Locations**, **Invoices**, **Maintenance** and **User management**, the section's fields are in the records template.
- In **Individual items**, **Lot items** and **Assemblies**, the template lists the fields of the blueprint picked in **Template for**.
  A value in a field the row's blueprint does not have is refused: "*blueprint* has no such field. Leave it blank on this row."

| Field type | Cell |
|---|---|
| **Text** | Any text. If the field is unique, no other record may use the value; for blueprint fields, no other record of the same blueprint. |
| **Checkbox** | `true` or `false`. |
| **Radio**, **Dropdown** | Exactly one of the options the Note lists, or blank. |
| **Date** | A date in the system's date format. |

To create or change the fields themselves from a file, pick the **Custom fields** template; its columns are below.

## Errors { #errors }

An import is all or nothing.
JAI Tool checks every row; if any row has a problem, nothing at all is imported, a red message says "Nothing imported", and the dialog lists every problem it found.

- A problem in a row reads "Row 5, customer_name: There is no partner "Acme"."
  Row numbers are the spreadsheet's own: the header is row 1, and blank rows count.
- A problem with the whole file has no row, such as "The file is larger than 5 MB.", "The file is not text. Save it from Excel as CSV." or "Two columns have the same name."
- A problem in the header names the column, such as "Unknown column. The template lists the columns this import takes." or "This column is required."
- The first 100 problems are listed, then "And 12 more problems."

Fix the file and import it again; nothing from the failed attempt was saved.

Other rules:

- The records templates only create records.
  A name another record already uses is refused, such as "Another category already uses this name."; change existing records in the app, or with [Edit multiple](tables.md#edit).
- A file may not name the same record twice, such as two rows with one name: "Row 3 already has this name."
- A blank cell takes the default the Note gives ("Blank means ...").

Some other templates can also change existing data: **Suppliers & Pricing**, **Custom fields**, **Add blueprints**, the **Add items** templates of invoices, **Checklist** and **Permissions**.
In these, a blank cell usually keeps the existing value; the Note says so per column.
When a file would change existing rows, the dialog warns first, such as "This import will also update 3 existing rows.", and shows **Slide to confirm**.
Drag the slider all the way to the right to import.
Choosing another file cancels the warning.

Every record an import creates gets a **Created** entry in its [History](records.md#history), as if made by hand.
New accounts from the **User management** import are emailed a link to choose a password when email is set up; otherwise each account's link is on its **Actions** tab, see [User management](../inventory/users.md#password).

## Sections with an import { #sections }

| Section | Select template | Template for |
|---|---|---|
| **Items** > **Individual items** | | The blueprint |
| **Items** > **Lot items** | | The blueprint |
| **Items** > **Individual blueprints** | **Blueprints**, **Suppliers & Pricing**, **Custom fields** | The field type (**Custom fields**) |
| **Items** > **Lot blueprints** | **Blueprints**, **Suppliers & Pricing**, **Custom fields** | The field type (**Custom fields**) |
| **Assemblies** > **Assemblies** | **Assemblies**, **Add items - Existing items**, **Add items - Create missing items** | The blueprint (**Assemblies**) |
| **Assemblies** > **Blueprints** | **Blueprints**, **Custom fields**, **Add blueprints** | The field type (**Custom fields**) |
| **Invoices** | **Invoices**, **Add items - Create**, **Add items - Link existing individual items**, **Add items - Link existing lot items**, **Add items - Link existing assemblies**, **Add items - Non-stock**, **Add items - VAT/Shipping**, **Custom fields** | The field type (**Custom fields**) |
| **Maintenance** | **Maintenance records**, **Checklist**, **Custom fields** | The field type (**Custom fields**) |
| **Categories** | **Categories**, **Custom fields** | The field type (**Custom fields**) |
| **Partners** | **Partners**, **Custom fields** | The field type (**Custom fields**) |
| **Locations** | **Locations**, **Custom fields** | The field type (**Custom fields**) |
| **User management** (admins) | **Users**, **Permissions**, **Custom fields** | The field type (**Custom fields**) |

The **Order list** and **Restore deleted** have no import.

## Columns of each import { #columns }

A quick reference; **\*** marks a required column, and `cf_…` stands for the custom field columns.
The guide in the dialog has the full notes, and each section's page explains the columns.

| Import | Columns |
|---|---|
| Individual items | `item_blueprint_name`\*, `name`, `faulty`, `reserved`, `retired`, `customer_name`, `assigned_to`, `due_date`, `note`, `cf_…` |
| Lot items | `item_blueprint_name`\*, `name`, `quantity`\*, `assigned_to`, `note`, `cf_…` |
| Individual blueprints: **Blueprints** | `name`\*, `category_name`, `manufacturer_name`, `min_stock`, `note` |
| Lot blueprints: **Blueprints** | `name`\*, `category_name`, `manufacturer_name`, `unit`, `min_stock`, `note` |
| Item blueprints: **Suppliers & Pricing** | `item_blueprint_name`\*, `supplier_name`\*, `lead_time_days`, `supplier_code`, `min_qty`, `unit_price` |
| Item blueprints: **Custom fields** | `item_blueprint_name`\*, `label`\*, `type`, `options`, `unique` |
| Assemblies | `assembly_blueprint_name`\*, `name`, `customer_name`, `manufacturer_name`, `assigned_to`, `due_date`, `note`, `cf_…` |
| Assemblies: **Add items - Existing items** | `assembly_name`\*, `item_name`\*, `quantity`\* |
| Assemblies: **Add items - Create missing items** | `assembly_name`\*, `item_blueprint_name`\*, `quantity`\*, `warehouse_location_name` |
| Assembly blueprints: **Blueprints** | `name`\*, `min_buildable`, `note` |
| Assembly blueprints: **Custom fields** | `assembly_blueprint_name`\*, `label`\*, `type`, `options`, `unique` |
| Assembly blueprints: **Add blueprints** | `assembly_blueprint_name`\*, `item_blueprint_name`\*, `amount`\* |
| Invoices | `name`, `type`, `supplier_name` (purchases), `customer_name` (sales), `assigned_to` (sales), `date`, `payment`, `delivery`, `note`, `cf_…` |
| Invoices: **Add items - Create** | `invoice_name`\*, `item_blueprint_name`\*, `quantity`\*, `unit_price`\*, `warehouse_location_name` |
| Invoices: **Add items - Link existing individual items** | `invoice_name`\*, `item_name`\*, `unit_price`\* |
| Invoices: **Add items - Link existing lot items** | `invoice_name`\*, `item_name`\*, `quantity`\*, `unit_price`\* |
| Invoices: **Add items - Link existing assemblies** | `invoice_name`\*, `assembly_name`\*, `unit_price`\*; sales only |
| Invoices: **Add items - Non-stock** | `invoice_name`\*, `description`\*, `quantity`\*, `unit_price`\* |
| Invoices: **Add items - VAT/Shipping** | `invoice_name`\*, `vat`, `shipping`; each row needs one of the two |
| Maintenance records | `name`, `serviced`\*, `status`, `completed_on`, `maintainer`\*, `note`, `cf_…` |
| Maintenance: **Checklist** | `maintenance_name`\*, `text`\*, `done` |
| Categories | `name`\*, `note`, `cf_…` |
| Partners | `name`\*, `role`, `note`, `cf_…` |
| Locations | `name`\*, `warehouse`, `address`, `latitude`, `longitude`, `note`, `cf_…` |
| Users | `email`\*, `first_name`\*, `last_name`\*, `cf_…` |
| Users: **Permissions** | `email`\*, `admin`, `items`, `item_blueprints`, `assemblies`, `assembly_blueprints`, `invoices`, `maintenance`, `categories`, `partners`, `locations` |
| Sections with their own fields: **Custom fields** | `label`\*, `type`, `options`, `unique` |

In the **Custom fields** templates:

- `type` is `text`, `checkbox`, `radio`, `dropdown` or `date`; blank means `text` for a new field.
  With **Template for** on **Date**, its Note gives the date format the field's cells take, such as "Date in YYYY-MM-DD format".
- `options` lists a **Radio** or **Dropdown** field's options separated by a vertical bar, such as `Red|Green|Blue`; an option cannot contain a comma.
- `unique` is `true` or `false`, for **Text** fields only.
- A row whose label the blueprint or section already has changes that field, and a blank cell keeps what the field has; fields the file leaves out are kept.

In the **Permissions** template, each area column takes `none`, `view`, `edit` or `delete`, and `admin` takes `true` or `false`; see [User management](../inventory/users.md#import).

Each section's page gives the details: [Individual items](../inventory/items/individual.md#import), [Lot items](../inventory/items/lots.md#import), [Assemblies](../inventory/assemblies.md#import), [Assembly blueprints](../inventory/assembly-blueprints.md#import), [Invoices](../inventory/invoices.md#import), [Maintenance](../inventory/maintenance.md#import), [Categories](../inventory/categories.md#import), [Partners](../inventory/partners.md#import), [Locations](../inventory/locations.md#import) and [User management](../inventory/users.md#import).
