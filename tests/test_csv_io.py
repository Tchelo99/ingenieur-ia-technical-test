from atlas_assistant.csv_io import read_dicts, write_dicts


def test_spaced_csv_roundtrip(tmp_path):
    path = tmp_path / "r.csv"
    rows = [
        {"id": "1", "reponse": 'Oui ; 55 € "par jour"', "sources": "CG art. 4.4 | Avenant art. 1"},
        {"id": "2", "reponse": "Non.", "sources": ""},
    ]
    write_dicts(path, ["id", "reponse", "sources"], rows)
    text = path.read_text(encoding="utf-8-sig")
    assert text.startswith("id; reponse; sources")
    assert read_dicts(path) == rows
