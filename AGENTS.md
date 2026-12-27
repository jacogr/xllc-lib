<!--
Copyright (c) 2026 xllc contributors
SPDX-License-Identifier: MIT OR Apache-2.0
-->

# Repository workflow

- Use `master` as the default branch and the base for pull requests.
- Use Conventional Commits for every commit subject and pull request title. Use `type: description` or `type(scope): description`, for example `docs: define repository workflow`.
- After the initial commit, make all changes on a separate branch and submit them through a pull request. Never push directly to `master`.
- Work only in your assigned folders. Use the assigned checkout as your working repository; do not substitute a temporary checkout or an unassigned worktree. Keep build output, scratch files, logs, and current delivery records in that checkout's `build/` directory.

## Copyright headers

- Start xllc source and fixtures with a copyright header
  `; Copyright (c) 2026 xllc contributors` and
  `; SPDX-License-Identifier: MIT OR Apache-2.0`, in that order.
- Start other checked-in files with the same notices in their own comment syntax.
- Keep a shebang on the first line when present. Preserve the archived license texts verbatim.

## Library and fixtures

- Follow [Naming storage operations](README.md#naming-storage-operations)
  for borrows, independent copies, transfers and resets.
- Keep the library optional and independent of the compiler source tree.
  Use syntax available in a published nightly.
- Use quoted file imports for local modules and named roots for LLVM,
  with explicit brace lists. Resolve paths from
  the importing file, as in `tests/smoke.xlls`.
- Put named behavior checks beside the implementation. Guard test-only
  helpers and imports with `&cfg(test)`. Keep the inline roots in `test-llvm`
  and `test-libc` disjoint. Run `xllc test` once per file or directory and
  keep programs with `@main` in the external fixture suite.
- Pair each executable `tests/<name>.xlls` with `tests/<name>.stdout`.
  Begin the expected file with the two license lines using `#`, then the
  exact output including its final newline. Keep case data in these files
  and keep the Make recipe independent of individual cases.
- Keep core fixtures independent of binding catalogues. Put libc-dependent
  executables in `tests/libc/` and endian, reader and writer cases in
  `tests/llvm/`. Set `BINDINGS_DIR` and `LLVM_BINDINGS_DIR` to the respective
  family directories to run all three suites.
- Pair each rejected `denied/<name>.xlls` with a `.codes` file.
  After the two license lines, list one expected diagnostic code per line
  in order. The check must exit with status 1.
- Run `make test` from a clean checkout and record the printed compiler
  version in the PR. Set `XLLC` and `LLVM_BIN` to override the local tools.
