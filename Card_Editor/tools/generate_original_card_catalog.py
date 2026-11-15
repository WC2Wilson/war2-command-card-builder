#!/usr/bin/env python3
"""Create immutable, read-only original card catalog for a v2-profile-compatible card editor."""
from pathlib import Path
import csv, hashlib, json, re, struct, collections, sys, os
ROOT=Path(__file__).resolve().parent.parent
RE=Path(os.environ.get("WAR2_RESEARCH_DIR",str(ROOT.parent/"War2_RE_2818"/"WHOLE_EXE")))
GAME=Path(os.environ.get("WAR2_REMASTER_DIR",os.environ.get("PROGRAMFILES(X86)",r"C:\Program Files (x86)")+r"\Warcraft II Remastered\x86"))
if GAME.is_dir() and (GAME/"x86/Warcraft II.exe").exists():GAME=GAME/"x86"
GAME=GAME/"Warcraft II.exe"
LEGACY=ROOT/"War2CardRuntime.exe"
assert GAME.is_file() and LEGACY.is_file()
exe=GAME.read_bytes()
SHA="1a396a77b123bbae46c6a2d92adc2ec6714134c24023ed8218f7a160a80ec162"
assert hashlib.sha256(exe).hexdigest()==SHA
assert hashlib.sha256(LEGACY.read_bytes()).hexdigest()=="d5016c7a04a1ba9d62c78d0c44c4a5509e12db16380b33e90a67cc8a9bb8025b"
def read_csv(name):
 with (RE/name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
raw=read_csv("UNIT_BUILDING_ALL_665_NATIVE_BUTTONS_2818.csv")
gate=read_csv("UNIT_BUILDING_ALL_665_BUTTON_DUAL_PREDICATE_MAP_2818.csv")
spl=read_csv("CASTER_18_ORIGINAL_HUMAN_ORC_SPELLS_MASK_COSTS_TECH_IDS_2818.csv")
alljson=json.loads((RE/"UNIT_BUILDING_ALL_NATIVE_BUTTONS_2818.json").read_text("utf8"))
assert alljson["group_count"]==120 and alljson["source_card_group_memberships"]==665 and alljson["unique_source_cards"]==369
assert len(raw)==len(gate)==665
# Original installed PE direct byte-range verification, not prior artifact trust.
peoff=struct.unpack_from("<I",exe,0x3C)[0]
assert exe[peoff:peoff+4]==b"PE\0\0"
section_count=struct.unpack_from("<H",exe,peoff+6)[0]
optional_size=struct.unpack_from("<H",exe,peoff+20)[0]
section_start=peoff+24+optional_size
sections=[]
for i in range(section_count):
 p=section_start+40*i
 name=exe[p:p+8].rstrip(b"\0").decode("ascii","ignore")
 virt,vrva,rawsize,rawoff=struct.unpack_from("<IIII",exe,p+8)
 sections.append((name,vrva,rawoff,rawsize))
def pe(r,n):
 for name,v,o,z in sections:
  if v<=r and r+n<=v+z:return exe[o+r-v:o+r-v+n]
 raise ValueError("RVA outside source file "+hex(r))
phys={}
for x in raw:
 r=int(x["record_rva"],16)
 expected=bytes.fromhex(x["source_24bytes"])
 assert len(expected)==24
 assert pe(r,24)==expected,("PE byte mismatch",hex(r))
 if r in phys:assert phys[r]==expected
 phys[r]=expected
assert len(phys)==369,len(phys)
# Runtime 1.3.0 whitelisted native exported semantic card keys, 56 exactly.
runtime_names=sorted(set(z.decode("ascii") for z in re.findall(rb"sg[A-Za-z0-9_]{3,64}Card",LEGACY.read_bytes())))
assert len(runtime_names)==56,len(runtime_names)
groups=alljson["groups"]
assert len(groups)==120,len(groups)
lookup={int(g["group_id"]):g for g in groups}
assert list(map(lambda g:int(g["group_id"]),groups))==list(range(120))
gates={(int(x["group_id"]),x["native_record_rva"].upper()):x for x in gate}
assert len(gates)==665,len(gates)
spells={int(x["action_id"]):{"spell":x["spell"],"mana":int(x["original_mana_word"]),
  "native_effect_rva":x["original_effect_rva"],"caster_family":x["caster_family"]} for x in spl}
assert len(spells)==18
canon=collections.defaultdict(list)
for g in groups:
 if g["record_count"]>0:
  symbol=g.get("oldsb_card_name")
  if symbol:canon[symbol].append(g)
assert len(canon)==60,len(canon)
missing=[x for x in runtime_names if x not in canon]
assert not missing,missing
cards=[]
for sym,group_options in sorted(canon.items(),key=lambda kv:min(int(g["group_id"]) for g in kv[1])):
 # Choose exact factory group whose pointer is confirmed in source. When aliases have same symbol,
 # all original pointer sets must be consistent with selected 24B records.
 group_options=sorted(group_options,key=lambda g:(not bool(g.get("pointer_name_correlated")),int(g["group_id"])))
 g=group_options[0]
 gid=int(g["group_id"])
 members=[x for x in raw if int(x["group_id"])==gid]
 assert len(members)==int(g["record_count"]),(sym,gid,len(members),g["record_count"])
 members.sort(key=lambda x:int(x["entry_index"]))
 assert [int(x["entry_index"]) for x in members]==list(range(len(members)))
 notes=[]
 if sym not in runtime_names:notes.append("SOURCE-ONLY: old Card Runtime does not recognize this semantic card; view is read-only.")
 opts={x["group_name"] for x in raw if x["source_symbol"]==sym}
 bts=[]
 for x in members:
  gatekey=(gid,x["record_rva"].upper())
  z=gates.get(gatekey)
  assert z,(sym,gid,x["record_rva"])
  slot=int(x["slot"]);icon=int(x["icon_id"]);textid=int(x["command_text_resource_id"])
  raw24=pe(int(x["record_rva"],16),24)
  assert struct.unpack_from("<H",raw24,0)[0]==slot
  assert struct.unpack_from("<H",raw24,2)[0]==icon
  assert struct.unpack_from("<H",raw24,18)[0]==textid
  assert 0<=slot<=15
  act=int(x["action_or_target_id"])
  spell=spells.get(act) if x["click_rva"]=="0x000E2B20" else None
  bts.append({
   "index":int(x["entry_index"])+1,
   "label":x["button"],
   "family":x["button_family"],
   "slot":slot,
   "icon":icon,
   "text_id":textid,
   "hotkey":x["original_shortcut_key"],
   "action_id":act,
   "original_action_parameter":raw24[17],
   "original_visibility_parameter":raw24[16],
   "original_auxiliary":struct.unpack_from("<H",raw24,22)[0],
   "original_targeting_word":struct.unpack_from("<H",raw24,20)[0],
   "record_rva":x["record_rva"],
   "original_24bytes":x["source_24bytes"],
   "click_rva":x["click_rva"],
   "primary_rva":x["eligibility_rva"],
   "secondary_rva":x["secondary_rva"],
   "primary_rule":z["primary_gate_rule"],
   "primary_rule_name":z["primary_gate_name"],
   "secondary_rule":z["secondary_gate_rule"],
   "secondary_rule_name":z["secondary_gate_name"],
   "source_confidence":x["legacy_match"],
   "native_spell":spell})
 cards.append({"symbol":sym,"name":g["name"],"source_group_id":gid,
  "source_group_va":g["record_pointer_va"],"aliases":sorted(opts),
  "runtime_supported":sym in runtime_names,
  "notes":notes,"buttons":bts,"record_count":len(bts)})
assert len(cards)==60
assert sum(c["record_count"] for c in cards)<665
supported=[c for c in cards if c["runtime_supported"]]
assert len(supported)==56
# The source contains 94 group references with button rows, but only 60 unique named underlying cards.
assert sum(1 for x in groups if int(x["record_count"])>0)==94
profile_groups=[]
for g in groups:
 profile_groups.append({"group_id":int(g["group_id"]),"name":g["name"],
  "category":g["category"],"source_symbol":g.get("oldsb_card_name") or "",
  "record_count":int(g["record_count"]),
  "source_descriptor":g["descriptor_va"],
  "runtime_supported":g.get("oldsb_card_name") in runtime_names and int(g["record_count"])>0})
catalog={"format":"War2OriginalCardsReadOnly2818",
 "schema_version":1,
 "original_exe_sha256":SHA,
 "original_runtime_1_3_sha256":hashlib.sha256(LEGACY.read_bytes()).hexdigest(),
 "original_source_120_groups":120,
 "original_source_nonempty_groups":94,
 "original_source_memberships":665,
 "original_source_physical_records":len(phys),
 "original_canonical_cards":len(cards),
 "runtime1_3_supported_cards":len(supported),
 "runtime_writes":"NOT PERMITTED FROM CATALOG; only legacy Card Runtime applies version2 profiles",
 "source_warning":"Native original source bytes, icons, text, callbacks and eligibility are verified; copied action context does not override research, actor class, mana, ownership, targets or unit/building factory rules.",
 "groups":profile_groups,"cards":cards}
(ROOT/"data"/"native_cards_2818.json").write_text(json.dumps(catalog,indent=2,ensure_ascii=False),encoding="utf8")
(rootfile:=ROOT/"data"/"original_665_manifest.csv").write_text("group_id,entry_index,source_symbol,original_record_rva,slot,icon_word_plus2,text_word_plus18,click_rva,primary_gate_rva,secondary_gate_rva,action_id\n"+"\n".join(",".join([x[k] for k in ["group_id","entry_index","source_symbol","record_rva","slot","icon_id","command_text_resource_id","click_rva","eligibility_rva","secondary_rva","action_or_target_id"]]) for x in raw)+"\n",encoding="utf8")
out={"original_exe_verified":True,"original_exe_sha256":SHA,
 "original_120_groups":120,"original_665_memberships":len(raw),
 "original_369_records":len(phys),"canonical_60_cards":len(cards),
 "runtime_1_3_56_compatible_cards":len(supported),
 "read_only_source_cards":len(cards)-len(supported),
 "original_x86_field_icon_offset":"+2","original_x86_field_text_offset":"+18",
 "source_spells_with_effect":len(spells),"catalog_sha256":hashlib.sha256((ROOT/"data"/"native_cards_2818.json").read_bytes()).hexdigest()}
(ROOT/"data"/"CATALOG_VERIFICATION.json").write_text(json.dumps(out,indent=2),encoding="utf8")
print("PASS",json.dumps(out,indent=2))
print("unsupported original card symbols",sorted(set(c["symbol"] for c in cards if not c["runtime_supported"])))