# Fontarium 1.0 search measurements

The slowest warm median was **36.89 ms** across six search cases on the test host. The longest single timed call took **342.18 ms**. All six cases stayed within the 500 ms warm-search target on this host. Performance on a particular Unraid server depends on storage, CPU, background work and the fonts in the library.

## Reproduce the offline benchmark

From the repository root, use a Linux development environment with the backend dependencies, Git and libseccomp installed. Run the benchmark in a fresh Python process.

```sh
python -B tests/benchmark.py
```

The script sets its own configuration, library and inbox paths under a new temporary directory before importing the application. It runs migrations, creates test records and deletes the temporary directory on exit. It makes no network requests and uses no production database.

## Test setup

- The Linux 6.18.64 x86-64 environment reported an AMD EPYC 9V74, nine visible logical CPUs and 9,967 MiB of RAM. This was a shared execution environment. Storage was a local temporary filesystem.
- Python 3.12.16 and SQLite 3.55.0 ran against a 16.55 MiB database with FTS5 and WAL enabled.
- The script generates 30 tiny TrueType fixtures across five Unicode coverage profiles and six cuts, then parses them with the same isolated worker used for imports. It reuses those files in 3,000 **synthetic** family records with 7,000 face rows, including variable faces. Each family receives a distinct synthetic private-use codepoint in its coverage metadata. This keeps the character filter from testing only five unique coverage keys.
- The script saves families through `app.catalog.store_item` and applies tags through `app.http.edit_members`. It times `app.http.search` directly, including the total count, page lookup, face and membership queries, and response object construction.
- Each case requests 36 results. The script compares the result IDs and total with the initial response on every run. The first call is shown separately. Three warm-up calls including the first precede 20 timed calls. P95 uses the nearest-rank method. Warm runs repeat the same query, so they benefit from the coverage cache. A new search string can cost more.
- This measures backend search in a single process. HTTP transport, authentication, JSON serialization, browser rendering, font downloads, concurrent sync and real NAS performance are outside the measurement.

## Results

All times are in milliseconds. “First” is the first invocation of that case after seeding the database. The test does not flush operating system caches.

| Query | Matches | First | Warm median | Warm P95 | Warm maximum |
| --- | ---: | ---: | ---: | ---: | ---: |
| Newest page | 3,000 | 10.61 | 8.07 | 10.24 | 10.39 |
| Name sort, offset 2,000 | 3,000 | 17.58 | 15.53 | 23.02 | 23.13 |
| FTS5 prefix `em` | 546 | 8.27 | 4.15 | 6.83 | 14.59 |
| Tag, rating, excluded favorites and two categories | 91 | 5.16 | 4.14 | 8.00 | 10.59 |
| One face with Greek, italic, weight 700 and `liga` | 800 | 34.33 | 34.69 | 58.87 | 342.18 |
| Required characters `é€Ж` in one face | 1,200 | 108.73 | 36.89 | 46.79 | 57.40 |

## Google Fonts storage planning

The following measurements come from the [complete upstream Git tree](https://api.github.com/repos/google/fonts/git/trees/ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9?recursive=1) at [google/fonts commit ba5b6e57](https://github.com/google/fonts/tree/ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9). The tree response reported 24,011 entries with no truncation. These counts describe the repository at one revision. They do not measure an installed mirror or the live public website.

| Item under the ofl, apache and ufl roots | Observed value |
| --- | ---: |
| Family directories containing font files | 2,074 |
| Directories with METADATA.pb | 2,049 |
| Additional directories containing fonts without METADATA.pb | 25 |
| Font binary paths | 3,929 |
| Sum of original font file sizes, before deduplication | 2,475,377,924 bytes (about 2.31 GiB) |
| Largest single font, Noto Color Emoji Compat Test Regular | 58,722,780 bytes (about 56.0 MiB) |
| Largest family directory by font bytes, Chiron Sung HK | 102,578,640 bytes (about 97.8 MiB) |
| Largest group of 32 alphabetically ordered family directories by font bytes | 243,440,228 bytes (about 232.2 MiB) |

The per-font default of 100 MiB covers every individual binary in this snapshot. The application checks that limit after fetching Git objects. A future oversized font can therefore occupy space in the Git cache even if its family fails validation. Failed updates leave the last successfully imported release available.

Allow additional capacity on the configuration mount for the Git cache, database, previews, temporary work and exports. The library mount also needs room for licenses, previous releases and personal files. Plan for separate backups and future growth. The raw 2.31 GiB figure excludes these costs.

Testing included parsing all 2,049 metadata files, checking their referenced filenames against the tree, an initial three-family live import followed by an unchanged resync, and binary inspection of eight additional real families. Full-mirror runtime and installed disk usage remain unmeasured.
