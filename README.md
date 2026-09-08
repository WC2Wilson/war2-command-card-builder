# Warcraft II Remastered Command Card Builder v3.4

Editable-source runtime command-card editor for Warcraft II Remastered x86. This repository uses the newest saved Builder branch, **v3.4**, rather than the older fixed-row Card Editor or Command Card Studio v2.

## What it does

Builder v3.4 edits command cards in the **running game**. It locates the live card-descriptor table, allocates a new runtime array for an edited card, writes the complete staged card, and redirects only that card descriptor to the new array. The Warcraft II executable on disk is not modified.

Major features include:

- true add and delete of button records;
- drag-and-drop panel placement and record reordering;
- duplicate, cut, copy and paste for one or many buttons;
- copy/paste an entire card;
- multiple conditional records in the same panel slot;
- complete editing of every field in the 24-byte command-button record;
- multi-card project save/load;
- individual card JSON import/export;
- undo/redo;
- apply one card or all dirty cards;
- restore the factory descriptor for one card or all cards;
- independent runtime cards even when two native card IDs originally shared a static array;
- optional runtime unit-producer compatibility for cross-training experiments;
- v3.4 bounded descriptor discovery, background attach progress and apply-time crash guards.

## Requirements

- Windows
- Python 3.10 or newer
- Warcraft II Remastered x86
- A supported game build matching the included runtime mapping
- Administrator rights may be required for process-memory access

No external Python packages are required.

## Start

1. Start Warcraft II Remastered.
2. Enter a match so the gameplay/card state is initialized.
3. Double-click `Run_Command_Card_Builder.bat`, or run `py -3 war2_command_card_builder.py`.
4. Click **Attach**.
5. Wait for v3.4 to locate and capture the live card descriptors.
6. Pick a card in the left pane and edit its staged records.

## Editing a card

The card workspace is staged in the editor until you apply it. You can add confirmed buttons from the searchable library, duplicate records, delete them completely, reorder them, and move them between panel slots 0 through 8. Every 24-byte field remains editable for advanced work.

When several conditional records occupy the same panel slot, their record order can affect which button appears. v3.4 preserves that ordering and validates dangerous duplicate-slot cases before applying.

## Applying changes

Use **Apply Current Card** for the selected card or the all-dirty apply command for a project. Builder allocates an array sized for the exact staged record count, writes it into the running process, and changes the live descriptor count/pointer.

After applying, select another object in Warcraft II and then reselect the edited unit/building to force the command card to redraw.

## Cross-training compatibility

The Builder contains the verified runtime producer-validation compatibility switch used for experiments such as a Human producer training an Orc unit or vice versa. It changes the running process only and is restored by **Restore All Factory Cards** or by exiting Warcraft II.

The compatibility switch is specific to unit-production validation. Upgrade, research and spell systems can have separate rules.

## Restore

Use **Restore Factory Card** to restore one card, or **Restore All Factory Cards** to restore all captured factory descriptors and the strict producer validation behavior. Exiting Warcraft II also discards the runtime changes.

Do not free or externally overwrite a runtime array while a live card descriptor still points to it.

## Project files

Project save/load stores the staged card definitions so a set of edits can be reopened later. Individual card JSON import/export is useful for sharing a single card definition without replacing a whole project.

## Repository files

- `war2_command_card_builder.py` — v3.4 application and runtime card allocator.
- `war2_backend.py` — shared process-memory/card-database layer used by the Builder.
- `War2_Remaster_Command_Cards_Final.json` — confirmed Remastered card mapping used by the runtime editor.
- `War2_Card_Reference.json` — command-button reference catalog used by the searchable library.
- `Run_Command_Card_Builder.bat` — Windows launcher.
- `tests/test_source.py` — portable source/data checks.

## Multiplayer

Runtime command-card changes are **not marked multiplayer-safe**. Simulation-changing runtime edits should be treated as experimental unless all peers are deliberately using an identical, verified setup.

## Distribution

This repository contains editor source and mapping/reference data only. It does not contain Warcraft II executables or game artwork/audio.
