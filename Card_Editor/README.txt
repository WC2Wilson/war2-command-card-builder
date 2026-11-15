WARCRAFT II CARD EDITOR — SOURCE VERIFIED 1.5.1
==================================================
Install:  Extract ZIP anywhere on Windows.
Launch:   Double-click Run_Card_Editor.bat  (or War2CardEditor.exe)
Test:     Double-click Verify_Card_Editor.bat
Rebuild:  Double-click Build_Card_Editor.bat

WHAT WAS ACTUALLY UPDATED
The standalone editor executable War2CardEditor.exe was rebuilt from supplied C#
WinForms source. It imports a cryptographically verified catalog extracted from
the installed Warcraft II Remastered x86 1.0.2.2818 game executable.
The existing Card Runtime 1.3.0 is preserved unchanged in this package.
The original 1.3.0 editor is preserved as War2CardEditor_1.3_Original_Backup.exe.

SOURCE PROOF
- 120 original command group descriptors (110 unit/building types + 10 menus).
- 665 original button/group references, 369 distinct physical 24-byte records.
- 60 distinct canonical source card definitions.
- The old Card Runtime 1.3.0 only recognizes 56 of the source card names.
  Four additional source-only cards are displayed but CANNOT be exported.
- Graphical icon WORD lives at offset +2, not the command text ID.
- Command text / resource WORD lives at offset +18.
- Shows original click callback RVA, visibility primary gate, and secondary predicate.
- Describes all original 18 actual spell source actions and original mana costs.
- Original game displays 9 verified command slots (0-8).
  Schema slots 9-15 are legacy extension fields, NOT verified visually supported.

EDITOR FEATURES
- Resizable full-window GUI with 196 Classic icon images loaded DIRECTLY from
  the installed Warcraft II Remastered; no artwork bundled or uploaded.
  unit/building picker, original card records,
  source button library, live 4x4 layout inspector (only 0-8 are stock), and
  callback/visibility/tooltips detail.
- New, Open, Save, Save As, Validate, reset one card, append, replace, delete,
  reorder, move a button to a slot, and explicit advanced field overrides.
- Conditional variants occupying one game slot remain in native evaluation order.
- Generic Train Unit by ID (0-57) or Construct Building by ID (58-104)
  uses a verified original callback template; engine prerequisites still apply.
- Saves the EXISTING War2CardMod version-2 .w2card.json project format.
- Save makes .bak backups and performs profile validity checks before writing.

IMPORTANT: VISIBLE IS NOT THE SAME AS USABLE
A copied spell/card button is not proof that an actor can cast it. Native owner,
unit type flags, technology, mana, target, placement, production and effect pool
rules still apply. A research button may be conditional, and a different unit
or producer may reject a copied action. Cross-race/generic use is experimental.

RUNTIME AND SAFETY
War2CardEditor.exe itself does not connect to or edit Warcraft II processes.
The preserved War2CardRuntime.exe is a SEPARATE application. It will only modify
an ALREADY RUNNING supported game when you explicitly use Attach + Apply there.
Prefer offline testing first, validate your project, and Restore Originals
inside Card Runtime when finished. Multiplayer requires synchronized clients.
Original game EXE/resources/maps, and the installed game were NOT modified.
No live runtime application test was performed during this rebuild.

Compatibility target of source catalog: Remastered x86 1.0.2.2818
SHA256 original EXE:
1a396a77b123bbae46c6a2d92adc2ec6714134c24023ed8218f7a160a80ec162

ADVANCED
src\War2CardEditor.cs — complete C# WinForms editor source
tools\generate_original_card_catalog.py — original exe SHA + all record byte proof
data\native_cards_2818.json — source-backed canonical cards and native predicates
data\original_classic_icons_forest_196.png — pixel-verified original forest icon frames
tests\ — read-only compiler, GUI and profile regression reports

For old version-1 profile import, use the preserved original 1.3 editor backup,
save a version-2 profile, and then open it in the new editor.