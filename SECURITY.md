# Security policy

Security fixes target the most recent beta on the main branch until 1.0.

Report suspected vulnerabilities through [private vulnerability reporting](https://github.com/laurojillian/rejuice/security/advisories/new). If unavailable, open a public issue asking for a private reporting channel without sharing any details of the vulnerability.

Include the app version, Windows version, edition, expected behavior, observed result and a minimal synthetic example. Remove personal paths, game content and credentials. Do not attach real exports, backups or database files.

Treat third-party workspaces, HTML reports, extracted content, ZIP files and builds as untrusted. Only restore trusted backups. Use a standard Windows account. The installer requests elevation for protected program folders. The application does not require elevation to run.

The updater compares the package with GitHub’s asset digest and public provenance record. For independent signature verification use the optional GitHub CLI check. The app requires explicit confirmation after CLI verification before opening Setup.

Verify the release provenance and hashes as described in BUILD.md. File hashes alone cannot establish who built the file. The executables do not have a Windows Authenticode signature.
