from pathlib import Path

import launcher


def test_launcher_icon_path_is_project_relative():
    expected_relative_path = (
        Path("tethys_desktop") / "resources" / "tethys_icon.ico"
    )

    assert launcher.ICON_PATH == expected_relative_path
    assert not launcher.ICON_PATH.is_absolute()

    resolved_path = launcher.resolve_project_path(launcher.ICON_PATH)

    assert resolved_path == (launcher.PROJECT_ROOT / expected_relative_path).resolve()
    assert resolved_path.is_file()
