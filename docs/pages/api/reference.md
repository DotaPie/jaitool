---
icon: app/lucide/list
---

# Reference

Endpoints are relative to the base URL, such as `https://inventory.example.com/api/v1/`.
`GET` on the base URL returns the endpoints, fields and filters the token can use, custom fields included.

| Method | Use |
|---|---|
| `GET` | Read |
| `POST` | Create, or run an action |
| `PATCH` | Change the fields sent |
| `PUT` | Replace a whole list; entries left out are removed |
| `DELETE` | Delete |

## All records { #records }

The same for `items`, `item-blueprints`, `assemblies`, `assembly-blueprints`, `invoices`, `maintenance`, `categories`, `partners` and `locations`.

| Endpoint | Description |
|---|---|
| `GET items/` | List, newest first |
| `POST items/` | Create |
| `GET items/143/` | Read |
| `PATCH items/143/` | Edit |
| `DELETE items/143/` | Delete; the record goes to [Restore deleted](../inventory/trash.md) |
| `POST items/143/restore/` | Restore (admins only) |
| `GET items/143/thumbnail/` | Download the thumbnail |
| `POST items/143/thumbnail/` | Replace the thumbnail |
| `DELETE items/143/thumbnail/` | Remove the thumbnail |
| `GET items/143/gallery/` | List the [Gallery](../basics/records.md#gallery) |
| `POST items/143/gallery/` | Add a picture |
| `GET items/143/gallery/5/` | Download a picture |
| `DELETE items/143/gallery/5/` | Delete a picture |
| `GET items/143/files/` | List the [Files](../basics/records.md#files) |
| `POST items/143/files/` | Add a file, with an optional `note` |
| `GET items/143/files/8/` | Download a file |
| `DELETE items/143/files/8/` | Delete a file |

Uploads are sent as a form with the field `file`; see [Pictures and files](examples.md#pictures).

Every record also returns `id`, `url` (its page in the app), `thumbnail`, `created_on`, `created_by`, `edited_on` and `edited_by`.

### Query parameters { #list }

| Parameter | Description |
|---|---|
| `q` | Search, as in the search box above the table |
| `page` | Page number, from 1 |
| `size` | Records per page: 50 by default, 200 at most |
| `name` | Exact name |
| `cf_...` | Exact value of a custom field, such as `cf_serial=SN-1041` |
| `deleted=true` | Deleted records instead (admins only, without other filters) |

Each kind of record has further filters, listed below.
Filters ignore case, and all of them have to match.
Unknown filters are refused.

## Items { #items }

[Items](../inventory/items/index.md), individual and lots.

| Endpoint | Description |
|---|---|
| `POST items/87/adjust/` | Add to a lot or remove from it: `{"amount": -5}` |

| Field | Value | |
|---|---|---|
| `item_blueprint_name` | Item blueprint, fixed after creation | **required** |
| `name` | Default: blueprint and ID, such as "Sensor #143" | |
| `quantity` | Lots only; changed later with `adjust/` | **required for lots** |
| `assigned_to` | Location, or a user's email address; for lots a warehouse location. Default: the default warehouse location | |
| `due_date` | Only with a user or a non-warehouse location | individual only |
| `customer_name` | Partner with the role customer | individual only |
| `faulty`, `reserved`, `retired` | `true` or `false` | individual only |
| `note` | Text | |
| `cf_...` | Custom fields of the blueprint | |

Also returned: `kind`, `unit`, `assembly_name`, `sale_name`.

The location, due date and customer of an item in an assembly are the assembly's and can't be changed on the item.

**Filters:** `kind`, `item_blueprint_name`, `category_name`, `customer_name`, `assigned_to`, `assembly_name`, `faulty`, `reserved`, `retired`

## Item blueprints { #item-blueprints }

[Item blueprints](../inventory/item-blueprints/index.md), individual and lots.

| Endpoint | Description |
|---|---|
| `GET item-blueprints/12/suppliers/` | Read [Suppliers & Pricing](../inventory/item-blueprints/index.md#suppliers) |
| `PUT item-blueprints/12/suppliers/` | Replace it |
| `GET item-blueprints/12/custom-fields/` | Read the [custom fields](#custom-fields) of its items |
| `PUT item-blueprints/12/custom-fields/` | Replace them |

| Field | Value | |
|---|---|---|
| `kind` | `individual` or `lot`, fixed after creation | **required** |
| `name` | Text | **required** |
| `category_name` | Category | |
| `manufacturer_name` | Partner with the role manufacturer | |
| `unit` | Such as `pcs`, `m` or `kg`. Default: `pcs` | lot only |
| `min_stock` | Number; `null` switches the low stock alarm off | |
| `note` | Text | |

Also returned: `total`, and `in_stock`, the part of it that is free to use.

**Filters:** `kind`, `category_name`, `manufacturer_name`

### Suppliers and prices { #suppliers }

The preferred supplier comes first.
Only `supplier_name` is required.

```json
[{"supplier_name": "Acme", "lead_time_days": 5, "supplier_code": "AC-1",
  "prices": [{"min_qty": 1, "unit_price": 0.08}, {"min_qty": 100, "unit_price": 0.05}]}]
```

## Assemblies { #assemblies }

[Assemblies](../inventory/assemblies.md).

| Endpoint | Description |
|---|---|
| `GET assemblies/12/items/` | List its items |
| `POST assemblies/12/items/` | Add an existing item: `item_name`, and `quantity` for a lot |
| `DELETE assemblies/12/items/143/` | Remove item 143 from it |
| `GET assemblies/12/missing/` | List the missing items and their stock |
| `POST assemblies/12/missing/` | Create missing items: `item_blueprint_name`, `quantity`, optional `warehouse_location_name` |
| `DELETE assemblies/12/?contents=true` | Delete it with its items; without `contents`, they return to the warehouse |
| `POST assemblies/12/restore/?contents=true` | Restore it with its items |

| Field | Value | |
|---|---|---|
| `assembly_blueprint_name` | Assembly blueprint, fixed after creation | **required** |
| `name` | Default: blueprint and ID, such as "Station #12" | |
| `status` | `not_started`, `in_progress`, `halted`, or `completed` once nothing is missing | `PATCH` only |
| `assigned_to` | Location, or a user's email address. Default: the default warehouse location | |
| `due_date` | Only with a user or a non-warehouse location | |
| `customer_name` | Partner with the role customer | |
| `manufacturer_name` | Partner with the role manufacturer | |
| `note` | Text | |
| `cf_...` | Custom fields of the blueprint | |

Also returned: `sale_name`.

**Filters:** `assembly_blueprint_name`, `status`, `assigned_to`, `customer_name`, `manufacturer_name`

## Assembly blueprints { #assembly-blueprints }

[Assembly blueprints](../inventory/assembly-blueprints.md).

| Endpoint | Description |
|---|---|
| `GET assembly-blueprints/3/blueprints/` | List its item blueprints, each with a row `id` |
| `POST assembly-blueprints/3/blueprints/` | Add one: `item_blueprint_name`, `amount` |
| `PATCH assembly-blueprints/3/blueprints/21/` | Change the `amount` of row 21 |
| `DELETE assembly-blueprints/3/blueprints/21/` | Remove row 21 |
| `GET assembly-blueprints/3/custom-fields/` | Read the [custom fields](#custom-fields) of its assemblies |
| `PUT assembly-blueprints/3/custom-fields/` | Replace them |

| Field | Value | |
|---|---|---|
| `name` | Text | **required** |
| `min_buildable` | Whole number; `null` switches the alarm off | |
| `note` | Text | |

## Invoices { #invoices }

[Invoices](../inventory/invoices.md), purchases and sales.

| Endpoint | Description |
|---|---|
| `GET invoices/7/lines/` | List its [lines](#lines) |
| `POST invoices/7/lines/` | Add a line |
| `PATCH invoices/7/lines/55/` | Change `unit_price`, and `quantity` while no stock depends on it |
| `DELETE invoices/7/lines/55/` | Remove a line; stock it created or linked stays |
| `POST invoices/7/create-items/` | Create the pending items |
| `GET invoices/custom-fields/` | Read the [custom fields](#custom-fields) of invoices |
| `PUT invoices/custom-fields/` | Replace them |

| Field | Value | |
|---|---|---|
| `name` | Default: "Invoice" and the ID, such as "Invoice #7" | |
| `type` | `purchase` (default) or `sale`, fixed after creation | |
| `supplier_name` | Partner with the role supplier | **required for purchases** |
| `customer_name` | Partner with the role customer | **required for sales** |
| `assigned_to` | Where sold stock goes: a user's email address or a non-warehouse location | sale only |
| `date` | Default: today | |
| `payment` | `unpaid` (default) or `paid` | |
| `delivery` | `ordered` (default), `transit` or `delivered` | |
| `note` | Text | |
| `cf_...` | Custom fields of invoices | |

Also returned: `total`.

**Filters:** `type`, `partner_name`, `payment`, `delivery`

### Lines { #lines }

The fields sent decide the kind of line:

| Line | Fields |
|---|---|
| New stock, created by `create-items/` | `item_blueprint_name`, `quantity`, `unit_price`, optional `warehouse_location_name` |
| Existing individual item | `item_name`, `unit_price` |
| Existing lot | `item_name`, `quantity`, `unit_price` |
| Assembly, on a sale | `assembly_name`, `unit_price` |
| Non-stock | `description`, `quantity`, `unit_price` |
| Shipping, VAT | `shipping`, `vat`, or both; `vat` is an amount, or a rate such as `"20%"` |

## Maintenance { #maintenance }

[Maintenance](../inventory/maintenance.md).

| Endpoint | Description |
|---|---|
| `GET maintenance/9/checklist/` | Read the [checklist](../inventory/maintenance.md#checklist) |
| `PUT maintenance/9/checklist/` | Replace it: `[{"text": "Clean the filter", "done": true}]` |
| `GET maintenance/custom-fields/` | Read the [custom fields](#custom-fields) of maintenance records |
| `PUT maintenance/custom-fields/` | Replace them |

| Field | Value | |
|---|---|---|
| `serviced` | Assembly or individual item | **required** |
| `maintainer` | List of users' email addresses, a partner, or any other text | **required** |
| `name` | Default: "Maintenance" and the ID, such as "Maintenance #9" | |
| `status` | `planned` (default), `in_progress` or `done` | |
| `completed_on` | Date | **required with** `done` |
| `note` | Text | |
| `cf_...` | Custom fields of maintenance records | |

**Filters:** `serviced`, `status`

## Categories { #categories }

[Categories](../inventory/categories.md).

| Endpoint | Description |
|---|---|
| `GET categories/custom-fields/` | Read the [custom fields](#custom-fields) of categories |
| `PUT categories/custom-fields/` | Replace them |

| Field | Value | |
|---|---|---|
| `name` | Text | **required** |
| `note` | Text | |
| `cf_...` | Custom fields of categories | |

## Partners { #partners }

[Partners](../inventory/partners.md).

| Endpoint | Description |
|---|---|
| `GET partners/custom-fields/` | Read the [custom fields](#custom-fields) of partners |
| `PUT partners/custom-fields/` | Replace them |

| Field | Value | |
|---|---|---|
| `name` | Text | **required** |
| `role` | List of `supplier`, `manufacturer` and `customer`. Default: `["supplier"]` | |
| `note` | Text | |
| `cf_...` | Custom fields of partners | |

**Filters:** `role`

## Locations { #locations }

[Locations](../inventory/locations.md).

| Endpoint | Description |
|---|---|
| `GET locations/custom-fields/` | Read the [custom fields](#custom-fields) of locations |
| `PUT locations/custom-fields/` | Replace them |

| Field | Value | |
|---|---|---|
| `name` | Text | **required** |
| `warehouse` | `true` (default) or `false` | |
| `address` | Text | |
| `latitude`, `longitude` | Number | |
| `note` | Text | |
| `cf_...` | Custom fields of locations | |

**Filters:** `warehouse`

## Custom fields { #custom-fields }

The `custom-fields/` endpoints hold the field definitions.

```json
[{"label": "Serial", "type": "text", "unique": true},
 {"label": "Colour", "type": "dropdown", "options": ["Red", "Blue"]}]
```

| Field | Value | |
|---|---|---|
| `label` | Text | **required** |
| `type` | `text` (default), `checkbox`, `radio`, `dropdown` or `date` | |
| `options` | List of choices | `radio` and `dropdown` only |
| `unique` | `true` or `false` | `text` only |

`GET` also returns each field's `key`. On a record, the value is in `cf_` and the key, such as `cf_serial`.

A field sent with the same `label` or `key` keeps its key and values.
A `PUT` that would remove values from records needs `?confirm=true`.
