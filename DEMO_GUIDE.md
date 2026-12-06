# ConnectPath classroom demo

## Start locally

From the repository root in PowerShell, use the existing virtual environment. On a fresh checkout, create it with `python -m venv .venv` and install the requirements with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. The app creates the fictional SQLite database
if needed. Accounts and personal graphs are stored in the ignored
`private_network/network.accounts/` directory.

## Real Network Forking

Use your own ConnectPath accounts and authorized LinkedIn exports. Follow the
[real-account setup](README.md#test-with-your-own-exports) and the
[two- to three-minute classroom walkthrough](README.md#two--to-three-minute-classroom-walkthrough).

After rehearsal, the requester can use **Contributors → Remove Fork**.
During the live demonstration, send a fresh request from the contributor’s
profile or use **Fork Requests → Sent requests → Request Again**. The
contributor approves it from their existing account.

## Weighted Demo Network

Run **Shortest vs. strongest + alternatives** to show why the fewest
introductions and the lowest total traversal cost can lead to different paths.
The fictional graph supports BFS, DFS, Dijkstra, and Yen routes. The
**Performance results** page shows the existing benchmarks.

## Troubleshooting

- If personal mode returns 403, use a loopback URL such as `http://127.0.0.1:8000/personal` from the machine running Uvicorn.
- If a LinkedIn preview requests a contributor, select the profile that exported the CSV. Add the profile under **People and account owner** if needed.
- If CSV validation fails, export as UTF-8 and read the line-specific errors in the preview. Custom relationship endpoints must refer to IDs in the selected people CSV.
- If a preview expires, preview again. Restarting the app or changing the personal network invalidates outstanding confirmations.
- If routes are unavailable, check the selected starting person and the known edges. Separate components have no available path in the recorded network.
- If port 8000 is occupied, use another port and open the corresponding loopback URL.

Run the regression suite with `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -t .`. The suite starts a temporary loopback server and writes synthetic databases to temporary directories.
