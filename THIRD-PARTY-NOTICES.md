# Third-party notices

NetMonitor itself is released under the [MIT License](LICENSE). The release builds contain the components below. Their
license texts are in the [licenses](licenses) folder, which is also shipped with the program.

| Component | Version | License | Source |
| --- | --- | --- | --- |
| Qt (Core, Gui, Widgets, Network, Svg) | 6.12.1 | LGPL-3.0 ([text](licenses/LGPL-3.0.txt), [GPL-3.0](licenses/GPL-3.0.txt)) | https://download.qt.io/official_releases/qt/6.12/ |
| PySide6 and Shiboken6 | 6.12.1 | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| Python runtime and standard library, with the libraries it includes (for example OpenSSL, SQLite, zlib) | 3.14 | PSF License and the licenses listed in [Python-LICENSE.txt](licenses/Python-LICENSE.txt) | https://www.python.org/downloads/source/ |
| PyInstaller bootloader | 6.22.3 | GPL-2.0 with an exception that permits distributing the built program under any license ([text](licenses/PyInstaller-COPYING.txt)) | https://github.com/pyinstaller/pyinstaller |
| Microsoft Visual C++ runtime | as bundled | Microsoft redistributable terms | https://visualstudio.microsoft.com/ |

## Using your own Qt libraries (LGPL-3.0)

Qt and PySide6 are used unmodified and are linked dynamically. The build is a folder, not a single packed file, so you
can replace the Qt and PySide6 libraries under `_internal\PySide6\` with your own compatible builds. You may also
build the program yourself from this source code with `build-release.ps1`. Modification of the program for your own
use and reverse engineering for debugging such modifications are permitted.

## Not included: Ookla Speedtest CLI

The Ookla Speedtest CLI is **not** part of NetMonitor and is not redistributed by this project. If you accept Ookla's
terms in the app, it is downloaded directly from `install.speedtest.net` to your PC. Ookla's
[EULA](https://www.speedtest.net/about/eula), [terms](https://www.speedtest.net/about/terms) and
[privacy policy](https://www.speedtest.net/about/privacy) apply; the EULA permits personal, non-commercial use.
Ookla and Speedtest are trademarks of Ookla, LLC.

## Build tools

[Inno Setup](https://jrsoftware.org/isinfo.php) creates the installer and is not part of the program.
