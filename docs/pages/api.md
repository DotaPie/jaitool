---
icon: app/lucide/key
---

# API

The API lets another program work with JAI Tool: an AI agent such as Claude, a script, or another system.
It reads and changes the same records as the app, with the same rules, permissions and [History](basics/records.md#history).

## Getting started { #start }

1. An admin switches on **Enable API** in [System settings > Security](system-settings.md#security).
2. You create a token in [User settings > API tokens](profile.md#api-tokens).
3. You give the program the token and the address of your JAI Tool followed by `/api/v1/`, such as `https://inventory.example.com/api/v1/`.

The program needs no sign-in and no password; the token is enough.
Everything it does shows in History under your name.

To give an AI agent access, paste it something like this:

```text
You can use our inventory through its API.
Address: https://inventory.example.com/api/v1/
Token: jt_...
Send the token in the header "Authorization: Bearer <token>".
Start with GET on the address itself: it lists what you can open and which fields each record takes.
```

!!! tip "Give an agent its own account"
    Create an account for the agent in [User management](inventory/users.md), and create the token while signed in as it.
    Its changes then show in History under its own name instead of yours.

## Permissions { #permissions }

A token has the [permissions](inventory/users.md#permissions) of the account that created it, at any moment: change them, and the token follows.
You can give a token lower ones for any area in [User settings](profile.md#api-tokens), such as **View only** on everything for a program that only reads.
It never gets more than its account has.

- Reading needs **View only** on the area, creating and changing need **Create/Edit**, and deleting needs **Create/Edit/Delete**.
- Creating items for an assembly or from an invoice also needs **Create/Edit** on **Items**.
- Listing and restoring deleted records is for admins only, as in the app.
  Restoring also needs the token to have **Create/Edit/Delete** on the area.
- User accounts, system settings, backups and label design have no API.

## Requests { #requests }

Every request carries the token in a header:

```bash
curl -H "Authorization: Bearer jt_..." https://inventory.example.com/api/v1/items/
```

What you send is JSON, and so is every answer.
Only file uploads are sent as a form; see [Files and pictures](#files).

| Method | What it does |
|---|---|
| `GET` | Reads. |
| `POST` | Creates, or runs an action. |
| `PATCH` | Changes only the fields you send; the others stay as they are. |
| `PUT` | Replaces a whole list, such as a checklist. What you leave out is removed. |
| `DELETE` | Deletes. |

`GET /api/v1/` lists everything your account may open: every address, its methods, the fields each record takes, and what may go in them.

### Values { #values }

- Fields have the same names as the columns of the [CSV import](basics/import.md#columns).
- Another record is given by its name, such as `"item_blueprint_name": "Sensor"`, and a user by email address.
  A record without a name of its own goes by the name the app shows, such as `Invoice #12`.
- Dates are always `YYYY-MM-DD`, whatever date format the system uses.
- Yes or no is `true` or `false`.
- A field that takes several values takes a list, such as `"role": ["supplier", "customer"]`.
- An empty field reads as `null`, and `null` empties it.
  On a new record, `null` or leaving the field out gives its default.
- A custom field is named `cf_` and its key, such as `cf_serial`; see [Custom fields](#custom-fields).

### Errors { #errors }

A refused request changes nothing, and says why:

```json
{"errors": [{"field": "name", "message": "Another item already uses this name."}]}
```

`field` is `null` when the reason is not about one field.
The messages are in the account's language.

| Status | Meaning |
|---|---|
| 200, 201, 204 | Done; 201 when something was created, 204 when there is nothing to answer with. |
| 400 | Refused by a rule, or the request can't be read. |
| 401 | The token is missing, wrong, expired, disabled or deleted, or its account is disabled. |
| 403 | The account or the token may not do this, or the API is switched off. |
| 404 | There is no such record or address. |
| 405 | The address doesn't take this method. |

## Lists { #lists }

| Address | Records |
|---|---|
| `items/` | [Items](inventory/items/index.md), individual and lots together |
| `item-blueprints/` | [Item blueprints](inventory/item-blueprints/index.md), individual and lots together |
| `assemblies/` | [Assemblies](inventory/assemblies.md) |
| `assembly-blueprints/` | [Assembly blueprints](inventory/assembly-blueprints.md) |
| `invoices/` | [Invoices](inventory/invoices.md) |
| `maintenance/` | [Maintenance records](inventory/maintenance.md) |
| `categories/` | [Categories](inventory/categories.md) |
| `partners/` | [Partners](inventory/partners.md) |
| `locations/` | [Locations](inventory/locations.md) |

Each works the same way:

| Request | What it does |
|---|---|
| `GET items/` | Lists the records, the newest first. |
| `POST items/` | Creates one. |
| `GET items/143/` | Reads one. |
| `PATCH items/143/` | Changes one. |
| `DELETE items/143/` | Deletes one. It goes to [Restore deleted](inventory/trash.md). |
| `POST items/143/restore/` | Brings a deleted one back. |

### Searching and filtering { #filters }

A list answers with one page:

```json
{"count": 128, "page": 1, "pages": 3, "results": [{"id": 143, "name": "Sensor A"}]}
```

| Parameter | What it does |
|---|---|
| `q` | Searches as the search box above the table does. |
| `page`, `size` | Which page, and how many records it holds: 50 by default, 200 at most. |
| `name` | The exact name. Upper and lower case don't matter, here and in the other filters. |
| `cf_...` | The exact value of a custom field. |
| `deleted=true` | The deleted records instead, with who deleted them and when. Takes no other filter. |

Each list also has filters of its own:

| List | Filters |
|---|---|
| `items/` | `kind` (`individual` or `lot`), `item_blueprint_name`, `category_name`, `customer_name`, `assigned_to`, `assembly_name`, `faulty`, `reserved`, `retired` |
| `item-blueprints/` | `kind`, `category_name`, `manufacturer_name` |
| `assemblies/` | `assembly_blueprint_name`, `customer_name`, `manufacturer_name`, `status`, `assigned_to` |
| `invoices/` | `type`, `partner_name`, `payment`, `delivery` |
| `maintenance/` | `serviced`, `status` |
| `partners/` | `role` |
| `locations/` | `warehouse` |

Several filters all have to match, such as `items/?kind=lot&assigned_to=Main Warehouse`.
A filter the list doesn't have is refused, so a typing mistake never reads as "nothing found".

## Records { #records }

The fields of each record are those of its import, listed in [Import from CSV](basics/import.md#columns) and explained on each section's page.
Every record also tells its `id`, its `url` in the app, its `thumbnail`, and who created and last edited it and when.

### Items { #items }

The blueprint decides whether an item is individual or a lot:

```bash
curl -X POST https://inventory.example.com/api/v1/items/ \
  -H "Authorization: Bearer jt_..." -H "Content-Type: application/json" \
  -d '{"item_blueprint_name": "Sensor", "assigned_to": "Main Warehouse", "cf_serial": "SN-1041"}'
```

To move an item, change its `assigned_to`; to lend it, add a `due_date`:

```json
{"assigned_to": "ann@example.com", "due_date": "2027-02-01"}
```

An item in an assembly is where its assembly is, so move the assembly instead.

A lot's `quantity` is set when you create it.
After that, `POST items/87/adjust/` adds to it or takes from it, so two programs never overwrite each other's count:

```json
{"amount": -5}
```

### Item blueprints { #item-blueprints }

A new blueprint needs its `kind`, `individual` or `lot`, which can never change.
Each blueprint also tells `total`, how much of it there is, and `in_stock`, how much of that is free to use.

### Assemblies { #assemblies }

A new assembly is empty and **Not started**; `status` is changed with a `PATCH`, and takes `completed` only once nothing is missing.
Deleting an assembly returns its items to the warehouse.
With `DELETE assemblies/12/?contents=true` its items are deleted with it, and `POST assemblies/12/restore/?contents=true` brings both back.

### Invoices { #invoices }

`type` is `purchase` or `sale` and can't change later.
A purchase takes `supplier_name`, a sale `customer_name`.
`total` is the sum of its lines.

## Tabs { #tabs }

What the app keeps on a record's tabs has addresses under the record.

### Suppliers and prices { #suppliers }

`GET` and `PUT item-blueprints/12/suppliers/`: the whole [Suppliers & Pricing](inventory/item-blueprints/index.md#suppliers) tab, the preferred supplier first.

```json
[{"supplier_name": "Acme", "lead_time_days": 5, "supplier_code": "AC-1",
  "prices": [{"min_qty": 1, "unit_price": 0.08}, {"min_qty": 100, "unit_price": 0.05}]}]
```

To change one price, read the list, change it, and send all of it back: a supplier or a price you leave out is removed.

### Assembly items { #assembly-items }

| Request | What it does |
|---|---|
| `GET assemblies/12/items/` | Lists what is in it. |
| `POST assemblies/12/items/` | Adds an existing item: `item_name`, and `quantity` for a lot. |
| `DELETE assemblies/12/items/143/` | Takes item 143 out again. |
| `GET assemblies/12/missing/` | Lists what its blueprint still asks for, and how much of that is in stock. |
| `POST assemblies/12/missing/` | Creates new items for it: `item_blueprint_name`, `quantity` and `warehouse_location_name`. |

### Added blueprints { #materials }

What an assembly blueprint is built from:

| Request | What it does |
|---|---|
| `GET assembly-blueprints/3/blueprints/` | Lists them, each with the `id` of its row. |
| `POST assembly-blueprints/3/blueprints/` | Adds one: `item_blueprint_name` and `amount`. |
| `PATCH assembly-blueprints/3/blueprints/21/` | Changes the `amount` in row 21. |
| `DELETE assembly-blueprints/3/blueprints/21/` | Removes row 21. |

### Invoice lines { #lines }

| Request | What it does |
|---|---|
| `GET invoices/7/lines/` | Lists the lines, each with its `id`. |
| `POST invoices/7/lines/` | Adds a line; see below. |
| `PATCH invoices/7/lines/55/` | Changes the `unit_price` of line 55, and its `quantity` while no stock hangs on it. |
| `DELETE invoices/7/lines/55/` | Removes line 55. Stock it created or linked stays. |
| `POST invoices/7/create-items/` | Creates the items of every line still waiting, as **Create pending items** does. |

One field says what the line is:

| Send | To |
|---|---|
| `item_blueprint_name`, `quantity`, `unit_price` | Buy new stock. `create-items/` then creates it, in `warehouse_location_name` if you send one. |
| `item_name`, `unit_price` | Link an individual item that exists. |
| `item_name`, `quantity`, `unit_price` | Link part of a lot that exists. |
| `assembly_name`, `unit_price` | Sell an assembly. |
| `description`, `quantity`, `unit_price` | Add something that is not stock. |
| `shipping`, `vat` | Add shipping, VAT or both. `vat` is an amount, or a rate such as `"20%"`. |

### Checklist { #checklist }

`GET` and `PUT maintenance/9/checklist/`: the whole [Checklist](inventory/maintenance.md#checklist).

```json
[{"text": "Change the oil", "done": true}, {"text": "Clean the filter", "done": false}]
```

### Custom fields { #custom-fields }

`GET` and `PUT` the fields themselves, as the **Custom fields** tab does:

- `item-blueprints/12/custom-fields/` and `assembly-blueprints/3/custom-fields/` for the items and assemblies made from a blueprint;
- `categories/custom-fields/`, `partners/custom-fields/`, `locations/custom-fields/`, `invoices/custom-fields/` and `maintenance/custom-fields/` for a whole list.

```json
[{"label": "Serial", "type": "text", "unique": true},
 {"label": "Colour", "type": "dropdown", "options": ["Red", "Blue"]}]
```

A field keeps its `key`, and with it the values, as long as you send the same `label` or `key`.
A `PUT` that would remove values from records is refused until you add `?confirm=true`.

## Files and pictures { #files }

| Address | What it holds |
|---|---|
| `items/143/files/` | The [Files](basics/records.md#files) tab. An upload may add a `note`. |
| `items/143/gallery/` | The [Gallery](basics/records.md#gallery). |
| `items/143/thumbnail/` | The thumbnail. An upload replaces it, `DELETE` removes it. |

Every list has these.
`GET` lists the files, each with the `address` that downloads it; `DELETE` on that address deletes it.
Upload one file at a time, as a form, in the field `file`:

```bash
curl -H "Authorization: Bearer jt_..." -F file=@invoice.pdf -F note="Original" \
  https://inventory.example.com/api/v1/invoices/7/files/
```

The limits are the app's own: 50 MB per file, and no `.exe`, `.bat` or `.msi`.

## Behind Cloudflare or a similar service { #cloudflare }

A program can't pass a "Verify you are human" page.
If your JAI Tool is behind one, let requests to `/api/` through without it; the token still protects them.

## Tips { #tips }

- Give each program its own token, so you can stop one without the others.
- Set **Expires on** for a program you only want to try.
- The addresses under `/api/v1/` stay as they are; a change that would break a program gets a new number.
