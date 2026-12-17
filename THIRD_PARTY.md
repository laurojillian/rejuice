# Distribution notices

Copyright 2026 .rejuice contributors. The original source, build scripts, tests, documentation and artwork in this project are distributed under GNU GPL version 3 only. See LICENSE at the source root or Licenses/GPL-3.0.txt in the Windows package. There is no warranty. Source for this release is at https://github.com/laurojillian/rejuice/tree/v0.9.2.

## Runtime components

These components retain their own licenses. The public source tree contains build instructions. The Windows ZIP and the identical payload inside setup include the following notices.

| Component | Terms and notice location |
| --- | --- |
| [CPython](https://www.python.org/downloads/) and included libraries | PSF and third-party notices in Licenses/Python.txt |
| [Tcl and Tk](https://www.tcl.tk/software/tcltk/license.html) | Tcl/Tk permissive terms in Licenses/tk8.6.txt |
| [Pillow](https://github.com/python-pillow/Pillow) and bundled image libraries | HPND and bundled notices in Licenses/pillow-LICENSE.txt |
| [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2) | MIT in Licenses/tkinterdnd2-LICENSE.txt |
| [TkDND](https://github.com/petasis/tkdnd) | Permissive notice at the top of _rejuice/tkinterdnd2/tkdnd/win-x64/tkdnd.tcl |
| [PyInstaller](https://pyinstaller.org/en/stable/license.html) | Bootloader distribution exception and other terms in Licenses/pyinstaller-COPYING.txt.txt |
| [.NET runtime](https://github.com/dotnet/runtime) | MIT and third-party notices in _rejuice/runtime/LICENSE.txt and ThirdPartyNotices.txt |
| Windows runtime components | Supplied with the Windows Python distribution or the operating system. Microsoft terms apply. |

Build and test dependencies are listed in requirements.txt, global.json and package-lock.json. Node, Playwright and Chrome are only used during testing.

## Names, assets and references

The .rejuice name, folder mark and wordmark identify the upstream project. The code license does not grant trademark rights or imply endorsement. Please identify modified distributions clearly.

The Division 2, Ubisoft, Massive Entertainment and related names belong to their owners. No game client, extracted artwork, game archive, comparison database or extractor is distributed. The app uses descriptive names, field identifiers and some references to public information. Public citations in acquisition.py and reward_intel.py do not give this project access to another service or its private code. Users are responsible for permission to use their own inputs and redistribute any exported content.
