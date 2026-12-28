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
- Временный внешний диск 500 ГБ (USB, `D:`, свободно ~341 ГБ; на нём есть
  личные файлы — их не трогаем). Внешний HDD 4 ТБ + док-станция ещё не
  забраны из магазина.
- Скрипт новой копии:

```powershell
python scripts/backup_local.py --target D:\Human2.0-backup --label <метка>
```

### GPU и Python

- RTX 3090 24 ГБ видна (`nvidia-smi`); драйвер 616.56.
- Python 3.13.15, `uv`, Git установлены.
- Владелец сообщает, что Gemma 31B и Qwen3-эмбеддинги уже есть; на этой
  машине `ollama` в PATH и стандартных каталогах (`~/.ollama`,
  `%LOCALAPPDATA%\Programs\Ollama`) пока не найден. Нужно найти рантайм
  или указать путь к моделям.

## Следующие шаги

1. Найти/запустить Ollama для Windows (или другой локальный рантайм) и
   проверить `ollama list`; при наличии — поставить EmbeddingGemma для
   сравнения с Qwen3-эмбеддингами.
2. Снять замеры Gemma 31B на 32K/64K/128K/162K: VRAM, KV-тип, GPU/CPU-слои,
   скорость и качество; сравнить 31B и 12B на одних задачах.
3. Обработать первые 10 документов (PDF/скан/таблицы, русский/английский)
   и проверить извлечение/повторы.
4. Реализовать схему `work/source/file/chunk/claim/evidence_span/review` в
   PostgreSQL и начать этап 1 (100 документов).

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
