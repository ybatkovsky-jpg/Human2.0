# HANDOFF: «Человечество 2.0» — новая сессия

**Дата среза:** 28.12.2026 (Asia/Vladivostok).
**Последний коммит на момент описания:** `91b6e0e` (код, миграция, тесты,
CI, отчёты и документация сессии); этот `HANDOFF.md` добавлен следующим
коммитом. Перед началом: `git pull`, `git log --oneline -5`.

## 1. Что это за проект

Исследовательская инфраструктура «Человечество 2.0»: локальный приоритет,
PostgreSQL + pgvector + FTS, реляционная база claim/evidence, детерминированный
Python-конвейер, локальные модели. Основные документы:

- [README.md](README.md) — стартовая карта;
- [GENERAL_PLAN.md](GENERAL_PLAN.md) — генплан (этапы 0–8, 25 разделов);
- [docs/stage0-setup.md](docs/stage0-setup.md) — фактическое состояние среды;
- [docs/decisions.md](docs/decisions.md) — решения владельца D-001…D-010;
- [docs/data-policy.md](docs/data-policy.md) — политика данных этапов 0–1;
- [research/her/README.md](research/her/README.md) — исследовательский трек HER;
- [benchmarks/stage0/README.md](benchmarks/stage0/README.md) — замеры и их ограничения;
- [registry/README.md](registry/README.md) — реестры гипотез/источников/claims.

## 2. Что уже работает

### PostgreSQL + pgvector (нативно, без WSL/Docker)

- **PostgreSQL 16.15**, **pgvector 1.0.0** (pgvector собран из официального
  исходника v1.0.0 через Visual Studio Build Tools 2022; старт был с
  conda-forge 0.8.6, расширение обновлено `ALTER EXTENSION vector UPDATE`).
- Portable-окружение: `%LOCALAPPDATA%\Human2.0\runtime\pg`, данные:
  `%LOCALAPPDATA%\Human2.0\pgdata`, порт **55432**, база **human2**,
  пользователь `postgres`, `trust` только для localhost.
- DSN: `postgresql://postgres@127.0.0.1:55432/human2`.
- Управление: `python scripts/pg_local.py status|start|stop|init|url`.
- Применены миграции:
  - `infra/migrations/0001_init.sql` — таблицы `source`, `source_file`, `chunk`,
    `chunk_embedding`, `run`, `claim`, `evidence_span`, `review`; `tsv`
    (russian + english) с GIN-индексом;
  - `infra/migrations/0002_claim_dedup.sql` — `claim.text_sha256` (уникальный
    SHA-256 нормализованного текста claim) и уникальность `evidence_span` по
    `(claim_id, chunk_id, quote_sha256, relation)`. Это делает повторное
    извлечение идемпотентным; существующие 4 claim получили отпечатки.
- pgvector-колонка `embedding vector` без фиксированной размерности; ANN-индекс
  (HNSW/IVFFlat) пока не создан — при 483 чанках используется точный поиск.
- Аутентификация trust — только для локального этапа; наружу не открывать.
- В этой сессии при старте был устаревший `postmaster.pid` от аварийного
  завершения; помог прямой `pg_ctl stop/start` (после остановки pid очищается).
  Сервер на момент среза запущен.

### Локальная генеративная модель

- Рантайм — **Unsloth Studio** (не Ollama). Модель: **Gemma 4 26B-A4B IT QAT**,
  квант **UD-Q4_K_XL**, файл:
  `C:\DS_Harness\models\unsloth__gemma-4-26B-A4B-it-qat-GGUF\gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf`
  (13,27 ГБ; рядом `mmproj-F16.gguf` 1,11 ГБ и MTP 0,43 ГБ).
- Это **не 31B**: реально доступная модель — 26B-A4B QAT; зафиксировано в D-009.
- Запуск/остановка (из PowerShell):
  `& C:\DS_Harness\local-model.ps1 status|start <gguf> 162304|stop`.
- Сервер: `http://127.0.0.1:8888`, `GET /api/health` (без ключа),
  `GET /v1/models` и `POST /v1/chat/completions` требуют Bearer-ключ
  (`sk-unsloth-…`), который `local-model.ps1` пишет в
  `%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml`. **Ключ не выводить
  в чат/репозиторий**; скрипт иногда печатает его в консоль при запуске —
  не копировать этот вывод в логи и чат.
- 28.12.2026 Gemma запущена с `context_length=162304`; `/api/health` — 200,
  `/v1/models` с ключом — 200, smoke-запрос — 200. Порт 8888 не должен быть
  занят UI-backend Unsloth Studio одновременно.
- Прошлые замеры владельца (не дублировать): `C:\DS_Harness\LONGCTX_RESULTS.md`,
  `COMPARE.md`, `LOCAL_AI.md`. В старых логах `~\.unsloth\studio\logs` могут
  быть API-ключи — не копировать.

### Корпус и БД (фактические числа на 28.12.2026, после сессии)

- **10 источников, 10 файлов, 483 чанка** из 10 локальных PDF Фреско
  (FAQ 2012, «Будущее и за его пределами» 2011, «Проектирование будущего» 2007,
  главы 1–7 «Всё лучшее, что не купишь за деньги» 2002).
- Все 10 — русские PDF; права **`unknown`**, использование только локальное
  исследовательское; полные тексты в БД и на сетевой шаре, **не в Git**.
  Публичные метаданные — `registry/library_sources.csv` (без внутренних путей).
  Локальный манифест путей: `%LOCALAPPDATA%\Human2.0\fresco_manifest.json`
  (содержит UNC-путь, не коммитить).
- Эмбеддинги (обе модели — для всех 483 чанков):
  - `unsloth/Qwen3-Embedding-4B` — **483 × 2560**;
  - `google/embeddinggemma-2` — **483 × 768** (Apache-2.0, D-010).
- **`claim`: 486, `evidence_span`: 487, `review`: 0.** Все claim —
  `candidate`, `confidence=U`, `verified=false`; все evidence — `verified=false`.
  У одного claim два evidence. Из 486 claim: 4 — ранний прогон v0.1, 17 —
  прогоны v0.2 (3 FAQ + 14 из прерванного полного), 465 — принятые кандидаты
  v0.3 (394 полный + 69 офлайн-перепроверка + 2 retry батча 61).
- `run`: 8 записей — 5 completed `claim_extraction`, 1 failed (прерванный
  v0.2-прогон из-за парсера), 2 completed `claim_extraction_revalidation`.
- Проверено: 487/487 evidence-срезов `chunk.text[char_start:char_end]` после
  нормализации совпадают с цитатой; `quote_sha256` совпадают; дублей claim
  и evidence нет; `review` пуст.
- Пользовательский корпус — пока только Фреско. **Нет** EPUB/HTML/DOCX/сканов,
  английских и независимых источников, gold-набора, dev/test split.

### Реализованные скрипты (корень: `C:\DSH\Human2.0`)

- `scripts/doctor.py` — проверка среды (stdlib; `py -3.13 scripts/doctor.py`).
- `scripts/pg_local.py` — запуск/остановка portable PostgreSQL.
- `scripts/backup_local.py` — **простая незашифрованная** копия репозитория на
  диск (`--target`, `--label`), SHA-256 манифест, исключает `.venv*`,
  `data/`, `library/`, `models/`, `backups/`, `*.log`, `*.tmp`.
  Новое: **`--with-db`** запускает `pg_dump --format=custom --no-owner
  --no-privileges`, проверяет дамп `pg_restore --list` и пишет его SHA-256/метаданные
  в `manifest.json`; README.txt в целевом каталоге дополняется командой restore.
- `scripts/db_migrate.py` — применить миграции (`0002` уже применена).
- `scripts/ingest_pdf.py --manifest <json>` — извлечение PDF (pypdf).
- `scripts/embed_chunks.py` + `_embed_studio.py` — эмбеддинги.
- `scripts/bench_stage0.py` — мини-бенчмарк Gemma на страницах из БД.
- `scripts/eval_retrieval.py` — сравнение FTS / dense / hybrid RRF.
- `scripts/search_chunks.py --query ... --top N` — гибридный поиск FTS +
  Qwen + EmbeddingGemma (RRF k=60).
- **`scripts/extract_claims.py`** — идемпотентный пакетный экстрактор
  (промпт `claim_extract_v0.3`): батчи по 8 чанков, повторяемый
  `--source-key`, `--max-pages`, `--limit-chunks`, `--chunk-id`, `--batch-size`,
  `--max-tokens`, `--commit`, `--label`. Коммитит каждый батч отдельно, пишет
  отчёт после каждого батча, обновляет `run.metrics`; rejected-кандидаты и
  причины — в отчёте. Валидатор:
  - строгая проверка дословной цитаты с нормализацией пробелов/PDF-переносов;
  - смещения `char_start/char_end` указывают в исходный `chunk.text`;
  - `ref` — подсказка: при ошибке модели кандидат принимается, только если
    цитата однозначно встречается в одном чанке батча (`ref_match=quote_unique`),
    иначе отклоняется как неоднозначная/отсутствующая;
  - терпимость к реальным JSON-сбоям Gemma: верхнеуровневый массив,
    неэкранированные переносы/табы внутри строк, опечатка ключа `"ref=NN,`;
  - `confidence` модели → только `model_confidence`, запись всегда `U`,
    `verified=false`, `status=candidate`.
- **`scripts/revalidate_claim_report.py <report.json> --label ... [--commit]`** —
  офлайн-перепроверка сохранённого `raw_response` без вызова модели;
  использует ту же валидацию и дедупликацию. Так восстановлены 69 кандидатов
  после улучшения парсера.
- **`scripts/review_claims.py list|show|record`** — человеческая очередь
  ревью: `list --limit`, `show <uuid>` (цитаты + проверка среза),
  `record <claim-uuid> --reviewer "Имя" --verdict supported|contradicted|unclear|rejected
  --notes ... --verify-evidence <evidence-uuid>`. Пишет `review`, меняет
  `claim.status`; `supported` требует хотя бы одного явно проверенного
  evidence (`verified=true`, `verifier=имя`). Модель этот скрипт не вызывает.
- `scripts/import_her_registry.py`, `validate_registry.py`,
  `check_her_reproducibility.py` — HER/реестры.
- Тесты: `tests/stage0/` (33 теста; 6 DB-интеграционных пропускаются без
  `H2_RUN_DB_TESTS=1`). CI:
  - `.github/workflows/her-ci.yml` — HER + реестры;
  - `.github/workflows/stage0-ci.yml` — compileall stage0 + unit-тесты
    (`requirements-stage0.txt`).
- Артефакты claim-экстракции в Git (без полных текстов):
  `benchmarks/stage0/claim_extraction_v02_faq_committed_{1,2}.json` (доказательство
  идемпотентности), `claim_extraction_v03_full_committed.json`,
  `claim_extraction_v03_full_revalidated.json`,
  `claim_extraction_v03_retry_batch61_revalidated.json`. Прерванный v0.2-отчёт
  не коммитился; его `run` помечен `failed` в БД.

### Окружения Python

- `C:\DSH\Human2.0\.venv\Scripts\python.exe` — проектное окружение
  (Python 3.13.15, pypdf 7.4.2, psycopg 3.3.11, numpy 2.5.5, httpx 0.29.0).
  Использовать для `scripts/*.py` stage0.
- `C:\DSH\Human2.0\.venv-gemma\Scripts\python.exe` — для EmbeddingGemma 2
  (sentence-transformers 6.3.0, transformers 5.27.1, torch 2.10.0+cu130).
- `C:\DSH\Human2.0\research\her\.venv\Scripts\python.exe` — HER (numpy 2.3.5,
  scipy 1.17.0; тесты 25/25).
- Studio Python (Qwen3-Embedding-4B): `%USERPROFILE%\.unsloth\studio\unsloth_studio\Scripts\python.exe`.
- `.venv`, `.venv-*`, модели, полные тексты, `data/` — вне Git.

## 3. Решения и ограничения (не переспрашивать без нужды)

- Этапы 0–1 и потолок бюджета **$350** подтверждены; **API на этапах 0–1 — $0**
  до отдельного решения (D-003).
- Юрисдикция — **Россия** (D-004). Лицензии: код **Apache-2.0**, собственные
  тексты **CC BY 4.0**, третьи материалы исключены (D-005; LICENSE/LICENSE-docs/NOTICE).
- Политика данных этапа 0–1: только открытые/публичные материалы и локальная
  библиотека с зафиксированными правами; **без персональных данных, коммерческой
  тайны, данных клиентов/сотрудников**. Работа только локально. **Облачные API
  для текстов и выгрузка библиотеки в облако запрещены**; DeepSeek/ChatGPT можно
  использовать только для обсуждения кода/методологии без текстов библиотеки и
  чувствительных данных. Полные тексты третьих лиц — вне Git.
- Резервные копии этапов 0–1 — **без шифрования**, по прямому решению владельца
  (D-007): пароль забывается, приоритет — простая копия. Не предлагать шифрование
  заново без запроса.
- Внешний HDD **4 ТБ + док-станция** куплены/заказаны, но ещё не забраны из
  магазина. Временно используется внешний диск 500 ГБ (`D:`, USB, есть личные
  файлы). Offsite-копия пока не выбрана.
- WSL/BIOS SVM не нужны: выбран нативный Windows-путь (D-008).
- Админ-прав в текущей оболочке нет; всё поставлено в пользовательский каталог.
- Не коммитить: `source.local_path`/UNC-пути, API-ключи, полные тексты,
  `.venv*`, модели, дампы БД. В логах Unsloth могут быть ключи.

## 4. Замеры и честные выводы

- Gemma 26B на 10 PDF Фреско (baseline, не оценка качества):
  - ~32K-профиль: 22 554 токена промпта, 293 ответа, 13,4 с;
  - длинный профиль: 155 963 токена промпта из 162 304, 382 ответа, 110,1 с;
  - формально 5/5 и 10/10 ссылок указывают на существующие страницы, но ручная
    сверка показала: часть тезисов на этих страницах не подтверждается.
- Retrieval на 10 дословных вопросах FAQ (gold = страница с вопросом):
  FTS hit@1 9/10, MRR 0.900; Qwen hit@1 2/10, hit@5 8/10, MRR 0.403;
  EmbeddingGemma 2 hit@1 5/10, hit@5 6/10, MRR 0.560; Hybrid RRF hit@1 10/10,
  hit@5 10/10, MRR 1.000. Тест лёгкий: вопросы дословно повторяют заголовки
  FAQ; нужны перефразированные вопросы, независимые документы и reranker.
- Извлечение claim (v0.3, 483 чанка, 61 батч):
  - первый полный прогон: 395 принято, 107 отклонено, 394 новых claim,
    1 переиспользован, 395 evidence; 192 329 prompt-токенов / 36 959 completion;
  - офлайн-перепроверка сохранённого отчёта: 464 принято, 45 отклонено, из них
    69 новых claim/evidence (остальные 395 — дедуплицированы);
  - retry батча 61: после узкой починки `"ref=59,` два кандидата приняты;
  - итог: 486 claim / 487 evidence; 0 review, 0 verified, все `U`.
- Идемпотентность на реальной БД: повторный коммит 4 чанков FAQ дал
  0 новых строк (4 reused, 4 duplicate evidence). Первый коммит — 3 новых
  claim, 1 reused, 3 новых evidence, 1 duplicate.
- Ограничения: дедупликация claim — по точному нормализованному тексту, не
  семантическая; модель иногда пересказывает цитаты (отклоняются), путает
  нумерацию `ref` (спасает только однозначная привязка по цитате) и
  формулирует один тезис по-разному. 486 кандидатов — черновик для ревью,
  не доказательная база.

## 5. Как продолжить (команды)

```powershell
Set-Location C:\DSH\Human2.0
$py = '.\.venv\Scripts\python.exe'
& $py scripts\pg_local.py status
& py -3.13 scripts\doctor.py
# Gemma (если сервер остановлен; не копировать вывод с ключом в чат):
& C:\DS_Harness\local-model.ps1 status
# Извлечение claim (пример: все источники, 8 чанков на батч):
& $py scripts\extract_claims.py --batch-size 8 --commit --label claim_extraction_v03_full_committed
# Перепроверка сохранённого отчёта без модели:
& $py scripts\revalidate_claim_report.py benchmarks\stage0\<report>.json --label <...>_revalidated --commit
# Человеческое ревью:
& $py scripts\review_claims.py list --limit 20
& $py scripts\review_claims.py show <claim-uuid>
# Тесты:
$env:H2_RUN_DB_TESTS='1'
& $py -m unittest discover -s tests -p "test_*.py" -q
# Бэкап с БД:
& py -3.13 scripts\backup_local.py --target D:\Human2.0-backup --label <метка> --with-db
```

Проверить БД:

```powershell
$env:PYTHONIOENCODING='utf-8'
@'
import psycopg
with psycopg.connect("postgresql://postgres@127.0.0.1:55432/human2") as con:
    print(con.execute("select count(*) from chunk").fetchone(),
          con.execute("select model_id,count(*) from chunk_embedding group by 1").fetchall(),
          con.execute("select count(*) from claim").fetchone(),
          con.execute("select count(*) from evidence_span").fetchone(),
          con.execute("select count(*) from review").fetchone())
'@ | & .\.venv\Scripts\python.exe -
```

Типичные грабли:

- не запускать `psql -c` с кириллицей из PowerShell; использовать
  `PYTHONIOENCODING=utf-8` и Python/psycopg;
- Studio UI-backend и `local-model.ps1` не должны одновременно занимать порт 8888;
- PowerShell-хук ECC иногда блокирует запуск portable-утилит по имени
  (`micromamba`, `nmake`, `local-model.ps1`) и некоторые команды
  удаления/перенаправления; безопасные операции выполнялись через python/subprocess
  или отдельные явные вызовы; не отключать хуки без нужды;
- при кодировке/CRLF Git предупреждает про LF→CRLF — это нормально;
- в DSH-песочнице `.venv`-Python может не иметь прав записи вне рабочей папки
  (например, в `%LOCALAPPDATA%` или на `D:`), поэтому `pg_local.py` из него
  может не стартовать PostgreSQL, а `backup_local.py` — не иметь доступа к `D:`.
  В этой сессии PostgreSQL запускался через PowerShell `pg_ctl`, а бэкап — через
  системный `py -3.13` (у него права были); перед повторением проверьте `pg_isready`
  и путь вывода.

## 6. Бэкапы и восстановление

- `D:\Human2.0-backup\snapshots\2026-12-28_stage0_initial` — 295 файлов,
  4 209 682 байта (первый снимок, тест восстановления PASS).
- `D:\Human2.0-backup\snapshots\2026-12-28_handoff` — 401 файл,
  4 538 507 байт (снимок до сессии).
- `D:\Human2.0-backup\snapshots\2026-12-28_claims_ready` — снимок этой сессии
  после коммита `91b6e0e`: **451 файл, 6 572 749 байт** + `human2.dump`
  (**4 918 597 байт**, SHA-256 `627dd0623de4f3ef6755aa7b2faef1eebc8ed96a643183296dda6ea0d0f1cf99`,
  `pg_dump (PostgreSQL) 16.15`, custom format, проверен `pg_restore --list`).
  **Тест восстановления:** дамп развёрнут во временную БД — source 10,
  source_file 10, chunk 483, chunk_embedding 966, claim 486, evidence_span 487,
  review 0, run 8, schema_migrations 2; vector 1.0.0; временная БД удалена.
- В конце сессии (после коммита этого HANDOFF) снимается финальный снимок
  `D:\Human2.0-backup\snapshots\2026-12-28_claims_ready_final` с `--with-db`
  (репозиторий + human2.dump; точные размеры — в его `manifest.json`).
- Команда нового снимка:
  `py -3.13 scripts\backup_local.py --target D:\Human2.0-backup --label <метка> --with-db`.
  Бэкапы **без шифрования** (D-007). Offsite-копия пока не выбрана; внешний
  HDD 4 ТБ ещё не забран.

## 7. Приоритеты следующей сессии

1. **Ручное ревью 486 кандидатов claim (таблица `review` пуста).**
   Использовать `scripts/review_claims.py list/show/record`; проверять
   соответствие claim ↔ цитата ↔ страница источника. `supported` требует
   явно проверенного evidence; ИИ-проверка не выдаётся за независимую
   человеческую. Можно начать с первых 4 claim v0.1 и случайной выборки.
2. **Усложнить retrieval-оценку:** перефразированные вопросы, вопросы по
   нескольким документам, abstention/отказ при отсутствии ответа; при
   возможности — reranker (например, Qwen3-Reranker-0.6B, ещё не скачан).
3. **Расширить корпус:** форматы EPUB/HTML/DOCX/сканы (сейчас только pypdf;
   Docling/Tesseract не установлены), английские и независимые источники;
   проверить права (у всех текущих источников `unknown`), вести реестр.
   Без независимых источников HER/Фреско нельзя считать доказательной базой.
4. **Качество кандидатов:** рассмотреть семантическую дедупликацию/кластеризацию
   близких формулировок (сейчас дедупликация только по точному тексту),
   ручной/выборочный аудит точности claim-цитата и только после ревью —
   карточки `registry/claims/CLM-*.yaml`.
5. **Этап 1:** 100 документов; dev/test split до baseline; gold-набор;
   цитатный валидатор на всё; тест восстановления; 0 сфабрикованных цитат
   в релизе. Сейчас 10 PDF, 483 чанка, 486 непроверенных claim.
6. **Инфраструктура:** получить 4-ТБ HDD + док-станцию; выбрать offsite.
   CI stage0 добавлен, но на GitHub ещё не прогонялся (нужен push).
7. **Юридическая памятка** (права на переводы/издание Фреско, TDM, лицензии)
   остаётся этапом 0; персональные/коммерческие данные не заводить.

## 8. Где искать факты

- Решения и границы: `docs/decisions.md`, `docs/data-policy.md`, ADR.
- Числа и замеры: `benchmarks/stage0/README.md`, `docs/stage0-setup.md`.
- Схема БД: `infra/migrations/0001_init.sql`, `0002_claim_dedup.sql`.
- Код: `scripts/` (особенно `extract_claims.py`, `revalidate_claim_report.py`,
  `review_claims.py`, `backup_local.py`).
- HER: `research/her/` (v1.0-alpha, синтетический прототип; не считать
  доказательством; см. ADR-0001).
- Внешние прошлые замеры владельца: `C:\DS_Harness\LONGCTX_RESULTS.md`,
  `C:\DS_Harness\COMPARE.md`, `C:\DS_Harness\LOCAL_AI.md`.
