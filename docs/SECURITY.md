# Security and privacy

Fontarium is a single-owner tool for a trusted private network. Keep the Unraid management interface, Docker socket, appdata and original store inaccessible to untrusted users. The default host mapping listens on available interfaces. Use firewall rules, a VPN or an HTTPS proxy as appropriate. HTTP alone exposes credentials and session traffic to anyone able to observe the connection.

## Access and files

- The setup token is random and stored under `/config/setup-token` with restrictive creation permissions. The server logs the retrieval command only. Account creation is serialized and the token is removed after setup. Docker access and direct access to appdata are privileged.
- Passwords are hashed with Argon2id. Sessions use random bearer cookies with hashed values in SQLite, HTTP-only access, Strict SameSite and seven-day expiry. Password reset invalidates sessions. Ten failed login attempts in five minutes trigger throttling by client address. Throttle state resets on process restart.
- Changing requests require `X-Fontarium: 1` and check the origin host when present. There is no cross-origin API. A content security policy restricts application scripts and network requests to the same origin. Rendering untrusted metadata as HTML is avoided. Authenticated API content uses private caching rules.
- The recommended container drops Linux capabilities, runs without root, uses a read-only application filesystem and exposes only the intended data mounts. The inbox is read-only. UID 99 and GID 100 may be shared with other NAS services. Use a dedicated account and restrictive shares if those services should be isolated.
- Font inspection is separated into short-lived processes with CPU, memory, descriptor, wall-time and output limits. A Linux seccomp denylist limits network, process and filesystem operations. It is defense in depth. The worker retains some read access. Browser font engines also parse downloaded font bytes. Keep the browser, host and package dependencies updated. Prefer trusted sources.
- ZIP processing rejects dangerous paths and unsupported archive structures and enforces size, ratio and count limits. The application stores originals by content hash. Avoid editing the blob tree, adding symlinks or exposing it as a writable share.

## License records and backups

Personal imports start with permissions disabled unless the owner explicitly confirms them. Private preview, extraction or conversion, project export and commercial use are separate records. Automatic Google permissions depend on recognized metadata, matching notices and embedding flags. A font's metadata may be incomplete. Review the actual terms before distribution. The owner can retrieve stored original bytes, including files with unconfirmed rights. Restricting previews later cannot recall files already delivered to a browser.

Project archives can contain notices, names, original binaries, family metadata, selected preset text and background images. Inspect them before sharing. A full backup contains sensitive account and library data and is unencrypted. Store it privately and protect it in transit. Checksums detect corruption. Only restore trusted backups since an attacker can change both a file and its manifest.

## Network and maintenance

Ordinary browsing and rendering run locally. First build fetches system packages. Sync contacts the official Google Fonts repository and optionally the Google Fonts API. The application includes no telemetry service or remote font CDN. A scheduled sync may run after a restore if the setting was enabled.

Before an update, back up and verify. Replace the container using the same data mounts, retain an offline rollback copy, then test login, previews, search and integrity. Source versions and notices are in the release. Review them periodically and rebuild the dependency bundle for relevant fixes. No independent penetration test has been performed.
