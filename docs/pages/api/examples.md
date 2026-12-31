---
icon: app/lucide/copy
---

# Examples

Everyday jobs, each with the command and its answer.
They use `TOKEN` and `API` as you set them in [Your first request](start.md#first).

- Replace the names and numbers with your own.
- The address comes first in each command, and the part with your token is the same at every end.
- The answers are shortened to the fields that matter here.
- A picked tab, Windows or Linux, stays picked on the whole page.

!!! warning
    Apart from the first section, these change your real data.
    To practise, create something you can delete again, such as an item named "Test".

## Find something { #find }

`q` searches as the search box above the table does:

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

The `id` is the number you use from now on.
To see everything about one record, open its address:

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

You can also filter, such as every item one person has:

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

All filters are in the [Reference](reference.md).

## Create an item { #create }

`-d` carries what you send, and makes the request a `POST`.
An item needs only its blueprint; the other fields are optional:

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

!!! note "Quotes on Windows"
    In cmd, the quotes inside `-d "..."` each need a backslash before them, as above.
    For longer data, save it in a file and send that instead: `-d @item.json`.

## Change an item { #change }

`-X PATCH` changes only the fields you send; everything else stays:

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

To empty a field, send `null`: `{"note": null}`.

## Move or lend an item { #move }

Change `assigned_to` to a location's name, or to a user's email address.
Lending adds the day it is due back:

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

And back to the warehouse, which also clears the due date:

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

## Take from a lot, or add to it { #lot }

Send the difference, not the new total: a minus takes, a plain number adds.
Two programs can then never overwrite each other's count.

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

A picture or file is sent with `-F` instead of `-d`, one at a time.
Add a picture to an item's **Gallery**, from the folder you are in:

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

`address` is where the picture can be downloaded.
A command line can't show a picture, so `-o` saves it to a file.
`-L` is for a JAI Tool that keeps its pictures in S3 or Azure, and does no harm elsewhere:

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/142/gallery/1/" -L -o copy.jpg -H "Authorization: Bearer %TOKEN%"
    start copy.jpg
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/142/gallery/1/" -L -o copy.jpg -H "Authorization: Bearer $TOKEN"
    ```

The other two places work the same way:

| Send it to | What happens |
|---|---|
| `items/142/thumbnail/` | **Replaces** the item's thumbnail. |
| `items/142/files/` | Adds it to **Files**. `-F note="Original"` adds a note. |

This works for every kind of record, such as an invoice's PDF:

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

## Fill an assembly { #assembly }

First, what does it still need?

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

Put a sensor in, then ten screws from a lot:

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

The answer lists what is in it now:

```json
[{"id": 87, "name": "Screw box", "quantity": 10},
 {"id": 142, "name": "Sensor A", "quantity": 1}]
```

Nothing is missing any more, so it can be completed:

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

## Enter a purchase { #purchase }

Create the invoice:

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

Add two new sensors to it, then shipping and VAT:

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

`pending` means the two sensors are bought, but not in the inventory yet.
When they arrive, create them, as **Create pending items** does in the app:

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

## Tick off a checklist { #checklist }

A checklist is saved whole, with `PUT`. Read it first:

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

Then send all of it back with your change. A task you leave out is removed:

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

=== "Windows (cmd)"

    ```bat
    curl -X DELETE "%API%/items/143/" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X DELETE "$API/items/143/" -H "Authorization: Bearer $TOKEN"
    ```

Nothing comes back when it worked.
The item is now in [Restore deleted](../inventory/trash.md), and an admin's token can bring it back:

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

## When something is refused { #refused }

A refused request changes nothing and says why.
Here the name is already in use:

=== "Windows (cmd)"

    ```bat
    curl -X PATCH "%API%/items/143/" -d "{\"name\": \"Screw box\"}" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl -X PATCH "$API/items/143/" -d '{"name": "Screw box"}' -H "Authorization: Bearer $TOKEN"
    ```

```json
{"errors": [{"field": "name", "message": "Another item already uses this name."}]}
```

What the error codes mean is on [Rules](rules.md#errors).

## Many at once { #many }

One request handles one record, so for many, a script repeats it.
This Python script creates an item for every row of a spreadsheet saved as CSV, with columns named as the [fields](reference.md#items):

```python
import csv
import requests

API = "https://inventory.example.com/api/v1"
HEADERS = {"Authorization": "Bearer jt_..."}

with open("sensors.csv", encoding="utf-8-sig", newline="") as file:
    for row in csv.DictReader(file):
        answer = requests.post(f"{API}/items/", headers=HEADERS, json=row)
        print(row["name"], "created" if answer.ok else answer.json()["errors"])
```

```text
item_blueprint_name,name,cf_serial
Sensor,Sensor B,SN-2001
Sensor,Sensor C,SN-2002
Sensor,Sensor D,SN-2001
```

Here the last row is refused, as its serial number is already in use; the other two are created.
If you would rather have all of them or none, use [Import from CSV](../basics/import.md) in the app.
