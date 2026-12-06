"""Rotina C: apaga relatórios PNG, prints de links e respostas MML brutas depois de alguns minutos."""
from __future__ import annotations
import logging, time
from pathlib import Path
from .config import ROOT

log = logging.getLogger(__name__)

# (pasta, padrão) — só estes arquivos são apagados; data/samples, data/simulation e o SQLite ficam
TARGETS = ((Path("data/reports"), "*.png"), (Path("data/raw"), "*.txt"))

def purge_old_files(max_age_min: float, root: Path = ROOT, now: float | None = None) -> int:
    """Apaga os arquivos de TARGETS modificados há mais de max_age_min minutos. Retorna quantos apagou."""
    limit = (now or time.time()) - max_age_min * 60
    removed = 0
    for folder, pattern in TARGETS:
        for f in (root / folder).glob(pattern):
            try:
                if f.is_file() and f.stat().st_mtime < limit:
                    f.unlink(); removed += 1
            except OSError as e:
                log.warning("limpeza: não apagou %s (%s)", f.name, e)
    if removed:
        log.info("limpeza: %d arquivo(s) com mais de %s min apagado(s)", removed, max_age_min)
    return removed
