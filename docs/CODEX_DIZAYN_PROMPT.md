# Codex uchun prompt — JavaPos dizaynini yakunlash

Quyidagi matnni Codex'ga to'liq nusxalab bering.

---

You are taking over the JavaPos (RestAron) staff-side redesign in the repository at `C:\RestAron`. The previous engineer (Claude) stopped mid-work. Your job is to finish the redesign to a professional, production-ready standard: every staff screen must look like one coherent product that follows the approved mockup.

## Read first, in this order
1. `docs/DIZAYN_DAVOMI.md` — the handoff: owner decisions, what is done (committed and uncommitted), what remains (items A–G), how to verify, and the hard rules. Treat it as the source of truth.
2. `docs/maket/alipos_maket.html` — the approved mockup. Open it in a browser and study every screen. This is the visual target.
3. `docs/ALIPOS_DIZAYN_MALUMOTNOMA.md` — the AliPos design language (layout and flow staff already know). Copy layout and flow, never the AliPos brand, logo, name or files.
4. `docs/ALIPOS_REJA.md` — history of parts S1–S11 and O1–O14.
5. Design tokens: `frontend/src/pages/waiter/alipos/alipos.css` (`--ap-*`, light/dark via `data-ap-mode`, three accents via `data-ap-accent`), `frontend/src/pages/waiter/till/till.css` (till and the new `.staff-rail`), `frontend/src/staffLight.css` (light layer for older screens), `frontend/src/index.css` (`--jp-*` JavaPos variables).

Run `git status` and `git diff` before changing anything: the uncommitted work listed in the handoff is in the working tree. Keep it; build on it.

## Goal
- One light/dark mode and one accent colour (violet, green or blue) for all staff screens. The shared store lives in `frontend/src/pages/waiter/alipos/aliposMode.js` and writes `<html data-staff-mode>`.
- No top bar for admin and cashier. Navigation lives in the left rail `frontend/src/components/StaffRail.jsx`; the till's own buttons are portalled into `#staff-rail-slot`.
- Every report under «Hisobotlar» has the «Smenalar bo‘yicha / Davr bo‘yicha» switch and shift list (`usePeriod`, `PeriodPicker` in `reports/alipos/reportParts.jsx`).
- No staff screen may still look old or dark in light mode. Recolouring is the floor, not the goal: bring the older screens (Boshqaruv sections, Stollar va QR, the «Boshqalar» reports, dialogs, kitchen and developer screens) to the mockup's visual language — white rounded cards (radius 16–20), clear headings, segmented pill buttons, tables styled like `.apr-table`, lucide icons instead of emoji, generous touch targets (min 44 px).

## Plan
Work through items A–G of section 4 of `docs/DIZAYN_DAVOMI.md`. Recommended order: E (rail polish) → A (audit and fix every screen) → F (report shift picker check and tests) → C (D4 order screen) → D (D6 category icons) → B (bring old screens to the mockup) → G (tests and docs). For B, prefer moving a screen onto the `--ap-*` tokens or shared classes over adding more overrides to `staffLight.css`. Delete dead code once replaced (for example `AdminPrimaryNavigation` and the admin-only parts of `Navbar`). Keep components small and readable; follow the existing code style.

## Quality bar
- Visual: match the mockup's spacing, type scale, radius, colour use and hierarchy. One primary action per area in the accent colour. Text contrast at least WCAG AA (4.5:1) in both modes and all three accents.
- Responsive: check every screen at 1366×768, 1920×1080 and 390×844. Nothing clipped or overlapping, no horizontal page scroll, the rail tools reachable at 768 px height.
- Accessibility: real buttons and labels, `aria-current` / `aria-pressed` where they apply, visible focus rings, keyboard usable.
- Behaviour must not change: no changes to server code, prices, kitchen sending, printing or payment logic. The payment window (`CheckoutModal`, `.dunyo-checkout`) follows light/dark in colour only; its layout and logic stay.

## Verify after every part
- `cd frontend && node --test tests/*.test.mjs` — all pass. Add tests for new logic (rail, mode store, `shiftRange` / `pickShift`).
- `cd frontend && npm run build` — passes.
- Look at the result in a browser against an isolated local copy only: a copy of the project with its own SQLite file in a temporary folder, bound to `127.0.0.1`, `AUTO_SEED=false`, `PRINTER_STATUS_POLL_SECONDS=0`, outbound HTTP blocked with a dead proxy. Copy the fresh `frontend/dist` into that copy. Clear the service worker and caches before each look, because old builds are served from cache. Check light and dark mode for each screen.

## Hard rules (never break them)
- Test only on this computer. Never send requests to the live choyxona server, the public domain, Cloudflare, GitHub or a real printer. Never run `RESTARON_ISHGA_TUSHIR.bat`, the tunnel or `server_manager.py`, and never touch the Windows scheduled task «RestAron Server».
- Never print or commit passwords, tokens, database URLs or customer data.
- Do not commit or push without the owner's explicit approval each time. When approved, push the same commit fast-forward to both `codex/pos-reporting-integration` and `codex/audit-improvements-20261101`; never force push; never commit `.claude/` or `.codex-attachments/`.
- Do not start load tests or long backend suites without asking: the owner works on this machine.
- Before each hard part (B, and any large refactor), tell the owner in one or two lines what will change and wait for a yes.

## Reporting
Write to the owner in Uzbek (Latin script), short and plain. After each part, say what changed, what you checked (tests, build, screens and modes), and what is left. Update section 3 and 4 of `docs/DIZAYN_DAVOMI.md` as you go so the next person can continue too.
