# Многоступенчатая автоматическая верификация claim

**Статус:** автоматический прескрининг (triage), **не человеческое ревью**.
Таблица `automated_check` (миграция `0003_automated_checks.sql`) отделена от
человеческой таблицы `review` и от флага `evidence_span.verified`. После
автоматического прогона 28.12.2026: `review=0`, `verified=false` у всех
evidence, все claim — `candidate` / `confidence=U`. Затем владелец отдельно
записал 5 ручных вердиктов (2 `supported`, 3 `unclear`, 2 evidence
`verified=true`), 671 claim остаются `candidate`. Только человек может выставить
`supported` и `verified=true` через `scripts/review_claims.py record`.

## Этапы

1. **`deterministic`** (`verify_deterministic_v1`, без модели) — повторная
   проверка кода:
   - нормализованный срез `chunk.text[char_start:char_end]` равен цитате;
   - `quote_sha256` и `claim.text_sha256` совпадают;
   - страница evidence совпадает со страницей chunk, source/chunk существуют;
   - ожидаемое состояние `candidate/U/verified=false` (флаг, если уже изменено
     человеком).
   Дополнительные эвристические флаги (не приговор): `short_quote`,
   `possible_overgeneralization` (в claim появилось универсальное слово
   «все/каждый/никогда…», которого нет в цитате), `number_not_in_quote`
   (арабское число claim отсутствует в цитате).
2. **`entailment`** (`verify_entailment_v0.1`, локальная Gemma) — по паре
   `claim + quote + chunk` оценивает, является ли claim верным сжатием
   фрагмента или он обобщает/искажает/добавляет условия. Вердикты:
   `entails`, `contradicts`, `unclear`; флаги `overgeneralization`,
   `scope_shift`, `missing_context`, `not_checkable`, `other`.
3. **`adversarial`** (`verify_adversarial_v0.1`, отдельный вызов Gemma) —
   скептическая попытка опровергнуть claim по тому же фрагменту. Вердикты:
   `not_refuted`, `refuted`, `insufficient`. Это не доказательство истинности
   claim вне текста.
4. **Агрегация** в отчёте:
   - `auto_supported`: детерминированно `ok`, `entails`, `not_refuted`, нет
     серьёзных флагов;
   - `auto_supported_flagged`: те же вердикты, но есть флаг возможного
     обобщения/потери контекста/числа;
   - `auto_contradicted`: `contradicts` или `refuted`;
   - `auto_unclear`: `unclear` / `insufficient` или расхождение этапов;
   - `auto_tech_failed`, `auto_error`, `incomplete` — технические состояния.

## Таблица и просмотр

Каждый этап пишется в `automated_check` отдельной строкой:
`run_id, claim_id, evidence_id, stage, verdict, confidence, flags, reason,
details, model_id, prompt_version, created_at`. Представление
`automated_check_latest` показывает последнюю запись по
`(evidence_id, stage)`.

```powershell
# полный прогон (батчи по 12–16 связок; коммит в automated_check + run)
python scripts/verify_claims.py --batch-size 16 --commit --label claim_verification_v1_full
# точечно/дозапуск после изменения промпта
python scripts/verify_claims.py --claim-id <claim-uuid> --batch-size 8 --commit --label retry
# суммарные результаты
python scripts/verify_claims.py --help
```

## Результаты 28.12.2026 (676 claim / 678 evidence; 23 PDF Фреско, 678 чанков)

- Детерминированный этап: **678/678 `ok`** (все срезы цитат и SHA-256
  совпали; дублей нет).
- Entailment: `entails` 666, `unclear` 11, `contradicts` 1.
- Adversarial: `not_refuted` 675, `insufficient` 2, `refuted` 1.
- Итог: **`auto_supported` 657, `auto_supported_flagged` 9,
  `auto_unclear` 11, `auto_contradicted` 1**.
- Токены двух LLM-этапов: 611 269 prompt / 53 641 completion.
- Все 678 результатов — в `benchmarks/stage0/claim_verification_v1_full.json`;
  `run` — `automated_claim_verification` (completed).

Примеры, которые стоит смотреть человеку:

- `auto_contradicted`: claim «Современные технологии могут производить
  необходимое количество пищи, одежды, жилья и благ для каждого…», цитата
  «современные технологии **не** могут производить…» — потеряно отрицание.
- `auto_unclear`: claim «Наблюдается неконтролируемый рост городов в ущерб
  сельской местности», цитата «**В более благополучных районах** наблюдается
  неконтролируемый рост городов…» — убрано ограничение области.
- `auto_supported_flagged`: claim «Развитие технологий… за последние 50–100
  лет…», цитата «за последние пятьдесят–сто лет…» — арабские числа дали
  эвристический флаг, хотя по смыслу claim верен. Флаг означает «проверить»,
  не «ошибка».

## Ограничения

- Экстрактор и верификатор — одна и та же модель Gemma 26B-A4B QAT (разные
  промпты, но общее семейство/предобучение): возможна общая слепая зона.
  Независимая модель-членовредитель и человеческая проверка не заменяются.
- У `auto_supported` нет измерения «истинности» claim о мире: только
  согласованность формулировки с фрагментом книги.
- Эвристики чисел путают «50–100» и «пятьдесят–сто», слово «все» в разных
  морфологических формах; поэтому они идут в `flags`, а не в вердикт.
- `--reuse-existing` позволяет дозапускать проверки после сбоя; история
  этапов в `automated_check` не перезаписывается (смотрите latest view и
  `run_id`).
- Перед использованием claim как доказательства нужен человек: начните с
  `auto_contradicted` → `auto_unclear` → `auto_supported_flagged` → выборка
  из `auto_supported`. Автоматические вердикты — только подсказка;
  человеческое ревью ведётся в `review` и `evidence_span.verified`.
- Пример ограничения подстрочного валидатора: в «Проектировании будущего»
  (2007), стр. 9, фраза является риторическим вопросом «Разве современные
  технологии не могут производить необходимое количество пищи, одежды,
  жилья и прочих материальных благ для каждого, если использовать их
  разумно?». Сохранённый quote начинался с «современные технологии не
  могут…» и потерял «Разве» и «?», поэтому автоматические этапы увидели
  противоречие с claim «технологии могут…». По полному контексту claim
  supported: валидатор проверяет дословность подстроки, но не границы
  предложения и не риторическую форму. При ревью обязательно смотрите
  страницу целиком/соседние предложения.
