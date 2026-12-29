# Changelog

All notable changes to NetMonitor. Downloads and full notes (English and German) are on the
[Releases](https://github.com/dwohlgemuth-link/NetMonitor/releases) page.

## 1.1.1 - 2026-12-29

### Fixed

- The window froze and could not be used after several days of measuring: filling the tables recalculated every
  column width after each cell. With about 620,000 measurements one refresh took around 50 seconds; it now takes well
  under a tenth of a second.
- The Speedtest CLI occasionally reports an impossible data rate (a huge negative number). Such a result is now
  recorded as a failed test, and values already stored are corrected on the first start.

## 1.1.0 - 2026-12-08

### Added

- Speed tests are marked in the ping history, with the time under load shaded
- Export of reports and data for any period and connection mode
- PDF report on A4 landscape pages with ping and loss charts

### Changed

- The pings of a cycle are sent one after another, with the DNS check in between
- A total outage needs two failing cycles and ends with the first reply

### Fixed

- Ping replies that were merely slow were counted as lost (re-published build)
- Several errors in outage, packet loss, jitter and report evaluation

## 1.0.0 - 2026-12-08

First public release.
