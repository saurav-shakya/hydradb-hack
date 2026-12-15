from bench.report import END, START, update_readme


def test_update_readme_replaces_only_the_marked_block(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text(f"# Title\n\n{START}\nold table\n{END}\n\nMore text.\n")
    assert update_readme(["| a | b |", "|---|---|"], readme)
    assert readme.read_text() == f"# Title\n\n{START}\n| a | b |\n|---|---|\n{END}\n\nMore text.\n"


def test_update_readme_leaves_a_readme_without_markers_alone(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("# Title\n")
    assert not update_readme(["x"], readme)
    assert readme.read_text() == "# Title\n"
