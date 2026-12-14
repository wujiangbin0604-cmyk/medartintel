from deploy.ubuntu22.build_release import selected_files, ROOT


def test_release_keeps_licenses_without_private_runtime():
    files = {p.relative_to(ROOT).as_posix() for p in selected_files()}
    assert not any(p.startswith("web/runtime/") for p in files)
    assert not any(".env" == p.rsplit("/", 1)[-1] for p in files)
    assert any(p.startswith("docs/third_party/npm/@babel/runtime/") for p in files)
    assert "research_extensions/rebuild_development.py" in files
