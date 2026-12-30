# Changelog

## 1.1.0

### Paragraph preview

Open a font family and look below **Type tester** on the **Overview** tab. Compare a headline with three paragraphs of Lorem ipsum in the same style. Choose one to five paragraphs and adjust the text from 12 to 36 px independently of the headline. The preview starts at 20 px and follows the selected face, variable axes and OpenType settings.

![The Type tester and Paragraph preview in Fraunces Regular](https://raw.githubusercontent.com/michel-9999/fontarium/v1.1.0/docs/screenshots/paragraph-preview.png)

The README now shows the updated family page. Fontarium also includes an AI development disclaimer and the MIT License, available in the image at `/app/LICENSE`.

### Updating on Unraid

Back up your library before updating. For `ghcr.io/michel-9999/fontarium:latest`, use **Docker → Check for Updates** and update Fontarium. For a pinned installation, change **Repository** to `ghcr.io/michel-9999/fontarium:1.1.0` and apply. Keep all existing settings and paths. The database schema is unchanged from 1.0.0.

## 1.0.0

### Library

- Added keyless Google Fonts sync, personal uploads, a watched inbox, family and release history, local previews, glyph inspection, smart collections and bulk organization.
- Added a typography workbench, comparison, font pairing, saved presets, PNG and SVG output, and permission-aware project exports.
- Added owner authentication, isolated font processing, integrity checks, snapshot backups and offline recovery.

### Distribution

- Migrated the local Unraid package to a Docker build from source with hash-checked Python wheels and npm lockfiles.
- Added automated browser, API and Docker recreation checks and release publication through GitHub Actions.
- Kept the local V1 database schema at `0002`, the existing owner credentials, storage paths inside the container and the application version. No database conversion is needed when migrating an existing V1 installation.
- Renamed the bundled workbench example to Alpine. Existing saved presets preserve their text and background selection.
