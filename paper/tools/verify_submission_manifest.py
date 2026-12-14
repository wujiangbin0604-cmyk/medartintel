"""Verify the current submission identity against the recorded native Word audit."""
from pathlib import Path
import hashlib, json, re, zipfile
import xml.etree.ElementTree as ET
ROOT = Path(__file__).resolve().parents[2]
def verify():
    manifest = json.loads((ROOT / "paper/SUBMISSION_MANIFEST.json").read_text(encoding="utf-8"))
    native = json.loads((ROOT / "docs/final_submission/NATIVE_PAPER_VALIDATION.json").read_text(encoding="utf-8"))
    for relative, expected in manifest["sha256"].items():
        file = (ROOT / relative).resolve()
        assert file.is_relative_to(ROOT) and file.is_file(), relative
        with file.open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == expected, relative
        assert native["sha256"][file.name] == expected, "Native audit is stale: " + relative
    with zipfile.ZipFile(ROOT / manifest["word_path"]) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
    ns = {"w":"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
          "m":"http://schemas.openxmlformats.org/officeDocument/2006/math",
          "a":"http://schemas.openxmlformats.org/drawingml/2006/main"}
    assert len(document.findall(".//w:tbl", ns)) == manifest["table_count"]
    assert len(document.findall(".//m:oMath", ns)) == manifest["equation_count"]
    md = (ROOT / manifest["markdown_path"]).read_text(encoding="utf-8")
    images = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", md)
    assert len(images) == manifest["figure_count"]
    for image in images:
        assert (ROOT / manifest["markdown_path"]).parent.joinpath(image).resolve().is_file(), image
    assert native["status"] == "PASS" and native["page_count"] == manifest["page_count"]
    for key in ("all_body_paragraphs_pdf", "all_table_cells_pdf", "all_markdown_paragraphs_word",
                "figures_byte_identical", "native_equations_unchanged", "all_figure_table_references"):
        assert native[key], key
    return {"status":"PASS","version":manifest["active_submission_version"],
            "pages":manifest["page_count"],"figures":manifest["figure_count"],
            "tables":manifest["table_count"],"equations":manifest["equation_count"],
            "references":manifest["reference_count"],
            "scope":"Byte identity and OOXML counts; full PDF/visual audit is recorded, not re-rendered by this command."}
if __name__ == "__main__":
    print(json.dumps(verify(), ensure_ascii=False, indent=2))
