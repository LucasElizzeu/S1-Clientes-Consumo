# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Visão geral

Monitor NOC 4G/5G da VELOSONET em Tefé: coleta usuários 4G/5G de 6 BBUs Huawei (via interface web, comandos MML) e tráfego via API do Grafana, gera um relatório PNG local e captura screenshots de painéis de links. Todo o código vive em `velosonet_noc/`; a documentação de ativação/operação está em `velosonet_noc/README.md`.

## Comandos

Execute tudo a partir de `velosonet_noc/` (o pacote é importado como `velosonet` e `ROOT` = `velosonet_noc/`, onde ficam `.env`, `config/`, `data/` e `logs/`).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && playwright install chromium

python -m pytest                                   # todos os testes
python -m pytest tests/test_parsers.py -k vertical # um teste específico

python -m velosonet simulate        # PNG com dados fictícios, sem rede (data/simulation/)
python -m velosonet check-config    # pendências de seletores/Grafana/TLS pin por BBU
python -m velosonet once            # um ciclo da Rotina B e sai
python -m velosonet run             # serviço contínuo (Rotinas A e B)
python -m velosonet capture --bbu 1 --command "DSP S1INTERFACE"  # resposta MML bruta + trace em data/samples/trace/
python -m velosonet snapshot --bbu 1   # screenshot/HTML da tela de login
python -m velosonet tls-pin --all      # SPKI pin dos certificados autoassinados das BBUs
python -m velosonet grafana-panels     # lista painéis (id, título, unidade, queries) do dashboard
python -m velosonet.link_monitor       # só captura os painéis de links
```

Se o `pip install` tentar compilar o `cryptography` a partir do código-fonte e falhar (visto com Python 3.14 em Mac Intel), rode `pip install --only-binary=cryptography "cryptography>=42"` antes. Os testes não precisam do `playwright install chromium`.

Não há linter configurado. Deploy: `deploy/velosonet.service` (systemd, em `/opt/velosonet_noc`) e `deploy/windows_install.md` (NSSM).

## Arquitetura

Fluxo: `__main__.py` (CLI argparse) → `app.App` cria um único Chromium Playwright compartilhado, um `BbuSession` por BBU e um `GrafanaClient`, e agenda via APScheduler (timezone `America/Manaus`):

- **Rotina A** (`routine_a`, a cada `keepalive_interval_min`): keep-alive das sessões web das BBUs, que expiram após ~10 min ociosas.
- **Rotina B** (`routine_b`, cron em `app.schedule()`: **somente 20h–07h**, no minuto 0): `db.claim_slot` reserva o slot horário (`YYYY-MM-DDTHH`) no SQLite → `collector.collect_bbu` para as 6 BBUs em paralelo → `db.save_rows` → `report.render_report` (PNG em `data/reports/`) → `link_monitor.capture_link_reports` (screenshots dos painéis de links Tefé/Tabatinga).
- **Rotina C** (`routine_c`, a cada `cleanup_interval_min`): `cleanup.purge_old_files` apaga os `*.png` de `data/reports/` e os `*.txt` de `data/raw/` com mais de `cleanup_max_age_min` (padrão 5 min). Só roda no `run`; `once` e `simulate` não limpam. `data/samples/`, `data/simulation/` e o SQLite nunca são tocados.

Pontos que atravessam vários arquivos:

- **Sessão BBU** (`bbu_session.py`): fluxo login → "Yes" → menu MML → comando → Assist → Exec → leitura do texto de todos os frames, recortado por `slice_response` (marcador `%%CMD:;%%` até `--- END`). Um `asyncio.Lock` por BBU impede keep-alive e coleta simultâneos; após esgotar `login_max_retries` entra em cooldown (`login_cooldown_min`) para não bloquear a conta. Seletores vêm de `config/bbus.yaml`; os `REQUIRED` ausentes geram `SelectorsNotConfigured`.
- **Somente leitura**: `assert_read_only` aceita apenas `DSP`/`LST` por regex. Nunca afrouxe isso — as BBUs são equipamentos de produção.
- **Parser MML** (`mml_parser.py`): `parse_mml` (tabelas Huawei, tabular e chave=valor) → `validate` (RETCODE, `Number of results`, `END`) → `extract_users` com o spec de `settings.yaml` (`mode`: `field_sum`/`field_total`/`unconfigured`, `field`, `dedupe_by`, `table_title`). O 5G usa só a primeira tabela de `DSP NRCELLUENUMBER` para não contar em dobro.
- **Estados e erros** (`errors.py` + `collector._classify`): cada exceção mapeia para uma categoria; a linha da BBU fica `ok`/`partial`/`failed`/`unavailable`. Regra central: **falha nunca vira 0** — `None` = FALHA/INDISP., `"N/A"` = BBU sem 5G (`has_5g: false`), `0` só quando lido de fato. Falha de uma BBU não afeta as outras.
- **Grafana** (`grafana.py`): painel localizado por `panel_title`/`panel_id` (o id deve estar em `allowed_panel_ids`), consulta via `/api/ds/query`, escala derivada da unidade do painel (`UNIT_SCALE`) e rejeição de dados velhos (`max_age_s`). Suporta painéis que reutilizam a query de outro painel (`-- Dashboard --`).
- **TLS**: `verify_tls` fica `true`; certificados autoassinados das BBUs são aceitos apenas via SPKI pin (`tls_spki_sha256` em `bbus.yaml` → flag `--ignore-certificate-errors-spki-list` no launch do Chromium).
- **Anti-duplicidade**: slot único na tabela `runs` + `run_lock` + `max_instances=1`; slot interrompido há mais de 15 min é retomado.

## Configuração

- `config/settings.yaml`: timeouts, comandos MML e specs de parser, flags (`grafana_enabled`, `links_monitor_enabled`, `mml_disabled_bbus`, `manual_login_bbus` — este abre o Chromium com interface).
- `config/bbus.yaml`: âncoras YAML `defaults`/`grafana_defaults` mescladas em cada BBU (`load_settings` faz o merge do `grafana`).
- `.env` (não versionado): `BBU_USER`, `BBU_PASS`, `GRAFANA_URL`, `GRAFANA_TOKEN` ou `GRAFANA_USER`/`GRAFANA_PASS`, `GRAFANA_ORG_ID`. O `RedactFilter` mascara nos logs valores de variáveis cujo nome contém PASS/TOKEN/SECRET.
- Saídas em `data/` (raw, reports, samples, `history.sqlite`) e `logs/` — ignoradas pelo `.gitignore` da raiz (o único do repositório).
- O relatório não é enviado a lugar nenhum (o Telegram foi removido); o horário da Rotina B é fixo em `app.schedule()`, não configurável.

## Convenções

- Código, logs, mensagens e comentários em português.
- Não presumir campos, seletores ou valores: o que não foi validado contra resposta real fica `null`/`unconfigured` e deve falhar explicitamente, não estimar.
- Os testes de parser usam respostas MML **sintéticas**; `simulate` e os testes não acessam rede.
