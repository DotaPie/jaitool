## Phone pages over https (dev)

The camera scanner on the phone pages (`/m/`) needs https. A Cloudflare quick tunnel gives the local
stack a temporary https address, with no account and no domain.

1. Install `cloudflared` once, then open a new PowerShell so it is on PATH:
   ```powershell
   winget install --id Cloudflare.cloudflared
   ```
2. Start the stack (`docker compose up`) and check that http://localhost:8000 opens.
3. Start the tunnel:
   ```powershell
   cloudflared tunnel --url http://localhost:8000
   ```
   It prints an address like `https://<random>.trycloudflare.com`.
4. On the phone, open `https://<random>.trycloudflare.com/m/` and sign in.
5. `Ctrl+C` stops the tunnel. The address changes on every run.

- `.env` can keep `PUBLIC_BASE_URL=http://localhost:8000`: the scanner reads only a label's path, so
  labels printed locally still scan.
- Anyone with the address can reach the app while the tunnel runs, so stop it when done.
