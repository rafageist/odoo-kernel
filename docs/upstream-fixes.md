# Fixes of upstream defects

A kernel ships upstream Odoo unchanged, with two kinds of declared exceptions. One is the removal of
Odoo Enterprise commercial promotions ([enterprise-promotions.md](enterprise-promotions.md)). The
other is the minimal fix of an upstream defect that breaks a kernel feature, described here.

A fix is a build-time transformation of category `upstream-fix` and kind `replace-text`, in
`src/odoo_kernel/transforms.py`:
- It replaces an exact text, which must occur the expected number of times. Otherwise the build
  fails.
- It is recorded in `BUILD-MANIFEST.json` (`transformations[]`) with the original and new text, the
  original and resulting hashes, and the defect it fixes. `KERNEL-NOTICE.md` lists it.
- `verify` applies it again to the upstream blob and requires the same bytes.
- It stays only while upstream has the defect. When upstream changes or fixes the text, the build
  fails, the tracker opens its issue, and the fix is removed from `SPECS`.

A fix is added only when the defect breaks something the kernel ships, and only with the smallest
change that removes the failure. Behaviour is never changed beyond that.

## Current fixes

| Series | File | Change |
|---|---|---|
| 20.0 | `addons/web_tour/static/src/tour_helpers/tour_helpers_clipboard.js` | `window.navigator.clipboard.writeText` → `window.navigator.clipboard?.writeText` (1 line) |

### 20.0: tours fail over plain HTTP

**Symptom.** You open Odoo over plain HTTP at an address other than `localhost`, for example
`http://192.168.1.10:8069`. After login, the web client shows "Cannot destructure property
'TourInteractive' of 'odoo.loader.modules.get(...)' as it is undefined", and no tour runs.

**Cause.**
1. The module reads `window.navigator.clipboard.writeText` at load time, to restore it later.
2. Browsers define `navigator.clipboard` only in secure contexts (HTTPS, `localhost`), so the read
   throws.
3. The module loader marks the module as failed, so `@web_tour/js/tour_interactive/tour_interactive`
   is never defined, and `TourPlugin.resumeTour` fails.

19.0 does not have this file.

**Fix.** Optional chaining on that read. The helpers that use the value
(`allowClipboardWrite`, `restoreClipboardWrite`) are only called by test tours, which run in a secure
context. Nothing else in the file changes.

**Without the fix** (0.3.0 and earlier, or stock Odoo 20.0): serve Odoo over HTTPS, or reach it as
`localhost`, for example through an SSH tunnel.

**Tests.**
- `tests/unit/test_transforms.py`: the replacement, determinism, and failure when the text changed or
  is already fixed.
- `tests/integration/test_upstream_fixes.py`: the manifest record, the exact bytes, and that the fixed
  file is the one in the `web_tour.interactive` bundle, which the web client loads for tours.
