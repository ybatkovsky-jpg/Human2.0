# Этап 0: что нужно сделать вручную и как ставится среда

**Срез на 28.12.2026.** Текущая сессия работает без прав администратора.
Проверка показала:

- виртуализация в прошивке выключена (`Virtualization Enabled In Firmware: No`);
- WSL-дистрибутива нет;
- подключён временный внешний диск 500 ГБ (USB 2.0, `D:`, свободно
  ~341 ГБ; на нём есть личные файлы — их не трогаем); внешний HDD 4 ТБ
  с док-станцией ещё не забран из магазина.

Без включённой SVM/Virtualization WSL2 и Docker Desktop не запустятся —
это требует перезагрузки и входа в BIOS, поэтому шаг выполняет владелец.

## Шаг 1. Включить виртуализацию (владелец, BIOS)

На плате Gigabyte B550 GAMING X V2 обычно:

1. Перезагрузиться и войти в BIOS (`Del`/`F2`).
2. `Settings → Advanced → CPU Configuration → SVM Mode → Enabled`
   (название меню может отличаться; искать SVM / Virtualization / AMD-V).
3. `Save & Exit` (F10), загрузиться в Windows.
4. Проверить в PowerShell:

```powershell
systeminfo.exe | Select-String "Virtualization"
```

Должно быть: `Virtualization Enabled In Firmware: Yes`.
Либо запустить `python scripts/doctor.py` — строка
`virtualization_firmware` должна быть `OK`.

## Шаг 2. Резервная копия

Временная копия уже размещается на `D:` в отдельной папке
`D:\Human2.0-backup\snapshots\...`. Простой скрипт:

```powershell
python scripts/backup_local.py --target D:\Human2.0-backup --label 2026-12-28_stage0_initial
```

Копия не шифруется (решение владельца D-007): пароли не нужны, файлы
открываются проводником. Когда приедет HDD 4 ТБ + док-станция:

1. Включить док-станцию в сеть/USB, дождаться появления диска.
2. Проверить:

```powershell
Get-Disk | Format-Table Number,FriendlyName,Size,BusType
```

3. Сделать на нём отдельную копию тем же скриптом. Диск не форматировать
   вслепую — сначала проверить, что на нём нет нужных данных.

## Шаг 3. Установить WSL2 + Ubuntu (после SVM, PowerShell от администратора)

```powershell
wsl --install -d Ubuntu
```

После перезагрузки создать пользователя Ubuntu и проверить:

```powershell
wsl --list --verbose
```

Ожидается `VERSION 2`. Если версия 1:

```powershell
wsl --set-version Ubuntu 2
```

## Шаг 4. Проверить GPU в WSL

Внутри Ubuntu:

```bash
nvidia-smi
```

Ожидается RTX 3090. Если GPU не виден, проверить установленный
Windows-драйвер NVIDIA и `nvidia-smi` в Windows.

## Шаг 5. Базовая среда Ubuntu (делаем после шагов 1–4)

- Python 3.13 через `uv` (отдельное окружение проекта);
- Git (в Ubuntu) и клонирование репозитория;
- PostgreSQL + pgvector (в WSL или Docker Desktop);
- Ollama или llama.cpp после проверки GPU;
- лимит памяти WSL 40–44 ГБ.

Конкретные команды и проверки будут оформлены отдельным скриптом после
того, как среда станет доступна. `scripts/doctor.py` фиксирует текущее
состояние до и после установки.

## Текущий вывод

Пока не выполнены шаги 1–2, этап 0 не может перейти к замерам моделей.
Всё, что не требует WSL/GPU (реестры, схемы, документация, проверка
источников, тесты на CPU), можно делать параллельно.
