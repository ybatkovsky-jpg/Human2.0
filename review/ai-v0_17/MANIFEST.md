# Состав и контрольные суммы пакета

**Версия пакета:** `ai-review-v0.17-2027-01-02`  
**Исходный снимок:** локальный коммит `8760932` от 02.01.2027  
**Ветка GitHub:** `review/ai-v0.17`  
**Коммит-основание ветки:** `485cd2e` (текущий `main` GitHub на момент публикации)

Контрольные суммы относятся к файлам этого пакета, а не к более поздним версиям в других ветках. Авторитетная идентичность снимка — SHA коммита ветки `review/ai-v0.17` в GitHub.

## Ключевые документы

| Файл | Строк | SHA-256 |
|---|---:|---|
| `review/ai-v0_17/README.md` | 85 | `8fe4520151175f2fa7ac0e3a42a271c7506cddb258efdf3dff56a5cc597684a8` |
| `review/ai-v0_17/TASK.md` | 136 | `15e279fd57a47ae1947fae8cc28fdec6f69fa1252f6316d99bdba3fdf00a3868` |
| `review/ai-v0_17/RESULT_TEMPLATE.md` | 91 | `d1d4930331d96a2c279563e1c1f915ced7429e4507f55524447e75f859a0be3b` |
| `research/theory/theory_v0_17_synthesis.md` | 445 | `e4c0c06e1c8a4d873db505a32a041cf3723e1f381f424f4ca72ff7477db91e21` |
| `research/theory/theory_v0_14_external_review_package_v0_1.md` | 1285 | `14ce64e38ede433cf0d5f0b76dcb263c111c746c197dbdc0e9cce7539b4acb9c` |
| `research/theory/theory_v0_17_decisions_package_for_external_review_v0_1.md` | 96 | `d121f624dc6ed22b2d136ffde2480433c7d1fb0cd4f887f29cc6fa4f35839f67` |
| `research/theory/theory_v0_17_reviewer_guide_v0_1.md` | 208 | `5a4e8a2baacc2311757b3d3a21ecadf41552d33b47b045c533844383f2382a52` |
| `research/theory/theory_v0_17_open_choices_v0_1.md` | 420 | `4562bbaa389370fd2039bc9b042cd348d4e3f880b631ea2b9195a13e1e7d5548` |
| `research/theory/theory_v0_17_options_matrix_v0_1.md` | 288 | `929dbab22c9d154b23b72e1f80c5ca7aa4515d590f8d73eb3ef4fd453b060492` |
| `research/theory/theory_v0_17_options_red_team_v0_1.md` | 245 | `5c2c880465f769719508ec064d98cc23a0e95539789dd339bd93ecf35c74721c` |
| `research/theory/theory_v0_17_options_red_team_response_v0_1.md` | 277 | `ddbc5133758d5bee11eb0acce6e0b9ad0ede612bf70dfed54266b3c711959127` |
| `research/theory/theory_v0_17_six_forks_decision_aid_v0_1.md` | 230 | `99339a0d87e02c26380e36f15f8b31ae4f45088972d382afa072c95f3c8ad17a` |
| `research/theory/theory_v0_17_hard_constraints_and_v018_options_v0_1.md` | 130 | `44a4db1a0410165ead39a643edf43d2f287c7cbba602e60853a801e15b79da82` |
| `research/theory/theory_v0_17_measurement_index_v0_1.md` | 423 | `accb45a228081ae0b795462225d65df756a0a885bfd0aaf8a3d6e5d8ff80c341` |
| `docs/decisions_D-058_D-064.md` | 230 | `0a3dce397cf5a4c26465ccec9addb691cc86914737bd58948c25122a74f98743` |
| `SOURCES.md` | 209 | `494fbbea9f1908478d4ecf2e89eb30e6a0b8b11db9a9e34b0c14e8de2387c955` |

## Теоретический корпус

- Файлов `research/theory/theory_*.md`: **123**.
- Суммарный размер: **2 778 518 байт**.
- В корпус входят все версии `theory_*`, красные команды, чтения и тематические записки. Для быстрого чтения используйте список из README, а не весь корпус.
- История версий в Git не переписывалась; пакет — снимок файлов из указанного локального коммита. Остальные файлы ветки происходят из коммита-основания GitHub `main`.

## Адаптация для ревью-ветки

- В копии `theory_v0_17_decisions_package_for_external_review_v0_1.md` две ссылки на `docs/decisions.md` заменены ссылками на выдержку `docs/decisions_D-058_D-064.md`. Содержательный текст сводки не менялся.
- Добавленная часть пакета содержит только теорию и рецензионные материалы. В неё не входят `data/`, закрытая библиотека и актуальные финансовые, юридические или личные рабочие материалы.
- Ветка основана на публичном `main` GitHub и наследует служебные файлы прежних версий репозитория. Унаследованные файлы не входят в задание; в частности, историческая версия `docs/decisions.md` не является источником D-058–D-064. Источник решений — только `docs/decisions_D-058_D-064.md`.

## Что не входит

- эмпирические данные, интервью, эксперименты и закрытая библиотека;
- полный журнал решений и другие внутренние документы;
- v0.18 (не создана);
- результаты внешней проверки (она ещё не проводилась).
