---
icon: app/lucide/archive
status: admin
---

# Backup & Restore

Backup & Restore lists every backup of this installation, and lets you take, download, upload, restore and delete them.
Open it from **Backup & Restore** in the sidebar.

!!! note "Admin only"
    Only admins see **Backup & Restore** in the sidebar.

[![Backup & Restore page](../assets/screenshots/backups.png)](../assets/screenshots/backups.png)

## What a backup holds { #contents }

A backup is one `.jtbak` file named after the moment it was taken, such as `jaitool-20261204-141046-445.jtbak`.
It holds:

- The whole database: every record, its history, every account with its password, and all settings.
- Every uploaded file: thumbnails, gallery pictures and attached files.

It does not hold who is signed in right now.

Restoring a backup puts everything back exactly as it was when the backup was taken.

### Encryption and the backup key { #key }

Every backup is encrypted with the installation's **backup key**, the `BACKUP_KEY` set when JAI Tool was installed (see [Install](../getting-started/install.md)).
Without that key nobody can open a backup, you included.
A downloaded backup is encrypted with it too.

!!! warning "Keep the backup key safe"
    Keep a copy of the backup key somewhere other than the server, such as a password manager.
    If the server is lost together with its key, every backup of it is unreadable.

If the backup key is ever changed, backups taken with the old one show **Requires old decryption key**.
They still work: type the old key when you download or restore one, or [re-encrypt](#re-encrypt) them for the new key.

### Where backups are kept { #storage }

Backups are kept in the backup store chosen at installation: a folder on the server (the default), an S3-compatible bucket, or an Azure Blob Storage container.
See [Install](../getting-started/install.md).
A copy that only lives on the same server does not survive the loss of that server, so download a backup now and then and keep it elsewhere, or use a bucket or container elsewhere.

Uploaded files are stored once and shared by every backup that has them, so ten backups of the same pictures don't take ten times the space.

## The page { #list }

The bar at the top shows:

| Fact | What it means |
|---|---|
| **Backups on disk** | The space all backups take in the backup store. |
| **Free space** | Space left in the backup folder. Shown only for a folder on the server. |
| **File pooling saving** | The space saved by storing each uploaded file once for all backups. |

The table lists backups newest first:

| Column | What it shows |
|---|---|
| **Backed up on** | When the backup was taken. An uploaded backup keeps the date it was originally taken. |
| **Name** | The file name. |
| **Database** | The size of the database part. |
| **Files** | The size of the uploaded files it holds. |
| **Total** | Both together. |
| **Source** | How it was made: **Manual** ([Create backup](#create)), **Automatic** (the schedule), **Restore point** (taken just before a [restore](#restore)), **Before DB migration** (taken just before an [upgrade](#upgrade)), or **Uploaded** ([Upload backup](#upload)). |
| **Created by** | The admin who took it; for an uploaded backup, whoever took it originally, else whoever uploaded it. **System** for one made by the app itself. Empty for an unreadable file. |
| **Status** | **OK**; **Requires old decryption key** for one encrypted with an earlier backup key; **Made by a newer version** for one taken by a newer JAI Tool, which this version can't restore; or **Unreadable** for a file the app can't open, such as a damaged one or one from a JAI Tool version whose backups this version can't read. |

Each row ends with :app-lucide-download: **Download**, :app-lucide-restore: **Restore** and :app-lucide-trash: **Delete**.
An **Unreadable** backup can only be deleted.
A backup **Made by a newer version** can be downloaded and deleted; update JAI Tool to restore it.

## Create a backup { #create }

Click :app-lucide-archive: **Create backup**.
The page shows "Creating" until it is done, then the toast "Backup created", and the new backup tops the list with **Source** **Manual**.

Take one before any big change, such as a large import or a bulk edit.
Only one backup or restore runs at a time; if one is already running, the toast says "Another backup is running".

## Download { #download }

Click :app-lucide-download: to save the backup to your computer as one `.jtbak` file.
The file is complete: it holds the database and every uploaded file, ready to [upload](#upload) to this or another installation.
It is encrypted with the current backup key.

For a backup that shows **Requires old decryption key**, the click opens the **Download** dialog, "Do you want to download this backup?", with its details and a **Backup key** box.
Type the old key; **Download** turns on once the key is checked (see [Checking a key](#check-key)).
The download is encrypted with the current key, so afterwards it opens without the old one.

## Upload { #upload }

Click :app-lucide-upload: **Upload backup** and pick a `.jtbak` file.
The page shows "Uploading" with progress, then the toast "Backup uploaded".
The backup joins the list with **Source** **Uploaded**; nothing is restored yet.

The upload is checked before it is kept.
"Upload failed:" toasts say why, for example "only .jtbak files", "not a JAI Tool backup", "incompatible JAI Tool version" or "damaged, database checksum mismatch".

A backup encrypted with another installation's key, or with an earlier key of this one, fails with "needs its old key".
A **Backup key** box then appears next to **Upload backup**: type that key and pick the file again.
The uploaded copy is stored encrypted with this installation's key.

## Restore { #restore }

Restoring replaces the whole database and every uploaded file with the backup's.
Everything done since the backup was taken is undone: records, history, accounts, passwords and settings.
[API tokens](../profile.md#api-tokens) deleted or disabled since then work again, so delete those you don't want.

1. Click :app-lucide-restore: on the backup's row.
2. Check the details in the **Restore** dialog, "Do you want to restore this backup?".
3. For a backup that shows **Requires old decryption key**, type that key in **Backup key**.
4. Click **Restore**, then drag **Slide to confirm** all the way to the right.

[![The Restore dialog with Slide to confirm](../assets/screenshots/backup-restore.png)](../assets/screenshots/backup-restore.png)

The page shows "Restoring" until it is done, then the toast "Database restored".

Before it changes anything, the restore:

- Refuses an **Unreadable** backup, and one made by a newer JAI Tool version: "made by a newer JAI Tool, update first".
- Checks that the backup and its files are complete and undamaged.
- Takes a new backup of the current state, listed with **Source** **Restore point**.
  If the restore was a mistake, restore that one to undo it.

A backup from an older JAI Tool version is brought up to date after restoring, so it works with this version.
The list of backups is not part of the database: restoring never removes backups taken after the one you restore.

If something fails halfway, the toast says what and names the restore point that holds the state from before.

!!! warning
    A restore can't be undone except by restoring the **Restore point** it took.
    Everyone loses what they did in the app after the backup was taken.

If JAI Tool can't start at all, you can also restore from the server's command line; see [Install](../getting-started/install.md).

## Delete { #delete }

Click :app-lucide-trash: on the row, check the details in the **Delete** dialog, "Do you want to delete this backup?", click **Delete**, then drag **Slide to confirm** all the way to the right.
The toast says "Backup deleted".

!!! warning
    A deleted backup is gone for good.

Uploaded files that no remaining backup uses are removed from the backup store too.

## Checking a key { #check-key }

In the **Download** and **Restore** dialogs, the **Backup key** is checked as you type: below the box it says **Valid key** or **Invalid key**.
**Download** and **Restore** work only with a valid key.
A key you type is used for that one download, restore, upload or re-encryption and is not kept.

## Re-encrypt older backups { #re-encrypt }

After the backup key changes, **Re-encrypt backups** appears above the list while any backup shows **Requires old decryption key**.
Re-encrypting turns those backups into backups of the current key, so they open without the old one.

1. Click :app-lucide-lock: **Re-encrypt backups**.
2. Type the old key.
   Below it, the dialog says how many waiting backups that key opens, such as "Opens 3/3 backups".
3. Click **Re-encrypt**.

A progress bar counts the backups as they are done, one by one, then the toast says how many were re-encrypted.
If several old keys were used over time, repeat with each of them.

## Automatic backups { #automatic }

Automatic backups run on the schedule set in [System settings > Backups](../system-settings.md#backups), which also sets how many of them are kept.
Only **Automatic** backups are deleted when there are too many; **Manual**, **Uploaded** and **Restore point** backups stay until you delete them.
**Before DB migration** backups follow their own rule (see [Backup before every upgrade](#upgrade)).

The Overview warns admins with a **Backups** event when no backup exists, when an automatic backup is more than an hour overdue, or when automatic backups are off and the newest backup is over 7 days old.
A **Scheduler not running** event means the app's scheduler stopped, so no automatic backups run until the app is restarted.
See [Attention & Ongoing](../system-settings.md#attention-ongoing).

## Backup before every upgrade { #upgrade }

When a new JAI Tool version needs to change the database, the app takes a backup first, listed with **Source** **Before DB migration**.
If that backup fails, the database is not changed.
Only the newest **Before DB migration** backup is kept; each upgrade replaces the previous one.
It holds the database as it was before the upgrade, your way back if an upgrade goes wrong; see [Install](../getting-started/install.md).

## Restoring on another installation { #other-installation }

To move JAI Tool to a new server, [download](#download) a backup, [upload](#upload) it on the new installation, and [restore](#restore) it.
If the new installation has a different backup key, type the old one when uploading.

The mail server password and everyone's two-factor authenticators are stored encrypted with the installation's `SECRET_KEY`.
If the new installation has a different `SECRET_KEY`, they read as empty after the restore: type the mail password again in [System settings > Email](../system-settings.md#email), and people with two-factor set it up again.

## Tips { #tips }

- Keep automatic backups on, running every day, in [System settings > Backups](../system-settings.md#backups).
- Keep a copy of the backup key off the server, such as in a password manager: without it, no backup can be opened.
- Keep backups away from the server too: use a bucket or container elsewhere, or download one now and then.
- Click **Create backup** before a big import or bulk edit, so you can go back.
- Keep enough automatic backups to cover the **Purge after** time of [automatic cleanup](../system-settings.md#cleanup), so a record cleanup removed is still in some backup.
