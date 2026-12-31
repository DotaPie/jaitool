---
icon: app/lucide/bolt
---

# Getting started

From switching the API on to your first answer.

## Switch it on { #start }

1. An admin switches on **Enable API** in [System settings > Security](../system-settings.md#security).
2. You create a token in [User settings > API tokens](../profile.md#api-tokens) and copy it.
   The token is the program's key: it needs no email and no password.
3. The API's address is the address of your JAI Tool followed by `/api/v1`, such as `https://inventory.example.com/api/v1`.

## Your first request { #first }

You can try the API without writing a program, with `curl`.
It sends one request from the command line, and Windows, macOS and most Linux systems already have it.

Open **Command Prompt** (cmd) on Windows, or a terminal on Linux and macOS.
Save your token and address, so that you can copy every command in these pages as it is:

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

They last until you close the window.
Now ask for your newest item:

=== "Windows (cmd)"

    ```bat
    curl "%API%/items/?size=1" -H "Authorization: Bearer %TOKEN%"
    ```

=== "Linux, macOS"

    ```bash
    curl "$API/items/?size=1" -H "Authorization: Bearer $TOKEN"
    ```

The answer, shortened:

```json
{"count": 2, "page": 1, "pages": 2, "results": [
  {"id": 142, "name": "Sensor A", "assigned_to": "Main Warehouse"}
]}
```

`count` is how many items there are, and `results` holds the ones on this page.

If it doesn't work:

| You see | Why |
|---|---|
| "Send a valid API token ..." | The token is mistyped, expired, disabled or deleted. |
| "The API is switched off in System settings." | An admin has to switch on **Enable API**. |
| An error about a certificate | Your JAI Tool uses a certificate it made itself, as test installations do. Add `-k` after `curl`. |
| An error about `Headers`, in red | You are in PowerShell. Type `cmd`, then set `TOKEN` and `API` again. |

Next, go to the [Examples](examples.md).

## Connect an AI agent { #agent }

An agent that can run commands or send web requests needs only the address and a token.
Paste it something like this:

```text
You can use our inventory through its API.
Address: https://inventory.example.com/api/v1/
Token: jt_...
Send the token in the header "Authorization: Bearer <token>".
Start with GET on the address itself: it lists what you can open and which fields each record takes.
Ask me before you delete anything.
```

`GET` on the address itself lists every address, method, field and filter your token may use, so the agent finds the rest on its own.

!!! tip "Start small"
    Give the token **View only** on every area first, and raise it once you trust what the agent does.
    See [Permissions](rules.md#permissions).

!!! tip "Give an agent its own account"
    Create an account for the agent in [User management](../inventory/users.md), and create the token while signed in as it.
    Its changes then show in History under its own name instead of yours.
