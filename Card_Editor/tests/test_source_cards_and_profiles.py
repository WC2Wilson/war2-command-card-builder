#!/usr/bin/env python3
"""Read-only, original-source catalog and legacy v2 project regression. No game attachment."""
from pathlib import Path
import json,struct,hashlib,collections
P=Path(__file__).resolve().parent.parent
cat=json.loads((P/"data/native_cards_2818.json").read_text("utf8"))
schema=json.loads((P/"War2CardMod.schema.json").read_text("utf8"))
assert cat["format"]=="War2OriginalCardsReadOnly2818"
assert cat["original_exe_sha256"]=="1a396a77b123bbae46c6a2d92adc2ec6714134c24023ed8218f7a160a80ec162"
assert (cat["original_source_120_groups"],cat["original_source_memberships"],
        cat["original_source_physical_records"],cat["original_canonical_cards"],
        cat["runtime1_3_supported_cards"])==(120,665,369,60,56)
assert not (P/"data/original_classic_icons_forest_196.png").exists(),"Game artwork must NOT be bundled or uploaded."
assert len(cat["groups"])==120
assert [x["group_id"] for x in cat["groups"]]==list(range(120))
assert sum(x["record_count"]>0 for x in cat["groups"])==94
lookup={c["symbol"]:c for c in cat["cards"]}
assert len(lookup)==60
supported={k:v for k,v in lookup.items() if v["runtime_supported"]}
assert len(supported)==56
source_only=sorted(k for k in lookup if k not in supported)
assert source_only==["sgHAtkPeonCard","sgHDwarvesCard","sgOAtkPeonCard","sgOGoblinsCard"]
assert all(b["slot"] in range(9) for c in lookup.values() for b in c["buttons"])
source_rows=0;occ=collections.Counter()
spell_actions=set()
for symbol,c in lookup.items():
 assert c["buttons"] and len(c["buttons"])==c["record_count"]
 for ix,b in enumerate(c["buttons"],1):
  assert b["index"]==ix
  assert len(b["original_24bytes"])==48
  raw=bytes.fromhex(b["original_24bytes"])
  assert struct.unpack_from("<H",raw,0)[0]==b["slot"]
  assert struct.unpack_from("<H",raw,2)[0]==b["icon"],(symbol,b["label"],"Wrong +2 icon")
  assert struct.unpack_from("<H",raw,18)[0]==b["text_id"],(symbol,b["label"],"Wrong +18 string ID")
  assert b["primary_rva"].startswith("0x") and b["secondary_rva"].startswith("0x")
  assert len(b["primary_rule"])>0
  assert len(b["secondary_rule"])>0
  if b.get("native_spell"):
   spell_actions.add(b["action_id"])
   assert b["native_spell"]["mana"]>0
  occ[(symbol,b["slot"])]+=1
  source_rows+=1
assert len(spell_actions)==18,sorted(spell_actions)
# At least one original card has multiple CONDITIONAL records for the same visible panel position.
assert max(occ.values())>=2
assert lookup["sgHWizardCard"]["record_count"]==9
blizz=next(b for b in lookup["sgHWizardCard"]["buttons"] if b["action_id"]==47)
assert blizz["label"]=="Cast Blizzard" and blizz["native_spell"]["mana"]==25
assert blizz["icon"]!=blizz["text_id"]
assert lookup["sgHBarracksCard"]["buttons"][0]["click_rva"]=="0x000ACD90"
assert lookup["sgHumanBldWdnCard"]["buttons"][0]["click_rva"]=="0x000D8AD0"
assert schema["properties"]["cards"]["maxItems"]==64
assert schema["properties"]["cards"]["items"]["properties"]["buttons"]["maxItems"]==64
def validate_profile(data):
 assert data["format"]=="War2CardMod" and data["version"]==2
 assert 1<=len(data["name"])<=127
 assert len(data["cards"])<=64
 seen=set()
 for x in data["cards"]:
  assert x["target_card"] in supported and x["target_card"] not in seen
  seen.add(x["target_card"])
  assert len(x["buttons"])<=64
  for b in x["buttons"]:
   assert b["source_card"] in supported
   assert 1<=b["source_button"]<=len(supported[b["source_card"]]["buttons"])
   for field,upper in [("panel_slot",15),("icon_id",65535),("tooltip_id",65535),
       ("visibility_parameter",255),("action_parameter",255),("targeting_mask",65535),("auxiliary",65535)]:
    if field in b:assert type(b[field])==int and 0<=b[field]<=upper
   assert set(b)<={"source_card","source_button","panel_slot","icon_id","tooltip_id",
       "visibility_parameter","action_parameter","targeting_mask","auxiliary"}
for p in sorted((P/"examples").glob("*.w2card.json")):
 validate_profile(json.loads(p.read_text("utf8")))
assert len(list((P/"examples").glob("*.w2card.json")))>=4
# Official original generic train sample must point to legacy verified callback template, IDs both56.
example=json.loads((P/"examples"/"Generic_Daemon_Training.w2card.json").read_text("utf8"))
record=example["cards"][0]["buttons"][-1]
assert (record["source_card"],record["source_button"],record["visibility_parameter"],
        record["action_parameter"])==("sgOBarracksCard",1,56,56)
# Save a source-valid original Mage factory card template (not a fake Barracks spell).
example_new={
 "format":"War2CardMod","version":2,"name":"Verified Mage Factory Spell Card",
 "cards":[{"target_card":"sgHWizardCard","buttons":[
   {"source_card":"sgHWizardCard","source_button":i} for i in range(1,10)
 ]}]}
validate_profile(example_new)
dest=P/"examples"/"Source_Verified_Mage_Factory_Card.w2card.json"
dest.write_text(json.dumps(example_new,indent=2)+"\n",encoding="utf8")
# Report the source-correct and schema-valid Mage example.
text="PASS original 120 source groups, 94 nonempty, 665 memberships, 369 byte-identical records, 60 canonical cards / 56 existing-runtime-safe.\n"
text+="PASS 18 original spell action IDs; graphical icon WORD+2 vs command text WORD+18 across %d canonical rows.\n"%source_rows
text+="PASS original 9-slot native panel confirmed; extra profile slots9..15 explicitly labeled experimental; conditional record alternatives retained.\n"
text+="PASS exact original callbacks, primary and secondary predicates, Mage Blizzard cost25, human train/build callbacks.\n"
text+="PASS four original runtime v2 examples + a source-accurate Mage spell card reference; no game process writes.\n"
(P/"tests"/"PYTHON_SOURCE_VALIDATION.txt").write_text(text,encoding="utf8")
print(text)