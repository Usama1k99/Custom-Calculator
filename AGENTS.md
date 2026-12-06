# Agent & Pair Programming Guidelines

Key constraints:
1. Push and commit only when explicitly instructed by the user; bump version before pushing.
   - When user says "release": bump the version for release, commit, push, and create a GitHub release with release binaries.
   - When user says "push": bump the version number based on update magnitude (patch for minor fixes/UI bugs, minor for decent functional features/significant updates), commit and push; if the update is significant, create a release as well.
2. Emoji usage is not allowed anywhere in the UI buttons, menus, dialogs, etc.
3. End users do not have Python or Git installed: software updates download pre-built release binaries from GitHub.
4. Pinned expression preview must remain visible after pressing `=` or Enter.
5. Automatically add non-core project code files and folders to .gitignore.
6. After each new core feature, consider and handle all edge cases (misinputs, empty/illogical inputs, math errors).
7. Always use clean-looking vector SVGs for UI buttons instead of special characters, letters, or unicode approximations.
8. All SVG icons throughout the app must be dynamically tinted (using currentColor or get_themed_icon) to react to theme changes (light/white in dark themes, dark in light themes). Never hardcode static black/dark icons on dark backgrounds.
9. Before every commit, push, or release, update `CHANGELOG.md` with all changes made since the last entry. Follow the existing Keep a Changelog format (Added, Fixed, Changed, Removed sections as applicable). Group entries under the new version heading with the current date.
10. Backward-compatible schema migrations for config.json: Always assume end users have older versions of the config.json schema when upgrading. When introducing, modifying, or renaming settings, ConfigManager must automatically detect older schema versions, migrate legacy keys and ranges to the new schema without losing user preferences (themes, window positions, custom rates), and write back clean sanitized configurations.
11. Every new release build must have its compiled standalone executable placed in the local `release_binaries/` folder organized hierarchically by major version (`release_binaries/v<major>/v<semver>/CustomCalculator.exe`, e.g. `release_binaries/v1/v1.0.0/CustomCalculator.exe`, `release_binaries/v0/v0.7.0/CustomCalculator.exe`). Never omit copying release binaries to `release_binaries/`.
