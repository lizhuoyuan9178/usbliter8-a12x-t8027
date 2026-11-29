# Target iBSS keys

This directory contains one public Apple Wiki key for the target iPad8,5
iPadOS 17.7 iBSS. No other firmware keys are committed here.

The file is `keys/iPad8,5.txt`, with one line per target iBSS:

```
ibss-17.7: <32-hex IV><64-hex key>
```

That is 96 hex characters after the colon, matching the upstream Surrealra1n
`keys/<identifier>.txt` format. The resolver only checks that
`ibss-<target version>` is present and has the expected length. Do not guess a
key. A wrong key will fail decryption, and a key that is not verified against
the target iBSS must not be used for a device write.
