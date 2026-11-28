# Remastered numeric command-card catalog

Read-only extractor for Warcraft II Remastered x86 build 1.0.2.2818. It uses the installed executable only, validates its SHA-256, reads the 120 eight-byte descriptors at RVA 0x4C5F48, and follows their pointers to 24-byte records. No historical names or game assets are required. Output is generated locally rather than distributed.

## Usage

Python 3.10+ (standard library only):

```powershell
python numeric_catalog/extract_cards.py "C:/Program Files (x86)/Warcraft II Remastered/x86/Warcraft II.exe" cards_numeric.json
```

Each group has its numeric index and descriptor RVA. Each card is identified by its record RVA and count, for example `card_004c6ba0_10`. Groups with identical pointer/count pairs share an ID. Button fields expose numeric icon and text IDs, slot, callback RVAs and parameter values; no unverified action names or capability claims are made.

## Verified results

On the supported executable, extraction yielded 120 groups, 94 nonempty groups, 665 group-to-button memberships, 369 distinct physical record addresses and 58 distinct pointer/count pairs. The earlier 60-name catalog uses a different grouping scheme; its count is not substituted for the binary result.

The extractor is not a profile converter or runtime editor. Legacy releases and files in this repository contain historical compatibility names and are not claimed to be independently sourced. The numeric extractor does not read them.

