# Irys Manifest Schema (`2.0`)

Canonical serialization: `json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`.  
Content hash: `SHA-256` computed over the exact canonical UTF-8 bytes uploaded to Irys.

## Privacy Policy (`2.0`)
- **Excluded by default:** Task titles, original task descriptions, source filenames, raw document text, emails, account IDs, tokens, DB URLs, and environment values.
- **Included:** Aggregate counts (`evidence`, `claims`, `contradictions`, `research_gaps`, `sources`), sorted source SHA-256 checksums (`source_hashes`), agent completion statuses, run number, execution mode, and UTC timestamp.
