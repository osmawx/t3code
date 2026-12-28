# Architecture

T3 Code is a monorepo for running coding agents. The Node server owns sessions, provider processes, workspaces and permissions. The browser, Electron desktop and mobile clients use the shared contracts and client runtime; they do not run the providers directly.

| Area | Location |
| --- | --- |
| Server and providers | `apps/server`, `packages/provider-*` |
| Clients | `apps/web`, `apps/desktop`, `apps/mobile`, `apps/mobile-nitro` |
| Shared wire contracts and runtime | `packages/contracts`, `packages/client-runtime` |
| macOS fork packaging | `contrib/t3-code-local` |

The macOS fork workflow patches a pinned upstream Electron bundle and packages a DMG. It does not build the monorepo. See the [upstream architecture notes](internals/01_architecture.md), [development setup](operations/00_development.md), and [ADR template](decisions/0000-template.md).
