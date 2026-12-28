# Testing

Run `bash dev/check.sh` at the root to verify the template's hooks and local workflow updater, and to run the portable T3 Code Local tests. It needs Git, Bash, Python 3.9+ and Node.js; it does not install monorepo dependencies or install Git hooks. `bash dev/check.sh --hooks` runs the template tests alone. Set `WORKFLOW_SYNC_OFFLINE=1` to use the bundled workflows without fetching updates.

## Monorepo source changes

Install dependencies with `vp i`, then run `vp run check:changed origin/osmaw` and focused checks for the affected packages. See the [development setup](operations/00_development.md) and [test conventions](internals/15_testing.md). For UI changes, use the project's browser or mobile test skill and check the real interaction when the environment permits.

## macOS release changes

Run the portable checks first, then build and verify the patched app with the original T3 Code Beta 0.1.15 bundle on Apple Silicon. Use `T3_ORIGINAL_APP` and `T3_LOCAL_APP` for the packaged-app test fixtures, and the Freehand Python environment for the context tests. The [release workflow](../.github/workflows/release-local-macos.yml) shows the exact build and signing checks. Never replace the live app or launch a test server against live user data.
