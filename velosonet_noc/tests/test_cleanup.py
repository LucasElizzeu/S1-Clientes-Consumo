import os, time
from velosonet.cleanup import purge_old_files

def _file(path, age_min):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")
    t = time.time() - age_min * 60
    os.utime(path, (t, t))
    return path

def test_purge_only_old_targets(tmp_path):
    old_png = _file(tmp_path / "data/reports/20260101_2000.png", 6)
    old_link = _file(tmp_path / "data/reports/20260101_2000_tefe.png", 10)
    old_raw = _file(tmp_path / "data/raw/20260101_200000_bbu1_S1INTERFACE.txt", 6)
    new_png = _file(tmp_path / "data/reports/20260101_2100.png", 1)
    sample = _file(tmp_path / "data/samples/bbu1_DSP.txt", 60)          # fora do alvo
    sim = _file(tmp_path / "data/simulation/simulacao.png", 60)        # fora do alvo
    db = _file(tmp_path / "data/history.sqlite", 60)                   # fora do alvo

    assert purge_old_files(5, root=tmp_path) == 3
    assert not (old_png.exists() or old_link.exists() or old_raw.exists())
    assert new_png.exists() and sample.exists() and sim.exists() and db.exists()

def test_purge_missing_folders(tmp_path):
    assert purge_old_files(5, root=tmp_path) == 0
