---
icon: app/lucide/profile
---

# User settings

User settings are your own: your name and photo, how the app looks for you, your password, two-factor sign-in and API tokens, how tables behave, and the summary email.
Open them by clicking your name at the bottom of the sidebar.
Every account can use them; nothing here changes what other people see.

[![User settings, General tab](assets/screenshots/profile.png)](assets/screenshots/profile.png)

The tabs are **General**, **Security**, **Tables**, **Email summary** while email is on, and **API tokens** while the API is on.
All but **API tokens** are one form: change fields on a tab, then click **Save**.
**Discard changes** throws away what you have not saved.

## General { #general }

| Field | What it does |
|---|---|
| **Email** | The address you sign in with. You can't change it here; an admin can, in [User management](inventory/users.md#overview). |
| **First name*** | Your name, shown at the bottom of the sidebar. |
| **Last name*** | As above. |
| **Thumbnail** | Your photo, shown in the sidebar and in tables. |
| **Language** | **English** or **Slovenčina**. The app, and the emails sent to you, use it. |
| **Theme** | The colours of the app. Light: **Porcelain** (default), **Linen**, **Graphite**, **Sakura**, **Paper**, **Navy rail**. Dark: **Midnight**, **Carbon**, **Fjord**, **Slate**, **Ink**, **Dusk**, **Steel**. |
| **Corners** | How round buttons, boxes and cards are: **Square**, **Sharp**, **Crisp**, **Medium**, **Soft** or **Round** (default). |
| **Compact sidebar** | **Off** (default) shows the sidebar with its labels. **Always** shows icons only. **Auto** shows icons only and widens over the page while the pointer is on it. |
| **Open rows in** | What clicking a table row opens: the record's **Overview**, or its **Edit** tab (default). **Edit** applies only where you may edit; elsewhere rows open in **Overview**. |

## Security { #security }

### Password { #password }

To change your password, type it in **New password** and again in **Repeat new password**, then click **Save**.
Leave both empty to keep your current password.
You stay signed in here; other places where you are signed in, such as your phone, are signed out.

A password needs at least 8 characters, must not be too similar to your name or email address, too common, or only digits.

If you forgot your password, see [Signing in](login.md).

### Two-factor authentication { #two-factor }

This row appears when an admin set two-factor authentication to **Optional** or **Required** in [System settings](system-settings.md#security).
With it, signing in asks for a six-digit code from an authenticator app on your phone after the password.

To add it:

1. Click **Add 2FA**.
2. Scan the QR code with an authenticator app.
   If you can't scan, click **Copy key**, or copy the **Key**, and add it to the app by hand.
3. Type the six-digit code the app shows in **Code**.
4. Click **Add 2FA**.

The toast says "Two-factor authentication on", or "Wrong code" if the code didn't match; then try again with the next code.

To remove it, click **Remove 2FA**, type a current code from your app in **Code**, and click **Remove 2FA**.
You can remove it only while two-factor is **Optional**; with **Required**, the button is greyed out.
A wrong code here counts toward the sign-in lockout, like a wrong password.

!!! tip
    If you lose the phone with your authenticator, ask an admin to remove your two-factor on the **Actions** tab of your account in [User management](inventory/users.md#two-factor-remove).

## Tables { #tables }

These change how every list behaves for you.
How lists work is explained in [Tables](basics/tables.md).

**Rows**

| Field | What it does |
|---|---|
| **Sync rows per page** | On (default), picking how many rows a page shows applies to every table. Off, each table remembers its own. |
| **Different thumbnail corners** | Off (default), thumbnails follow **Corners**. On, they take their own **Thumbnail corners**. |
| **Thumbnail corners** | Shown with **Different thumbnail corners** on: **Square**, **Sharp**, **Crisp**, **Medium**, **Soft** or **Round**. |
| **Pop out thumbnails** | On (default), pointing at a thumbnail in a table shows it enlarged. |
| **Remember row filters** | Off (default), every list opens unfiltered. On, each list keeps its search, sorting, status filter and date filters for your next visit. Switching it off forgets them. |
| **Row height** | **Compact** (default) or **Comfortable**, with more space in each row. |

**Columns**

| Field | What it does |
|---|---|
| **Sync shown columns** | On (default), showing or hiding a column in one table does the same in every other table that has that column. |
| **Export to CSV** | What **Export filtered rows** writes: **Shown columns** (default) or **All columns**. |

## Email summary { #email-summary }

This tab appears only while email is on in [System settings](system-settings.md#email).

Switch on **Enable email summary** to get the Overview's **Attention** cards by email, on the schedule an admin set.
Each email lists the cards you would see on your **Attention** tab, with links back into the app.
If there is nothing to report, no email is sent.

Below the switch, every Attention event you can see is listed by group, with its colour and how many rows it has right now.
Untick an event to leave it out of your emails; it stays on your Overview.
Which events count as Attention is set by an admin in [Attention & Ongoing](system-settings.md#attention-ongoing).

## API tokens { #api-tokens }

This tab appears when an admin switched on **Enable API** in [System settings](system-settings.md#security).
A token lets a program, such as an AI agent, use JAI Tool through the [API](api/index.md) as you: with your permissions or lower ones, never more.

To create one:

1. Click **Create API token** under the list.
2. Type a **Name** that says what it is for, such as "Stock agent".
3. Pick a date in **Expires on** if the token should stop working after that day.
   Empty, it works until you delete it.
4. Under **Permissions**, pick what the program may do in each area.
   **Same as my account** (default) follows your own [permission](inventory/users.md#permissions) there, also when an admin changes it later.
   The other choices go only as high as your own.
5. Click **Create API token**.
6. Click **Copy token** and give it to the program.
   The token is shown only this once.

The tab lists your tokens: whether each is **Enabled** or **Disabled**, when it was **Created on**, and the date it **Expires on**.
Once that date has passed, the token also says **Expired** and stops working until you pick a later date.
Click :app-lucide-pencil: to change a token's name, end date or permissions; the program keeps using the same token.
To stop a program for a while, switch off **Enabled** there; switched back on, the same token works again.
To stop it for good, click :app-lucide-trash: on its token.

!!! warning
    Treat a token like your password.
    Whoever has it can do everything it allows, without a password or a two-factor code.
