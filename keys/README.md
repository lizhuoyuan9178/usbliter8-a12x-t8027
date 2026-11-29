# Target iBSS keys

This directory is intentionally empty. No Apple firmware key is committed here.

For Phase 2, place a target-version key file at:

```
keys/iPad8,5.txt
```

with one line per target iBSS:

```
ibss-17.7: <128-hex-character-iv-and-key material>
```

The exact line format must match the upstream Surrealra1n key file format; the
resolver only checks that `ibss-<target version>` is present and non-empty.
Do not guess a key. A wrong key will fail decryption, and a key that is not
verified against the target iBSS must not be used for a device write.
