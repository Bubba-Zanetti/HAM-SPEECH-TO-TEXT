# Web Deployment Notes

This folder contains website assets for the live transcript dashboard.

## Files

- `stream.html`: Frontend dashboard with 3 panels:
  - live transcript
  - decoded callsigns
  - confirmed callsigns
- `ingest.php`: receives posts from `hamstt` and writes `stream_state.json`
- `stream.php`: returns `stream_state.json` as JSON for polling
- `deploy-sftp.ps1`: uploads web files to your server over SFTP
- `deploy-ftp.ps1`: uploads web files to your server over FTP
- `deploy-ftp-coreftp.ps1`: minimal CoreFTP-style FTP upload fallback
- `sftp-deploy.config.example.ps1`: template for SFTP connection settings

## FTP-Simple (Workspace Config)

Use the workspace-owned config at:

- `.vscode/ftp-simple.json`

Canonical deploy target is:

- `/public_html/radiotron`

Connection profile included:
- `name`: `radiotron`
- `host`: `<your-ftp-host>`
- `port`: `21`
- `type`: `ftp`
- `username`: `<your-ftp-user>@<your-domain>`

Set your real password in `.vscode/ftp-simple.json` before first use.

Upload workflow:
1. `FTP-Simple: Remote directory open to workspace`
2. Upload `web/stream.php` first and verify remote path in cPanel is `/public_html/radiotron/stream.php`
3. Upload `web/stream.html` and `web/ingest.php`

If FTP-Simple misbehaves, use fallback:

```powershell
.\web\deploy-ftp-coreftp.ps1 -RemoteDir "public_html/radiotron"
```

## Server-side Files Needed

Place these in the same web directory on your host (for example `public_html/radiotron`):

- `ingest.php`: receives posts from `hamstt` and writes `stream_state.json`
- `stream.php`: returns `stream_state.json` as JSON for polling
- `stream_state.json`: current state file read by `stream.php`

## SFTP Deploy (Recommended)

1. Copy config template:

```powershell
Copy-Item .\web\sftp-deploy.config.example.ps1 .\web\sftp-deploy.config.ps1
```

2. Edit `web/sftp-deploy.config.ps1` and set:
- `$SftpHost`
- `$SftpUser`
- `$RemoteDir` (example: `/home/<cpanel-user>/public_html/radiotron`)
- `$SshKeyPath` (optional, recommended)

3. Run upload:

```powershell
.\web\deploy-sftp.ps1
```

This uploads:
- `web/stream.html`
- `web/ingest.php`
- `web/stream.php`

## FTP Deploy (CoreFTP-compatible)

If your host account currently uses plain FTP (port 21), use:

```powershell
.\web\deploy-ftp.ps1
```

Default values in the script match your CoreFTP profile:
- Host: `<your-ftp-host>`
- Port: `21`
- User: `<your-ftp-user>@<your-domain>`
- Remote dir: `/public_html/radiotron`

You will be prompted for password at runtime.

## Expected JSON Shape

`stream.php` should return:

```json
{
  "live_lines": [
    { "timestamp": "15:20:00", "text": "Sample transcript line" }
  ],
  "decoded_callsigns": ["N0CALL", "K1ABC"],
  "confirmed_callsigns": ["K1ABC"]
}
```

`stream.html` polls `stream.php` every ~1.5 seconds and renders these arrays.

## App Environment Variables

Set these before running `src/hamstt/app.py`:

- `HAMSTT_ENDPOINT_URL` (example: `https://radiotron.com/radiotron/ingest.php` or `https://radiotron.com/ingest.php`)
- `HAMSTT_API_KEY`
- `HAMSTT_POST_TIMEOUT` (optional, default `2`)

PowerShell example:

```powershell
$env:HAMSTT_ENDPOINT_URL = "https://radiotron.com/ingest.php"
$env:HAMSTT_API_KEY = "your-secret-key"
```

## Quick Troubleshooting

- `404 Not Found`: wrong endpoint path.
- `406 Not Acceptable`: WAF/mod_security is blocking request format.
- `Warning: posting API key is still placeholder`: `HAMSTT_API_KEY` was not set.
