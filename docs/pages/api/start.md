---
icon: app/lucide/bolt
---

# Getting started

## Enable the API { #enable }

1. An admin switches on **Enable API** in [System settings > Security](../system-settings.md#security).
2. Create a token in [User settings > API tokens](../profile.md#api-tokens).

The base URL is the address of your JAI Tool followed by `/api/v1`, such as `https://inventory.example.com/api/v1`.
Every request carries the token in a header:

```text
Authorization: Bearer jt_...
```

## First request { #first }

The commands on these pages use `curl` and two variables:

=== "Windows (cmd)"

    ```bat
    set TOKEN=jt_...
    set API=https://inventory.example.com/api/v1
    ```

=== "Linux, macOS"

    ```bash
    TOKEN=jt_...
    API=https://inventory.example.com/api/v1
    ```

Get the newest item:

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/?size=1" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/?size=1" -H "Authorization: Bearer $TOKEN"
    ```

Response, shortened:

```json
{"count": 2, "page": 1, "pages": 2, "results": [
  {"id": 142, "name": "Sensor A", "assigned_to": "Main Warehouse"}
]}
```

| Error | Cause |
|---|---|
| "Send a valid API token ..." | The token is wrong, expired, disabled or deleted. |
| "The API is switched off in System settings." | **Enable API** is off. |
| A certificate error | The server uses a self-signed certificate. Add `-k`. |
| "Cannot bind parameter 'Headers'" | The command was run in PowerShell instead of cmd. |

## AI agents { #agent }

An agent needs the base URL and a token, for example:

```text
Use our inventory through its API.
Base URL: https://inventory.example.com/api/v1/
Token: jt_...
Send the token in the header "Authorization: Bearer <token>".
GET on the base URL lists the endpoints and the fields of each record.
```

With an account of its own in [User management](../inventory/users.md), an agent's changes show under its own name in History.
