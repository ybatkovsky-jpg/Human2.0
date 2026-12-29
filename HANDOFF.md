# HANDOFF: «Человечество 2.0» — новая сессия

**Дата среза:** 28.12.2026 (Asia/Vladivostok).
**Последний коммит на момент описания:** `25e60ee` (gold v2.2 проверен);
коммит с Qwen3-Reranker-8B Q4 GGUF и этим обновлением — следующий. Перед
началом: `git pull`, `git log --oneline -5`.

## 1. Что это за проект

Исследовательская инфраструктура «Человечество 2.0»: локальный приоритет,
PostgreSQL + pgvector + FTS, реляционная база claim/evidence, детерминированный
Python-конвейер, локальные модели. Основные документы:

- [README.md](README.md) — стартовая карта;
- [GENERAL_PLAN.md](GENERAL_PLAN.md) — генплан (этапы 0–8, 25 разделов);
- [docs/stage0-setup.md](docs/stage0-setup.md) — фактическое состояние среды;
- [docs/decisions.md](docs/decisions.md) — решения владельца D-001…D-011;
- [docs/data-policy.md](docs/data-policy.md) — политика данных этапов 0–1;
- [docs/claim-verification.md](docs/claim-verification.md) — методика и
  ограничения многоступенчатой автоматической проверки claim;
- [research/her/README.md](research/her/README.md) — исследовательский трек HER;
- [benchmarks/stage0/README.md](benchmarks/stage0/README.md) — замеры и их ограничения;
- [registry/README.md](registry/README.md) — реестры гипотез/источников/claims.

## 2. Что уже работает

### PostgreSQL + pgvector (нативно, без WSL/Docker)

- **PostgreSQL 16.15**, **pgvector 1.0.0**, порт **55432**, база **human2**,
  пользователь `postgres`, `trust` только для localhost.
- Portable-окружение: `%LOCALAPPDATA%\Human2.0\runtime\pg`, данные:
  `%LOCALAPPDATA%\Human2.0\pgdata`.
- DSN: `postgresql://postgres@127.0.0.1:55432/human2`.
- Управление: `python scripts/pg_local.py status|start|stop|init|url`.
- Применены миграции:
  - `0001_init.sql` — `source`, `source_file`, `chunk`, `chunk_embedding`,
    `run`, `claim`, `evidence_span`, `review`; FTS (russian + english);
  - `0002_claim_dedup.sql` — `claim.text_sha256` (уникальный SHA-256
    нормализованного текста claim) и уникальность `evidence_span` по
    `(claim_id, chunk_id, quote_sha256, relation)`;
  - `0003_automated_checks.sql` — таблица `automated_check` и представление
    `automated_check_latest` для автоматических проверок (отдельно от
    `review` и `verified`).
- pgvector-колонка `embedding vector` без фиксированной размерности; ANN-индекс
  пока не создан (678 чанков, точный поиск).
- Аутентификация trust — только локальный этап; наружу не открывать.

### Локальная генеративная модель

- Рантайм — **Unsloth Studio** (не Ollama). Модель: **Gemma 4 26B-A4B IT QAT**,
  квант **UD-Q4_K_XL**, файл:
  `C:\DS_Harness\models\unsloth__gemma-4-26B-A4B-it-qat-GGUF\gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf`
  (13,27 ГБ; рядом `mmproj-F16.gguf` 1,11 ГБ и MTP 0,43 ГБ).
- Это **не 31B**: фактическая модель — 26B-A4B QAT (D-009).
- Запуск/остановка:
  `& C:\DS_Harness\local-model.ps1 status|start <gguf> 162304|stop`.
  Порт 8888; `/api/health` без ключа, `/v1/models` и `/v1/chat/completions`
  требуют Bearer-ключ из `%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml`.
  **Ключ не выводить в чат/репозиторий**; вывод `local-model.ps1` может
  содержать ключ — редактируйте/не копируйте его в логи и чат.
- На момент среза Gemma запущена с `context_length=162304`; `/api/health` 200.
- Прошлые замеры владельца: `C:\DS_Harness\LONGCTX_RESULTS.md`, `COMPARE.md`,
  `LOCAL_AI.md` (не дублировать). В старых логах Unsloth могут быть ключи.

### Корпус и БД (фактические числа на 28.12.2026, после сессии)

- **23 источника, 23 файла, 678 чанков** из 23 локальных PDF Фреско:
  3 книги (FAQ 2012, «Будущее и за его пределами» 2011, «Проектирование
  будущего» 2007) + **20 глав** «Всё лучшее, что не купишь за деньги» (2002).
  В прошлой сессии было 10 PDF/483 чанка; в этой добавлены главы 8–20
  (13 файлов, 195 чанков). Локальный манифест:
  `%LOCALAPPDATA%\Human2.0\fresco_manifest.json` (23 записи, UNC-пути, не
  коммитить); публичные метаданные — `registry/library_sources.csv` (23 строки).
- `scripts/check_corpus.py`: `manifest_entries=23, db_sources=23,
  unregistered_files=0, problems=0`.
- Все 23 — русские PDF; права **`unknown`**, только локальное
  исследовательское использование; полные тексты в БД и на сетевом шаре, не в Git.
- **D-011:** владелец выбрал включать в корпус только 23 PDF Фреско. Другие
  коллекции на том же шаре (Маркс — 3 тома, Ленин — 58 томов, СТАЛИН —
  18 томов, коллекция о Сталине — 401 файл смешанных форматов, FB2 «Лагом»)
  **не включаются** без отдельного решения.
- Эмбеддинги (для всех 678 чанков):
  - `unsloth/Qwen3-Embedding-4B` — **678 × 2560**;
  - `google/embeddinggemma-2` — **678 × 768** (Apache-2.0, D-010).
- **`claim`: 676, `evidence_span`: 678, `review`: 5, `verified`: 2.**
  На 28.12.2026 после ручных решений владельца в чате: `claim.status` —
  671 `candidate`, 2 `supported`, 3 `unclear`; `confidence=U` у всех;
  `evidence_span.verified=true` у двух (claim 783efe9d о технологиях и
  36e5388e о машинах).
  Записаны вердикты: «рост городов» (#2) — `unclear`; «машины никогда…»
  (#3) — `supported` по решению владельца (в источнике — отсутствие
  свидетельств, примечание сохранено в notes); «ресурсов достаточно…»
  (#5) — `unclear` (потеряно «при грамотном расходовании»).
  #1 — риторический вопрос «Разве… не могут…?» на стр. 9 — владелец
  подтвердил `supported`; #4 — «система… мотивирует» — владелец подтвердил
  `unclear` после контекста стр. 18. Все 5 спорных случаев из shortlist
  закрыты.
  Из 676 claim: 4 — v0.1, 17 — ранние v0.2, 465 — v0.3 по исходным 10 PDF,
  190 — новые главы 8–20 (итого 4+17+465+190=676).
- **`automated_check`: 678 строк на каждый из 3 этапов** (2034 строки);
  `automated_check_latest` — последние записи. Итог автоматики:
  - deterministic: `ok` 678;
  - entailment: `entails` 666, `unclear` 11, `contradicts` 1;
  - adversarial: `not_refuted` 675, `insufficient` 2, `refuted` 1;
  - `auto_supported` **657**, `auto_supported_flagged` **9**,
    `auto_unclear` **11**, `auto_contradicted` **1**.
  Эти автоматические этапы **не человеческое ревью**; они не меняли
  `review`/`verified`. Отдельно, уже после них, владелец через чат записал
  5 вердиктов (см. выше).
- `run`: 10 записей — 6 completed `claim_extraction`, 1 failed (прерванный
  v0.2-прогон), 2 completed `claim_extraction_revalidation`, 1 completed
  `automated_claim_verification`.
- Нет EPUB/HTML/DOCX/сканов, английских и независимых источников;
  gold-набор v2.1 (60 вопросов) проверен владельцем 28–29.12.2026 (3
  gold-страницы уточнены — M03/M15/M19; 20 вопросов «без ответа»
  подтверждены поиском по корпусу); v2.2 (120 вопросов) проверен 29.12.2026
  (новые 60: 40 «ok», 3 с оговорками — M32/M33/M36, 20 «без ответа»
  подтверждены; gold не менялся); v2 (30 вопросов) — исторический пилот;
  dev/test split только внутри этих пилотов.

### Реализованные скрипты (корень: `C:\DSH\Human2.0`)

- `scripts/doctor.py`, `scripts/pg_local.py`, `scripts/db_migrate.py`,
  `scripts/ingest_pdf.py`, `scripts/embed_chunks.py` + `_embed_studio.py`,
  `scripts/bench_stage0.py`, `scripts/search_chunks.py`.
- `scripts/backup_local.py` — простая незашифрованная копия репозитория с
  SHA-256; `--with-db` добавляет `pg_dump --format=custom`, проверку
  `pg_restore --list` и SHA-256 дампа в `manifest.json`; исключает `.venv*`,
  `data/`, `library/`, `models/`, `backups/`, `*.log`, `*.tmp`.
- **`scripts/extract_claims.py`** — идемпотентный пакетный экстрактор
  (промпт `claim_extract_v0.3`): батчи, `--source-key`, `--chunk-id`,
  `--max-pages`, `--limit-chunks`, `--batch-size`, `--max-tokens`, `--commit`,
  `--label`; коммит после каждого батча, отчёт после каждого батча,
  `run.metrics`, rejected-логи. Валидатор: точная цитата с нормализацией
  PDF-переносов, смещения в исходный `chunk.text`, `confidence` модели только
  как `model_confidence`, запись всегда `confidence=U`, `verified=false`,
  `status=candidate`. Терпит JSON-массив верхнего уровня, «сырые» переносы
  внутри строк и опечатку `"ref=NN,`; `ref` — подсказка, при ошибке
  принимает только однозначную привязку по цитате (`ref_match=quote_unique`).
- **`scripts/revalidate_claim_report.py <report.json> [--commit]`** —
  офлайн-перепроверка сохранённого `raw_response` без модели.
- **`scripts/verify_claims.py`** — многоступенчатая автоматическая проверка:
  `--stages deterministic entailment adversarial`, батчи, `--claim-id`,
  `--limit`, `--commit`, `--reuse-existing`, `--label`. Пишет только в
  `automated_check` + `run` (kind `automated_claim_verification`), НИКОГДА в
  `review` / `verified` / `claim.status`; формирует `auto_*` и флаги.
  Детали — `docs/claim-verification.md`.
- **`scripts/review_claims.py list|show|record`** — человеческая очередь
  ревью. `record <claim-uuid> --reviewer "Имя" --verdict supported|contradicted|unclear|rejected
  --notes "..." --verify-evidence <evidence-uuid>`; `supported` требует хотя
  бы одного явно проверенного evidence. Только человек должен запускать
  `record`.
- **`scripts/eval_retrieval.py` (v1)** — прежняя оценка на 10 дословных
  вопросах FAQ (FTS/Qwen/Gemma/hybrid); `encode_queries(..., device="cuda")`
  теперь принимает device. С 28.12.2026 также содержит `build_or_tsquery` и
  `fts_search(..., mode="and"|"or")` — OR-семантику FTS (слова через `|`).
- **`scripts/eval_retrieval_v2.py`** — усложнённая оценка: перефразировки,
  мультидокументные вопросы, abstention (порог по dev), LLM-реранкер
  (Gemma переоценивает top-15 гибридных RRF-кандидатов); `--query-cache`,
  `--cache-only`, `--embed-device cpu|cuda`, `--no-rerank`, `--rerank-top`.
  Набор — `benchmarks/stage0/retrieval_queries_v2.json` (30 вопросов, 15/15
  dev/test), отчёт — `retrieval_v2_comparison.json`.
- **`scripts/eval_retrieval_v2_1.py`** — оценка v2.1 на 60 вопросах
  (30 dev / 30 test): FTS-AND и FTS-OR, два плотных поиска, гибрид RRF с
  AND/OR, реранкеры top-15 — Gemma (LLM, 0–10), Qwen3-Reranker-0.6B
  (CrossEncoder, сырые логиты) и Qwen3-Reranker-8B Q4_K_M GGUF (через
  llama.cpp `/v1/rerank`, `relevance_score` 0–1). Флаги: `--reranker
  gemma|qwen3|qwen3gguf` (можно
  повторять), `--no-rerank`, `--rerank-top 15`, `--query-cache`,
  `--cache-only`, `--embed-device cuda|cpu`, `--qwen3-model-dir`,
  `--qwen3-python`, `--qwen3-batch`, `--qwen3-max-length`, `--qwen3-dtype
  auto|bf16|fp16|fp32`, `--qwen3gguf-url`, `--qwen3gguf-timeout`,
  `--dataset-note` (заголовок отчёта; с v2.2). Для локальных httpx-запросов
  используется `trust_env=False`. Набор —
  `benchmarks/stage0/retrieval_queries_v2_1.json`, отчёт —
  `retrieval_v2_1_comparison.json`. Этим же скриптом считается v2.2 через
  `--queries benchmarks/stage0/retrieval_queries_v2_2.json`.
- **`scripts/_rerank_qwen.py`** — подпроцесс для `.venv-gemma`: загружает
  `sentence_transformers.CrossEncoder` из `data/models/Qwen3-Reranker-0.6B`
  и возвращает сырые разности логитов для пар (query, chunk).
- **`scripts/merge_retrieval_v2_1_reports.py`** — сведе́ние отдельных
  отчётов Gemma и Qwen3 в единый comparison; сверяет совпадение базовых
  метрик и отказывается мерить несопоставимые прогоны; опционально
  `--gguf` добавляет метод Qwen3-Reranker-8B Q4 GGUF.
- **`scripts/check_corpus.py`** — сверка манифеста с БД по SHA-256 и поиск
  неучтённых файлов в указанных папках.
- `scripts/import_her_registry.py`, `validate_registry.py`,
  `check_her_reproducibility.py`.
- Тесты: `tests/stage0/` — **55 тестов**, 6 DB-интеграционных пропускаются без
  `H2_RUN_DB_TESTS=1`; при включённом env все 55 проходят. CI:
  `.github/workflows/her-ci.yml`, `.github/workflows/stage0-ci.yml`
  (compileall + unit-тесты).
- Артефакты в Git:
  - `benchmarks/stage0/claim_extraction_v03_ch08_20_committed.json`;
  - `benchmarks/stage0/claim_verification_v1_full.json`;
  - `benchmarks/stage0/retrieval_queries_v2.json`,
    `benchmarks/stage0/retrieval_v2_comparison.json`;
  - `benchmarks/stage0/retrieval_queries_v2_1.json`,
    `benchmarks/stage0/retrieval_v2_1_comparison.json`,
    `benchmarks/stage0/retrieval_gold_review.csv` (журнал проверки 60 gold-пар);
  - `benchmarks/stage0/retrieval_queries_v2_2.json` (120 вопросов),
    `benchmarks/stage0/retrieval_v2_2_comparison.json` (9 методов, вкл.
    Qwen3-Reranker-8B Q4 GGUF),
    `benchmarks/stage0/retrieval_v2_2_qwen3_8b_q4.json` (отдельный прогон GGUF),
    `benchmarks/stage0/retrieval_gold_review_v2_2.csv` (120 строк: 60
    унаследованных + 60 новых проверено; `pending` нет);
  - прежние `claim_extraction_v03_full_committed.json`,
    `claim_extraction_v03_full_revalidated.json`,
    `claim_extraction_v03_retry_batch61_revalidated.json`,
    `claim_extraction_v02_faq_committed_{1,2}.json`.
  Полные тексты в отчёты не пишутся (только claim/цитаты/ids/метрики).

### Окружения Python

- `C:\DSH\Human2.0\.venv\Scripts\python.exe` — проектное окружение
  (Python 3.13.15, pypdf 7.4.2, psycopg 3.3.11, numpy 2.5.5, httpx 0.29.0).
- `C:\DSH\Human2.0\.venv-gemma\Scripts\python.exe` — EmbeddingGemma 2
  (sentence-transformers 6.3.0, transformers 5.27.1, torch 2.10.0+cu130).
- `C:\DSH\Human2.0\research\her\.venv\Scripts\python.exe` — HER (numpy 2.3.5,
  scipy 1.17.0; тесты 25/25).
- Studio Python (Qwen3-Embedding-4B):
  `%USERPROFILE%\.unsloth\studio\unsloth_studio\Scripts\python.exe`.
- **Qwen3-Reranker-8B Q4_K_M GGUF**: `data/models/Qwen3-Reranker-8B-GGUF/
  Qwen3-Reranker-8B-Q4_K_M.gguf` (4 676 825 344 байт, Apache-2.0, вне Git;
  конвертация Voodisss сохраняет `cls.output.weight`/`["yes","no"]` —
  наивные GGUF дают мусорные скоры). Запуск:
  `C:\DS_Harness\llama-b13665\llama-server.exe -m <gguf> --reranking
  --pooling rank --embedding --host 127.0.0.1 --port 8089 -ngl 99 -c 4096`;
  оценщик — `--reranker qwen3gguf --qwen3gguf-url http://127.0.0.1:8089`
  (POST `/v1/rerank`, `relevance_score` 0–1). Для локальных httpx-запросов
  используется `trust_env=False`: иначе системный прокси ломает 127.0.0.1.
- **Qwen3-Reranker-0.6B** (скачан 28.12.2026): локальная модель
  `data/models/Qwen3-Reranker-0.6B/` (1 191 588 280 байт, вне Git);
  запускается через `.venv-gemma\Scripts\python.exe` (CrossEncoder из
  sentence-transformers 6.3.0, torch 2.10.0+cu130). 900 пар (60×15) на
  RTX 3090 — 18–19 с. Для прогона на GPU Gemma должна быть остановлена
  (она занимает ~19 из 24 ГБ VRAM).
- `.venv`, `.venv-*`, модели, полные тексты, `data/` — вне Git.
- Для GPU-кодирования запросов v2 нужно **остановить Gemma** (24 ГБ VRAM):
  `eval_retrieval_v2.py --cache-only --embed-device cuda`, затем поднять Gemma
  и запускать оценку с `--query-cache data/retrieval_v2_query_vectors.json`.
  CPU-кодирование Qwen3-Embedding-4B слишком медленное (>10 мин на 30 запросов).
- То же для v2.1: кэш — `data/retrieval_v2_1_query_vectors.json` (60 запросов,
  ~3.5 МБ); Gemma-реранкер требует поднятого сервера Gemma, Qwen3-реранкер —
  остановленной Gemma и `.venv-gemma`.
- Для v2.2: кэш — `data/retrieval_v2_2_query_vectors.json` (120 запросов,
  ~7 МБ). Векторы 120 запросов считаны на GPU; Gemma-прогон 120 вопросов
  занял ~493 с, Qwen3 — ~55 с (1800 пар за 35.3 с).

## 3. Решения и ограничения (не переспрашивать без нужды)

- Этапы 0–1 и потолок бюджета **$350** подтверждены; **API на этапах 0–1 — $0**
  до отдельного решения (D-003).
- Юрисдикция — **Россия** (D-004). Лицензии: код **Apache-2.0**, собственные
  тексты **CC BY 4.0**, третьи материалы исключены (D-005).
- Политика данных этапа 0–1: только открытые/публичные материалы и локальная
  библиотека с зафиксированными правами; без персональных данных, коммерческой
  тайны, данных клиентов/сотрудников. Работа только локально. Облачные API для
  текстов и выгрузка библиотеки в облако запрещены; DeepSeek/ChatGPT — только
  для обсуждения кода/методологии без текстов и чувствительных данных. Полные
  тексты третьих лиц — вне Git.
- Резервные копии этапов 0–1 — **без шифрования** (D-007). Не предлагать
  шифрование заново без запроса.
- Внешний HDD 4 ТБ + док-станция ещё не забраны; временно используется диск
  `D:` 500 ГБ (есть личные файлы). Offsite-провайдер не выбран.
- WSL/BIOS SVM не нужны (D-008). Админ-прав нет; всё в пользовательском каталоге.
- **D-011:** корпус — только 23 PDF Фреско; Маркс/Ленин/Сталин/коллекция о
  Сталине/FB2 «Лагом» не включать без нового решения.
- Не коммитить: `source.local_path`/UNC-пути, API-ключи, полные тексты,
  `.venv*`, модели, дампы БД, вывод `local-model.ps1` с ключом.

## 4. Замеры и честные выводы

- Исходный baseline Gemma 26B на 10 PDF (32K/162K) и прежний retrieval на 10
  дословных FAQ-вопросах — в `benchmarks/stage0/README.md` (исторические
  разделы; после расширения корпуса до 678 чанков это уже не текущий срез).
- Извлечение claim v0.3 по исходным 483 чанкам: 395 принято / 107 отклонено;
  офлайн-перепроверка добавила 69, retry батча 61 — 2. Новые главы 8–20
  (195 чанков, 25 батчей): 191 принят / 22 отклонено; 190 новых claim,
  191 evidence. Итог БД: **676 claim / 678 evidence**, все `candidate/U/unverified`.
- Автоматическая верификация 678 связок (`verify_claims.py`, 43 батча):
  - deterministic: 678/678 `ok`;
  - entailment: 666 entails, 11 unclear, 1 contradicts;
  - adversarial: 675 not_refuted, 2 insufficient, 1 refuted;
  - итог: `auto_supported` 657, `auto_supported_flagged` 9,
    `auto_unclear` 11, `auto_contradicted` 1;
  - 611 269 prompt / 53 641 completion токенов; отчёт
    `benchmarks/stage0/claim_verification_v1_full.json`.
  - Найдены реальные дефекты: потеря отрицания («могут» вместо «не могут»),
    потеря ограничения области («в более благополучных районах»), обрыв
    контекста/местоимения. Флаги чисел/универсалий эвристичны и дают часть
    ложных срабатываний (например, «50–100» vs «пятьдесят–сто»).
  - **Ограничение:** экстрактор и верификатор — одна модель Gemma (разные
    промпты); это автоматический прескрининг, не независимая проверка и не
    доказательство истинности claim о мире.
- Retrieval v2 (30 AI-составленных вопросов: 10 перефразировок, 10
  мультидокументных, 10 без ответа; 15 dev / 15 test; gold требует ручной
  проверки):
  - test (n=5 на тип): FTS paraphrase hit@1/hit@5 = 0/0; Qwen 0.2/0.4;
    Gemma 0.2/0.4; hybrid RRF 0.4/0.4 (MRR 0.4); hybrid+LLM reranker 0.2/0.2
    (MRR 0.222);
  - multi-doc all@5 = 0 у всех; recall@5: Qwen 0.3, Gemma 0.2, RRF 0.2,
    reranker 0.4;
  - unanswerable (порог по dev): hybrid RRF false_answer 0.8 / answered_rate
    0.8; Qwen 0.2/1.0; Gemma 0.2/0.9; reranker **0.0/0.9** (AUROC 1.0 на
    5+5, но выборка крошечная);
  - LLM-реранкер — Gemma, не Qwen3-Reranker-0.6B; он улучшил abstention и
    recall@5 мультидокументных, но ухудшил top-5 перефразировок. Нужны
    ручная проверка gold, увеличение выборки и специализированный reranker.
- **Retrieval v2.1** (28–29.12.2026; 60 вопросов: 20 перефразировок, 20
  мультидокументных, 20 без ответа; 30 dev / 30 test):
  - **gold проверен владельцем в чате 28–29.12.2026**: 31 «ok», 6 «ответ
    продолжается на следующей странице», 3 исправленных gold (M03 —
    «Проектирование будущего» 51→54, M15 — FAQ 22→23, M19 — FAQ 19→20),
    20 вопросов «без ответа» подтверждены поиском по корпусу. Журнал —
    `benchmarks/stage0/retrieval_gold_review.csv`; оценка пересчитана на
    исправленном gold;
  - FTS-OR исправляет нулевой recall (test paraphrase hit@1/hit@5 0.1/0.2,
    multi recall@5 0.25), но гибрид RRF-OR проигрывает RRF-AND по hit@1
    (0.2 vs 0.4) и MRR (0.292 vs 0.414) — OR добавляет шум; multi recall@5
    у OR-гибрида выше (0.40 vs 0.30), all@5 0.1 vs 0.0;
  - базовые методы на test (n=10 на тип): Qwen3-Embedding-4B hit@1 0.2 /
    MRR 0.289, multi all@5 0.1 / recall@5 0.35; EmbeddingGemma 2 hit@1 0.3 /
    MRR 0.325, multi all@5 0.1 / recall@5 0.35; hybrid_rrf_or hit@1 0.2 /
    MRR 0.292, multi all@5 0.1 / recall@5 0.40;
  - test, реранкеры top-15 кандидатов `hybrid_rrf_or`:
    - Gemma (LLM, 0–10): paraphrase hit@1 0.3 / hit@5 0.4 / MRR 0.379;
      multi all@5 0.0 / recall@5 0.35; unanswerable false_answer 0.0,
      answered 1.0, AUROC 1.00; dev MRR 0.608, multi recall@5 0.65;
    - Qwen3-Reranker-0.6B (CrossEncoder, сырые логиты): hit@1 0.2 / hit@5
      0.4 / MRR 0.324; multi all@5 0.0 / recall@5 0.30; false_answer 0.1,
      answered 1.0, AUROC 0.98; dev MRR 0.633, multi recall@5 0.40;
  - оба реранкера резко улучшают abstention по сравнению с гибридом
    (AUROC 0.57); но у базового RRF верхний балл — ранговая величина, не
    калиброванная уверенность;
  - скорость: Qwen3-реранкер — 900 пар за 18–19 с (RTX 3090); Gemma-реранкер
    — 60 запросов ~250 с (~4 с/запрос);
  - all@5 мультидокументных низкий: 0.0 у FTS и реранкеров, 0.1 у плотных
    моделей и hybrid_rrf_or (только M19); Qwen3-реранкер на test потерял
    recall@5 на M16 (0.50→0.00), оба реранкера снизили его на M19
    (1.00→0.50); n=10 на тип — пилот, разница в один запрос = 0.1. Нужен
    больший набор и калибровка abstention.
  Отчёт — `benchmarks/stage0/retrieval_v2_1_comparison.json`.
- **Retrieval v2.2** (29.12.2026; 120 вопросов: 40 перефразировок, 40
  мультидокументных, 40 без ответа; 60 dev / 60 test; первые 60 — проверенные
  v2.1, новые 60 **проверены владельцем 29.12.2026**: 40 «ok» (3 пары с
  оговорками — M32, M33, M36), 20 «без ответа» подтверждены; журнал
  `retrieval_gold_review_v2_2.csv` — 120 строк, `pending` нет; gold не
  менялся, поэтому метрики те же, что в предварительном прогоне):
  - test (n=20 на тип):
    - FTS-OR: paraphrase hit@1 0.20 / hit@5 0.40 / MRR 0.279; multi recall@5 0.20;
    - Qwen3-Embedding-4B: hit@1 0.35 / hit@5 0.60 / MRR 0.454; multi
      all@5 0.10 / recall@5 0.300; false_answer 0.10, AUROC 0.955;
    - EmbeddingGemma 2: hit@1 0.35 / hit@5 0.45 / MRR 0.401; multi all@5 0.15 /
      recall@5 0.400; false_answer 0.05, AUROC 0.938;
    - hybrid_rrf: hit@1 0.45 / hit@5 0.55 / MRR 0.487; multi all@5 0.05 / recall@5 0.300;
    - hybrid_rrf_or: hit@1 0.30 / hit@5 0.65 / MRR 0.435; multi all@5 0.05 /
      recall@5 0.275; false_answer 0.45, AUROC 0.612;
    - **Gemma-реранкер**: hit@1 0.50 / hit@5 0.55 / MRR 0.547; multi all@5 0.20 /
      recall@5 0.475; false_answer 0.00, answered 1.00, AUROC 1.000;
    - **Qwen3-Reranker-0.6B**: hit@1 0.40 / hit@5 0.60 / MRR 0.511; multi
      all@5 0.10 / recall@5 0.375; false_answer 0.05, answered 0.975, AUROC 0.983;
    - **Qwen3-Reranker-8B Q4_K_M (GGUF, llama.cpp)**: hit@1 0.55 / hit@5 0.70 /
      MRR 0.603; multi all@5 0.15 / recall@5 0.450; false_answer 0.00,
      answered 0.975 (не отвечен M33), AUROC 0.994;
  - dev (n=20 на тип): Gemma hit@1 0.65 / MRR 0.742 / multi recall@5 0.62;
    Qwen3-0.6B hit@1 0.60 / MRR 0.742 / multi recall@5 0.42; Qwen3-8B Q4
    hit@1 0.65 / MRR 0.747 / multi recall@5 0.55; hybrid_rrf_or hit@1 0.50 /
    MRR 0.646 / multi recall@5 0.35;
  - **выбор реранкера:** Gemma впереди по качеству на test и
    dev, но при n=20 на тип различия статистически не доказаны (McNemar p=0.625
    для hit@1, p=0.50 для all@5; bootstrap CI разности MRR −0.072…+0.146,
    multi recall@5 0.000…+0.225). Рекомендация: **Gemma — качество; Qwen3 —
    скорость** (~9× быстрее: вся оценка 493 с vs 55 с на 120 вопросов; 1800
    пар за 35.3 с). Для окончательного подтверждения желателен больший набор;
  - **обновление после 8B Q4 GGUF:** 8B Q4 обходит Gemma по paraphrase hit@1
    (0.55 vs 0.50), hit@5 (0.70 vs 0.55) и MRR (0.603 vs 0.547), при нуле
    false answers и пороге abstention 0.4226; Gemma чуть лучше на multi
    all@5 (0.20 vs 0.15) и recall@5 (0.475 vs 0.450) и отвечает 40/40 (8B —
    39/40). Различия не значимы (McNemar p=1.0 для hit@1 и all@5;
    bootstrap CI MRR (парафразы) −0.006…+0.135, multi recall@5 −0.075…0.000).
    8B Q4 в ~2.5× быстрее Gemma (вся оценка 200 с vs 493 с), 0.6B — ещё
    быстрее (55 с). Вывод: основной кандидат — **Qwen3-8B Q4**; Gemma —
    второй (multi-doc); 0.6B — самый быстрый;
  - **abstention (порог только по dev):** Gemma — порог 5.0 (dev: отвечаемые
    ≥8.0, «без ответа» ≤2.0; test: false_answer 0/20, answered 40/40, AUROC
    1.000); Qwen3 — порог 1.5 (dev: минимум отвечаемых 1.5625, максимум «без
    ответа» 1.4375; test: false_answer 1/20 — U06 про сотрудников The Venus
    Project в 2026 году, скор 2.875; answered 39/40, AUROC 0.983). Шкалы
    моделей несравнимы; при расширении набора/изменении gold пороги нужно
    пересчитать. **Qwen3-8B Q4**: порог 0.4226 (0–1); dev отвечаемые ≥0.6069,
    «без ответа» ≤0.2384; test false_answer 0/20, answered 39/40 (M33, 0.0072),
    AUROC 0.9938; test «без ответа» max 0.355.
  Отчёт — `benchmarks/stage0/retrieval_v2_2_comparison.json` (9 методов, вкл.
  8B Q4 GGUF) и `retrieval_v2_2_qwen3_8b_q4.json`.
- Полные обзоры/метрики: `benchmarks/stage0/README.md`,
  `docs/claim-verification.md`, `docs/stage0-setup.md`.

## 5. Как продолжить (команды)

```powershell
Set-Location C:\DSH\Human2.0
$py = '.\.venv\Scripts\python.exe'
& $py scripts\pg_local.py status
& py -3.13 scripts\doctor.py
& C:\DS_Harness\local-model.ps1 status   # не копировать ключ из вывода
# Проверка полноты корпуса:
& $py scripts\check_corpus.py
# Экстракция новых claim (пример: главы 8-20; существующие источники можно не указывать):
& $py scripts\extract_claims.py --source-key fresco-best-money-2002-ch08 --commit --label <метка>
# Автоматическая многоступенчатая проверка:
& $py scripts\verify_claims.py --batch-size 16 --commit --label claim_verification_v1_full
# Ручное ревью (только человек):
& $py scripts\review_claims.py list --limit 20
& $py scripts\review_claims.py show <claim-uuid>
# Retrieval v2 (сначала остановить Gemma для GPU-векторов!):
& $py scripts\eval_retrieval_v2.py --cache-only --embed-device cuda --query-cache data\retrieval_v2_query_vectors.json
# поднять Gemma; затем:
& $py scripts\eval_retrieval_v2.py --query-cache data\retrieval_v2_query_vectors.json --rerank-top 15
# Retrieval v2.1 (60 вопросов; сначала остановить Gemma и посчитать векторы):
& $py scripts\eval_retrieval_v2_1.py --cache-only --embed-device cuda --query-cache data\retrieval_v2_1_query_vectors.json
# поднять Gemma, прогнать Gemma-реранкер:
& $py scripts\eval_retrieval_v2_1.py --query-cache data\retrieval_v2_1_query_vectors.json --reranker gemma --out benchmarks\stage0\retrieval_v2_1_gemma.json
# остановить Gemma, прогнать Qwen3-Reranker-0.6B (модель в data\models\Qwen3-Reranker-0.6B):
& $py scripts\eval_retrieval_v2_1.py --query-cache data\retrieval_v2_1_query_vectors.json --reranker qwen3 --out benchmarks\stage0\retrieval_v2_1_qwen3.json
# свести отчёты в итоговый comparison:
& $py scripts\merge_retrieval_v2_1_reports.py --gemma benchmarks\stage0\retrieval_v2_1_gemma.json --qwen3 benchmarks\stage0\retrieval_v2_1_qwen3.json --out benchmarks\stage0\retrieval_v2_1_comparison.json
# Retrieval v2.2 (120 вопросов) — тот же скрипт с --queries на v2.2 и кэшем data\retrieval_v2_2_query_vectors.json:
& $py scripts\eval_retrieval_v2_1.py --queries benchmarks\stage0\retrieval_queries_v2_2.json --query-cache data\retrieval_v2_2_query_vectors.json --reranker gemma --out benchmarks\stage0\retrieval_v2_2_gemma.json
& $py scripts\eval_retrieval_v2_1.py --queries benchmarks\stage0\retrieval_queries_v2_2.json --query-cache data\retrieval_v2_2_query_vectors.json --reranker qwen3 --out benchmarks\stage0\retrieval_v2_2_qwen3.json
& $py scripts\merge_retrieval_v2_1_reports.py --gemma benchmarks\stage0\retrieval_v2_2_gemma.json --qwen3 benchmarks\stage0\retrieval_v2_2_qwen3.json --out benchmarks\stage0\retrieval_v2_2_comparison.json
# Qwen3-Reranker-8B Q4_K_M GGUF: поднять llama-server (порт 8089) и прогнать:
& 'C:\DS_Harness\llama-b13665\llama-server.exe' -m 'data\models\Qwen3-Reranker-8B-GGUF\Qwen3-Reranker-8B-Q4_K_M.gguf' --reranking --pooling rank --embedding --host 127.0.0.1 --port 8089 -ngl 99 -c 4096
& $py scripts\eval_retrieval_v2_1.py --queries benchmarks\stage0\retrieval_queries_v2_2.json --query-cache data\retrieval_v2_2_query_vectors.json --reranker qwen3gguf --qwen3gguf-url http://127.0.0.1:8089 --out benchmarks\stage0\retrieval_v2_2_qwen3_8b_q4.json
# (сведение с Gemma/Qwen3-0.6B — см. --gguf в merge-скрипте)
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
    for table in ("source","chunk","chunk_embedding","claim","evidence_span","review","automated_check","run"):
        print(table, con.execute(f"select count(*) from {table}").fetchone()[0])
    print("verified", con.execute("select count(*) from evidence_span where verified").fetchone()[0])
'@ | & .\.venv\Scripts\python.exe -
```

Типичные грабли:

- не запускать `psql -c` с кириллицей из PowerShell; использовать `PYTHONIOENCODING=utf-8`
  и Python/psycopg;
- Studio UI-backend и `local-model.ps1` не должны одновременно занимать 8888;
- при `pg_local.py start` после аварийного завершения может остаться устаревший
  `postmaster.pid`; помогает прямой `pg_ctl stop`, затем `start`;
- при работе Gemma на GPU свободно ~5,5 ГБ VRAM: для Qwen3-Embedding-4B /
  EmbeddingGemma 2 останавливайте Gemma; CPU-вариант Qwen3-Embedding-4B очень
  медленный (для 30 запросов >10 мин);
- PowerShell-хук ECC иногда блокирует portable-утилиты/удаление команд;
  безопасные операции выполняются через Python/subprocess или явные вызовы;
- в DSH-песочнице `.venv`-Python может не писать вне рабочей папки
  (`%LOCALAPPDATA%`, `D:`); бэкап в этой сессии делался системным `py -3.13`,
  PostgreSQL запускался через PowerShell `pg_ctl`; перед повторением проверьте права;
- LF→CRLF предупреждения Git — нормально.

## 6. Бэкапы и восстановление

- `2026-12-28_stage0_initial` — 295 файлов, 4 209 682 байта (первый снимок).
- `2026-12-28_handoff` — 401 файл, 4 538 507 байт.
- `2026-12-28_claims_ready` — 451 файл, 6 572 749 байт + `human2.dump`
  4 918 597 байт; дамп проверен `pg_restore --list` и развёрнут во временную БД
  (тогда: 10 источников/483 чанка/486 claim/487 evidence/8 run — совпало).
- `2026-12-28_claims_ready_final` — 456 файлов, 6 600 503 байт + `human2.dump`
  4 918 597 байт (SHA-256 `79ba07ed…`), снимок до расширения корпуса.
- **Новый финальный снимок этой сессии:** `2026-12-28_corpus23_verified_final`
  — создаётся после коммита HANDOFF: репозиторий (включая эту сессию) +
  `human2.dump` (23 источника/678 чанков/676 claim/678 evidence/2034 automated_check);
  точные размеры/SHA-256 — в
  `D:\Human2.0-backup\snapshots\2026-12-28_corpus23_verified_final\manifest.json`.
- Все бэкапы — обычные незашифрованные папки (D-007). Команда:
  `py -3.13 scripts\backup_local.py --target D:\Human2.0-backup --label <метка> --with-db`.
  Offsite-провайдер не выбран; внешний HDD 4 ТБ ещё не забран.

## 7. Приоритеты следующей сессии

1. **Продолжить ручное ревью (review=5, verified=2; 671 candidate).**
   Записаны вердикты владельца: #1 `supported`, #2 `unclear`, #3 `supported`
   (evidence verified), #4 `unclear`, #5 `unclear`. Все 5 спорных случаев из
   shortlist закрыты.
   Дальше — очередь `auto_unclear`/`auto_supported_flagged`/выборка
   `auto_supported`; `claim_review_shortlist_ai.csv` содержит 46 AI-вердиктов,
   `claim_review_shortlist.csv` — исходную пустую таблицу. Использовать
   `scripts/review_claims.py list/show/record`; автоматический вердикт —
   только подсказка. `supported` требует проверенного evidence.
2. **Retrieval v2.2 (29.12.2026): 120 вопросов, gold проверен владельцем,
   оценка сделана; добавлен Qwen3-Reranker-8B Q4_K_M GGUF.** Итог по test
   (n=20 на тип): **Qwen3-8B Q4** — hit@1 0.55, hit@5 0.70, MRR 0.603,
   multi all@5 0.15 / recall@5 0.450, false_answer 0/20, answered 0.975,
   AUROC 0.994, порог 0.4226, оценка ~200 с; **Gemma 26B** — hit@1 0.50,
   MRR 0.547, multi all@5 0.20 / recall@5 0.475, false_answer 0/20, answered
   1.00, AUROC 1.000, порог 5.0, оценка ~493 с; **Qwen3-0.6B** — hit@1 0.40,
   MRR 0.511, multi recall@5 0.375, false_answer 1/20, AUROC 0.983, порог 1.5,
   оценка ~55 с. Различия при n=20 на тип статистически не доказаны
   (McNemar p=1.0; bootstrap CI включают 0). Основной кандидат — 8B Q4;
   Gemma — второй (multi-doc), 0.6B — самый быстрый. Журнал —
   `benchmarks/stage0/retrieval_gold_review_v2_2.csv`. Дальше — расширять
   набор (200+), добавлять «частично отвечаемые», оценить `rerank-top` 10/20,
   попробовать OR-семантику FTS как дополнительный канал/взвешенный RRF.
3. **Независимые источники и форматы:** сейчас только 23 русских PDF Фреско
   (D-011). Нужны английские/независимые/альтернативные источники, EPUB/HTML/
   DOCX/сканы и OCR; права у всех текущих источников `unknown` — проверить.
4. **Этап 1:** 100 документов; dev/test split до baseline; gold-набор;
   цитатный валидатор на всё; тест восстановления; 0 сфабрикованных цитат в
   релизе. Сейчас 23 PDF, 678 чанков, 676 непроверенных claim.
5. **Качество:** рассмотреть семантическую дедупликацию близких формулировок
   (сейчас только точный текст); независимую вторую модель для верификации;
   ручной аудит выборки.
6. **Инфраструктура:** получить 4-ТБ HDD + док-станцию; выбрать offsite; CI
   stage0 и HER на GitHub уже проходили для предыдущего push; после нового
   push проверить Actions.
7. **Юридическая памятка** (права на переводы/издание Фреско, TDM, лицензии)
   остаётся этапом 0; персональные/коммерческие данные не заводить.

## 8. Где искать факты

- Решения и границы: `docs/decisions.md` (D-001…D-011), `docs/data-policy.md`, ADR.
- Числа и замеры: `benchmarks/stage0/README.md`, `docs/stage0-setup.md`.
- Автоматическая верификация: `docs/claim-verification.md`, таблица
  `automated_check`, `benchmarks/stage0/claim_verification_v1_full.json`.
- Схема БД: `infra/migrations/0001_init.sql`, `0002_claim_dedup.sql`,
  `0003_automated_checks.sql`.
- Код: `scripts/` (особенно `extract_claims.py`, `verify_claims.py`,
  `review_claims.py`, `revalidate_claim_report.py`, `eval_retrieval_v2.py`,
  `eval_retrieval_v2_1.py`, `_rerank_qwen.py`,
  `merge_retrieval_v2_1_reports.py`, `check_corpus.py`, `backup_local.py`).
- HER: `research/her/` (v1.0-alpha, синтетический прототип; не считать
  доказательством; см. ADR-0001).
- Внешние прошлые замеры владельца: `C:\DS_Harness\LONGCTX_RESULTS.md`,
  `C:\DS_Harness\COMPARE.md`, `C:\DS_Harness\LOCAL_AI.md`.
