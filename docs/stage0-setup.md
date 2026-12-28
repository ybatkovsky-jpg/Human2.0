# Этап 0: текущее состояние и нативная среда Windows

**Срез на 28.12.2026.** Выбран нативный путь Windows: **WSL2/Ubuntu и
включение SVM в BIOS не требуются** (решение D-008). Сессия работает без
прав администратора — всё установленное ниже поставлено в пользовательский
каталог.

## Что уже работает

### PostgreSQL + pgvector

- **PostgreSQL 16.15** (conda-forge, portable) и **pgvector 1.0.0**
  (официальный исходник v1.0.0 собран MSVC через Visual Studio Build Tools;
  старт был с conda-forge 0.8.6, затем `ALTER EXTENSION vector UPDATE` в базе `human2`).
- Установлено через `micromamba` в
  `%LOCALAPPDATA%\Human2.0\runtime\pg`.
- Данные кластера: `%LOCALAPPDATA%\Human2.0\pgdata`.
- Сервер: `127.0.0.1:55432`, база `human2`, пользователь `postgres`,
  аутентификация `trust` **только для localhost** (для этапов 0–1
  приемлемо; для сети/многопользовательского режима нужны пароль и
  отдельная настройка).
- Проверено: `CREATE EXTENSION vector` → `vector 1.0.0`; HNSW-индекс
  `vector_cosine_ops` создаётся; `'[1,2,3]'::vector <=> '[1,2,4]'::vector` считается; `english` FTS
  работает. Русский FTS нужно проверить из UTF-8-клиента (через
  `psql -c` из PowerShell кириллица искажалась кодировкой консоли).
- Исходник pgvector 1.0.0 и bat-сборка лежат в
  `%LOCALAPPDATA%\Human2.0\runtime\pgvector-src` и
  `%LOCALAPPDATA%\Human2.0\runtime\build_pgvector_1_0_0.bat`.

Управление из корня репозитория:

```powershell
python scripts/pg_local.py status
python scripts/pg_local.py start
python scripts/pg_local.py stop
python scripts/pg_local.py url
# postgresql://postgres@127.0.0.1:55432/human2
```

### Резервная копия

- Первая простая (без шифрования) копия:
  `D:\Human2.0-backup\snapshots\2026-12-28_stage0_initial\repo`
  — 295 файлов, 4 209 682 байта, SHA-256 сверены, тест восстановления PASS.
- Снимки сессии: `2026-12-28_handoff` (401 файл, 4 538 507 байт) и
  `2026-12-28_claims_ready` (451 файл, 6 572 749 байт + `human2.dump`
  4 918 597 байт). Дамп снят `pg_dump --format=custom`, проверен
  `pg_restore --list` и развёрнут во временную БД: количества строк всех
  таблиц совпали (10 источников, 10 файлов, 483 чанка, 966 эмбеддингов,
  486 claim, 487 evidence, 8 run), pgvector 1.0.0 восстановлен; временная БД
  удалена. Финальный снимок сессии — `2026-12-28_claims_ready_final`
  (создан после коммита HANDOFF; размеры — в его `manifest.json`).
- Временный внешний диск 500 ГБ (USB, `D:`, свободно ~341 ГБ; на нём есть
  личные файлы — их не трогаем). Внешний HDD 4 ТБ + док-станция ещё не
  забраны из магазина. Offsite-копия пока не выбрана.
- Скрипт новой копии:

```powershell
python scripts/backup_local.py --target D:\Human2.0-backup --label <метка> --with-db
```

`--with-db` добавляет в снимок `human2.dump` и проверяет его через
`pg_restore --list`; бэкапы этапов 0–1 остаются **без шифрования** (D-007).

### GPU и Python

- RTX 3090 24 ГБ видна (`nvidia-smi`); драйвер 616.56.
- Python 3.13.15, `uv`, Git установлены.

### Локальные модели: Unsloth Studio

- Рантайм — **Unsloth Studio** (`%LOCALAPPDATA%\Unsloth Studio`,
  `%USERPROFILE%\.unsloth\studio`), не Ollama. Скрипт запуска:
  `C:\DS_Harness\local-model.ps1 start <путь к .gguf> [контекст]`
  (сервер `127.0.0.1:8888`, логи `C:\DS_Harness\logs`, ключ API — в
  профиле DSH `cordis.patch.yml`).
- **Gemma 4 26B-A4B IT QAT**, квант `UD-Q4_K_XL`:
  `C:\DS_Harness\models\unsloth__gemma-4-26B-A4B-it-qat-GGUF\gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf`
  — 13,27 ГБ; рядом `mmproj-F16.gguf` (1,11 ГБ) и
  `MTP__mtp-gemma-4-26B-A4B-it-Q8_0.gguf` (0,43 ГБ).
- Это **не 31B**, как предполагал ранний план; документация и замеры должны
  ссылаться на фактическую 26B-A4B QAT. Qwen3.8-27B-GGUF, Qwen4-35B-A3B,
  MiMo-9B, Qwen3-Embedding-4B и другие модели есть в кэше Hugging Face /
  `C:\DS_Harness\models`; EmbeddingGemma 2 скачана отдельно (D-010).
- 28.12.2026 Gemma 26B запущена на `context_length=162304`; smoke-запрос
  (`enable_thinking=false`) вернул `OK`, VRAM ≈18,9 ГБ из 24 ГБ.
- Прошлые замеры (24.12.2026) уже есть и не требуют повтора:
  `C:\DS_Harness\LONGCTX_RESULTS.md` — 162304: 146 150 токенов промпта,
  3/3 «иголки», 78,1 с, VRAM 18,5 ГБ; 198912: 176 812 токенов — 107,1 с;
  prefill ~3,9k → 1,7k ток/с на глубине 9K → 151K, decode 90–198 ток/с.
  `C:\DS_Harness\COMPARE.md` — сравнение Gemma 26B (быстрее всех на
  суммаризации: 143,5 с на 54 дока), Qwen3.8-27B, Qwen4-35B, MiMo.
  Это тесты на пользовательских задачах/«иголках», а не научная приёмка
  качества; для этапа 0 ещё нужна проверка на наших экономических текстах.

### Первый корпус, схема БД и эмбеддинги

- Применена миграция `infra/migrations/0001_init.sql`: `source`, `source_file`,
  `chunk`, `chunk_embedding`, `run`, `claim`, `evidence_span`, `review`;
  объединённый русско-английский FTS-индекс и `vector`-колонка (pgvector 1.0.0).
- Применена миграция `infra/migrations/0002_claim_dedup.sql`:
  `claim.text_sha256` (уникальный отпечаток нормализованного текста claim) и
  уникальность `evidence_span` по `(claim_id, chunk_id, quote_sha256, relation)`.
  Это делает повторное извлечение идемпотентным на уровне БД; существующие
  4 claim получили отпечатки, их старые смещения evidence исправлены на
  координаты в исходном `chunk.text`.
- Импортированы **10 локальных PDF Фреско** (3 книги + 7 глав): 10 источников,
  10 файлов, **483 чанка**; все страницы с извлечённым текстом. Права —
  `unknown`; локальное исследовательское использование, не для
  перераспределения. В Git — только метаданные
  `registry/library_sources.csv`; полные тексты и сетевой путь — только
  локально в БД.
- `Qwen3-Embedding-4B` (Studio venv, GPU): **483 эмбеддинга × 2560**;
  совпадение chunk/embedding 483/483, русский FTS работает (запрос
  «экономика» — 99 чанков). Эмбеддинги считаны через
  `scripts/embed_chunks.py` (вспомогательный `scripts/_embed_studio.py`).
- Скачана и проверена **EmbeddingGemma 2** (`google/embeddinggemma-2`,
  Apache-2.0, 768d): **483 эмбеддинга × 768**; отдельное `.venv-gemma`
  (sentence-transformers 6.3.0, transformers 5.27.1, torch из Studio).
  Контрольные 10 вопросов FAQ: Qwen hit@5 8/10, Gemma hit@1 5/10,
  MRR 0.560; это только sanity-тест (см. `benchmarks/stage0/README.md`).
- Гибридный поиск RRF (FTS + Qwen3-Embedding-4B + EmbeddingGemma 2):
  на тех же 10 вопросах hit@1 10/10, hit@5 10/10, MRR 1.000; FTS отдельно —
  9/10, Qwen — 8/10 hit@5, Gemma — 6/10. Вопросы дословно повторяют FAQ,
  поэтому тест лёгкий; следующий — перефразированные вопросы и reranker.
  CLI: `python scripts/search_chunks.py --query ... --top 5`.
- Мини-замер Gemma 26B на этих текстах: 32K-профиль — 22 554 токена
  промпта, 293 ответа, **13,4 с**; длинный — 155 963 токена промпта
  (лимит 162 304), 382 ответа, **110,1 с**. Ссылки существуют → 5/5 и 10/10,
  но ручная выверка показала: часть тезисов на процитированных страницах
  не подтверждается. Это baseline, а не качество; отчёт —
  `benchmarks/stage0/README.md`.
- Реализован идемпотентный пакетный `scripts/extract_claims.py`
  (промпт v0.3): Gemma возвращает JSON с кандидатами и дословной цитатой;
  код проверяет цитату по chunk (с нормализацией пробелов/переносов),
  отклоняет пересказ, пишет `claim`/`evidence_span` только после проверки,
  коммитит каждый батч отдельно и ведёт `run.metrics`. Валидатор
  восстанавливает однозначную привязку по цитате, если модель перепутала
  `ref` (пометка `ref_match=quote_unique`), и терпит реальные JSON-сбои
  модели (верхнеуровневый массив, неэкранированные переносы, опечатка
  `ref=NN`). Повторный коммит тех же 4 чанков FAQ дал **0 новых строк**.
- Результат полного прогона v0.3 по 483 чанкам (61 батч): 395 принято,
  107 отклонено; офлайн-перепроверка отчёта добавила 69 кандидатов без
  вызова модели, точечный retry батча 61 — ещё 2. Итог в БД:
  **486 claim и 487 evidence_span** (у одного claim два evidence),
  все `candidate`, `confidence=U`, `verified=false`; `review=0`.
  Дублей нет, все 487 срезов цитат и SHA-256 проверены. Детали и
  ограничения — `benchmarks/stage0/README.md`.
- Добавлены `scripts/revalidate_claim_report.py` (перепроверка сохранённого
  отчёта без модели) и `scripts/review_claims.py` (человеческая очередь
  ревью: `list`/`show`/`record`; запись в `review`, `supported` требует
  явно проверенного `--verify-evidence`). Модель никогда не выставляет
  `verified=true` и не пишет в `review`.
- Добавлены stage0 unit-тесты (`tests/stage0/`) и CI
  `.github/workflows/stage0-ci.yml` (compileall + unit-тесты; DB-тесты
  включаются переменной `H2_RUN_DB_TESTS=1` и требуют локальный PostgreSQL
  с применёнными миграциями).

## Следующие шаги

1. Провести **ручное** ревью очереди кандидатов (`scripts/review_claims.py
   list/show/record`): на 28.12.2026 в БД 486 непроверенных claim,
   `review=0`. ИИ-проверка не выдаётся за независимую человеческую.
2. Проверить гибридный поиск на перефразированных вопросах и независимых
   документах; при возможности добавить reranker (например,
   Qwen3-Reranker-0.6B).
3. Расширить корпус: EPUB/HTML/DOCX/сканы, английские и независимые
   источники (сейчас только русские PDF Фреско; права не проверены).
4. Инфраструктура: настроить offsite-копию (провайдер не выбран),
   забрать 4-ТБ HDD; `backup_local.py --with-db` уже умеет добавлять
   `pg_dump` и проверять дамп через `pg_restore --list`.
5. WSL/BIOS не требуется; нативный путь выбран решением D-008.

## Если когда-нибудь понадобится WSL2

Это необязательно и не требуется для текущего плана. Для WSL2 нужна
включённая виртуализация AMD-V (SVM) в BIOS; на Gigabyte B550 GAMING X V2
обычно `Settings → Advanced → CPU Configuration → SVM Mode → Enabled`.
После перезагрузки — `wsl --install -d Ubuntu` из PowerShell от
администратора. Docker Desktop без виртуализации тоже не запустится; для
этапа 0–1 он не нужен.

## Проверка

```powershell
python scripts/doctor.py
python scripts/pg_local.py status
```
