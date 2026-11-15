# Warcraft II Remastered — Source-Verified Card Editor

**New primary editor: version 1.5.1 (Windows x86).** This replaces the default launcher of the previous Python Command Card Builder v3.4; that legacy application remains in the repository and can still be launched separately.

## Install

Download the latest asset-free Windows ZIP from the [Releases page](https://github.com/WC2Wilson/war2-command-card-builder/releases), extract, then run **Run_Card_Editor.bat**. Or clone the repository and run **Card_Editor/Run_Card_Editor.bat**. The included Card Editor is an offline Windows Forms executable: it stages and validates version 2 War2CardMod JSON projects. It never attaches to a game by itself.

## Automatically loads original artwork from your installed game

No Warcraft II artwork or other Blizzard assets are bundled or uploaded. The editor detects an installed Warcraft II Remastered x86 directory and reads the **original game files** Data/Art/classic/HUD/Portrait-face.png and Portrait-face.json. Using the game's own metadata, it crops 196 classic Forest icon frames, 46x38 pixels, in memory. Original game resources are read-only. Comparison against our previously verified atlas matched all 342,608 source pixels exactly.

Standard Windows Program Files installations and portable game folders are detected automatically. For a custom location, set the environment variable **WAR2_REMASTER_DIR** to the game's install directory (with or without x86). Without the game, the editor still works with button IDs and text; only art previews are absent.

## Source-verified card editing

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

## Original source fingerprint

Warcraft II Remastered x86 1.0.2.2818 SHA256: 1a396a77b123bbae46c6a2d92adc2ec6714134c24023ed8218f7a160a80ec162.

Game icon detection tolerates other installed versions with the same original Classic frame geometry; the separate older runtime still enforces its own supported-build checks.