from pathlib import Path


def test_batch_shortcut_uses_project_relative_icon_source():
    script = Path("create_shortcut.vbs").read_text(encoding="utf-8")

    assert (
        'IconRelativePath = "tethys_desktop\\resources\\tethys_icon.ico"'
        in script
    )
    assert "IconPath = FSO.BuildPath(ScriptDir, IconRelativePath)" in script
    assert 'Shortcut.IconLocation = IconPath & ",0"' in script
    assert 'Shortcut.IconLocation = ScriptDir & "\\tethys_desktop' not in script
