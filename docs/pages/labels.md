---
icon: app/lucide/qr
---

# QR labels

JAI Tool makes printable QR labels for items and assemblies.
Stick a label on a unit, a box or a shelf; scanning it with a phone opens that record.
You generate labels from a table, a record's **Overview**, or an assembly's or invoice's **Add items** tab.

Generating labels needs only **View only**: on **Items** for item labels, on **Assemblies** for assembly labels.
How labels look is one design for the whole installation, set by an admin in [Label design](label-design.md).

## What a label shows { #content }

Depending on the [Label design](label-design.md#options), a label carries the QR code and the ID, the QR code only, or the ID only.

- The QR code holds the address of the record's page in JAI Tool, built from the app's public address set at installation; see [Install](getting-started/install.md#env-address).
- The ID is `#` and the record's number, such as `#143`: the grey number beside the record's name and in the **ID** column.
  A label shows the ID, not the name, so it stays right when the record is renamed.

There is one label per record: an individual item, a lot item or an assembly.
A lot gets one label for the whole lot.
Every label has the same size, whatever its ID; see [Label size](label-design.md#size).

!!! warning
    A label keeps the address it was printed with.
    If the app later moves to another address, phone cameras open the old one; the phone app's **Scan label** still reads such labels.
    Set the public address before printing many labels.

## Generating labels { #print }

Open the **Generate labels** dialog from one of these places:

| Where | What gets a label |
|---|---|
| **Individual items**, **Lot items** or **Assemblies** table | The selected rows: tick them, then click **Generate labels** (:app-lucide-qr:). See [Selecting rows](basics/tables.md#select). |
| An item's or assembly's **Overview** | That record: click **Generate label** (:app-lucide-qr:). |
| An assembly's **Add items** tab | Every individual item in the assembly: click **Generate labels**. It is greyed out while the assembly holds none. See [Assemblies](inventory/assemblies.md#labels). |
| An invoice's **Add items** tab | Every individual item on the invoice: click **Generate labels**. See [Invoices](inventory/invoices.md#labels). |

[![Generate labels dialog](assets/screenshots/labels-print.png)](assets/screenshots/labels-print.png)

| Field | What it does |
|---|---|
| **Copies of each label** | How many times each record's label is printed: a whole number from 1 to 100. Default 1. |
| **Fill a sheet** | Off (default): the PDF has one label per page, each page exactly the size of a label, as label printers want. On: labels are laid side by side on sheets of paper. |
| **Paper** | With **Fill a sheet** on. **A3**, **A4** (default), **A5**, **A6**, **B4 (ISO)**, **B5 (ISO)**, **B5 (JIS)**, **Letter**, **Legal**, **Tabloid**, **Executive** or **Half Letter**, each listed with its size in mm. |
| **Cut lines** | With **Fill a sheet** on. Draws dashed lines along the edges of the labels, to cut along. |

The preview below the fields changes as you edit them.
It shows a sample label with `#<ID>`, or a whole sheet, and a line such as:

- "24.2 x 27.6 mm, one per page, 3 labels, 3 pages" without **Fill a sheet**.
- "24.2 x 27.6 mm, 80 per sheet (8 x 10), 3 labels, 1 sheet" with it.
- "too big for this paper" when not even one label fits the chosen paper.

On a sheet, labels touch each other with no gap between them, the grid is centred, and at least 5 mm is left free along every edge for the printer.
The sheet is turned to portrait or landscape, whichever fits more labels.

Click **Download PDF** to download `jaitool-labels.pdf`; the dialog closes by itself.
Print it at actual size (100 %), not "fit to page", so the labels keep their size.

JAI Tool remembers your **Copies of each label**, **Fill a sheet**, **Paper** and **Cut lines** for the next time.
They are yours alone; the look of the label is the [Label design](label-design.md).

## Scanning a label { #scan }

There are two ways to scan a label.

**With the phone's own camera app.**
Point the camera at the code and open the link it offers.

- On a phone, the link opens the record in the [phone app](phone.md).
  If the phone is not signed in, it asks you to sign in first.
- On a tablet or a computer, it opens the record's normal **Overview** page.
- The phone must be able to reach the app's public address, for example by being on the same network.

**With the phone app's Scan label button.**
The phone app reads labels with the camera inside the browser; see [Scanning](phone.md#scanning).
Phone browsers open the camera only when the app is served over https; see [The camera needs https](phone.md#https).
Instead of scanning, you can type the ID printed on the label into the phone app's ID box.

The QR code uses a higher level of error correction than usual, so a slightly worn label still scans.
