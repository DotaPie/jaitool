---
icon: app/lucide/list
---

# Reference

Every address of the API, what it does, and the fields it takes.
Addresses are written without the first part: `items/` means `https://inventory.example.com/api/v1/items/`.
How to send a request is on [Examples](examples.md).

Your own API also tells all of this, custom fields included: `GET` on `https://inventory.example.com/api/v1/` lists what your token may use.

## Every record { #records }

These work the same for all nine kinds of records.
`items` stands for any of them: `items`, `item-blueprints`, `assemblies`, `assembly-blueprints`, `invoices`, `maintenance`, `categories`, `partners`, `locations`.

| Method and address | What it does |
|---|---|
| `GET items/` | Lists the records, the newest first. |
| `POST items/` | Creates one. |
| `GET items/143/` | Reads one. |
| `PATCH items/143/` | Changes the fields you send. |
| `DELETE items/143/` | Deletes one. It goes to [Restore deleted](../inventory/trash.md). |
| `POST items/143/restore/` | Brings a deleted one back. Admins only. |
| `GET items/143/thumbnail/` | Downloads the thumbnail. |
| `POST items/143/thumbnail/` | Replaces the thumbnail. |
| `DELETE items/143/thumbnail/` | Removes the thumbnail. |
| `GET items/143/gallery/` | Lists the pictures in the [Gallery](../basics/records.md#gallery). |
| `POST items/143/gallery/` | Adds a picture. |
| `GET items/143/gallery/5/` | Downloads picture 5. |
| `DELETE items/143/gallery/5/` | Deletes picture 5. |
| `GET items/143/files/` | Lists the [Files](../basics/records.md#files). |
| `POST items/143/files/` | Adds a file, with a `note` if you like. |
| `GET items/143/files/8/` | Downloads file 8. |
| `DELETE items/143/files/8/` | Deletes file 8. |

Pictures and files are sent as a form with one `file`, not as JSON; see [Pictures and files](examples.md#pictures).

Every record you read also tells:

| Field | What it is |
|---|---|
| `id` | Its number, as in its address. |
| `url` | Its page in the app. |
| `thumbnail` | The address of its thumbnail, or `null`. |
| `created_on`, `created_by`, `edited_on`, `edited_by` | When, and by whom. |

### Listing { #list }

A list answers with one page at a time.
Add these after a `?`, joined by `&`, such as `items/?q=sensor&size=100`:

| Parameter | What it does |
|---|---|
| `q` | Searches as the search box above the table does. |
| `page` | Which page, from 1. |
| `size` | How many records on a page: 50 by default, 200 at most. |
| `name` | Only the record with this exact name. |
| `cf_...` | Only records with this exact value in a custom field, such as `cf_serial=SN-1041`. |
| `deleted=true` | The deleted records instead. Admins only, and no other filter goes with it. |

Each kind also has **filters** of its own, listed below.
Upper and lower case don't matter, and several filters all have to match.
A filter that doesn't exist is refused, so a typing mistake never looks like "nothing found".

## Items { #items }

Individual items and lots together; the blueprint decides which one it is.
See [Items](../inventory/items/index.md).

| Method and address | What it does |
|---|---|
| `POST items/87/adjust/` | Adds to a lot or takes from it: `{"amount": -5}`. |

| Field | What goes in | |
|---|---|---|
| `item_blueprint_name` | The blueprint's name. It can't change later. | **required** |
| `name` | Left out, it gets one such as "Sensor #143". | |
| `quantity` | Lots only. Later it changes with `adjust/`. | **required for a lot** |
| `assigned_to` | A location's name or a user's email address; for a lot, a warehouse location. Left out, the default warehouse. | |
| `due_date` | The day it is due back. Only with a user or a location that is not a warehouse. | individual only |
| `customer_name` | A partner with the role customer. | individual only |
| `faulty`, `reserved`, `retired` | `true` or `false` | individual only |
| `note` | Text | |
| `cf_...` | The custom fields of its blueprint. | |

It also tells its `kind` (`individual` or `lot`), a lot's `unit`, the `assembly_name` it is in, and the `sale_name` it was sold on.

An item in an assembly is where its assembly is, so move the assembly instead.

**Filters:** `kind`, `item_blueprint_name`, `category_name`, `customer_name`, `assigned_to`, `assembly_name`, `faulty`, `reserved`, `retired`

## Item blueprints { #item-blueprints }

See [Item blueprints](../inventory/item-blueprints/index.md).

| Method and address | What it does |
|---|---|
| `GET item-blueprints/12/suppliers/` | Reads the [Suppliers & Pricing](../inventory/item-blueprints/index.md#suppliers) tab. |
| `PUT item-blueprints/12/suppliers/` | Saves the whole tab. |
| `GET item-blueprints/12/custom-fields/` | Reads the [custom fields](#custom-fields) its items have. |
| `PUT item-blueprints/12/custom-fields/` | Saves all of them. |

| Field | What goes in | |
|---|---|---|
| `kind` | `individual` or `lot`. It can't change later. | **required** |
| `name` | Text | **required** |
| `category_name` | A category's name. | |
| `manufacturer_name` | A partner with the role manufacturer. | |
| `unit` | What a lot is counted in, such as `pcs`, `m` or `kg`. Left out, `pcs`. | lot only |
| `min_stock` | A number, or `null` for no low stock alarm. | |
| `note` | Text | |

It also tells `total`, how much of it there is, and `in_stock`, how much of that is free to use.

**Filters:** `kind`, `category_name`, `manufacturer_name`

### Suppliers and prices { #suppliers }

The preferred supplier comes first.
A supplier or price you leave out is removed, so read the list, change it, and send all of it back:

```json
[{"supplier_name": "Acme", "lead_time_days": 5, "supplier_code": "AC-1",
  "prices": [{"min_qty": 1, "unit_price": 0.08}, {"min_qty": 100, "unit_price": 0.05}]}]
```

Only `supplier_name` is required.

## Assemblies { #assemblies }

See [Assemblies](../inventory/assemblies.md).

| Method and address | What it does |
|---|---|
| `GET assemblies/12/items/` | Lists what is in it. |
| `POST assemblies/12/items/` | Puts an existing item in: `item_name`, and `quantity` for a lot. |
| `DELETE assemblies/12/items/143/` | Takes item 143 out again. |
| `GET assemblies/12/missing/` | Lists what its blueprint still asks for, and how much of that is in stock. |
| `POST assemblies/12/missing/` | Creates new items in it: `item_blueprint_name`, `quantity`, and `warehouse_location_name` if you like. |
| `DELETE assemblies/12/?contents=true` | Deletes it **with** its items. Without `contents`, they return to the warehouse. |
| `POST assemblies/12/restore/?contents=true` | Brings both back. |

| Field | What goes in | |
|---|---|---|
| `assembly_blueprint_name` | The blueprint's name. It can't change later. | **required** |
| `name` | Left out, it gets one such as "Station #12". | |
| `status` | `not_started`, `in_progress`, `halted`, or `completed` once nothing is missing. | only with `PATCH` |
| `assigned_to` | A location's name or a user's email address. Left out, the default warehouse. | |
| `due_date` | The day it is due back. Only with a user or a location that is not a warehouse. | |
| `customer_name` | A partner with the role customer. | |
| `manufacturer_name` | A partner with the role manufacturer. | |
| `note` | Text | |
| `cf_...` | The custom fields of its blueprint. | |

It also tells the `sale_name` it was sold on.

**Filters:** `assembly_blueprint_name`, `status`, `assigned_to`, `customer_name`, `manufacturer_name`

## Assembly blueprints { #assembly-blueprints }

See [Assembly blueprints](../inventory/assembly-blueprints.md).

| Method and address | What it does |
|---|---|
| `GET assembly-blueprints/3/blueprints/` | Lists what it is built from, each with the `id` of its row. |
| `POST assembly-blueprints/3/blueprints/` | Adds one: `item_blueprint_name` and `amount`. |
| `PATCH assembly-blueprints/3/blueprints/21/` | Changes the `amount` in row 21. |
| `DELETE assembly-blueprints/3/blueprints/21/` | Removes row 21. |
| `GET assembly-blueprints/3/custom-fields/` | Reads the [custom fields](#custom-fields) its assemblies have. |
| `PUT assembly-blueprints/3/custom-fields/` | Saves all of them. |

| Field | What goes in | |
|---|---|---|
| `name` | Text | **required** |
| `min_buildable` | A whole number, or `null` for no alarm. | |
| `note` | Text | |

**Filters:** only those every list has.

## Invoices { #invoices }

See [Invoices](../inventory/invoices.md).

| Method and address | What it does |
|---|---|
| `GET invoices/7/lines/` | Lists its lines, each with its `id`. |
| `POST invoices/7/lines/` | Adds a line; see [below](#lines). |
| `PATCH invoices/7/lines/55/` | Changes the `unit_price` of line 55, and its `quantity` while no stock depends on it. |
| `DELETE invoices/7/lines/55/` | Removes line 55. Stock it created or linked stays. |
| `POST invoices/7/create-items/` | Creates the items of every pending line. |
| `GET invoices/custom-fields/` | Reads the [custom fields](#custom-fields) invoices have. |
| `PUT invoices/custom-fields/` | Saves all of them. |

| Field | What goes in | |
|---|---|---|
| `name` | The invoice number. Left out, it gets one such as "Invoice #7". | |
| `type` | `purchase` or `sale`. Left out, `purchase`. It can't change later. | |
| `supplier_name` | A partner with the role supplier. | **required for a purchase** |
| `customer_name` | A partner with the role customer. | **required for a sale** |
| `assigned_to` | Where sold stock goes: a user's email address, or a location that is not a warehouse. | sale only |
| `date` | Left out, today. | |
| `payment` | `unpaid` or `paid`. Left out, `unpaid`. | |
| `delivery` | `ordered`, `transit` or `delivered`. Left out, `ordered`. | |
| `note` | Text | |
| `cf_...` | The custom fields of invoices. | |

It also tells its `total`, the sum of its lines.

**Filters:** `type`, `partner_name`, `payment`, `delivery`

### Lines { #lines }

What you send says what kind of line it is:

| To | Send |
|---|---|
| Buy new stock | `item_blueprint_name`, `quantity`, `unit_price`, and `warehouse_location_name` if you like. `create-items/` then creates it. |
| Link an individual item you have | `item_name`, `unit_price` |
| Link part of a lot you have | `item_name`, `quantity`, `unit_price` |
| Sell an assembly | `assembly_name`, `unit_price` |
| Add something that is not stock | `description`, `quantity`, `unit_price` |
| Add shipping, VAT or both | `shipping`, `vat`. `vat` is an amount such as `9`, or a rate such as `"20%"`. |

## Maintenance { #maintenance }

See [Maintenance](../inventory/maintenance.md).

| Method and address | What it does |
|---|---|
| `GET maintenance/9/checklist/` | Reads the [Checklist](../inventory/maintenance.md#checklist). |
| `PUT maintenance/9/checklist/` | Saves the whole checklist: `[{"text": "Clean the filter", "done": true}]`. |
| `GET maintenance/custom-fields/` | Reads the [custom fields](#custom-fields) maintenance records have. |
| `PUT maintenance/custom-fields/` | Saves all of them. |

| Field | What goes in | |
|---|---|---|
| `serviced` | The name of an assembly or of an individual item. | **required** |
| `maintainer` | A list of users' email addresses, a partner's name, or any other text. | **required** |
| `name` | Left out, it gets one such as "Maintenance #9". | |
| `status` | `planned`, `in_progress` or `done`. Left out, `planned`. | |
| `completed_on` | The day it was done. | **required with** `done` |
| `note` | Text | |
| `cf_...` | The custom fields of maintenance records. | |

**Filters:** `serviced`, `status`

## Categories { #categories }

See [Categories](../inventory/categories.md).

| Method and address | What it does |
|---|---|
| `GET categories/custom-fields/` | Reads the [custom fields](#custom-fields) categories have. |
| `PUT categories/custom-fields/` | Saves all of them. |

| Field | What goes in | |
|---|---|---|
| `name` | Text | **required** |
| `note` | Text | |
| `cf_...` | The custom fields of categories. | |

**Filters:** only those every list has.

## Partners { #partners }

See [Partners](../inventory/partners.md).

| Method and address | What it does |
|---|---|
| `GET partners/custom-fields/` | Reads the [custom fields](#custom-fields) partners have. |
| `PUT partners/custom-fields/` | Saves all of them. |

| Field | What goes in | |
|---|---|---|
| `name` | Text | **required** |
| `role` | A list of `supplier`, `manufacturer` and `customer`, such as `["supplier", "customer"]`. Left out, `["supplier"]`. | |
| `note` | Text | |
| `cf_...` | The custom fields of partners. | |

**Filters:** `role`

## Locations { #locations }

See [Locations](../inventory/locations.md).

| Method and address | What it does |
|---|---|
| `GET locations/custom-fields/` | Reads the [custom fields](#custom-fields) locations have. |
| `PUT locations/custom-fields/` | Saves all of them. |

| Field | What goes in | |
|---|---|---|
| `name` | Text | **required** |
| `warehouse` | `true` or `false`. Left out, `true`. | |
| `address` | Text | |
| `latitude`, `longitude` | Numbers, such as `48.1486`. | |
| `note` | Text | |
| `cf_...` | The custom fields of locations. | |

**Filters:** `warehouse`

## Custom fields { #custom-fields }

The addresses ending in `custom-fields/` hold the fields themselves, not their values: what the **Custom fields** tab of a blueprint, or **Edit custom fields** above a list, does in the app.
The whole list is saved at once:

```json
[{"label": "Serial", "type": "text", "unique": true},
 {"label": "Colour", "type": "dropdown", "options": ["Red", "Blue"]}]
```

| Field | What goes in | |
|---|---|---|
| `label` | The name people see. | **required** |
| `type` | `text`, `checkbox`, `radio`, `dropdown` or `date`. Left out, `text`. | |
| `options` | A list of choices. | `radio` and `dropdown` only |
| `unique` | `true` if no two records may have the same value. | `text` only |

`GET` also tells each field's `key`.
A record's value is then the field `cf_` and that key: the serial above is `cf_serial` on an item.

A field keeps its key, and its values, as long as you send the same `label` or `key`.
If a `PUT` would remove values from records, it is refused until you add `?confirm=true` to the address.
