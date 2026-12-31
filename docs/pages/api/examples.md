---
icon: app/lucide/copy
---

# Examples

`TOKEN` and `API` are set as in [First request](start.md#first).
Responses are shortened.

## Search { #search }

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/?q=sensor" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/?q=sensor" -H "Authorization: Bearer $TOKEN"
    ```

```json
{"count": 1, "page": 1, "pages": 1, "results": [
  {"id": 142, "name": "Sensor A", "assigned_to": "Main Warehouse"}
]}
```

With a [filter](reference.md#list), here the items assigned to a user:

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/?assigned_to=bob@example.com" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/?assigned_to=bob@example.com" -H "Authorization: Bearer $TOKEN"
    ```

```json
{"count": 0, "page": 1, "pages": 1, "results": []}
```

[Sorted](reference.md#list), here the overdue items, the longest overdue first:

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/?overdue=true&sort=due_date" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/?overdue=true&sort=due_date" -H "Authorization: Bearer $TOKEN"
    ```

```json
{"count": 2, "page": 1, "pages": 1, "results": [
  {"id": 131, "name": "Sensor #131", "assigned_to": "bob@example.com", "due_date": "2026-11-28"},
  {"id": 118, "name": "Sensor #118", "assigned_to": "Site A", "due_date": "2026-12-15"}
]}
```

One record:

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/142/" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/142/" -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 142, "name": "Sensor A", "item_blueprint_name": "Sensor", "kind": "individual",
 "faulty": false, "assigned_to": "Main Warehouse", "due_date": null, "note": null,
 "cf_serial": "SN-1041", "created_by": "ann@example.com"}
```

## Create an item { #create }

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/" -d "{\"item_blueprint_name\": \"Sensor\", \"cf_serial\": \"SN-1042\"}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/" -d '{"item_blueprint_name": "Sensor", "cf_serial": "SN-1042"}' -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 143, "name": "Sensor #143", "assigned_to": "Main Warehouse", "cf_serial": "SN-1042"}
```

`-d` sends a `POST`.
It also takes a file: `-d @item.json`.

## Edit an item { #edit }

=== "Windows (cmd)"

    ```bat
    curl -X PATCH "%API%/items/143/" -d "{\"note\": \"Calibrated in March\"}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X PATCH "$API/items/143/" -d '{"note": "Calibrated in March"}' -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 143, "name": "Sensor #143", "note": "Calibrated in March", "cf_serial": "SN-1042"}
```

## Assign an item { #assign }

To a user, with a due date:

=== "Windows (cmd)"

    ```bat
    curl -X PATCH "%API%/items/143/" -d "{\"assigned_to\": \"bob@example.com\", \"due_date\": \"2027-02-01\"}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X PATCH "$API/items/143/" -d '{"assigned_to": "bob@example.com", "due_date": "2027-02-01"}' -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 143, "assigned_to": "bob@example.com", "due_date": "2027-02-01"}
```

To a warehouse location, which clears the due date:

=== "Windows (cmd)"

    ```bat
    curl -X PATCH "%API%/items/143/" -d "{\"assigned_to\": \"Main Warehouse\"}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X PATCH "$API/items/143/" -d '{"assigned_to": "Main Warehouse"}' -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 143, "assigned_to": "Main Warehouse", "due_date": null}
```

## Adjust a lot { #adjust }

`amount` is the difference: negative removes, positive adds.

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/87/adjust/" -d "{\"amount\": -5}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/87/adjust/" -d '{"amount": -5}' -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 87, "name": "Screw box", "quantity": 195, "unit": "pcs"}
```

## Pictures and files { #pictures }

Uploads are sent as a form, one file per request.

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/142/gallery/" -F file=@photo.jpg -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/142/gallery/" -F file=@photo.jpg -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 1, "name": "photo.jpg",
 "address": "https://inventory.example.com/api/v1/items/142/gallery/1/"}
```

`thumbnail/` instead of `gallery/` replaces the thumbnail, and `categories/default-thumbnail/` a list's [default thumbnail](reference.md#default-thumbnail).
`files/` adds a file, with an optional `note`:

=== "Windows (cmd)"

    ```bat
    curl "%API%/invoices/6/files/" -F file=@invoice.pdf -F note="Original" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/invoices/6/files/" -F file=@invoice.pdf -F note="Original" -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 1, "name": "invoice.pdf", "note": "Original"}
```

Download:

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/142/gallery/1/" -L -o copy.jpg -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/142/gallery/1/" -L -o copy.jpg -H "Authorization: Bearer $TOKEN"
    ```

With files stored in S3 or Azure, a download answers with a redirect, which `-L` follows.

## Assemblies { #assemblies }

List the missing items:

=== "Windows (cmd)"

    ```bat
    curl "%API%/assemblies/12/missing/" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/assemblies/12/missing/" -H "Authorization: Bearer $TOKEN"
    ```

```json
[{"item_blueprint_name": "Sensor", "quantity": 1, "unit": null, "in_stock": 2},
 {"item_blueprint_name": "Screw", "quantity": 10, "unit": "pcs", "in_stock": 195}]
```

Add an individual item and part of a lot:

=== "Windows (cmd)"

    ```bat
    curl "%API%/assemblies/12/items/" -d "{\"item_name\": \"Sensor A\"}" -H "Authorization: Bearer %TOKEN%"
    curl "%API%/assemblies/12/items/" -d "{\"item_name\": \"Screw box\", \"quantity\": 10}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/assemblies/12/items/" -d '{"item_name": "Sensor A"}' -H "Authorization: Bearer $TOKEN"
    curl "$API/assemblies/12/items/" -d '{"item_name": "Screw box", "quantity": 10}' -H "Authorization: Bearer $TOKEN"
    ```

```json
[{"id": 87, "name": "Screw box", "quantity": 10},
 {"id": 142, "name": "Sensor A", "quantity": 1}]
```

Set the status:

=== "Windows (cmd)"

    ```bat
    curl -X PATCH "%API%/assemblies/12/" -d "{\"status\": \"completed\"}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X PATCH "$API/assemblies/12/" -d '{"status": "completed"}' -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 12, "name": "Station 1", "status": "completed"}
```

## Invoices { #invoices }

Create a purchase:

=== "Windows (cmd)"

    ```bat
    curl "%API%/invoices/" -d "{\"name\": \"INV-2027-01\", \"supplier_name\": \"Acme\"}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/invoices/" -d '{"name": "INV-2027-01", "supplier_name": "Acme"}' -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 7, "name": "INV-2027-01", "type": "purchase", "supplier_name": "Acme", "total": 0}
```

Add new stock, then shipping and VAT:

=== "Windows (cmd)"

    ```bat
    curl "%API%/invoices/7/lines/" -d "{\"item_blueprint_name\": \"Sensor\", \"quantity\": 2, \"unit_price\": 20}" -H "Authorization: Bearer %TOKEN%"
    curl "%API%/invoices/7/lines/" -d "{\"shipping\": 5, \"vat\": \"20%\"}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/invoices/7/lines/" -d '{"item_blueprint_name": "Sensor", "quantity": 2, "unit_price": 20}' -H "Authorization: Bearer $TOKEN"
    curl "$API/invoices/7/lines/" -d '{"shipping": 5, "vat": "20%"}' -H "Authorization: Bearer $TOKEN"
    ```

```json
[{"id": 55, "name": "Sensor", "stock": "pending", "quantity": 2, "total": 40},
 {"id": 56, "name": "Shipping", "total": 5},
 {"id": 57, "name": "VAT 20 %", "total": 9}]
```

Create the pending items:

=== "Windows (cmd)"

    ```bat
    curl -X POST "%API%/invoices/7/create-items/" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X POST "$API/invoices/7/create-items/" -H "Authorization: Bearer $TOKEN"
    ```

```json
[{"id": 55, "name": "Sensor", "stock": "created"}, {"id": 56}, {"id": 57}]
```

## Checklists { #checklist }

`PUT` replaces the whole checklist; tasks left out are removed.

=== "Windows (cmd)"

    ```bat
    curl "%API%/maintenance/9/checklist/" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/maintenance/9/checklist/" -H "Authorization: Bearer $TOKEN"
    ```

```json
[{"text": "Clean the filter", "done": false},
 {"text": "Check the battery", "done": false}]
```

=== "Windows (cmd)"

    ```bat
    curl -X PUT "%API%/maintenance/9/checklist/" -d "[{\"text\": \"Clean the filter\", \"done\": true}, {\"text\": \"Check the battery\", \"done\": false}]" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X PUT "$API/maintenance/9/checklist/" -d '[{"text": "Clean the filter", "done": true}, {"text": "Check the battery", "done": false}]' -H "Authorization: Bearer $TOKEN"
    ```

```json
[{"text": "Clean the filter", "done": true},
 {"text": "Check the battery", "done": false}]
```

## Delete and restore { #delete }

A successful delete returns 204 and no body.

=== "Windows (cmd)"

    ```bat
    curl -X DELETE "%API%/items/143/" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X DELETE "$API/items/143/" -H "Authorization: Bearer $TOKEN"
    ```

Restoring is for admins only:

=== "Windows (cmd)"

    ```bat
    curl -X POST "%API%/items/143/restore/" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X POST "$API/items/143/restore/" -H "Authorization: Bearer $TOKEN"
    ```

```json
{"id": 143, "name": "Sensor #143"}
```
