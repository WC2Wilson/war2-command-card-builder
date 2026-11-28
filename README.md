# Warcraft II Remastered — Source-Verified Card Editor

## Numeric catalog and compatibility notice

For mods that require independently reproducible data, use the new [numeric catalog extractor](numeric_catalog/README.md). It reads card descriptors and 24-byte button records directly from the installed Remastered 1.0.2.2818 executable. It does not import the older reference JSON, research catalogs, or runtime symbol tables. IDs are derived from record RVAs and counts rather than historical names.

The older editor, runtime, profiles and reference JSON still contain historical identifiers. Those identifiers are compatibility labels, not symbols recovered from the Remastered executable. The legacy reference also includes historical structure information; it is not an executable-only dataset. The old catalog generator checks native record bytes against the game but that check does not establish independent provenance of its labels or semantic annotations. Do not use the legacy files if your project excludes historical source-derived material.

The numeric extractor is a separate read-only path, not yet a replacement for the legacy runtime. Automatic publication of the legacy package is paused pending migration.



**New primary editor: version 1.5.1 (Windows x86).** This replaces the default launcher of the previous Python Command Card Builder v3.4; that legacy application remains in the repository and can still be launched separately.

## Screenshot: what the Card Editor does

![Warcraft II Card Editor showing the Human Guard Tower command card, original icon artwork, source button library and editable command slots](docs/Card_Editor_Screenshot.png)

*User-provided screenshot of Card Editor 1.5.0. The current 1.5.1 edition keeps this interface but reads original button artwork directly from the user's installed Warcraft II Remastered game instead of bundling sprites.*

**Warcraft II Card Editor** lets you inspect and customize the command buttons that units and buildings display in Warcraft II Remastered. It uses verified original game records to show icons, text resource IDs, action callbacks, visibility requirements and byte offsets. You can edit a card and save it as a version-2 **.w2card.json** profile. **The editor does not modify a running game**; the separate **Card Runtime** is what intentionally attaches to the game and applies a validated profile.

| Screenshot area | What it does |
|---|---|
| **Top toolbar** | **New**, **Open**, **Save**, **Save As**, **Validate**, **Restore Factory Card**, **Open Runtime** and **Help**. Restore Factory Card here resets staged edits, not the live game. |
| **Left — Original cards / units** | Browse or filter **120 original command groups** covering units, buildings and special menus. Some are marked **[no card]** or source-only; those are inspection-only. |
| **Middle — Current card** | View the selected unit/building's ordered original button records, including **slot**, source icon, original command, icon ID and text resource ID. **Add**, **Replace**, **Delete**, **Move Up/Down** and **Set slot** modify the staged card. Order matters when conditional records share a slot. |
| **Middle — Command layout** | Preview the original nine visible button positions **0–8**; profile slots **9–15** are labeled **[EXTENDED]** because their visibility is not verified in the stock game. |
| **Middle — Source details** | Inspect the underlying **24-byte native record**, original source address, graphical icon WORD at **+2**, text WORD at **+18**, native click callback, primary visibility rule and secondary gate. |
| **Right — Verified button library** | Search the original action/button library and select a button to add to or replace one on the active card. |
| **Right — Generic train / construct** | Stage **Train Unit IDs 0–57** or **Construct Building IDs 58–104** using original runtime command templates. Actual game producer, research and target requirements still apply. |
| **Right — Button overrides** | Optionally edit the selected record's icon, text ID, visibility byte, action byte, target WORD and auxiliary WORD; leave fields blank for the original values. |
| **Bottom status** | Indicates the number of locally modified cards and whether changes have been applied anywhere. |

**Example shown:** The selected **Human Guard Tower** (original group **096**) has two commands: **Upgrade into Human Guard Tower** and **Upgrade into Human Cannon Tower**, shown in slots 0 and 1. The right-hand library is ready to supply additional verified buttons. The asterisk in **Unsaved project** indicates that staged changes are not yet saved.

> **Important:** Copying a spell, training or upgrade button does **not** grant that capability to another unit. Research, player ownership, unit type, mana, targets, production conditions and other engine rules still apply. Test experimental changes offline.

## Install

Download the latest asset-free Windows ZIP from the [Releases page](https://github.com/WC2Wilson/war2-command-card-builder/releases), extract, then run **Run_Card_Editor.bat**. Or clone the repository and run **Card_Editor/Run_Card_Editor.bat**. The included Card Editor is an offline Windows Forms executable: it stages and validates version 2 War2CardMod JSON projects. It never attaches to a game by itself.

## Automatically loads original artwork from your installed game

No standalone Warcraft II art atlases, sprites or other game assets are bundled with the editor or release. The user-provided screenshot above is documentation only and is not used as an asset by the program. The editor detects an installed Warcraft II Remastered x86 directory and reads the **original game files** Data/Art/classic/HUD/Portrait-face.png and Portrait-face.json. Using the game's own metadata, it crops 196 classic Forest icon frames, 46x38 pixels, in memory. Original game resources are read-only. Comparison against our previously verified atlas matched all 342,608 source pixels exactly.

Standard Windows Program Files installations and portable game folders are detected automatically. For a custom location, set the environment variable **WAR2_REMASTER_DIR** to the game's install directory (with or without x86). Without the game, the editor still works with button IDs and text; only art previews are absent.

## Legacy card editing

The included original 1.0.2.2818 research catalog contains 120 original group descriptors, 665 original button references, 369 distinct 24-byte original records, 60 canonical cards and 56 editable card types compatible with the preserved runtime. Four additional original cards are inspection-only because the runtime does not support their symbols.

The editor displays original native click callbacks, primary visibility and secondary predicates, 18 actual spells with mana requirements, and the correct record fields: **graphical icon ID at byte offset +2** and **text resource ID at +18**. Original game command slots 0–8 are confirmed; historical schema slots 9–15 are marked experimental.

Available operations include add, delete, replace, reorder, move-slot, advanced overrides, source library search, full-card project save/load, and Generic Train IDs 0–57 / Construct IDs 58–104. An added button does not bypass research, mana, unit-capability, target or producer restrictions.

## The separate, unchanged Card Runtime

**Card_Editor/War2CardRuntime.exe is the original 1.3.0 executable, preserved byte-for-byte, not rebuilt or live-tested in this update.** To apply a saved version-2 card project, start a supported Warcraft II Remastered x86 offline match, open the separate runtime, load and Validate the profile, then explicitly use Attach + Apply. Reselect the unit to refresh the card, and choose Restore Originals after testing. Multiplayer synchronization is not guaranteed.

## Files and builds

- **Card_Editor/War2CardEditor.exe** — new compiled Windows x86 Card Editor 1.5.1, no game art.
- **Card_Editor/src/War2CardEditor.cs** — complete editor implementation.
- **Card_Editor/War2CardRuntime.exe** — unchanged v1.3 runtime.
- **Card_Editor/data/native_cards_2818.json** — extracted source-verified button catalog, no art.
- **Card_Editor/data/original_665_manifest.csv** — exact native source reference metadata.
- **Card_Editor/War2CardMod.schema.json** — legacy v2 project schema.
- **Card_Editor/Build_Card_Editor.bat** — rebuild from source with the Windows .NET Framework C# compiler.
- **Card_Editor/Verify_Card_Editor.bat** — source, saved v2 project, compiled executable and actual WinForms GUI tests (including a no-art mode).
- **Card_Editor/README.html** — illustrated usage instructions (text only; does not embed game art).

The GitHub Actions workflow rebuilds the Windows EXE and publishes an asset-free release ZIP. The installed game EXE/assets are not uploaded or modified.

## Preserved older Python command-card builder

The repository also still contains the previous live process-memory editing tool, **war2_command_card_builder.py** and **war2_backend.py**. Start it with **Run_Legacy_Command_Card_Builder.bat**. Its extra drag/drop, undo/redo and live runtime features have not been removed. The repository's original launcher now opens the source-verified offline editor as the default.

## Remastered executable fingerprint

Warcraft II Remastered x86 1.0.2.2818 SHA256: 1a396a77b123bbae46c6a2d92adc2ec6714134c24023ed8218f7a160a80ec162.

Game icon detection tolerates other installed versions with the same original Classic frame geometry; the separate older runtime still enforces its own supported-build checks.