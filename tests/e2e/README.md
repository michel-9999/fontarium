# Studio browser test

Use a Linux checkout with the project Python virtual environment active and Node.js 24. From the repository root, install the dependencies and build the frontend.

```sh
python -m pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
cd tests/e2e
npm ci
npx playwright install chromium
npm test
```

On a minimal development host, Playwright may need its documented Linux browser dependencies. You can point `CHROMIUM_BIN` at an installed Chromium executable and skip the browser download. Set `PYTHON` to an interpreter path if the virtual environment uses a different command.

The test starts Uvicorn on an unused loopback port with temporary configuration, library and inbox paths. It creates a disposable owner, imports the two bundled OFL font files, and checks real previews, preset persistence, independent and linked comparison, pairing, PNG and SVG downloads, phone-width layout, Unicode block filtering, note edits, rating and permissions. It never uses an existing Fontarium instance or fetches fonts. The runner removes its temporary library when finished.

On the family overview it also checks paragraph count, independent text sizes, shared font and OpenType settings, and preview visibility when permission is revoked and restored.
