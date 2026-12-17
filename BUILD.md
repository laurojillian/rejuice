# Windows builds and verification

## Verify a download

Download one Windows file and SHA256.txt from the [same GitHub release](https://github.com/laurojillian/rejuice/releases/tag/v0.9.5). Run the following in that folder with PowerShell. Change the filename for the portable edition.

```powershell
$file = 'Rejuice-0.9.5-Setup-Win64.exe'
$hash = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
if ((Get-Content -LiteralPath SHA256.txt) -cnotcontains "$hash  $file") { throw 'Checksum mismatch' }
gh attestation verify $file --repo laurojillian/rejuice --source-ref refs/tags/v0.9.5
```

The first check detects a damaged or mismatched download. The second requires [GitHub CLI](https://cli.github.com/) with GitHub access. It checks the [GitHub build attestation](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations) for this repository and tag. Stop if either check fails. Files you build locally have different timestamps and may have different hashes. They have no GitHub attestation. The Windows executables are unsigned.

For an offline functional check run `Rejuice.exe --self-test` and inspect Rejuice-Self-Test.json. It must contain `"ok": true`. The [user guide](docs/README.md) lists its location.

## Build from a clean checkout

Use a Windows x64 desktop with PowerShell, Git, Python 3.14.6 x64 including Tcl/Tk, .NET SDK 10.0.404 x64 (runtime 10.0.15), .NET Framework 4.x with Framework64 v4.0.30319 csc.exe, Node.js 24.16.0 and Google Chrome. The Node and browser requirements apply only to testing. No game installation, account, live data or local server is needed. Initial tool and dependency downloads need network access.

```powershell
git clone --branch v0.9.5 https://github.com/laurojillian/rejuice.git
Set-Location rejuice
python -m venv .venv
$env:Path = "$PWD\.venv\Scripts;" + $env:Path
$env:PYTHONUTF8 = '1'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'
dotnet --version
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python -m pip check
npm ci --ignore-scripts
./scripts/test.ps1
python scripts/build_windows.py
python scripts/verify_release.py
./scripts/verify_installer.ps1
```

Stop on any error. The test script compiles the reader, runs the Python suite, exercises the desktop and runs offline report tests in headless Chrome. After compiling the reader, run `python src/desktop.py` to launch from source. Use a disposable working directory for packaging. Never put a workspace in Build or Release. PyInstaller replaces its own output on rebuild.

Outputs in `Release/` include the portable ZIP, setup EXE and SHA256.txt. The installer embeds the portable ZIP and verifies its hash before extraction. Verification compares every file in both extraction modes, tests refusal of unrelated nonempty directories and portable targets, and runs both copies with temporary synthetic data. An in-place repair test checks rollback on a sharing violation and verifies SQLite and preference files by hash. The PowerShell check exercises installation detection, elevation routing and shortcut migration in a temporary directory. Interactive UAC approval remains a manual step.

## Release automation

Pull requests and main pushes run Windows tests. The manual Windows packages workflow builds and verifies a temporary artifact. A version tag such as v0.9.5 runs the reusable build with a version check. Only the release job receives the permissions to attest the downloaded artifact and publish a GitHub release. Tags in the v0.x.y series use --prerelease. Numeric tags starting at v1.0.0 use --latest. Publish regular versions in ascending order. It verifies the checksums again before publishing.

Use a new version and tag for each public build. Keep the release and its corresponding source together. Do not upload a developer's working folder or reuse tagged release filenames for a different build.
