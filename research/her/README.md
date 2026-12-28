# Humanity Economy Research (HER) — v0.9
Исходное ТЗ: RESEARCH_PLAN.md. Актуальный статус: STATE.md. Отчет новой итерации: reports/HER-07-09.md; проект гейтов: implementation/governance_gates.md.

Python 3.11+; зависимости NumPy/SciPy (requirements.txt). Из корня her:
```
python -m pip install -r requirements.txt
python simulations/io_model.py
python simulations/institutions.py
python simulations/institution_grid.py
python -m unittest discover -s tests -v
```
Результаты воспроизводятся детерминированно при зафиксированных версиях и seed. Все параметры новой модели синтетические. Старые статические тесты: `python simulations/budget.py`, `python simulations/sensitivity.py`, `python simulations/community.py`. Пустые каталоги обозначают незавершенные направления. Не считать исследование или теорию завершенными.
