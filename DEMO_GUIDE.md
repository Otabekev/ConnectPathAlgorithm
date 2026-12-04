# ConnectPath classroom demo

## Start locally

From the repository root in PowerShell, use the existing virtual environment. On a fresh checkout, create it with `python -m venv .venv` and install the requirements with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. The app creates the fictional SQLite database at first start if needed. The separate personal database is created at `private_network/network.db` on first use. Use only data you are authorized to process. The three files in [samples](samples/) contain synthetic data.

## Five-minute walkthrough

1. Run the **Shortest vs. strongest + alternatives** demo case. Point out that the fewest introductions and the lowest total traversal cost can lead to different paths.
2. Open **Personal network**. Pick **Custom CSV**, enter dataset label `classroom`, select [people.csv](samples/people.csv) and [connections.csv](samples/connections.csv), and set starting person CSV ID to `1`. Preview shows five valid profile rows, four valid relationships, zero matches on a fresh network, and three missing profile URLs. Cancel once to show the network stays unchanged. Select the files again, preview, and confirm.
3. Check for five people, four relationships, two companies, two direct contacts, one reachable indirect contact, and two connected components. Find a route to Alex Kim. BFS gives a single introduction with cost 8. Dijkstra prefers two introductions through Sam Lee with total cost 4. Search for **Northwind** to see paths to Alex and Chris and an unreachable result for Jordan.
4. Open **Known relationships** and raise the direct strength to Alex from 3 to 10. Run routes again. The direct route now costs 1 and wins both comparisons.
5. Preview the [synthetic LinkedIn export](samples/linkedin-connections.csv) using the same account owner. Alex is matched by URL, and Min is a new direct contact. Confirm. The existing explicit strength for Alex is preserved, and Min gets the documented default strength of 5. Inspect the relationship list for source labels and dates.
6. Switch back to **Demo network**. The fictional cases and the benchmark page are available. If you want to reset the classroom data, return to personal mode and choose **Clear personal network**. This also removes manually entered personal data.

## Troubleshooting

- If personal mode returns 403, use a loopback URL such as `http://127.0.0.1:8000/personal` from the machine running Uvicorn.
- If a LinkedIn preview requests an owner, add a profile under **People and account owner**, select it, and choose **Set as account owner**.
- If CSV validation fails, export as UTF-8 and read the line-specific errors in the preview. Custom relationship endpoints must refer to IDs in the selected people CSV.
- If a preview expires, preview again. Restarting the app or changing the personal network invalidates outstanding confirmations.
- If routes are unavailable, check the selected starting person and the known edges. Separate components have no available path in the recorded network.
- If port 8000 is occupied, use another port and open the corresponding loopback URL.

Run the regression suite with `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -t .`. The suite starts a temporary loopback server and writes synthetic databases to temporary directories.
