# Security Policy

## Supported versions

Fixes are provided for the latest release only.

## Report a vulnerability

Please do not publish details in an issue or discussion. Use **Report a vulnerability** on the repository's
[Security tab](https://github.com/dwohlgemuth-link/NetMonitor/security) (GitHub private vulnerability reporting). If
that button is not shown, open an issue that only asks for a private contact, without any details.

In the private report, include the app version, the steps to reproduce and the impact you see. Remove IP addresses you
do not want to share from logs.

This is a spare-time project, so there is no guaranteed response time.

## Network architecture

NetMonitor opens **no listening network port** and needs no firewall rule or administrator rights.

| Connection | Direction | Purpose |
| --- | --- | --- |
| ICMP echo | PC to router and two internet targets | Latency and packet loss |
| UDP 53 | PC to router or configured DNS server | DNS check |
| TCP 443 | PC to 1.1.1.1 / 8.8.8.8 (IPv4 and IPv6) | Reachability, no data sent |
| HTTPS | PC to `install.speedtest.net` | One-time download of the Ookla CLI after consent, checked against a pinned SHA-256 |
| Ookla CLI | PC to Ookla test servers | Speed tests |
| HTTPS | PC to GitHub | Update check (can be switched off) and downloads you start |

- Updates are installed only if the download comes from this repository's release URL and matches the size and SHA-256
  digest reported by the GitHub API. The installer is not code-signed, so this relies on the integrity of the GitHub
  account and of the HTTPS connection.
- Replies to DNS queries are only used to judge whether the server answers.
- A second start of the app talks to the running one over a local named pipe (show window or quit).

Data handling is described in [PRIVACY.md](PRIVACY.md).
