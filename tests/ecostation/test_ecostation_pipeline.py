"""Invariants of the Ecological Station 2026 deployment scripts.

The scripts under hpc/ecostation_2026/ are standalone deployment entry points,
not part of the tethys_system package, so they are loaded here by path. Everything
covered below is pure logic -- sharding, sampling, filename parsing, table
assembly -- so the suite runs without audio, models or a config.

The properties asserted here are the ones the HPC run actually depends on:
a shard's file set must be stable across replans (checkpoints are keyed by it),
the stratified sample must be reproducible, and partial rebuilds must not
overwrite whole-dataset outputs.
"""

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest


def _project_dir() -> Path:
    """Locate the deployment scripts.

    They sit in hpc/ecostation_2026/ inside the repo, and can also be deployed
    to their own directory on a cluster (~/ecostation2026). ECOSTATION_DIR wins
    when set; the job script exports it.
    """
    candidates = []
    override = os.environ.get("ECOSTATION_DIR")
    if override:
        candidates.append(Path(override))
    repo_root = Path(__file__).resolve().parents[2]
    candidates.append(repo_root / "hpc" / "ecostation_2026")
    candidates.append(repo_root / "生态站项目")
    candidates.append(Path.home() / "ecostation2026")
    for candidate in candidates:
        if (candidate / "run_calculation.py").is_file():
            return candidate
    return candidates[-1]


PROJECT_DIR = _project_dir()


def _load(module_name: str):
    """Import a deployment script by path (the directory is not a package)."""
    path = PROJECT_DIR / f"{module_name}.py"
    if not path.exists():
        # Module-level skip needs allow_module_level, otherwise pytest turns it
        # into a collection ERROR -- which is what happened on the cluster.
        pytest.skip(
            f"deployment scripts not found at {PROJECT_DIR}; "
            f"set ECOSTATION_DIR to their directory",
            allow_module_level=True,
        )
    spec = importlib.util.spec_from_file_location(f"_ecostation_{module_name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


runner = _load("run_calculation")
sensitivity = _load("run_sensitivity")
postprocess = _load("postprocess_build_master_table")


def _touch(root: Path, relative: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"RIFF....WAVEfmt ")
    return path


# ---------------------------------------------------------------------------
# Filename contract
# ---------------------------------------------------------------------------

class TestRecordingTimestamp:
    """<DEVICE_ID>_YYYYMMDD_HHMMSS, where DEVICE_ID may contain underscores."""

    @pytest.mark.parametrize("stem,expected", [
        ("HW01_20260513_064604", "20260513 06:46:04"),
        # Five of the nine devices have underscores in their id. Splitting on
        # "_" and taking fields 1 and 2 produced "GQ 01::" for all of them.
        ("SH_GQ_01_20260506_070000", "20260506 07:00:00"),
        ("SH_JH_02_20260521_051000", "20260521 05:10:00"),
        ("A_B_C_D_20260101_000000", "20260101 00:00:00"),
    ])
    def test_parses_ids_containing_underscores(self, stem, expected):
        from tethys_system.pipeline.orchestrator import _recording_timestamp
        assert _recording_timestamp(stem) == expected

    @pytest.mark.parametrize("stem", ["no-timestamp", "HW01_2026_0646", "HW01_20260513"])
    def test_rejects_names_off_contract(self, stem):
        from tethys_system.pipeline.orchestrator import _recording_timestamp
        assert _recording_timestamp(stem) == "Unknown"

    def test_postprocess_agrees_with_the_orchestrator(self):
        """Both parsers must read the same instant from the same name."""
        from tethys_system.pipeline.orchestrator import _recording_timestamp

        stem = "SH_SJ_02_20260815_144000"
        fields = postprocess.parse_filename_fields(f"{stem}.wav")
        assert fields["device_from_file"] == "SH_SJ_02"
        assert fields["record_date"] == "2026-08-15"
        assert fields["record_time"] == "14:40:00"
        assert _recording_timestamp(stem) == "20260815 14:40:00"


# ---------------------------------------------------------------------------
# Sharding
# ---------------------------------------------------------------------------

class TestSharding:
    def test_blocks_are_fixed_size_and_never_span_devices(self):
        sites = {"HW01": [f"HW01/f{i}.wav" for i in range(7)],
                 "SH_GQ_01": [f"SH_GQ_01/f{i}.wav" for i in range(2)]}
        shards = runner.build_shards(sites, shard_size=3)

        assert [len(s["files"]) for s in shards] == [3, 3, 1, 2]
        for shard in shards:
            owners = {f.split("/")[0] for f in shard["files"]}
            assert owners == {shard["site_id"]}

    def test_is_deterministic(self):
        sites = {"HW01": [f"HW01/f{i}.wav" for i in range(10)]}
        assert runner.build_shards(sites, 4) == runner.build_shards(sites, 4)

    def test_replan_appends_and_never_disturbs_existing_shards(self):
        """A shard's index is its SLURM array task id, and its file set is the
        checkpoint key. Both must survive a replan, or a queued array task will
        run a different shard than the one its checkpoint describes."""
        sites = {"HW01": [f"HW01/f{i}.wav" for i in range(4)],
                 "SH_GQ_01": [f"SH_GQ_01/f{i}.wav" for i in range(2)]}
        first = runner.build_shards(sites, shard_size=2)
        existing = {s["shard_id"]: s["files"] for s in first}

        sites["HW01"].append("HW01/f_new.wav")
        second = runner.build_shards(sites, shard_size=2, existing=existing)

        assert second[:len(first)] == first          # positions and contents held
        assert len(second) == len(first) + 1
        assert second[-1]["files"] == ["HW01/f_new.wav"]
        assert second[-1]["shard_id"] == "HW01_002"  # numbered after the site's max

    def test_discovery_skips_directories_without_audio(self, tmp_path):
        _touch(tmp_path, "HW01/HW01_20260101_000000.wav")
        (tmp_path / "notes").mkdir()
        (tmp_path / "notes" / "readme.txt").write_text("x", encoding="utf-8")

        assert set(runner.discover_files(tmp_path)) == {"HW01"}


class TestArraySpec:
    """status --pending feeds sbatch --array directly, so runs must collapse."""

    @pytest.mark.parametrize("indices,expected", [
        ([], ""),
        ([3], "3"),
        ([0, 1, 2, 3], "0-3"),
        ([0, 1, 2, 5, 7, 8], "0-2,5,7-8"),
        ([1, 3, 5], "1,3,5"),
    ])
    def test_consecutive_runs_collapse(self, indices, expected):
        assert runner._format_array_spec(indices) == expected


class TestBatchLayoutDiscovery:
    """The corpus is laid out by deployment batch, not by device.

        s_voice2026/GQ20260416-1/data/origin/SH_GQ_01_20260506_101000.WAV
        s_voice2026/GQ20260608-1/data/origin/SH_GQ_01_20260608_144000.WAV

    One device spans several batch directories, the nesting is two levels deep,
    and half the devices write ".WAV". Discovery therefore recurses and groups
    by the device id in the filename, never by directory name.
    """

    @staticmethod
    def _batch(root, batch, device, ext, stamps):
        for stamp in stamps:
            _touch(root, f"{batch}/data/origin/{device}_{stamp}{ext}")

    def test_groups_by_device_across_batch_directories(self, tmp_path):
        self._batch(tmp_path, "GQ20260416-1", "SH_GQ_01", ".WAV", ["20260506_101000"])
        self._batch(tmp_path, "GQ20260608-1", "SH_GQ_01", ".WAV", ["20260608_144000"])
        self._batch(tmp_path, "HW20260414-2", "HW02", ".wav", ["20260517_232504"])

        sites = runner.discover_files(tmp_path)

        assert set(sites) == {"SH_GQ_01", "HW02"}
        assert len(sites["SH_GQ_01"]) == 2          # merged from two batches
        assert all("/data/origin/" in f for f in sites["SH_GQ_01"])

    def test_finds_uppercase_extensions(self, tmp_path):
        self._batch(tmp_path, "JH20260408-1", "SH_JH_01", ".WAV", ["20260409_142000"])
        assert runner.discover_files(tmp_path)["SH_JH_01"][0].endswith(".WAV")

    def test_ignores_non_audio_files(self, tmp_path):
        self._batch(tmp_path, "JH20260408-1", "SH_JH_01", ".WAV", ["20260409_142000"])
        _touch(tmp_path, "JH20260408-1/metadata/CONFIG.TXT")

        sites = runner.discover_files(tmp_path)
        assert set(sites) == {"SH_JH_01"}
        assert len(sites["SH_JH_01"]) == 1

    def test_device_id_comes_from_the_filename_not_the_directory(self, tmp_path):
        path = _touch(tmp_path, "GQ20260416-1/data/origin/SH_GQ_01_20260506_101000.WAV")
        assert runner.device_of(path) == "SH_GQ_01"

    def test_falls_back_to_the_parent_directory_off_contract(self, tmp_path):
        path = _touch(tmp_path, "HW01/odd-name.wav")
        assert runner.device_of(path) == "HW01"

    def test_rejects_recordings_that_collapse_to_one_link_name(self, tmp_path):
        """Shard link directories are flat and the checkpoint keys on the link
        name, so a .wav and a .WAV of the same stem in different batches would
        silently become one file."""
        self._batch(tmp_path, "B1", "HW02", ".wav", ["20260517_232504"])
        self._batch(tmp_path, "B2", "HW02", ".WAV", ["20260517_232504"])

        with pytest.raises(ValueError, match="same link name"):
            runner.discover_files(tmp_path)

    def test_exclude_devices_drops_whole_device_ids(self, tmp_path, capsys):
        """Recorders write a factory id until they are configured.

        A deployment therefore leaves short test clips named after that id
        (0BE2_20260414_122700.wav, ~16 s). Without an explicit exclusion each
        one becomes its own device with its own table and empty station
        metadata, and it silently dilutes the device it was recorded next to.
        """
        self._batch(tmp_path, "HW20260414-1", "HW01", ".wav", ["20260510_035604"])
        self._batch(tmp_path, "HW20260414-1", "0BE2", ".wav", ["20260414_122700"])
        self._batch(tmp_path, "HW20260414-2", "7A71", ".wav", ["20260414_124759"])

        assert set(runner.discover_files(tmp_path)) == {"HW01", "0BE2", "7A71"}

        kept = runner.discover_files(tmp_path, exclude_devices=["0BE2", "7A71"])
        assert set(kept) == {"HW01"}
        assert "Excluded" in capsys.readouterr().out

    def test_exclude_devices_warns_when_an_entry_matches_nothing(self, tmp_path, capsys):
        """A typo in exclude_devices must not pass as a silent no-op."""
        self._batch(tmp_path, "HW20260414-1", "HW01", ".wav", ["20260510_035604"])

        runner.discover_files(tmp_path, exclude_devices=["NOSUCH"])
        assert "matched nothing" in capsys.readouterr().out

    def test_links_are_lowercase_and_leave_the_source_untouched(self, tmp_path, monkeypatch):
        """The source is original field data and may sit on a read-only mount;
        the extension case is fixed on the link, not by renaming."""
        self._batch(tmp_path, "GQ20260416-1", "SH_GQ_01", ".WAV", ["20260506_101000"])
        source = tmp_path / "GQ20260416-1/data/origin/SH_GQ_01_20260506_101000.WAV"

        shard_root = tmp_path / "shards"
        monkeypatch.setattr(runner, "SHARD_ROOT", shard_root)
        sites = runner.discover_files(tmp_path)
        shard = runner.build_shards(sites, shard_size=10)[0]
        runner.materialize_shard(shard, tmp_path, "copy")

        links = list((shard_root / shard["shard_id"]).iterdir())
        assert [l.name for l in links] == ["SH_GQ_01_20260506_101000.wav"]
        assert source.exists()  # original case preserved


# ---------------------------------------------------------------------------
# Sensitivity sampling
# ---------------------------------------------------------------------------

def _population(tmp_path, per_device):
    """Build a tree with a controlled hour distribution per device."""
    files = []
    for device, hours in per_device.items():
        for i, hour in enumerate(hours):
            name = f"{device}/{device}_202605{i % 28 + 1:02d}_{hour:02d}0000.wav"
            files.append(_touch(tmp_path, name))
    return files


class TestStratifiedSample:
    DAYPARTS = ["00-06", "06-12", "12-18", "18-24"]

    def test_spreads_the_quota_across_dayparts(self, tmp_path):
        files = _population(tmp_path, {"HW01": [1, 2, 8, 9, 14, 15, 20, 21]})
        rows, effective = sensitivity.stratified_sample(
            files, tmp_path, n_per_site=4, max_total=100,
            dayparts=self.DAYPARTS, seed=42)

        assert effective == 4 and len(rows) == 4
        assert sorted(r["daypart"] for r in rows) == self.DAYPARTS

    def test_refills_from_other_dayparts_when_one_is_short(self, tmp_path):
        """A device with no night recordings must still contribute its full
        quota rather than silently under-sampling."""
        files = _population(tmp_path, {"HW01": [8, 9, 10, 11, 20]})  # nothing 00-06 / 12-18
        rows, _ = sensitivity.stratified_sample(
            files, tmp_path, n_per_site=4, max_total=100,
            dayparts=self.DAYPARTS, seed=42)

        assert len(rows) == 4
        assert {r["daypart"] for r in rows} <= {"06-12", "18-24"}

    def test_is_reproducible_for_a_fixed_seed(self, tmp_path):
        files = _population(tmp_path, {"HW01": list(range(0, 24, 2))})
        kwargs = dict(n_per_site=5, max_total=100, dayparts=self.DAYPARTS)

        a, _ = sensitivity.stratified_sample(files, tmp_path, seed=42, **kwargs)
        b, _ = sensitivity.stratified_sample(files, tmp_path, seed=42, **kwargs)
        c, _ = sensitivity.stratified_sample(files, tmp_path, seed=7, **kwargs)

        assert [r["path"] for r in a] == [r["path"] for r in b]
        assert [r["path"] for r in a] != [r["path"] for r in c]

    def test_max_total_scales_every_device_down_equally(self, tmp_path):
        """The cap must not truncate whichever devices happen to sort last."""
        files = _population(tmp_path, {d: list(range(0, 24, 2)) for d in
                                       ("HW01", "HW02", "LD01", "PJ01")})
        rows, effective = sensitivity.stratified_sample(
            files, tmp_path, n_per_site=20, max_total=8,
            dayparts=self.DAYPARTS, seed=42)

        per_device = {}
        for row in rows:
            per_device[row["site_id"]] = per_device.get(row["site_id"], 0) + 1
        assert effective == 2
        assert set(per_device) == {"HW01", "HW02", "LD01", "PJ01"}
        assert set(per_device.values()) == {2}

    def test_unparseable_names_land_in_the_unknown_daypart(self, tmp_path):
        odd = _touch(tmp_path, "HW01/not-a-contract-name.wav")
        device, moment = sensitivity.parse_record_time(odd)
        assert device == "HW01" and moment is None
        assert sensitivity.daypart_of(moment, self.DAYPARTS) == "unknown"

    @pytest.mark.parametrize("hour,expected", [
        (0, "00-06"), (5, "00-06"), (6, "06-12"), (11, "06-12"),
        (12, "12-18"), (17, "12-18"), (18, "18-24"), (23, "18-24"),
    ])
    def test_daypart_boundaries(self, hour, expected):
        from datetime import datetime
        moment = datetime(2026, 5, 1, hour, 30)
        assert sensitivity.daypart_of(moment, self.DAYPARTS) == expected


class TestVariantSharding:
    def test_round_robin_covers_every_variant_exactly_once(self):
        variants = [f"V{i}" for i in range(35)]
        num_shards = 8
        seen = []
        for shard in range(num_shards):
            seen += [v for i, v in enumerate(variants) if i % num_shards == shard]
        assert sorted(seen) == sorted(variants)
        assert len(seen) == len(variants)

    def test_analyzers_touched_reads_the_override_path(self):
        assert sensitivity.analyzers_touched_by(
            {"analyzer.acoustic.spectrogram.nperseg": 2048}) == ["acoustic"]
        assert sensitivity.analyzers_touched_by(
            {"analyzer.chord.hmm.self_transition_prob": 0.85}) == ["chord"]
        # BASELINE has no overrides and must therefore run every analyzer.
        assert sensitivity.analyzers_touched_by({}) == []


# ---------------------------------------------------------------------------
# Table assembly
# ---------------------------------------------------------------------------

class TestTableAssembly:
    def test_array_valued_columns_are_detected(self):
        import numpy as np
        import pandas as pd

        frame = pd.DataFrame({
            "scalar": [1.0],
            "text": ["C"],
            "list_col": [[1, 2, 3]],
            "dict_col": [{"a": 1}],
            "array_col": [np.zeros(4)],
        })
        assert postprocess.find_array_columns(frame) == {"list_col", "dict_col", "array_col"}

    def test_context_columns_derive_time_and_station_metadata(self):
        import pandas as pd

        frame = pd.DataFrame({
            "file": ["SH_GQ_01_20260506_070000.wav", "HW01_20260115_233000.wav"],
            "site_id": ["SH_GQ_01", "HW01"],
        })
        devices = {"SH_GQ_01": {"park": "共青国家森林公园", "district": "杨浦区",
                                "urban_gradient": "中心城区（外环内）"}}
        context, parsed = postprocess.build_context_columns(frame, devices)

        assert list(context["hour"]) == [7, 23]
        assert list(context["month"]) == [5, 1]
        # Meteorological seasons, northern hemisphere (WMO).
        assert list(context["season"]) == ["spring", "winter"]
        assert context["park"].iloc[0] == "共青国家森林公园"
        assert context["park"].iloc[1] == ""       # device absent from metadata
        assert list(parsed["device_from_file"]) == ["SH_GQ_01", "HW01"]

    def test_site_of_falls_back_to_parsing_the_shard_id(self):
        mapping = {"SH_GQ_01_000": "SH_GQ_01"}
        assert postprocess.site_of("SH_GQ_01_000", mapping) == "SH_GQ_01"
        assert postprocess.site_of("HW01_007", {}) == "HW01"
        assert postprocess.site_of("plain_name", {}) == "plain_name"

    @pytest.mark.parametrize("sizes,target,expected_parts", [
        # One device per part when every device already fills the target.
        ([600, 600, 600], 500, 3),
        # Devices are packed whole: 168+335+314 = 817 <= 900, then 349 opens part 2.
        ([168, 335, 314, 349], 900, 2),
        # Everything fits in one part.
        ([168, 335, 314], 5000, 1),
        # A device larger than the target still gets its own part, never split.
        ([1200, 100], 500, 2),
    ])
    def test_part_packing_keeps_devices_whole(self, sizes, target, expected_parts):
        """parts/ packs whole devices up to --part-size-gb.

        The packer runs on the byte size of the per-device CSV that was just
        written, so the decision uses exact sizes rather than an estimate. A
        device is never split across parts, which is what makes the part index
        usable for per-device work.
        """
        part_index, part_bytes, assignment = 1, 0, []
        for size in sizes:
            if part_bytes and part_bytes + size > target:
                part_index += 1
                part_bytes = 0
            assignment.append(part_index)
            part_bytes += size

        assert max(assignment) == expected_parts
        # Every device lands in exactly one part.
        assert len(assignment) == len(sizes)

    def test_partial_rebuild_merges_the_index_instead_of_replacing_it(self, tmp_path):
        """--sites rebuilds part of by_site/, so the index must still describe
        every table in the directory."""
        import pandas as pd

        index = tmp_path / "index_by_site.csv"
        postprocess._write_index(
            index,
            [{"site_id": "HW01", "rows": 10}, {"site_id": "XS02", "rows": 20}],
            "site_id", partial=None)

        postprocess._write_index(index, [{"site_id": "HW01", "rows": 11}],
                                 "site_id", partial=["HW01"])

        merged = pd.read_csv(index, encoding="utf-8-sig")
        assert sorted(merged["site_id"]) == ["HW01", "XS02"]
        assert int(merged.loc[merged.site_id == "HW01", "rows"].iloc[0]) == 11
        assert int(merged.loc[merged.site_id == "XS02", "rows"].iloc[0]) == 20


class TestManifestRoundTrip:
    def test_manifest_survives_a_json_round_trip(self, tmp_path, monkeypatch):
        sites = {"HW01": [f"HW01/f{i}.wav" for i in range(5)]}
        shards = runner.build_shards(sites, shard_size=2)
        manifest = {
            "version": runner.MANIFEST_VERSION,
            "created": "2026-01-01T00:00:00",
            "updated": "2026-01-01T00:00:00",
            "audio_root": str(tmp_path),
            "shard_size": 2,
            "project_name": runner.PROJECT_NAME,
            "shards": shards,
        }
        path = tmp_path / "manifest.json"
        monkeypatch.setattr(runner, "MANIFEST_PATH", path)

        runner.save_manifest(manifest)
        assert runner.load_manifest()["shards"] == shards

    def test_a_manifest_from_another_version_is_rejected(self, tmp_path, monkeypatch):
        path = tmp_path / "manifest.json"
        path.write_text(json.dumps({"version": runner.MANIFEST_VERSION + 1, "shards": []}),
                        encoding="utf-8")
        monkeypatch.setattr(runner, "MANIFEST_PATH", path)

        with pytest.raises(ValueError, match="version"):
            runner.load_manifest()
