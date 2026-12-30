![NetMonitor](docs/images/banner.png)

# NetMonitor

[![Latest release](https://img.shields.io/github/v/release/dwohlgemuth-link/NetMonitor?label=release)](https://github.com/dwohlgemuth-link/NetMonitor/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/dwohlgemuth-link/NetMonitor/total?label=downloads)](https://github.com/dwohlgemuth-link/NetMonitor/releases)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078d4)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.14-3776ab)
![Local only](https://img.shields.io/badge/telemetry-none-lightgrey)

**[Download the latest release](https://github.com/dwohlgemuth-link/NetMonitor/releases/latest)** (installer or portable ZIP) · **[Website](https://dwohlgemuth-link.github.io/NetMonitor/)**

Find out when your internet connection really drops. NetMonitor measures around the clock from your Windows PC,
tells local problems apart from provider problems, logs speed tests against your contract, and writes a report you
can send to your provider's support. Data stays on your PC; no account, no telemetry.

**[Deutsche Version](README.de.md)**

## Preview

Screenshots rendered by [scripts/make_previews.py](scripts/make_previews.py) from invented sample data.

![Dashboard: live ping per target, disrupted time today, ping history graph and grouped disruptions](docs/images/dashboard.png)

<img src="docs/images/export.png" width="420" alt="Export dialog: period, connection mode, PDF, text or CSV, and the level of detail of the charts">

PDF report: first page and one of the landscape chart pages.

<p>
<img src="docs/images/report.png" width="270" alt="First page of the PDF report: contract and system overview and figures per target">
<img src="docs/images/report-chart.png" width="540" alt="Landscape page of the PDF report: ping and packet loss history with speed tests">
</p>

<img src="docs/images/settings.png" width="620" alt="Settings: network and targets, provider and plan, connection modes, app, privacy and updates">

## Features

### Monitoring

| Feature | Details |
| --- | --- |
| Three independent targets | Your router and two anycast addresses (default `1.1.1.1` and `8.8.8.8`), 3 pings each every 3 s |
| DNS check | Asks your router's DNS server directly, including random names so the cache cannot hide a failure |
| Local or provider? | Separates a local drop (LAN/Wi-Fi) from a WAN outage and a DNS outage |
| Outage vs. packet loss | Partial loss is never counted as an outage |
| Own load excluded | Cycles during the app's own speed tests are flagged and not rated |
| Standby aware | Pauses of the PC are not counted as disruptions |
| Tray | Closing the window keeps it running; notification on a total outage, all-clear with the outage duration a few seconds after the line is back; tray, window and taskbar icon show the live status |

### Evaluation and evidence

| Feature | Details |
| --- | --- |
| Grouped disruptions | A flapping line becomes one block with duration, outage time, loss intervals and loss |
| Live events | Every state change with the second it happened |
| Ping history | Last 30 minutes, 60 minutes or 24 hours, with loss per target; mouse wheel zooms, drag pans, double-click or *Reset zoom* shows everything |
| Speed test markers | Every own speed test is marked in the graph with the time under load; hover for download, upload and ping under load |
| Speed tests | Official Ookla Speedtest CLI, on demand, at a fixed or a random interval |
| Contract rating | Compares results with maximum, normal and minimum rate of your plan |
| Statistics | Loss, median, P95, P99 and jitter per target, DNS failure rate |
| Export | Pick any period and connection mode, or *Last 24 hours*, *Last 7 days*, *Everything* |
| PDF report | Contract and system overview, all figures including DNS failure rate, ping and loss history on A4 landscape pages (*Compact*, *Standard* or *Detailed* with time windows and block charts), every disruption block, speed tests with idle and loaded ping and the contract criteria |
| Text report | Method, environment and every disruption, as a file or to the clipboard |
| CSV export | Disruptions, events or speed tests; separator follows the language |

### Setup

| Feature | Details |
| --- | --- |
| Settings page | Targets, interval, latency threshold, provider, plan, rates, connection modes; no file editing |
| Gateway detection | Your router address is detected on first start |
| Languages | English and German, picked from Windows, switchable |
| Installer | Per user, no administrator rights; optional desktop shortcut and autostart |
| Updates | Checks GitHub releases (can be switched off); installed copies update with one click |

## Installation

Download from the [Releases](https://github.com/dwohlgemuth-link/NetMonitor/releases/latest) page. Python is not needed.

- **Installer** (`NetMonitor-v1.1.1-win-x64-Setup.exe`): installs for the current user. Uninstalling quits the app,
  removes the program and the autostart entry and asks whether to delete your data too (default: no).
- **Portable** (`NetMonitor-v1.1.1-win-x64-portable.zip`): unzip the whole folder and run `NetMonitor.exe`.
- `SHA256SUMS.txt` on the release page holds the checksums of both files.

Requirements: Windows 10 version 1809 or newer, or Windows 11, 64-bit.

The binaries are not code-signed, so Windows SmartScreen may warn on first start ("More info" > "Run anyway").

Settings and measurements are stored in `%LocalAppData%\NetMonitor`, also for the portable version.

**WinGet:** installs the package from
[microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs). New versions appear there after Microsoft's review.

```powershell
winget install --id dwohlgemuth-link.NetMonitor -e
```

What changed in each version: [CHANGELOG.md](CHANGELOG.md).

## Quick start

1. Start NetMonitor. It detects your router and begins measuring right away.
2. Open **Settings** and enter your provider and the rates from your plan's product information sheet.
3. Pick the **connection mode** at the top that matches how the PC is connected.
4. Press **Run speed test** once and accept Ookla's terms if you want speed tests.
5. After a few days, press **Export report & data**, pick the period and save the PDF.

Tip: for results that say something about your line, connect the PC by LAN cable directly to the router, and disable
Wi-Fi and VPN.

## How faults are classified

| Observation | Name | Counts as outage |
| --- | --- | --- |
| Router and both external targets silent | Local drop (LAN/Wi-Fi) | yes |
| Router replies, both external targets lose 100 % | WAN outage | yes |
| IP addresses reachable, name resolution silent | DNS outage | yes |
| Some external packets lost, router loses none | WAN packet loss (single interval or sustained) | no |
| Only one of the two targets silent | WAN degradation | no |
| Ping above the threshold (default 100 ms) | High latency (local or WAN) | no |

A ping counts as lost if no reply arrives within 800 ms. An outage starts after 2 consecutive failing cycles (about
6 s) and ends with the first reply; a failing DNS check alone never confirms a line outage. The all-clear notification
follows after 2 cycles with replies. Sustained loss starts at 8 % within the last minute. Incidents no more than 60 s
apart are grouped into one block.

**Measurements from older builds:** Windows ends a ping early unless it is given more time than needed. v1.0.0 and the
first v1.1.0 build did not account for this and therefore counted replies as lost that were merely slower. Packet loss
and outages recorded by them are too high; reports mark such periods with a warning.

## Standards used

| Reference | Used for |
| --- | --- |
| RFC 792 | ICMP echo request/reply |
| RFC 6673 | Round-trip packet loss ratio |
| RFC 3550, section 6.4.1 | Jitter estimator, applied to consecutive round-trip times |
| BNetzA general order Vfg. 99/2021 | Criteria for a substantial deviation of fixed-line data rates (Germany) |
| Section 57 (4) TKG | Legal basis for price reduction or termination in Germany |

**This is not legal proof.** In Germany, only the Federal Network Agency's
[Breitbandmessung desktop app](https://breitbandmessung.de) produces proof under section 57 (4) TKG. NetMonitor shows
you whether running that measurement campaign is worthwhile and documents what happens in between. Outside Germany,
treat the rating as a plain comparison with the figures you entered.

## Speed tests and data volume

Speed tests use the Ookla Speedtest CLI. It is not part of NetMonitor: on first use, after you accept Ookla's license
and privacy terms, it is downloaded from `install.speedtest.net` and checked against a fixed SHA-256. The Ookla CLI is
licensed for personal, non-commercial use only.

Every test saturates your line. A test on a 1 Gbit/s line transfers roughly 1.5 GB, so an hourly schedule adds up to
about 35 GB a day. The app shows an estimate; switch the schedule off if you have a data cap.

## Updates

If the check is enabled (default, switch under *Settings*), the app reads the latest release from `api.github.com` at
start (after a few seconds) and every six hours. No personal data is sent. *Settings* shows the comparison, for example
"Installed: 1.1.1 · GitHub: 1.1.1 (up to date)", and a separate window announces an update. If NetMonitor sits in the tray, it appears the next time you open the main window.

- **Show release notes** loads the full release notes from GitHub.
- **Install now** (installed copies) downloads the new installer, checks its size and the SHA-256 digest GitHub reports
  and runs it; the installer quits the app and starts it again. Portable copies open the release page instead.
- **Re-published builds** under the same version number are detected: installed copies compare the SHA-256 of their
  installer with the one on GitHub, portable copies the commit they were built from with the commit of the release tag.
- **Skip this update** hides exactly this version and build; **Reset skipped updates** in the settings brings it back.

The language follows Windows (German or English) and can be changed in the settings at any time. Entries already
written to the live event list keep the language they were recorded in.

Details: [PRIVACY.md](PRIVACY.md).

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Router shows "No reply" although internet works | *Settings > Detect gateway*. Some routers ignore pings; this is not counted as an outage |
| DNS check fails permanently | Enter a DNS server under *Settings* (for example `1.1.1.1`) if your router does not answer DNS queries |
| Loss to one external target only | Often that service, not your line; it is counted as degradation, not outage |
| Many local drops | Test with another LAN cable or port; Wi-Fi is a common cause |
| Results are "Not rated" | Enter all three rates, select a mode marked "rate against contract", use LAN without VPN |
| Speed far below plan | LAN cable direct to the router, close downloads and cloud sync, check the link speed of your network card |
| No notifications | Windows *Settings > System > Notifications*, and "Do not disturb" |
| Speed test fails | Firewall or proxy blocking `speedtest.exe`; accept the terms via *Run speed test* |

Log file: `%LocalAppData%\NetMonitor\netmonitor.log`. Reports, logs and CSV files contain IP addresses and adapter
details; review them before you share them.

## Known limits

- Nothing is measured while the PC is off or in standby.
- ICMP replies can be deprioritised by routers; a single lost ping is not meaningful on its own.
- Speed results depend on the test server, the PC and other devices using the line at the same time.
- A 1 Gbit/s network card reaches about 940 Mbit/s at most.
- Only IPv4 targets are pinged; IPv6 reachability is checked every few minutes.

## Build from source

Needs Python 3.14 (64-bit). The installer additionally needs [Inno Setup 6](https://jrsoftware.org/isinfo.php).

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python netmonitor.pyw
```

Tests and release build (EXE, portable ZIP, installer in `release\`):

```powershell
.venv\Scripts\python -m unittest discover -s tests
.\build-release.ps1
```

## Code signing policy

Signing is not active: the downloads are unsigned. An application for free code signing by
[SignPath Foundation](https://signpath.org) is planned.

| Role | Member |
| --- | --- |
| Authors (committers) | Damon C. Wohlgemuth-Link ([@dwohlgemuth-link](https://github.com/dwohlgemuth-link)) |
| Reviewers | Damon C. Wohlgemuth-Link ([@dwohlgemuth-link](https://github.com/dwohlgemuth-link)) |
| Approvers | Damon C. Wohlgemuth-Link ([@dwohlgemuth-link](https://github.com/dwohlgemuth-link)) |

Privacy policy: [PRIVACY.md](PRIVACY.md).

## Privacy and license

© 2026 Damon C. Wohlgemuth-Link ([@dwohlgemuth-link](https://github.com/dwohlgemuth-link))

Your data stays local; see [PRIVACY.md](PRIVACY.md) for every network connection the app makes. Released under the
[MIT License](LICENSE); third-party components are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

Ookla and Speedtest are trademarks of Ookla, LLC. This project is independent open-source software and is not
affiliated with Ookla, the German Federal Network Agency or any internet provider.
