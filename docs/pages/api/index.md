---
icon: app/lucide/key
---

# API

The API lets another program work with JAI Tool: an AI agent such as Claude, a script, or another system.
It reads and changes the same records as the app, with the same rules, permissions and [History](../basics/records.md#history).

| Page | Read it for |
|---|---|
| [Getting started](start.md) | Switching the API on, your first request, and connecting an AI agent. |
| [Examples](examples.md) | Everyday jobs, each with a command to copy and the answer you get. |
| [Reference](reference.md) | Every address, what it does, and the fields it takes. |
| [Rules](rules.md) | Permissions, dates and empty values, errors, and limits. |

## How it works { #how }

A program sends a **request** to an address and gets an **answer**.
Each record has an address of its own: item 143 is `items/143/`, invoice 7 is `invoices/7/`.
The number is the ID the app shows, such as **#143**.

The request's **method** says what to do there:

| Method | What it does | Example |
|---|---|---|
| `GET` | Reads. Changes nothing. | `GET items/143/` shows item 143. |
| `POST` | Creates, or runs an action. | `POST items/` creates an item. |
| `PATCH` | Changes only the fields you send. | `PATCH items/143/` changes item 143. |
| `PUT` | Replaces a whole list. **What you leave out is removed.** | `PUT maintenance/9/checklist/` saves the whole checklist. |
| `DELETE` | Deletes. | `DELETE items/143/` deletes item 143. |

What you send and what comes back is **JSON**: names and values in curly brackets, such as `{"name": "Sensor A", "faulty": false}`.

New to this? Start with [Getting started](start.md).
