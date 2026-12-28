# Security and privacy

## Reporting a problem

Please use **Security > Report a vulnerability** on this repository's GitHub page, or contact
[@LakshanGA-DEV](https://github.com/LakshanGA-DEV) if that is not available. Do not open a public issue for a vulnerability.
Only the latest version on `main` is maintained.

## What is stored

| Data | Kept |
| --- | --- |
| Searches: title, description, interpretation, results | 90 days, or until you delete them |
| Workspace: a hash of a random browser token, no name or email | 180 days after the last visit |
| Collections and notes | As long as the workspace |
| Public dataset metadata and profiles | 90 days, longer while a search or collection refers to it |
| Uploaded documents | Not stored. They are read in memory, in a separate process, and discarded |
| Files sent to **Check your own file** | Kept in a temporary folder while they are read, then deleted. The result is not stored either |
| Downloaded dataset files | Deleted as soon as the inspection ends |

**Delete all my data** in the profile menu removes everything linked to the browser.

What leaves the server: search words go to the dataset sources. The project text goes to a language model only if the operator
has connected one. The interface loads no trackers, external fonts or third-party scripts. The developer page
`/api/docs` is the exception: it loads its viewer from a CDN.

## Threats and controls

| Threat | Control |
| --- | --- |
| A file link that reaches internal systems (SSRF) | HTTPS on port 443 only, host allowlist, public addresses only, and the checked address is the one connected to. Every redirect is checked again |
| Malicious or huge files | Limits on size, rows, columns, expansion and compression ratio. Datasets and uploaded documents are parsed in a separate process with memory, CPU and time limits and without any secrets |
| Code inside datasets | Never executed. Pickle, scripts and notebooks are not read |
| Spreadsheet formulas in CSV exports | Neutralised |
| Code smuggled into the loading examples through a dataset name or link | Identifiers are checked, and text is always written as a quoted string |
| Script injection | React escaping and a strict Content-Security-Policy |
| Requests forged by other sites | Origin check and SameSite cookies |
| Reading someone else's searches | Every query is limited to the workspace; others get 404 |
| Instructions hidden in a project text | A connected model can only fill a fixed schema. It has no tools and does not affect scores directly |
| Overload | Rate limits, request size limits, bounded concurrency and job time limits |
| Leaked keys | Secret types, no keys in logs or API answers, `.env` ignored by Git, checks in CI |

## Known limits

- Behind a mandatory outbound proxy, the proxy resolves names. The host allowlist still applies, but address pinning then
  depends on the proxy.
- Memory and CPU limits for inspections use POSIX features. On Windows only the time limit applies.
- Rate limits are per address and held in memory.
- There are no user accounts. Anyone who has the cookie has the workspace.
- No external security review has taken place.
