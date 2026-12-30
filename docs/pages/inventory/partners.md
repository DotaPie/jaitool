---
icon: app/lucide/partner
---

# Partners

Partners are the companies and people you deal with: the suppliers you buy from, the manufacturers that make what you use, and the customers you build, keep, service or sell things for.
One partner can be any mix of the three.
**Partners** is in the sidebar.
You need **View only** on Partners to open it, **Create/Edit** to create, edit, duplicate and import, and **Create/Edit/Delete** to delete.

[![The Partners list, with each partner's roles](../assets/screenshots/partners.png)](../assets/screenshots/partners.png)

## Roles { #roles }

A partner has one or more of three roles, switched on under **Role**:

| Role | Where the partner can be picked |
| --- | --- |
| **Supplier** | On an item blueprint's **Suppliers & Pricing** tab, and as a purchase invoice's **Supplier**. |
| **Manufacturer** | In the **Manufacturer** field of item blueprints and assemblies. |
| **Customer** | In the **Customer** field of individual items and assemblies, and as a sale invoice's **Customer**. |

Any partner, whatever its roles, can be the maintainer of a maintenance record.

A customer is only a label on what it is for.
It does not limit what anyone sees: everyone who can view Items sees every item, whatever its customer.

!!! tip
    Switch on every role that fits when you create the partner: a company you buy from and also sell to is one partner, with **Supplier** and **Customer** on.
    A role can't be taken away later while something still uses the partner in it (see [Changing the roles](#role)).

## The list { #list }

The bar above the table counts partners by role:

| Button | What it shows |
| --- | --- |
| **Partners** | All partners. Click it to show the whole list again. |
| **Supplier** | Partners with the Supplier role, whatever else they are. |
| **Manufacturer** | Partners with the Manufacturer role, whatever else they are. |
| **Customer** | Partners with the Customer role, whatever else they are. |

Click a role button to show only those partners, and click it again to go back.
A partner with two roles is counted under both.
The role counts follow the search and **Filter rows**, so each one tells you how many rows clicking it shows.
**Filtered** on the right is the number of rows the table shows now.

| Column | What it shows |
| --- | --- |
| **ID** | The partner's number, given when it is created. Always shown. |
| **Thumbnail** | The partner's picture. |
| **Name** | The partner's name. |
| **Role** | One pill per role: **Supplier**, **Manufacturer**, **Customer**. |
| **Created on**, **Created by** | When and by whom it was created. |
| **Edited on**, **Edited by** | When and by whom it was last changed. |
| Custom fields | One column per [custom field](custom-fields.md), hidden until you tick it in **Show columns**. |

The table has the usual controls, explained in [Tables](../basics/tables.md):

- **Search rows...** finds partners by name, note or custom field value.
- **Filter rows** narrows by **Role**, by **Created on** and **Edited on** date ranges, and by custom field values.
  Ticking two roles shows the partners that have either.
- **Show columns** picks the columns.
- **Import** reads new partners from a CSV file (see [Import](#import)).
- **Export filtered rows** downloads the rows that match as a CSV file.

On the right of the toolbar:

- **Edit custom fields** opens the custom fields every partner has (see [Custom fields](#custom-fields)).
- **Edit default thumbnail** sets the picture a new partner starts with (see [Records](../basics/records.md)).
- **New partner** opens the form for a new partner.

Click a row to open the partner.
Each row also has two buttons:

- :app-lucide-copy: **Duplicate** opens **New partner** filled in from this one.
- :app-lucide-trash: **Delete** deletes the partner.
  It is greyed out while the partner is in use (see [Deleting a partner](#delete)).

The list has no row selection and no bulk actions.

## New partner { #new }

1. Click **New partner**.
2. Type a **Name**.
3. Under **Role**, switch on each role the partner has.
4. Optionally pick a **Thumbnail**, write a **Note** and fill in the custom fields.
5. Click **Save**.

The new partner opens on its **Overview** tab.

| Field | What it does |
| --- | --- |
| **Name** * | The partner's name, up to 200 characters. It must be unique among partners, ignoring upper and lower case, and it cannot be an email address. |
| **Thumbnail** | A picture shown in tables and on the record. A new partner starts with the list's default thumbnail, if one is set. |
| **Role** * | The switches **Supplier**, **Manufacturer** and **Customer**; at least one must be on. Starts with **Supplier** on. Decides where the partner can be picked (see [Roles](#roles)). |
| **Note** | Free text, such as terms or contacts. Search finds it. |
| Custom fields | One field per custom field set with **Edit custom fields**. |

**Duplicate** fills the form with the name plus "(copy)", the thumbnail, the roles, the note and the custom field values.
A unique custom field keeps its value too: change it before you save, or the save is refused.

### Changing the roles { #role }

You can add a role at any time, for example switch on **Customer** for a supplier that starts buying from you.
Taking a role away is refused while something still uses the partner in that role:

- Dropping **Supplier**, while an item blueprint lists the partner as a supplier or a purchase invoice names it: **Item blueprints or invoices still use it as a supplier. Remove it there first.**
- Dropping **Manufacturer**, while an item blueprint or an assembly names it as manufacturer: **Item blueprints or assemblies still use it as a manufacturer. Remove it there first.**
- Dropping **Customer**, while an item, an assembly or a sale invoice names it as customer: **Items, assemblies or sale invoices still use it as a customer. Remove it there first.**

## The partner record { #overview }

A partner has the record tabs every record has: **Overview**, **Edit**, **History**, **Gallery** and **Files**.
They work as described in [Records](../basics/records.md).

[![A partner's Overview tab, with its roles, note and custom fields](../assets/screenshots/partner.png)](../assets/screenshots/partner.png)

The **Overview** tab shows the **Name**, **Role**, **Created on**, **Created by**, **Edited on**, **Edited by**, the **Note** and the custom fields, with the thumbnail beside them.
Its **Delete** and **Duplicate** buttons work as the row buttons do.

## Where partners are used { #used }

As a supplier:

- **Item blueprints**: the **Suppliers & Pricing** tab lists where you buy the blueprint, with a supplier code, a lead time and prices per quantity.
  See [Item blueprints](item-blueprints/index.md#suppliers).
- **Invoices**: a purchase names one **Supplier**.
  See [Invoices](invoices.md).
- The [Order list](order-list.md) and an assembly blueprint's **Available to build** tab read their suppliers and prices from the blueprints.

As a manufacturer:

- **Item blueprints**: the **Manufacturer** field.
  Items show their blueprint's manufacturer in a **Manufacturer** column.
- **Assemblies**: the **Manufacturer** field.
  See [Assemblies](assemblies.md).

As a customer:

- **Items**: individual items have a **Customer** field; lot items, which are stock, don't.
  An item inside an assembly has the assembly's customer, marked with :app-lucide-link:, and its own can't be changed until it leaves the assembly.
  See [Items](items/index.md).
- **Assemblies**: the **Customer** field.
  See [Assemblies](assemblies.md).
- **Invoices**: a sale names one **Customer**, and what it sells takes that customer.
  See [Invoices](invoices.md#sales).

As a maintainer (any role):

- **Maintenance**: a record's **Maintainer** can be a **Partner**, for work done by an outside company.
  See [Maintenance](maintenance.md).

Pickers list only the partners with the role they need.
A partner missing from a picker usually lacks that role: switch it on in the partner's **Edit** tab.

## Deleting a partner { #delete }

You can delete a partner only while nothing uses it: no item blueprint lists it as a supplier or manufacturer, no invoice names it, no item or assembly names it as customer, no assembly names it as manufacturer and no maintenance record names it as maintainer.
Until then, **Delete** is greyed out in the list and on the record.

A deleted partner goes to [Restore deleted](trash.md), where an admin can bring it back.

## Custom fields { #custom-fields }

**Edit custom fields** opens the list of extra fields every partner has, such as your account number with a supplier, how you order, or a customer's contact person and contract end date.
They appear on the form and the **Overview** tab, as hidden columns in the list, and in **Filter rows** (all but **Text** fields).
See [Custom fields](custom-fields.md).

## Import { #import }

**Import** creates partners from a CSV file.
In the **Import** window, **Select template** picks what the file holds:

- **Partners**: one new partner per row.
- **Custom fields**: the custom field definitions of the list (see [Custom fields](custom-fields.md)).

The **Partners** template has these columns:

| Column | What it takes |
| --- | --- |
| `name` * | The partner's name. It must be unique. |
| `role` | `supplier`, `manufacturer` or `customer`, one or several separated by a vertical bar (&#124;), such as supplier&#124;customer. Blank means `supplier`. |
| `note` | Free text. |
| `cf_...` | One column per custom field. A checkbox field takes true/false, a date field a date in the app's date format, a dropdown or radio field one of its options. |

The import only creates partners.
A row whose name is already taken is refused.
How files are read and how errors are reported is explained in [Import from CSV](../basics/import.md).
