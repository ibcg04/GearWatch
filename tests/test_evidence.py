"""La evidencia de matching de v0.5 existe y tiene un formato válido (D13, tarea 10)."""
import json
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parent.parent / "docs" / "evidence" / "v0.5-matching.json"


def test_evidence_has_a_valid_structure():
    data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    assert {"date", "sources", "merges", "false_negatives", "conflicts"} <= set(data)
    for info in data["sources"].values():
        assert 0 <= info["with_match_key"] <= info["products"]
        assert isinstance(info["brands"], list)
    for merge in data["merges"]:
        assert set(merge) >= {"match_key", "product_ids", "verdict", "applied"}
        assert merge["verdict"] in ("correct", "false_positive")
        assert isinstance(merge["applied"], bool) and len(merge["product_ids"]) >= 2
    for fn in data["false_negatives"]:
        assert isinstance(fn["names"], list) and len(fn["names"]) >= 2


def test_no_false_positive_was_applied():
    data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    assert not [m for m in data["merges"] if m["verdict"] == "false_positive" and m["applied"]]
