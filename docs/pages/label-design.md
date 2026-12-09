---
icon: app/lucide/qr
status: admin
---

# Label design

Label design sets how every QR label looks: what it carries, where the ID goes, and its margins and frame.
It is one design for the whole installation, used by everyone who prints labels.
Open it from **Label design** in the sidebar.

!!! note "Admin only"
    Only admins see **Label design** in the sidebar.

[![Label design page](assets/screenshots/label-design.png)](assets/screenshots/label-design.png)

Printing labels, and the print options each person picks for themselves (paper, sheets, cut lines, copies), are described in [QR labels](labels.md).

## Options { #options }

Change the options on the left, check the preview on the right, and click **Save**.
**Discard changes** goes back to the saved design.

| Option | What it does |
|---|---|
| **It carries** | **QR code and ID** (default), **QR code only**, or **ID only**. |
| **ID goes** | **Above the code** or **Below the code** (default). Shown only with **QR code and ID**. |
| **Inner margin** | White space around the code and the ID, from 0% to 100% of the code's width. Default 10%. It is also the code's quiet zone: with too little, some phones read it less easily. |
| **Frame** | Off by default. On, draws a thin black line around the label, outside the inner margin, to cut along. |
| **Outer margin** | Space between the frame and the label's edge, from 0% to 100% of the code's width. Default 10%. Shown only with **Frame** on. |

With **ID only**, the label has no code: it becomes a narrow strip with the ID turned on its side.

## Preview { #preview }

The preview draws a sample label with `#<ID>` in place of a real ID, and shows its size below it, such as "24.2 x 27.6 mm".
It changes as you move a slider or pick an option, before you save.
The preview and the printed label come from the same layout, so the print matches what you see.

## What the label holds { #contents }

The QR code holds the web address of the item's or assembly's page in JAI Tool.
Scanning it with a phone's camera opens the record in the [phone app](phone.md), after signing in; on a tablet or computer it opens that page (see [Scanning a label](labels.md#scan)).
The ID is the record's number, such as `#144`, for reading by eye or typing into the phone app's ID box.

## Label size { #size }

Every label has the same size, whatever record it is for.
The code is sized for the longest address this installation can put on a label, with each dot 0.5 mm wide so a phone reads it at arm's length.
The ID's text is sized for the longest possible ID, a `#` and nine digits.
So the size depends only on this design and on the app's public address; you change it here with the margins and the frame.

The code uses a higher level of error correction than usual, so a slightly worn label still scans.

## How it affects printing { #printing }

Every label printed after you save uses the new design: the PDF from **Generate labels** and the sheet preview in its dialog.
Labels already stuck on things keep working: the design changes only how new labels look, not what they point to.

## Tips { #tips }

- Before printing a batch, print one label and scan it with a phone.
- Switch on **Frame** if you cut labels apart by hand: the line shows where to cut.
