---
icon: app/lucide/lock
---

# Rules

## Permissions { #permissions }

A token has the current [permissions](../inventory/users.md#permissions) of its account, or lower ones set per area in [User settings](../profile.md#api-tokens).

| Action | Permission |
|---|---|
| Read | **View only** |
| Create, edit | **Create/Edit** |
| Delete a record | **Create/Edit/Delete** |
| Create items for an assembly or from an invoice | Also **Create/Edit** on **Items** |
| Read the order list | **View only** on **Items - Blueprints** |
| List deleted records | Admin |
| Read the history of everything | Admin |
| Restore a deleted record | Admin, and **Create/Edit/Delete** |

User accounts, system settings, backups, label design and label printing are not available through the API.

## Values { #values }

| Type | Format |
|---|---|
| Date | `"2027-02-01"`, whatever date format the app uses |
| Yes or no | `true`, `false` |
| Number | `2.5` |
| Empty | `null` |
| Several values | `["supplier", "customer"]` |
| Another record | Its name, such as `"Sensor"`, or the one the app shows for an unnamed record, such as `"Invoice #12"` |
| User | Email address |

A field left out of a `PATCH` keeps its value; left out of a `POST`, it gets its default.
Unknown fields are refused.

## Errors { #errors }

A refused request changes nothing.
`field` is `null` when the error is not about one field, and messages are in the account's language.

```json
{"errors": [{"field": "name", "message": "Another item already uses this name."}]}
```

| Status | Meaning |
|---|---|
| 200 | OK |
| 201 | Created |
| 204 | Done, no body |
| 400 | Refused by a rule, or not readable |
| 401 | Token missing, wrong, expired, disabled or deleted, or its account is disabled |
| 403 | No permission, or the API is off |
| 404 | No such record or endpoint |
| 405 | Method not supported by the endpoint |

## Limits { #limits }

- One record per request
- 200 records per page
- 50 MB per file; no `.exe`, `.bat` or `.msi`

## Cloudflare { #cloudflare }

Programs can't pass a "Verify you are human" page.
Behind Cloudflare or a similar service, exclude `/api/` from the verification.
