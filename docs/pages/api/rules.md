---
icon: app/lucide/lock
---

# Rules

What holds for every request.

## Permissions { #permissions }

A token has the [permissions](../inventory/users.md#permissions) of the account that created it, at any moment: change them, and the token follows.
You can give a token lower ones for any area in [User settings](../profile.md#api-tokens), such as **View only** on everything for a program that only reads.
It never gets more than its account has.

| To | The token needs |
|---|---|
| Read | **View only** on the area |
| Create and change | **Create/Edit** on the area |
| Delete a record | **Create/Edit/Delete** on the area |
| Create items for an assembly or from an invoice | **Create/Edit** on **Items** as well |
| List deleted records | An admin's account |
| Restore a deleted record | An admin's account, and **Create/Edit/Delete** on the area |

User accounts, system settings, backups and label design have no API.

## Values { #values }

| Value | How to write it |
|---|---|
| Text | `"Sensor A"` |
| Number | `5` or `2.5`, with a point |
| Yes or no | `true` or `false` |
| Date | `"2027-02-01"`: year, month, day, whatever date format the app shows |
| Nothing | `null`. It empties a field, and an empty field reads as `null`. |
| Several values | A list, such as `["supplier", "customer"]` |
| Another record | Its name, such as `"item_blueprint_name": "Sensor"`. A record without a name of its own goes by the one the app shows, such as `Invoice #12`. |
| A user | Their email address |

A field you leave out keeps its value when you change a record, and gets its default when you create one.
A field that doesn't exist is refused, so a typing mistake never passes unnoticed.

## Errors { #errors }

A refused request changes nothing, and says why:

```json
{"errors": [{"field": "name", "message": "Another item already uses this name."}]}
```

`field` is `null` when the reason is not about one field.
The messages are in the account's language.

Every answer also has a number, its status:

| Status | Meaning | What to do |
|---|---|---|
| 200 | Done. | |
| 201 | Created. | |
| 204 | Done, and there is nothing to show, as after deleting. | |
| 400 | Refused by a rule, or the request can't be read. | Read the message. |
| 401 | The token is missing, wrong, expired, disabled or deleted, or its account is disabled. | Check it in [User settings](../profile.md#api-tokens). |
| 403 | The account or the token may not do this, or the API is switched off. | Raise the permission, or ask an admin. |
| 404 | There is no such record or address. | Check the number and the spelling. |
| 405 | The address doesn't take this method. | Look it up in the [Reference](reference.md). |

To see the status with `curl`, add `-i`.

## Limits { #limits }

- One request handles one record; see [Many at once](examples.md#many).
- A list gives 200 records at a time at most.
- A file can have up to 50 MB, and can't be an `.exe`, `.bat` or `.msi`.
- The addresses under `/api/v1/` stay as they are; a change that would break a program gets a new number.

## Behind Cloudflare or a similar service { #cloudflare }

A program can't pass a "Verify you are human" page.
If your JAI Tool is behind one, let requests to `/api/` through without it; the token still protects them.

## Keep it safe { #safe }

- A token is like a password: whoever has it can do everything it allows.
- Give each program its own token, so you can stop one without the others.
- Give it only the permissions it needs.
- Set **Expires on** for a program you only want to try.
