# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

## [1.1.0] - 2026-12-07 (Official Release)

### Fixed
- Maximized window not expanding on screen (`src/ui/native_window.py`, `src/ui/main_window.py`):
  - Root cause: Windows maximizes a `WS_THICKFRAME` window with an 8px off-screen overhang, but `WM_NCCALCSIZE` shrank the client area back to the work area. Qt sizes its layered-window blit (`UpdateLayeredWindowIndirect`) from the frame geometry, so every flush failed silently and the screen kept the stale restored-size image while Qt believed the window was maximized. Headless/offscreen screenshots and `QWidget.grab()` bypass the compositor, which hid the bug.
  - The client area now always equals the window rect, and the overhang is padded with transparent, click-through margins computed per monitor (`get_maximized_overhang`), also on multi-monitor moves.
- Window blur never worked (`src/ui/native_window.py`, `src/ui/theme_manager.py`): there was no blur implementation at all. Added native DWM blur-behind (`set_window_blur`, active while transparency is on and the window is restored). The stylesheet also painted the translucent background on both `QMainWindow` and the central widget, double-blending the alpha (0.85 became ~0.98, so transparency was barely visible) and filling the rounded corners; `QMainWindow` is now transparent.
- Changing the theme while maximized left the previous theme's background behind (`src/ui/main_window.py`).
- Results were truncated (not rounded) to 10 decimals and literals were parsed through floats, producing wrong answers such as `1 / 3 x 3 = 0.9999999999`, `10 / 3 x 3 = 9.9999999999` and `sqr(sqrt(2)) = 1.9999999997` (`src/core/engine.py`, `src/core/state.py`):
  - Results are rounded to 16 significant digits (Windows Calculator precision); literals keep their exact decimal value; sqrt, ln, log, log2, e^x, 10^x, 2^x, x^2, x^3 and 1/x use exact 36-digit Decimal math; trig/hyperbolic results drop float noise (e.g. `acos(0.5)` in degrees is `60`, not `60.00000000000001`); pi and e use 36-digit constants.
  - Chaining from a displayed result (Ans, unary results, percentages, bracket groups, memory recall, repeated equals) reuses the exact value behind the rounded display.
- `A op B + C%` took the percentage of only the nearest number (`2 x 3 + 10%` gave 6.3 instead of 6.6; `5 - 3 + 10%` gave 2.3 instead of 2.2) (`src/core/engine.py`).
- `10^400` and similar large-but-valid results reported "Overflow"; the limit is now 1e9999 (`src/core/engine.py`).
- Typing a digit after `%` appended to the computed percentage (`50 + 10%` then `4` evaluated `50 + 54`) (`src/core/state.py`).
- Typing a number after a closing bracket was silently ignored; it now means implicit multiplication (`(2 + 3)4 = 20`), and unary keys after a bracket apply to the whole group (`sqr((2 + 3))`) (`src/core/state.py`).
- `5 + = =` did not repeat the operation (`src/core/state.py`).
- Memory keys: MS / M+ / M- ignored a typed number (they only used the last `=` result) and MR did nothing for grouped numbers such as `1,234`; storing 0 now also counts as a stored value (`src/core/state.py`, `src/ui/main_window.py`).
- Programmer mode (`src/core/engine.py`, `src/core/state.py`, `src/ui/keypad_widget.py`, `src/ui/main_window.py`):
  - Input was locked to HEX while results were shown in decimal (`FF + 1` showed `256`), plain digits typed in HEX were read as decimal (`10 + 1` gave 11 instead of 0x11), and the saved `programmer_radix` setting was never used.
  - Division produced fractions (`10 / 3 = 3.33...`); Programmer math is now signed 64-bit integer math with truncating division, QWORD wrap-around and two's complement display for HEX/OCT/BIN.
  - The key labelled "CE" performed a full clear.
- Primary display auto-shrink never applied because the theme stylesheet's `font-size: 44px` overrode `setFont()`; long numbers were clipped (16 typed digits showed 12). The fitted size now starts at 44px and shrinks only as far as the available width requires (`src/ui/display_widget.py`).
- Expression ribbon was cut at 45 characters regardless of window width, and clicking it restored the truncated text as a different formula; it now elides by pixel width and always restores the full formula (`src/ui/display_widget.py`).
- The application-wide Enter / `=` filter hijacked other inputs (history search box, theme dialog fields, other windows) and evaluated the calculator instead (`src/ui/main_window.py`).
- Keyboard digits pressed in converter, date or graphing modes edited the hidden calculator expression; they are now routed to the converter or ignored (`src/ui/main_window.py`, `src/ui/converter_view.py`).
- Converter (`src/ui/converter_view.py`):
  - Results were limited to 6 significant digits (`12345678 cm` showed `123457 m`); now up to 12.
  - Inexact conversion factors (km/h, knots, ounces, stone, acres, horsepower, PSI, radians) replaced with exact values.
  - Live currency sync never completed: the worker thread used `QTimer.singleShot`, which never fires outside a Qt thread, leaving "Syncing live rates..." and a disabled button forever. Results now reach the GUI thread through a queued Qt signal.
  - Free-text input accepted letters; partial input like `-` flashed "Invalid input".
- History export crashed the app (crash report) when the CSV target was open in another program; it now shows an error message. CSV is written with a BOM so Excel shows math symbols correctly (`src/ui/history_drawer.py`).
- Settings, history and custom themes were read from the current working directory, so launching from a pinned taskbar icon or a shortcut with another "Start in" folder appeared to lose them; the app now always uses its own folder (`main.py`).

### Added
- Programmer radix panel showing the current value in HEX / DEC / OCT / BIN; click a row to switch radix, converting the whole expression on screen. The choice is saved (`programmer_radix`).
- Programmer keypad: `mod`, `CE`, `(` and `)` fill the previously empty key slots; `%` on the keyboard is modulo in Programmer mode.
- Converter keypad: backspace (themed SVG icon) and `+/-` (Temperature only, matching Windows Calculator); keyboard input works while the converter is shown.
- Keypad labels scale with key size, so large or maximized windows no longer show tiny text.
- History search shows "No matching calculations" instead of an empty panel.
- Regression test suite `tests/test_regression_fixes.py` (30 tests) covering every fix above.
- Release tooling: `scripts/build_release.py` builds the standalone executable and copies it to `release_binaries/v<major>/v<semver>/`; `scripts/publish_release.py` also keeps that local copy.

## [1.0.0] - 2026-11-20 (Official Release)

### Added
- Minimalist 4-Quadrant Checkerboard Transparency SVG Icon Pair (`src/ui/toggle_switch.py`):
  - Installed Pair B vector icons into `TransparencyToggle` featuring a clean 2×2 window pane with diagonal translucent checkerboard quadrants for the ON state, and a matching solid opaque window pane for the OFF state.
  - Implemented dynamic luminance-aware tinting for the OFF icon (`#4B5563` on light tracks, `#9CA3AF` on dark tracks) ensuring high contrast and adherence to dynamic SVG icon theming guidelines.
- Dual-Mode Color Palette Memory & Schema v3 Migration (`src/core/config.py`, `src/ui/theme_dialog.py`):
  - Added dedicated `dark_theme_id` and `light_theme_id` configuration keys alongside active `theme_id` to persist user-selected palettes independently across Dark and Light modes.
  - Implemented automatic backward-compatible Schema v3 migration in `ConfigManager._migrate_schema`, safely inferring and migrating legacy v1 and v2 settings without overwriting user customizations.
  - Updated `ThemeDialog._on_theme_mode_toggled` to dynamically restore the user's previously set palette for the toggled mode instead of resetting to the first item in the preset dropdown.
  - Synced preset dropdowns, custom theme selectors, import/export flows, Done button commits, and Esc/reject rollbacks to guarantee persistent dual-theme state.
- Large Number Scientific Display & Text Field Width Protection (`src/core/engine.py`, `src/ui/display_widget.py`):
  - Automatically formats numbers with magnitude $\ge 10^{16}$ or $< 10^{-7}$ in scientific notation (e.g. `1.485715964482e+138` for `fact(90)`) in Standard and Scientific modes, eliminating text field overflow and endless comma-separated zero strings.
  - Enhanced `DualTierDisplay._auto_scale_font` with dynamic `QFontMetrics` measurement and resize events, dynamically adjusting point size to guarantee text never clips or overflows the display width.
- 16-Digit Input Cap (`src/core/state.py`, `src/ui/display_widget.py`):
  - Enforced strict 16-digit maximum limit per operand across all input pathways (keypad clicks, window key events, direct display typing, and clipboard paste) matching Windows 11 Calculator ergonomics.
  - Added word-size radix bounds for Programmer mode (HEX: 16 chars, DEC: 20 chars, OCT: 22 chars, BIN: 64 chars).
- Open Parentheses Tracking & Dynamic Keypad Corner Badge (`src/core/state.py`, `src/ui/keypad_widget.py`, `src/ui/main_window.py`):
  - Implemented real-time `open_parentheses_count` tracking in `CalculatorState` with a hard limit of 50 open brackets.
  - Re-architected open parenthesis button with custom `KeypadParenButton` featuring a prominent centered `(` and a dedicated bottom-right corner badge label displaying the open brackets count in crisp 11px bold `Segoe UI Variable Text`, with dynamic theme tinting and automatic visibility toggling.
  - Added auto-insertion of multiplication operator `×` when placing brackets beside a number, evaluated expression, or closing bracket (e.g. `((((0))) × ((` and `5 × (`).
  - Implemented inner subexpression evaluation upon closing `)` and automatic bracket balancing on `=` evaluation (e.g. `5 × (2 + 3` evaluates to `25` with pinned formula `5 × (2 + 3) =`).
  - Synced backspace over parentheses across all expression states to decrement unclosed bracket counts accurately.
- Unified Keyboard Event Routing & Keypad Button Press Animations (`src/ui/display_widget.py`, `src/ui/main_window.py`, `src/ui/keypad_widget.py`, `src/ui/theme_manager.py`):
  - Fixed issue where keypad buttons did not show the pressed/down animation when the primary text field was in focus; forwarded all calculator keystrokes uniformly through `MainWindow.keyPressEvent`.
  - Added missing `:pressed` stylesheet rules for `QPushButton.equalsKey` and `QPushButton.fnKey` in `ThemeManager` so equals, parentheses, clear, backspace, and factorial buttons visibly react to keyboard press animations.
  - Fixed issue where Enter and Return keys (both main Return and Numpad Enter) did not trigger the button pressed visual effect on `=`; installed global event filtering, set `Qt.FocusPolicy.NoFocus` across all keypad and memory buttons to prevent focus interception, and routed evaluation cleanly to flash the equals button.
  - Added full, symmetrical support for both Numpad and Num Row inputs across digits (`0-9`), arithmetic operators (`+`, `-`, `*`, `/`, `%`), brackets (`(`, `)`), factorial (`!`), decimal (`.`, `,`), and evaluation (`=`, Enter).
  - Ensured every valid keystroke triggers the tactile button press flash animation (110ms) on the corresponding keypad button whether the display edit is in focus or not.
- Exclamation Mark (`!`) Factorial Keyboard Trigger (`src/ui/main_window.py`, `src/ui/display_widget.py`, `src/core/input_validator.py`):
  - Added keyboard handler for `!` and `Key_Exclam` in `MainWindow` and `CalculatorDisplayEdit` to trigger `n!` (`fact`) on the active operand in Scientific mode with keypad button flash animation.
  - Added `!` to allowed character whitelist in `input_validator.py`.

### Fixed
- Percentage Calculation Logic (`src/core/state.py`):
  - Fixed mathematical flaw where pressing `%` in arithmetic operations (e.g. `20 - 10% =`) mistakenly evaluated the entire expression and set `active_token` to the total result (`18`), causing subsequent `=` evaluation to double-apply the operator (`20 - 18 = 2`, effectively calculating `20 - 90%`).
  - Implemented standard Windows Calculator percentage behavior:
    - Addition/subtraction (`A ± B%`): calculates `B%` of `A` (`A * B / 100`) and populates the active token with this delta (`2`), previewing `A ± delta` (`18`) and evaluating correctly to `18` on `=`.
    - Multiplication/division (`A * B%`, `A / B%`): converts `B%` to `B / 100` (`0.1`), evaluating `20 * 0.1 = 2` and `20 / 0.1 = 200`.
    - Chained operations (`10 + 20 - 10% =`): computes percentage against accumulated preceding terms (`10% of 30 = 3`), yielding `27`.
    - Standalone percentage (`50%`): evaluates cleanly to `0.5`.
    - Empty active token with trailing operator (`20 - %`): repeats base operand (`20% of 20 = 4`), yielding `16`.
- Expression Parsing & Evaluation Enhancements (`src/core/engine.py`):
  - Incomplete Expression Detection (`is_expression_incomplete`): Fixed postfix percentages directly attached to numbers or groups (e.g. `50%`, `(2+3)%`, `20 - 10%`) being incorrectly flagged as incomplete binary operators, which had suppressed live preview calculations.
  - Contextual Parenthesized Percentages: Added full support for parenthesized bases in percentage formulas (e.g. `(50 + 50) - 10% = 90`, `(20 + 30)% = 0.5`).
  - Integer Redundant Leading Zeros: Normalized numbers with redundant leading zeros (e.g. `05 + 2 = 7`, `007 * 3 = 21`) that previously triggered Python `SyntaxError: leading zeros in decimal integer literals are not permitted` and showed "Invalid input".
  - Formatted Numbers with Grouping Commas: Stripped digit grouping commas (e.g. `1,000 + 200 = 1,200`) so pasted or restored formatted strings evaluate seamlessly.
  - Factorial Exclamation Mark Notation: Added parser translation for factorial notation (e.g. `5! = 120`, `(3+2)! = 120`).
  - Implicit Multiplication: Added support for implicit multiplication with math functions (e.g. `2sqrt(4) = 4`, `(2)sqrt(4) = 4`, `3sin(30) = 1.5`).

### Changed
- Version Marking (`src/core/updater.py`, `.github/workflows/release.yml`):
  - Promoted release to `v1.0.0` as official stable release.
  - Marked `v0.7.0` as `not_recommended`.
  - Marked `v0.5.0` and `v0.6.0` as `deprecated`.

## [0.7.0] - 2026-11-18 (Official Release)

### Changed
* Window Transparency Range Capped at 0-25% & Blur Discontinuation (`src/ui/theme_dialog.py`, `src/ui/main_window.py`, `src/ui/theme_manager.py`, `src/core/config.py`, `src/ui/toggle_switch.py`):
  * Capped the window transparency slider range to strictly 0-25%, preventing over-transparent illegibility and scaling backend transparency down to subtle, crisp levels (alpha 0.85 at maximum 25%).
  * Updated default `window_transparency` configuration value to 15%.
  * Ensured the Navigation Menu Sidebar strictly remains 100% solid and opaque (`tokens['bg_surface']`, alpha 255) regardless of transparency setting.
  * Renamed UI settings from "Window Blur" to "Window Transparency", introducing `TransparencyToggle` with clean vector SVG icons (transparency layers when ON, solid square when OFF). Zero emojis.
  * Completely discontinued and purged all DWM blur code and files (`src/ui/window_effects.py`).
* ConfigManager Backward-Compatible Schema Migration Engine (`src/core/config.py`):
  * Introduced automatic schema migration engine (`CURRENT_SCHEMA_VERSION = 2`).
  * Automatically detects older unversioned/v1 user configurations upon upgrade, migrates legacy `blur_enabled`/`blur_effect` to `transparency_enabled`, rescales older transparency values to the 0-25 cap, cleans up obsolete blur keys, and saves sanitized configuration to disk without losing any user themes or preferences.
  * Added fallback aliases in `ConfigManager.get()` for seamless backward compatibility.
* Test Suite Consolidation & Optimization (`tests/`):
  * Eliminated obsolete, long-running challenger and stress test scripts (`test_adversarial_maximized_modes.py`, `test_adversarial_window_geometry.py`, `test_challenger_*`) that repeatedly looped `time.sleep` and `QTest.qWait` cycles.
  * Consolidated core geometry, Aero Snap, NCHITTEST codes, multi-monitor clamping, and emoji enforcement into [`tests/test_window_geometry.py`](file:///d:/PartA/Usama/Programming/Calculator/tests/test_window_geometry.py).
  * Reduced full test suite execution time from over 40 minutes down to ~50 seconds across all 14 core test modules.
* Project Repository Cleanup:
  * Purged untracked and redundant workspace artifacts, including `.agents/`, `build/`, `dist/`, `tools/`, screenshots (`screenshots_m3/`, `screenshots_m4/`, `visual_proof/`, root `.png` files), and stale `__pycache__` directories.

### Added
* Offline Internet Handling (`src/core/updater.py`, `src/ui/main_window.py`, `src/ui/theme_dialog.py`):
  * Integrated proactive internet connectivity detection (`is_connected_to_internet`).
  * Suppressed automatic update checks on application startup when offline.
  * In the Version Settings panel, automatically disabled update check and version switching buttons when offline, displaying a clean "Not connected to internet." notice without emojis.

### Fixed
* Freeze / Hang on Application Exit (`src/ui/main_window.py`, `src/ui/theme_dialog.py`):
  - Discovered and eliminated the root cause of app freezing/hanging in "Not Responding" state upon closing: `MainWindow.closeEvent()` and `ThemeDialog.closeEvent()` called `terminate()` on running background `QThread` network workers followed by unbounded `wait()`. On Windows, calling `TerminateThread` on threads blocked in Win32 socket calls (`mswsock.dll`) corrupts CRT state and deadlocks the Qt GUI thread.
  - Replaced unsafe `terminate()` calls with safe signal disconnection (`disconnect()`), cooperative thread interruption (`requestInterruption()`), and bounded non-blocking waits (`wait(50)`).
* Instant Application Startup Acceleration (`src/ui/main_window.py`, `src/ui/theme_dialog.py`):
  - Removed synchronous `is_connected_to_internet(timeout=1.5)` socket probes that ran directly on the GUI main thread inside `_start_version_check()` and `_load_live_builds()`, which previously froze window rendering for 1.5–4.5 seconds on latent networks. All connectivity checks now run purely within background worker threads.
  - Deferred automatic update check invocation via non-blocking `QTimer.singleShot(1000, self._start_version_check)`, allowing the calculator window to render instantly on launch.
  - Removed duplicate `self._apply_theme()` execution during `MainWindow.__init__`, consolidating theme application into `showEvent` and eliminating redundant stylesheet recalculations.
* Version Marking System & "(latest release)" Labeling (`src/core/updater.py`, `src/ui/theme_dialog.py`):
  - Marked `0.5.0` build as `[Deprecated]` (mandatory automatic upgrade without prompt) and `0.6.0` as `[Not Recommended]` (amber warning banner) in compliance with `planning/versions_and_exe_build.md`.
  - Automatically identifies the latest semantic release across all available builds and appends ` (latest release)` to its dropdown entry and details view header.
* Multi-Tiered Update & Version Listing Resilience (`src/core/updater.py`):
  - Solved GitHub REST API unauthenticated 60 requests/hour IP rate limiting (`HTTP 403: rate limit exceeded`) that caused the app to silently fail to discover newer releases and left the Versions dropdown empty.
  - Implemented multi-tiered release discovery:
    1. Primary: GitHub Releases REST API (`/releases`).
    2. Secondary (Anti-Rate-Limit): GitHub Releases Atom feed (`/releases.atom`), which is public and completely immune to the 60 req/hr rate limit.
    3. Tertiary: Built-in catalog of official releases (`OFFICIAL_KNOWN_RELEASES`), guaranteeing version discovery even under severe network restrictions.
* Toggle Switch Responsiveness & Instant Theme Application (`src/ui/toggle_switch.py`, `src/ui/theme_dialog.py`, `src/ui/history_drawer.py`, `src/ui/main_window.py`):
  - Upgraded both `ThemeModeToggle` and `TransparencyToggle` easing curves from slow-accelerating `InOutCubic` to immediate-peak-velocity `OutQuad` (110ms), eliminating toggle startup hesitation.
  - Discovered and eliminated the root cause of the ~900ms stylesheet reapplication freeze: SQLite history was generating 14,000+ QWidgets in `HistoryDrawer`, causing Qt's C++ styling engine to traverse the massive widget tree on every theme change.
  - Capped rendered calculation cards in `HistoryDrawer` to 50 items (with an on-demand "Load more" button for older items) and purged hidden cards when the drawer closes. This slashed total window styling time from **890ms to 31ms** (a 96.5% performance improvement).
  - Toggles and sliders are treated distinctly: toggles apply themes immediately (<31ms) with zero perceptible delay as the knob glides smoothly, while the transparency slider keeps mouse scrubbing completely lag-free (updating percentage labels in memory and applying the theme upon `sliderReleased` or 40ms debounce).
  - Fixed `NameError: name 'QPropertyAnimation' is not defined` in `src/ui/theme_dialog.py`.
* Minimalist Transparency Vector SVGs (`src/ui/toggle_switch.py`):
  - Replaced noisy dashed lines and prohibition-style diagonal slashes with clean, minimal vector artwork:
    - **ON**: Two overlapping minimalist rounded window panes (`rx=2.5`, `stroke-width=1.8`) representing layering and transparency.
    - **OFF**: Single solid rounded window pane (`rx=2.5`, `stroke-width=1.8`, 35% solid fill) representing an opaque surface.
* Transparency Slider Lag & Smooth Scrubbing (`src/ui/theme_dialog.py`):
  * Decoupled transparency slider movement from stylesheet re-parsing and full-tree SVG re-rendering during active mouse dragging.
  * Live dragging updates only the in-memory percentage label with zero frame drops, and applies the theme stylesheet cleanly only after dragging ends (`sliderReleased` or debounced navigation) for buttery-smooth movement.
* Test Runner Blocking Modal Dialogs (`src/ui/main_window.py`):
  * Guarded `_start_version_check()` against running in `unittest` or `pytest` execution environments, preventing background worker threads from launching modal update dialogs (`dlg.exec()`) that stalled test runs.
* PyInstaller Self-Replacement Child DLL & Working Directory Fix (`src/core/updater.py`):
  * Stripped `_MEIPASS2` and `_MEIPASS` environment variables from both the Python `subprocess.Popen` caller environment and the child PowerShell execution environment prior to relaunching the replaced executable. This prevents PyInstaller onefile bootloader from falsely assuming child process status and failing with `Failed to load Python DLL ... python312.dll: The specified module could not be found`.
  * Applied literal PowerShell here-strings (`@'...'@`) for target and destination executable paths to eliminate quote and backslash parsing anomalies.
  * Explicitly passed `-WorkingDirectory` matching the target executable's directory to `Start-Process`, preventing "invalid or wrong path" errors upon relaunch.
* Self-Update Detached Process Replacement (`src/core/updater.py`):
  * Replaced the broken `timeout /t 1` command in the update batch script with `ping 127.0.0.1 -n 2 >nul`, preventing Windows CMD from terminating immediately with `ERROR: Input redirection is not supported` when executed in non-interactive/detached shells without stdin.
  * Added a robust 30-attempt retry loop with 1-second delays to wait for Windows to release file locks on the running executable before replacing it, followed by automatic relaunch and cleanup.
* Pure Greyscale Application Icon (`assets/icons/app_icon.svg`, `assets/icons/app_icon.ico`):
  * Normalized all gradient stops, borders, and fills in `app_icon.svg` to 100% pure neutral greyscale (`R == G == B`).
  * Regenerated the multi-resolution Windows executable icon (`app_icon.ico`) with 16, 20, 24, 32, 40, 48, 64, 128, and 256 pixel frames, eliminating rasterization color fringes and blue-tinted zinc artifacts.
* Legacy Branding Purge:
  * Completely removed all references to "Apex Calculator", "ApexCalc", and `.apexcalculator` across the repository (`README.md`, `main.py`, `src/core/crash_reporter.py`, `src/core/currency_engine.py`, `src/ui/crash_dialog.py`, `src/ui/date_calc_view.py`, `src/ui/theme_dialog.py`, `tests/test_crash_reporter.py`).
  * Updated crash report directories to `%LOCALAPPDATA%/CustomCalculator/CrashReports` and `%APPDATA%/CustomCalculator/CrashReports`.

## [0.6.0] - 2026-11-11 (Official Release)

### Fixed
* Window Maximization & Aero Snap Layout (`src/ui/main_window.py`, `src/ui/theme_manager.py`, `src/ui/native_window.py`):
  * Adopted the proven Enveil architectural pattern for frameless windows on Windows 11: removed `WA_TranslucentBackground` from the top-level window and styled `QMainWindow` with solid `{bg_window}` palette background to prevent DirectComposition visual swapchain freeze on maximize.
  * Replaced broken DirectComposition/DWM composition backdrop overrides with clean OS-level window opacity (`setWindowOpacity`), eliminating transparent void borders, frozen top-left thumbnails, and click-through artifacts across all calculator and graphing modes.
  * Clamped `params.rgrc[0] = mi.rcWork` in `WM_NCCALCSIZE` to ensure zero border spillover across multi-monitor setups.
* Multi-Monitor Boundary Clamping (`src/ui/native_window.py`):
  * Configured explicit 64-bit ctypes `c_void_p` parameter and return types for `HMONITOR` and `HWND` to prevent pointer truncation in multi-monitor coordinate lookups.
  * Replaced window-handle queries with `MonitorFromRect` on proposed coordinates in `WM_NCCALCSIZE`, properly handling negative virtual coordinates on secondary displays and clamping strictly to `mi.rcWork` with zero monitor leakage.
* Dynamic Resizing State Integrity (`src/ui/main_window.py`):
  * Guarded `_toggle_history`, mode switching, and always-on-top against calling `self.resize()` while maximized.
  * Used in-place Win32 `SetWindowPlacement` to update `rcNormalPosition` when the history drawer is closed while maximized, ensuring subsequent restore returns cleanly to the 380px compact width.
  * Replaced window recreation in `_toggle_always_on_top` with in-place Win32 `SetWindowPos` Z-order toggling.
  * Guarded `resizeEvent` and `closeEvent` against writing maximized dimensions into `config.json`.
* Vector SVG Window Controls (`src/ui/title_bar.py`, `src/ui/mode_icons.py`):
  * Replaced Unicode font glyphs with clean, dynamically tinted vector SVGs (`WindowMinimize`, `WindowMaximize`, `WindowRestore`, `WindowClose`) that automatically adapt to light and dark theme palettes.
* Sign Inversion & Ghost Preview Synchronization (`src/core/state.py`, `src/ui/display_widget.py`):
  * Fixed `+/-` (negate) button behavior so operands in binary calculations wrap into clean `negate(...)` representations.
  * Standalone negative decimals (e.g. `-0.95`) suppress phantom positive ghost previews (`= 0.95`).
  * Pressing `=` preserves negative numbers without inverting signs.
* Unary Operator Chaining (`src/core/state.py`):
  * Sequential unary operations (`1/x`, `sqr`, `sqrt`) now chain cleanly in the ribbon representation (e.g. `10 -> 1/(10) -> sqr(1/(10)) -> √(sqr(1/(10)))`).
* Graphing Mode Function Input Crash (`src/ui/graphing_view.py`):
  * Replaced lambda monkey-patch on `mousePressEvent` with `FunctionInputLineEdit` subclass emitting custom Qt signals, eliminating `TypeError: invalid argument to sipBadCatcherResult()`.

### Added
* Release Status Marking System (`src/core/updater.py`, `src/ui/update_dialog.py`):
  * Added version status labeling (`deprecated`, `not_recommended`, `functional`). Deprecated builds update immediately without prompts; Not Recommended builds warn the user with highlighted alerts; Functional builds offer standard update notifications.
* Greyscale Application Logo & Multi-Resolution ICO (`assets/icons/app_icon.svg`, `assets/icons/app_icon.ico`):
  * Redesigned calculator logo into clean greyscale with transparent empty areas, vertical rectangular proportions, and lighter outer border.
* Adversarial Multi-Monitor & Geometry Test Suites (`tests/`):
  * Added automated test suites (`test_challenger_m4_adversarial.py`, `test_challenger_m4_empirical_stress.py`, `test_adversarial_window_geometry.py`) validating layout integrity across all 18 calculator and converter modes (259 tests passing).

---

## [0.3.0] - 2026-11-07 (Official Release)

### Added
* Automated GitHub Releases Publishing (`.github/workflows/release.yml`, `scripts/publish_release.py`):
  * Automated GitHub Actions release pipeline configured to trigger exclusively on major/minor version pushes (`v*.*.0`), compiling `CustomCalculator.exe` and publishing directly to GitHub Releases with zero manual steps.
  * Added `scripts/publish_release.py` for direct authenticated API uploads using personal access tokens.
* Direct In-App Executable Self-Update Engine (`src/core/updater.py`, `src/ui/update_dialog.py`, `src/ui/theme_dialog.py`):
  * Replaced all fallback browser redirects with direct executable auto-updates: clicking "Update to Latest" or "Switch to Version" downloads the `.exe` directly inside the app with real-time percentage progress.
  * Enhanced Windows process replacement (`apply_update_and_restart`): uses PID-targeted process monitoring (`tasklist /fi "PID eq %PID%"`) to cleanly wait for process exit, unlock file handles, replace the binary, and relaunch the updated calculator.
  * Robust binary download fallback (`BinaryDownloadWorker`): resolves tag-specific release downloads and automatically falls back to canonical latest release endpoints.

---

## [0.2.2] - 2026-11-07 (Pre-Release)

### Fixed
* Fixed Software Update Manager and Live Version Detection (`src/core/updater.py`, `src/ui/theme_dialog.py`):
  * Resolved the root cause where updates and past builds failed to show up: GitHub Releases was empty (`0 releases`) because no GitHub Release objects existed.
  * Implemented a dual-tier live fetching engine: falls back to and merges the GitHub Commits API so builds and versions are pulled live in real-time even before formal releases are drafted.
  * Added semver comparison (`parse_semver`) so newer remote versions or differing build commits are correctly detected as available updates.
  * Excluded license/initial commits from the version picker per specification.
  * Added background worker (`BuildsFetchWorker`) in `ThemeDialog` to auto-fetch builds on open without UI stutter.
  * Provided seamless fallback action: displays "View vX.Y.Z on GitHub" when commit builds lack standalone `.exe` attachments, opening directly in the default browser.
* Fixed Missing Dropdown Arrow / Chevron in QSS (`src/ui/mode_icons.py`, `src/ui/theme_dialog.py`, `src/ui/theme_manager.py`, `src/ui/graph_options_popover.py`):
  * Replaced process-cwd-relative stylesheet URLs (`image: url(...)`) with dynamically tinted absolute forward-slash POSIX paths (`get_themed_svg_path`).
  * Resolves cleanly across any working directory, desktop shortcut launch, and PyInstaller frozen executable environment.
  * Down-arrow chevrons dynamically adapt to active theme colors (light in dark mode, dark in light mode) in compliance with Rule 9.
* Fixed Update Notification Integration (`src/ui/update_dialog.py`, `src/ui/main_window.py`):
  * "Browse Builds..." in update notification dialog now directly navigates to the Settings modal's "Updates & Versions" tab.
  * Startup version check cleanly detects updates and prompts the user.

---

## [0.2.1] - 2026-11-07 (Pre-Release)

### Fixed
* Fixed operator trailing preview bug across Standard, Scientific, and Programmer modes:
  * Entering an operator after a number (e.g. `60 +`) no longer synthesizes duplicate operands or shows bogus live previews (`= 120`).
  * Incomplete drafting expressions ending with any operator (`+`, `-`, `*`, `/`, `×`, `÷`, `−`, `%`, `^`, `mod`, `AND`, `OR`, `XOR`, `NOT`, `<<`, `>>`), unclosed parenthesis, or trailing comma cleanly suppress live ghost previews.
  * Ribbon text formatting fixed so trailing operator is not concatenated with 0 (`60 +` instead of `60 + 0`).
  * Primary display retains current operand value until the next digit is typed, matching Windows Calculator ergonomics.
  * Enhanced backspace to remove trailing operator and restore preceding operand when active token is empty.
* Fixed Qt Style Sheets warning: removed unsupported `caret-color` property that logged warnings on application startup.
* Fixed Windows Taskbar icon: registered explicit `AppUserModelID` via `ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID` and prioritized multi-resolution `.ico` via `sys._MEIPASS`.

### Added
* Settings modal footer: added subtle current version indicator (`v0.2.1 (pre-release)`) adhering to active theme palette.

---

## [0.2.0] - 2026-11-06 (Alpha Build)

### Added
* Native Windows Acrylic / Mica blur behind effect (`src/ui/window_effects.py`, `src/ui/theme_manager.py`, `src/ui/main_window.py`, `src/ui/theme_dialog.py`):
  * DWM composition integration (`DwmExtendFrameIntoClientArea`, `DWMWA_SYSTEMBACKDROP_TYPE = 38` Acrylic / Mica, `ACCENT_ENABLE_ACRYLICBLURBEHIND`).
  * Acrylic window frame extension without forcing `WS_EX_LAYERED`, preserving Windows 11 Snap Layouts.
  * Dynamically reactive semi-transparent window base styling (`rgba(..., 0.82)`) with user toggle in Theme Settings.
* Complete Interactive Graphing Mode (`src/core/graph_engine.py`, `src/ui/graph_canvas.py`, `src/ui/graphing_view.py`):
  * Natural mathematical notation parser with implicit multiplication (`2x`, `3sin(x)`, `(x+1)(x-1)`, `5pi`).
  * High-performance antialiased Cartesian coordinate canvas with dynamic zoom-adaptive intervals.
  * Smooth mouse drag panning & wheel zooming centered on cursor.
  * Asymptote and discontinuity protection (e.g. `tan(x)`, `1/x`) preventing spurious vertical lines.
  * Multi-function equation deck supporting up to 6 simultaneous curves with distinct color palettes (`CURVE_PALETTE`).
  * Dynamic parameter detection and interactive live sliders (e.g. $m, b, a$).
  * Key Graph Features (KGF) analyzer: roots ($x$-intercepts via bisection search), $y$-intercepts, and local extrema (minima/maxima).
  * Interactive curve tracing with real-time coordinate HUD tooltip.
  * Dedicated function writing keypad with Trigonometry, Inequalities, and Functions flyout popovers.
* Full Windows Calculator Scientific Mode with Floating Popover Drawers (`src/ui/keypad_widget.py`, `src/core/engine.py`):
  * Ribbon bar with DEG / RAD / GRAD cycling button and Fixed-to-Exponential (`F-E`) notation toggle.
  * Trigonometry flyout panel (4x2): `sin`, `cos`, `tan`, `sec`, `csc`, `cot` with `2ⁿᵈ` inverse toggle and `hyp` hyperbolic toggle.
  * Function flyout panel (3x2): `|x|` (abs), `⌊x⌋` (floor), `⌈x⌉` (ceil), `rand` (0-1 random), `→dms` (degrees to DMS), and `→deg` (DMS to degrees).
  * 5x7 main keypad grid with `2ⁿᵈ` function alternate: `x²` <-> `x³`, `²√x` <-> `³√x`, `10ˣ` <-> `2ˣ`, `log` <-> `log₂`, `ln` <-> `eˣ`.
* Windows Calculator Date Calculation Mode (`src/core/date_engine.py`, `src/ui/date_calc_view.py`):
  * "Difference between dates": calculates years, months, weeks, days, total days, business/working days (Monday-Friday).
  * "Add or subtract days": adds/subtracts years, months, and days with month-end day clamping and leap-year (Feb 29) handling.
  * Interactive `QDateEdit` with themed calendar popups in `dd-MM-yyyy` format with industry-standard min/max bounds (1753-9999).
* Complete suite of 19 vector SVG line-art icons for sidebar navigation modes and converters (`src/ui/mode_icons.py`, `assets/icons/modes/`).
* High-resolution multi-size Windows icon (`assets/icons/app_icon.ico`) with 16x16, 24x24, 32x32, 48x48, 64x64, 128x128, and 256x256 pixel layers generated from `assets/icons/app_icon.svg`.
* Dynamic SVG icon tinting engine (`get_themed_icon` in `src/ui/mode_icons.py`) providing theme-reactive vector rendering across all dark and light themes.
* Windows Calculator-style navigation sidebar drawer (`src/ui/sidebar_drawer.py`) supporting Calculator modes and 12 Unit Converters with Windows 11 Fluent scrollbar.
* Comprehensive In-App Diagnostics & Crash Reporter (`src/core/crash_reporter.py`, `src/ui/crash_dialog.py`):
  * Global `sys.excepthook` and `threading.excepthook` capture with formatted stack traces and system diagnostics.
  * User-friendly crash dialog with copy-to-clipboard and one-click GitHub Issue reporting.
* Software Update & Version Picker Management (`src/core/updater.py`, `src/ui/theme_dialog.py`, `src/ui/update_dialog.py`):
  * Automatic GitHub release checks and build browser.
  * Smart filtering excluding non-executable commits (such as initial license commits).
* Strict Input Sanitization & Leading Zero Management across Standard, Scientific, and Programmer modes (`src/ui/display_widget.py`).
* 141 automated unit, math engine, UI interaction, and edge-case tests.

### Fixed
* Primary display `QLineEdit` initialized at small 10pt size; now immediately scales to 44px on instantiation.
* Primary display `QLineEdit` theme color styling corrected with proper `QLineEdit#PrimaryValueDisplay` QSS selector.
* Backspace icon theme reactivity: icon dynamically rendered in white in dark themes and dark rose/gray in light themes.
* Sidebar menu items hover and active highlighting fixed across all 6 themes using high-contrast theme tokens.
* Modern Windows 11 Fluent scrollbar added to sidebar drawer navigation.

---

## [0.1.0] - 2026-11-05

### Added
* Initial project license (MIT) on GitHub.

