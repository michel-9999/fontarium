# Fontarium

> [!IMPORTANT]
> **Disclaimer**
>
> Fontarium was **vibe coded with AI**. I came up with the idea, described the features I wanted, and gave feedback. ChatGPT and Codex wrote the code.
>
> Fontarium is provided **“as is” without warranty of any kind**, express or implied. Use it at your own risk and keep backups of your font library. See the [MIT License](LICENSE) for the full terms.

[![Test and publish Fontarium](https://github.com/michel-9999/fontarium/actions/workflows/docker.yml/badge.svg?branch=main)](https://github.com/michel-9999/fontarium/actions/workflows/docker.yml)

A self-hosted font library for one owner. Search local copies of Google Fonts alongside your own typefaces, compare them on a piece of real text, and keep collections for the projects you work on. Browsing, previews and organization work offline after import.

**[Install on Unraid](INSTALL-UNRAID.md)** · **[Migrate an existing V1 library](INSTALL-UNRAID.md#switch-an-existing-local-v1-installation)** · [Docker Compose](docs/DEPLOYMENT.md#docker-compose) · [Container images](https://github.com/michel-9999/fontarium/pkgs/container/fontarium)

## Screenshots

These screenshots show Fontarium with a sample library of 14 imported font families. Select any image to open it at full size.

[![The library in dark mode shows “Moonrise” in nine typefaces, with favorites, collections and tags in the sidebar.](docs/screenshots/library.png)](docs/screenshots/library.png?raw=true)

| Workbench | Collections |
| :---: | :---: |
| [![The workbench previews an Alpine title over a snowy village, with alternative fonts and typography controls.](docs/screenshots/workbench.png)](docs/screenshots/workbench.png?raw=true) | [![The Book covers collection in light mode compares “Wildflower” in six fonts alongside tags and star ratings.](docs/screenshots/collection.png)](docs/screenshots/collection.png?raw=true) |

| Font family | Character map |
| :---: | :---: |
| [![The Fraunces family page shows a headline in Type tester and three paragraphs of Lorem ipsum at 20 px below it.](docs/screenshots/family.png)](docs/screenshots/family.png?raw=true) | [![The Fraunces character map shows the selected ampersand, its Unicode code point and the Copy character button.](docs/screenshots/glyphs.png)](docs/screenshots/glyphs.png?raw=true) |

## What you can do

- Mirror Google Fonts from its official Git repository without an API key. Keep past releases and source notices alongside your own curation.
- Import TTF, OTF, WOFF, WOFF2, TTC, OTC and ZIP files through the browser or a read-only watched folder. Review ambiguous imports before combining them.
- Preview a title across families. Filter for scripts, required characters, weight, format, variable axes and OpenType features. Save a search as a smart collection.
- Compare a headline with body text in the same font. On a family's **Overview** tab, use [**Paragraph preview**](docs/screenshots/paragraph-preview.png?raw=true) below **Type tester** to try one to five paragraphs of Lorem ipsum at a separate size.
- Inspect glyphs and styles, assign tags, stars and notes, or assemble project collections. Archiving a family preserves its files.
- Compare faces, pair headings with body text and experiment with a background in the workbench. Save presets and export PNG or editable SVG previews.
- Export permitted originals with notices and metadata. Create a separate private backup for recovery.

## Run it

The production image targets **Linux x86-64**. Use `ghcr.io/michel-9999/fontarium:latest` for the current stable build or select a published version such as `1.1.0`. Confirm the tag is available before changing an existing installation. Registry visibility is separate from repository visibility.

| Container path | Access | Contents |
|---|---|---|
| `/config` | Read/write | SQLite, owner account, curation, provider cache, job records and archives. Keep this on a local disk. |
| `/library` | Read/write | Immutable original files and notices |
| `/inbox` | Read-only | Optional watched imports |
| TCP `8080` | Default host port `8765` | UI and authenticated API |

For a new installation, prepare the host directories for UID 99 and GID 100 and follow the [deployment guide](docs/DEPLOYMENT.md). Once the service is ready, run `docker exec Fontarium python -m app.cli token` privately and open the web interface to create the owner. Start a repository sync in **Settings → Sync** or import a local font first. A large sync can take time and several gigabytes of storage.

**Existing users** should keep their original mounts and account. A fresh setup prompt after an update is a reason to stop and check the configuration path. Never initialize over a missing library.

## Build from source

A development instance with isolated named volumes and a loopback-only port can be started from a checkout.

```sh
docker compose -p fontarium-dev -f compose.dev.yaml up -d --build
docker exec FontariumDev python -m app.cli token
```

Open `http://127.0.0.1:8765`. For native development, CI commands and release instructions, see [Development](docs/DEVELOPMENT.md). The Docker build compiles the client and installs hash-checked Python dependencies. No generated client bundle or dependency wheels are tracked here.

## Project guide

[Architecture](docs/ARCHITECTURE.md) · [API](CONTRACT.md) · [Security](docs/SECURITY.md) · [Backup and recovery](docs/DEPLOYMENT.md#offline-recovery) · [Benchmarks](docs/BENCHMARK.md) · [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Codex instructions](AGENTS.md)

Keep personal fonts, backups and private settings out of issues and commits.

## License

Fontarium is released under the [MIT License](LICENSE). Bundled fonts and third-party components retain their [own licenses](THIRD_PARTY.md). Fonts you import or sync remain subject to their own terms. Check those terms before sharing or exporting fonts.
