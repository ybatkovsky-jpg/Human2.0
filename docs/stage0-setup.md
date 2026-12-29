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
- Финальный снимок этой сессии (после расширения корпуса до 23 PDF/678
  чанков, автоматической верификации и retrieval v2) —
  `D:\Human2.0-backup\snapshots\2026-12-28_corpus23_verified_final`
  (репозиторий + `human2.dump`; размеры — в `manifest.json`; создаётся
  после коммита HANDOFF). Дамп проверяется `pg_restore --list`.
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
- Применена миграция `infra/migrations/0003_automated_checks.sql`:
  таблица `automated_check` и представление `automated_check_latest` для
  многоступенчатой **автоматической** проверки claim/evidence. Она отделена
  от `review` и `evidence_span.verified`; автоматика не имеет права писать
  человеческие вердикты.
- Импортированы **23 локальных PDF Фреско** (3 книги + 20 глав): 23 источника,
  23 файла, **678 чанков**; все страницы с извлечённым текстом. Права —
  `unknown`; локальное исследовательское использование, не для
  перераспределения. В Git — только метаданные
  `registry/library_sources.csv`; полные тексты и сетевой путь — только
  локально в БД. `scripts/check_corpus.py` подтверждает
  `manifest_entries=23, db_sources=23, unregistered_files=0, problems=0`.
  Другие коллекции на сетевом шаре (Маркс, Ленин, Сталин и др.) в корпус не
  включались по выбору владельца.
- `Qwen3-Embedding-4B` (Studio venv, GPU): **678 эмбеддингов × 2560**;
  совпадение chunk/embedding 678/678. Эмбеддинги считаны через
  `scripts/embed_chunks.py` (вспомогательный `scripts/_embed_studio.py`).
- **EmbeddingGemma 2** (`google/embeddinggemma-2`, Apache-2.0, 768d):
  **678 эмбеддингов × 768**; отдельное `.venv-gemma` (sentence-transformers
  6.3.0, transformers 5.27.1, torch из Studio).
- Гибридный поиск RRF (FTS + Qwen3-Embedding-4B + EmbeddingGemma 2):
  на тех же 10 вопросах hit@1 10/10, hit@5 10/10, MRR 1.000; FTS отдельно —
  9/10, Qwen — 8/10 hit@5, Gemma — 6/10. Вопросы дословно повторяют FAQ,
  поэтому тест лёгкий. `scripts/eval_retrieval_v2.py` на 30 черновых
  вопросах (10 перефразировок, 10 мультидокументных, 10 без ответа; 15/15
  dev/test) показал, что задача стала существенно труднее: на test гибрид RRF
  получил paraphrase hit@1 0.4, multi recall@5 0.2, false_answer 0.8;
  LLM-реранкер (Gemma) дал paraphrase hit@1 0.2, multi recall@5 0.4,
  false_answer 0.0. **Retrieval v2.1** (60 вопросов: 20
  перефразировок, 20 мультидокументных, 20 без ответа; 30 dev / 30 test)
  добавил FTS-OR и сравнил Gemma с локальным Qwen3-Reranker-0.6B: на test
  FTS-OR поднял paraphrase hit@1 с 0 до 0.1, оба реранкера резко улучшили
  abstention (AUROC 0.98–1.00 против 0.57 у гибрида), all@5
  мультидокументных низкий (0–0.1); мелкая выборка (n=10 на тип) не позволяет
  выбрать реранкер. Gold v2.1 **проверен владельцем 28–29.12.2026** (3
  gold-страницы уточнены: M03, M15, M19; 20 «без ответа» подтверждены),
  оценка пересчитана. Набор **v2.2** (29.12.2026) расширен до 120 вопросов
  (40/40/40; 60 dev / 60 test): первые 60 — проверенные v2.1, новые 60 проверены
  владельцем 29.12.2026 (40 «ok», 3 с оговорками — M32/M33/M36); gold не
  менялся, метрики те же. На test (n=20 на тип):
  Gemma-реранкер — hit@1 0.50 / MRR 0.547 / multi recall@5 0.475 /
  false_answer 0/20 (порог 5.0); Qwen3-Reranker-0.6B — 0.40 / 0.511 /
  0.375 / 1/20 (порог 1.5); Qwen3-Reranker-8B Q4_K_M GGUF — hit@1 0.55 /
  hit@5 0.70 / MRR 0.603, multi all@5 0.15 / recall@5 0.45, false_answer 0/20,
  порог 0.4226, ~2.5× быстрее Gemma (оценка ~200 с); различия при n=20
  статистически не доказаны.
  Подробности и ограничения — `benchmarks/stage0/README.md`.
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
  вызова модели, точечный retry батча 61 — ещё 2. Дополнительно
  извлечение по новым главам 8–20 (195 чанков, 25 батчей) дало 191 принятого
  кандидата (190 новых claim и 191 evidence), 22 отклонено. Итог в БД:
  **676 claim и 678 evidence_span**; дублей нет. После автоматического прогона
  все были `candidate`, `confidence=U`, `verified=false`; затем владелец записал
  5 ручных вердиктов (`review=5`: 2 `supported`, 3 `unclear`, 2 evidence
  `verified=true`), 671 claim остаётся `candidate`. Детали и ограничения —
  `benchmarks/stage0/README.md`.
- Добавлены `scripts/revalidate_claim_report.py` (перепроверка сохранённого
  отчёта без модели) и `scripts/review_claims.py` (человеческая очередь
  ревью: `list`/`show`/`record`; запись в `review`, `supported` требует
  явно проверенного `--verify-evidence`). Модель никогда не выставляет
  `verified=true` и не пишет в `review`.
- Добавлены stage0 unit-тесты (`tests/stage0/`) и CI
  `.github/workflows/stage0-ci.yml` (compileall + unit-тесты; DB-тесты
  включаются переменной `H2_RUN_DB_TESTS=1` и требуют локальный PostgreSQL
  с применёнными миграциями).
- Добавлен `scripts/verify_claims.py`: этапы `deterministic`, `entailment`,
  `adversarial` и агрегация `auto_*`; результаты 28.12.2026 по 678 связкам:
  `auto_supported` 657, `auto_supported_flagged` 9, `auto_unclear` 11,
  `auto_contradicted` 1. Это **только автоматический прескрининг**; `review`
  и `verified` не изменялись. Методика — `docs/claim-verification.md`.
- Добавлены `scripts/eval_retrieval_v2.py` и
  `benchmarks/stage0/retrieval_queries_v2.json`; набор — черновой,
  ИИ-разметка требует ручной проверки (см. `benchmarks/stage0/README.md`).
- Добавлены `scripts/eval_retrieval_v2_1.py`, `scripts/_rerank_qwen.py` и
  `scripts/merge_retrieval_v2_1_reports.py`, набор
  `benchmarks/stage0/retrieval_queries_v2_1.json` (60 вопросов, 30/30
  dev/test) и итоговый отчёт `retrieval_v2_1_comparison.json`; FTS получил
  OR-семантику (`build_or_tsquery`). Qwen3-Reranker-0.6B скачан локально в
  `data/models/` (вне Git) и запускается через `.venv-gemma`; Qwen3-Reranker-8B
  Q4_K_M GGUF лежит в `data/models/Qwen3-Reranker-8B-GGUF/` и запускается
  через llama-server (`--reranking --pooling rank`). Gold проверен
  владельцем 28–29.12.2026 (журнал `benchmarks/stage0/retrieval_gold_review.csv`).

## Следующие шаги

1. Продолжить **ручное** ревью очереди кандидатов (`scripts/review_claims.py
   list/show/record`): на 28.12.2026 в БД 676 claim, из них 671 `candidate`,
   `review=5` (2 `supported`, 3 `unclear`), 2 evidence `verified`; автоматические
   проверки лежат в `automated_check_latest` и
   помогают приоритизировать (`auto_contradicted` → `auto_unclear` →
   `auto_supported_flagged`). ИИ-проверка не выдаётся за независимую
   человеческую.
2. Retrieval v2.2 (120 вопросов) собран 29.12.2026, gold проверен
   владельцем (журнал `benchmarks/stage0/retrieval_gold_review_v2_2.csv`);
   добавлен Qwen3-Reranker-8B Q4_K_M GGUF. Предварительный выбор: 8B Q4 —
   основной (hit@1 0.55, MRR 0.603, ~200 с), Gemma — multi-doc (hit@1 0.50,
   MRR 0.547, ~493 с), Qwen3-0.6B — самый быстрый (~55 с); пороги abstention:
   Gemma 5.0, Qwen3-0.6B 1.5, Qwen3-8B Q4 0.4226 (по dev). Дальше — расширять
   набор (200+) и пересчитать пороги.
3. Расширить корпус независимыми/английскими источниками: EPUB/HTML/DOCX/сканы
   (сейчас 23 русских PDF Фреско; права не проверены; остальные коллекции
   сети в корпус не входят).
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
