from pathlib import Path
import ast, json, sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import war2_backend as backend


def test_record_layout():
    assert len(backend.FIELD_LAYOUT) == 10
    assert max(info["offset"] + info["size"] for info in backend.FIELD_INFO.values()) == 24


def test_mapping_and_reference():
    mapping = json.loads((ROOT / "War2_Remaster_Command_Cards_Final.json").read_text(encoding="utf-8"))
    reference = json.loads((ROOT / "War2_Card_Reference.json").read_text(encoding="utf-8"))
    db = backend.CardDatabase(ROOT / "War2_Remaster_Command_Cards_Final.json", ROOT / "War2_Card_Reference.json")
    assert mapping.get("button_mappings")
    assert reference.get("arrays")
    assert len(db.effective) >= 50
    assert len(db.all_unique_rvas()) >= 100


def test_builder_is_v34_and_runtime_only():
    text = (ROOT / "war2_command_card_builder.py").read_text(encoding="utf-8")
    ast.parse(text)
    assert "Command Card Builder v3.4" in text
    assert "VirtualAllocEx" in text
    assert "PRODUCER_MISMATCH_BRANCH_RVA" in text
    assert "pefile" not in text
