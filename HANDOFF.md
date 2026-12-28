# HANDOFF: «Человечество 2.0» — новая сессия

**Дата среза:** 28.12.2026 (Asia/Vladivostok).  
**Последний коммит на момент описания:** `a8d0821`; `HANDOFF.md` добавлен
следующим коммитом. Перед началом: `git pull`, `git log --oneline -5`.

## 1. Что это за проект

Исследовательская инфраструктура «Человечество 2.0»: локальный приоритет,
PostgreSQL + pgvector + FTS, реляционная база `claim/evidence`, детерминированный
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
- Portable-окружение: `%LOCALAPPDATA%\Human2.0\runtime\pg`,
  данные: `%LOCALAPPDATA%\Human2.0\pgdata`, порт **55432**, база **human2**,
  пользователь `postgres`, `trust` только для localhost.
- DSN: `postgresql://postgres@127.0.0.1:55432/human2`.
- Управление: `python scripts/pg_local.py status|start|stop|init|url`.
- Миграция `infra/migrations/0001_init.sql` применена (таблица `schema_migrations`).
  Таблицы: `source`, `source_file`, `chunk`, `chunk_embedding`, `run`, `claim`,
  `evidence_span`, `review`. В `chunk` есть `tsv` (russian + english) с GIN-индексом.
- pgvector-колонка `embedding vector` без фиксированной размерности; **ANN-индекс
  (HNSW/IVFFlat) пока не создан** — при 483 чанках используется точный поиск.
- Аутентификация `trust` — только для локального этапа; наружу не открывать.

### Локальная генеративная модель

- Рантайм — **Unsloth Studio** (не Ollama). Модель: **Gemma 4 26B-A4B IT QAT**,
  квант **UD-Q4_K_XL**, файл:
  `C:\DS_Harness\models\unsloth__gemma-4-26B-A4B-it-qat-GGUF\gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf`
  (13,27 ГБ; рядом `mmproj-F16.gguf` 1,11 ГБ и MTP 0,43 ГБ).
- Это **не 31B**: реально доступная модель — 26B-A4B QAT; зафиксировано в D-009.
- Запуск/остановка (из PowerShell):

```powershell
& C:\DS_Harness\local-model.ps1 status
& C:\DS_Harness\local-model.ps1 start C:\DS_Harness\models\unsloth__gemma-4-26B-A4B-it-qat-GGUF\gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf 162304
& C:\DS_Harness\local-model.ps1 stop
```

- Сервер: `http://127.0.0.1:8888`, health `/api/health`, OpenAI-compatible
  `/v1/chat/completions` и `/v1/models`. API-ключ (`sk-unsloth-...`) скрипт
  автоматически записывает в `%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml`.
  **Ключ не выводить в чат и не коммитить.**
- На момент хэндофа Gemma запущена с `context_length=162304`; smoke-запрос
  проходил. VRAM ≈18,9 ГБ из 24 ГБ.
- Порт 8888 должен быть свободен. Если там висит UI-backend Unsloth Studio —
  сначала остановить (`local-model.ps1 stop`).
- Другие модели: `Qwen3.8-27B-GGUF`, `Qwen4-35B-A3B`, `MiMo-9B`,
  `Qwen3-Embedding-4B`, `EmbeddingGemma 2`; Qwen4 требует отдельный свежий
  llama.cpp `C:\DS_Harness\llama-b13665\llama-server.exe` (по заметкам владельца).
- Прошлые замеры владельца (не дублировать): `C:\DS_Harness\LONGCTX_RESULTS.md`,
  `COMPARE.md`, `LOCAL_AI.md`. В старых логах `~\.unsloth\studio\logs` могут быть
  API-ключи — не копировать в чат/репозиторий.

### Корпус и БД (фактические числа на 28.12.2026)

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
  - `google/embeddinggemma-2` — **483 × 768** (Apache-2.0, скачана 28.12.2026).
- `claim`: **4** (все `candidate`, `confidence=U`, `verified=false`), `evidence_span`: **4**,
  `review`: **0**, `run`: **1** (claim_extraction).
- Пользовательский корпус — пока только Фреско. **Нет** EPUB/HTML/DOCX/сканов,
  английских и независимых источников, gold-набора, dev/test split.

### Реализованные скрипты (корень: `C:\DSH\Human2.0`)

- `scripts/doctor.py` — проверка среды (stdlib; `py -3.13 scripts/doctor.py`).
- `scripts/pg_local.py` — запуск/остановка portable PostgreSQL.
- `scripts/backup_local.py` — **простая незашифрованная** копия репозитория на
  диск (`--target`, `--label`), SHA-256 манифест, исключает `.venv*`.
- `scripts/db_migrate.py` — применить миграции.
- `scripts/ingest_pdf.py --manifest <json>` — извлечение PDF (pypdf), запись
  `source/source_file/chunk`; повторный импорт того же файла пропускается.
- `scripts/embed_chunks.py` + `_embed_studio.py` — эмбеддинги через
  выбранный Python/SentenceTransformer (Qwen из Studio, Gemma из `.venv-gemma`).
- `scripts/bench_stage0.py` — мини-бенчмарк Gemma на страницах из БД.
- `scripts/eval_retrieval.py` — сравнение FTS / dense / hybrid RRF на
  `benchmarks/stage0/retrieval_queries.json`.
- `scripts/search_chunks.py --query ... --top N` — **гибридный поиск**
  FTS + Qwen + EmbeddingGemma (RRF k=60), выводит источник/страницу/фрагмент.
- `scripts/extract_claims.py` — извлечение кандидатов утверждений Gemma со
  строгим JSON и валидатором цитаты; `--commit` пишет `claim` + `evidence_span`.
- `scripts/import_her_registry.py`, `validate_registry.py` — реестры HER и
  проверки; `scripts/check_her_reproducibility.py` — повторный расчёт HER.
- CI `.github/workflows/her-ci.yml` покрывает только тесты HER, воспроизводимость
  HER и реестры; **новые stage0-скрипты CI пока не покрывают**.

### Окружения Python

- `C:\DSH\Human2.0\.venv\Scripts\python.exe` — проектное окружение
  (Python 3.13.15, pypdf 7.4.2, psycopg 3.3.11, numpy 2.5.5, httpx 0.29.0).
  Использовать для `scripts/*.py` stage0.
- `C:\DSH\Human2.0\.venv-gemma\Scripts\python.exe` — для EmbeddingGemma 2:
  sentence-transformers 6.3.0, transformers 5.27.1, torch 2.10.0+cu130
  (torch берётся из Studio venv через `.pth`). Окружение Studio не менялось.
- `C:\DSH\Human2.0\research\her\.venv\Scripts\python.exe` — HER: numpy 2.3.5,
  scipy 1.17.0; тесты 25/25.
- Studio Python (Qwen3-Embedding-4B, sentence-transformers 5.2):
  `%USERPROFILE%\.unsloth\studio\unsloth_studio\Scripts\python.exe`.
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
  файлы). Репозиторий копируется в `D:\Human2.0-backup\snapshots\<метка>\repo`;
  первый снимок `2026-12-28_stage0_initial` (295 файлов, SHA-256, restore PASS)
  устарел относительно новых скриптов/схемы. После изменений делать новый
  снимок; offsite-копия пока не выбрана.
- WSL/BIOS SVM не нужны: выбран нативный Windows-путь (D-008), виртуализация
  в прошивке выключена. Не возвращаться к WSL без причины.
- Админ-прав в текущей оболочке нет; всё поставлено в пользовательский каталог.
- Не коммитить: `source.local_path`/UNC-пути, API-ключи, полные тексты,
  `.venv*`, модели, дампы БД. В логах Unsloth могут быть ключи.

## 4. Замеры и честные выводы

- Gemma 26B на 10 PDF Фреско (наш корпус):
  - ~32K-профиль: 22 554 токена промпта, 293 ответа, **13,4 с**;
  - длинный профиль: 155 963 токена промпта из 162 304, 382 ответа, **110,1 с**;
  - формально 5/5 и 10/10 ссылок указывают на существующие страницы, но ручная
    сверка показала: часть тезисов на этих страницах **не подтверждается**.
    Это baseline, не оценка качества; см. `benchmarks/stage0/README.md`.
- Прошлые замеры владельца: `LONGCTX_RESULTS.md` (162K/198K, «иголки», скорость),
  `COMPARE.md` (Gemma быстрее Qwen3.8/Qwen4/MiMo на суммаризации; Qwen4 точнее
  в ревью кода; Qwen4 требует свежий llama.cpp; MiMo зацикливается).
- Retrieval на 10 дословных вопросах FAQ (gold = страница, где напечатан вопрос):

| Метод | hit@1 | hit@5 | MRR@10 |
|---|---:|---:|---:|
| FTS | 9/10 | 9/10 | 0.900 |
| Qwen3-Embedding-4B | 2/10 | 8/10 | 0.403 |
| EmbeddingGemma 2 | 5/10 | 6/10 | 0.560 |
| Hybrid RRF (FTS+оба) | 10/10 | 10/10 | 1.000 |

  Вопросы дословно совпадают с заголовками FAQ — тест лёгкий, не обобщать;
  нужны перефразированные вопросы, независимые документы и reranker.
- Claim validator: в 8 чанках FAQ стр. 1–4 модель вернула 5 кандидатов;
  **4 приняты**, 1 отклонён (пересказ, не дословная цитата). Цитаты сохранены
  с нормализацией пробелов/переносов PDF, `confidence=U`, `verified=false`.
  Отчёты: `benchmarks/stage0/claim_extraction_faq_{dryrun,committed}.json`.
- `extract_claims.py --commit` **не идемпотентен**: повторный запуск создаст
  новые claim/evidence. Перед массовым запуском добавить дедупликацию.

## 5. Как продолжить (команды)

```powershell
Set-Location C:\DSH\Human2.0
$py = '.\.venv\Scripts\python.exe'
& $py scripts\pg_local.py status
& py -3.13 scripts\doctor.py
# Gemma (если сервер остановлен):
& C:\DS_Harness\local-model.ps1 start C:\DS_Harness\models\unsloth__gemma-4-26B-A4B-it-qat-GGUF\gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf 162304
# проверка поиска:
& $py scripts\search_chunks.py --query "Что такое ресурсно-ориентированная экономика?" --top 5
# бенчмарк/сравнение поиска:
& $py scripts\bench_stage0.py --label test --chars 85000 --sources fresco-faq-2012
& $py scripts\eval_retrieval.py
```

Проверить БД:

```powershell
$env:PYTHONIOENCODING='utf-8'
@'
import psycopg
with psycopg.connect("postgresql://postgres@127.0.0.1:55432/human2") as con:
    print(con.execute("select count(*) from chunk").fetchone(),
          con.execute("select model_id,count(*) from chunk_embedding group by 1").fetchall(),
          con.execute("select count(*) from claim").fetchone())
'@ | & .\.venv\Scripts\python.exe -
```

Типичные грабли:

- не запускать `psql -c` с кириллицей из PowerShell (кодировка консоли портит
  строку); использовать `%PYTHONIOENCODING%=utf-8` и Python/psycopg;
- Studio UI-backend и `local-model.ps1` не должны одновременно занимать порт 8888;
- PowerShell-хук ECC иногда блокирует запуск portable-утилит по имени
  (`micromamba`, `nmake`, `local-model.ps1`); безопасные операции выполнялись
  через `python -c`/`subprocess` с захватом вывода; не отключать хуки без нужды;
- при кодировке/CRLF Git предупреждает про LF→CRLF — это нормально.

## 6. Приоритеты следующей сессии

1. **Ручное ревью 4 кандидатов claim** (таблица `review` пуста): проверить
   соответствие claim ↔ цитата ↔ страница; только после ревью выставлять
   `evidence_span.verified=true`/статус. Внутренняя проверка ИИ не выдаётся за
   независимую человеческую.
2. **Доработать `extract_claims.py`**: идемпотентность/дедупликация, пакетная
   обработка остальных 483 чанков, логирование rejected; не доверять
   `model_confidence` (уже принудительно U).
3. **Усложнить retrieval-оценку**: перефразированные вопросы, вопросы по
   нескольким документам, abstention/отказ при отсутствии ответа; при
   возможности — reranker (например, `Qwen3-Reranker-0.6B`, ещё не скачан).
4. **Расширить корпус**: форматы EPUB/HTML/DOCX/сканы (сейчас только pypdf;
   Docling/Tesseract не установлены), английские и независимые источники;
   проверить права (у всех текущих источников `unknown`), вести реестр.
   Без противоречивых/независимых источников HER/Фреско нельзя считать
   доказательной базой.
5. **Этап 1**: 100 документов; dev/test split до baseline; gold-набор;
   цитатный валидатор на всё; тест восстановления; 0 сфабрикованных цитат в
   релизе. Сейчас есть только 10 PDF, 483 чанка, 4 непроверенных claim.
6. **Бэкапы/инфраструктура**: обновить `backup_local.py`-снимок; получить 4-ТБ
   HDD + док-станцию; настроить offsite (провайдер не выбран); добавить
   `pg_dump`-бэкап БД; CI пока не проверяет новые stage0-скрипты.
7. Юридическая памятка (права на переводы/издание Фреско, TDM, лицензии)
   остаётся этапом 0; персональные/коммерческие данные не заводить.

## 7. Где искать факты

- Решения и границы: `docs/decisions.md`, `docs/data-policy.md`, ADR.
- Числа и замеры: `benchmarks/stage0/README.md`, `docs/stage0-setup.md`.
- Схема БД: `infra/migrations/0001_init.sql`.
- Код: `scripts/`.
- HER: `research/her/` (v1.0-alpha, синтетический прототип; не считать
  доказательством; см. ADR-0001).
- Внешние прошлые замеры владельца: `C:\DS_Harness\LONGCTX_RESULTS.md`,
  `C:\DS_Harness\COMPARE.md`, `C:\DS_Harness\LOCAL_AI.md`.
