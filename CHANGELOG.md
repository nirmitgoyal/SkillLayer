# Changelog

All notable changes to this project are documented here.

## [0.1.2.0] - 2026-05-10

### Added

- Added explicit hardlink rejection so required lead-qualification files cannot alias customer data through another filesystem path.
- Added regression coverage for FIFO, Unix socket, device, hardlink, and swapped required-file paths using synthetic temporary filesystem shapes.

### Changed

- Required file reads now use read-only, no-follow, nonblocking open flags and classify special filesystem nodes before opening.
- Validator path-safety docs now name hardlinked files and FIFO, socket, and device paths as rejected folder shapes.

### Fixed

- Required file access failures are now classified accurately instead of treating unreadable required files as missing files.

## [0.1.1.0] - 2026-05-09

### Added

- Added customer-artifact safety guards so local review folders are checked for tracked files, obvious unsafe data, symlinks, binary files, oversized files, and unsafe filenames before PRs ship.
- Added focused tests for the Codex keep-going hook, customer-artifact scanning, report redaction, approval-state ambiguity, path-boundary safe reads, PII detection, and docs alignment.

### Changed

- Hardened lead-qualification validation reports so external customer folder paths are redacted while committed synthetic fixture paths stay repo-relative.
- Tightened CI to fail when the validator script or valid fixture is missing, and to run customer-artifact safety checks before fixture validation.
- Hardened validator path handling, approval-state checks, PII matching, content-lock behavior, and JSON-only CLI exit handling.

### Fixed

- Prevented unsafe customer values from leaking through validation errors, scan annotations, unexpected filenames, artifact filenames, and report paths.
- Fixed false positives in phone-like PII detection for ISO-style dates.
