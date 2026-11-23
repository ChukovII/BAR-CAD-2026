# bar_cad — САПР стержневых систем (растяжение-сжатие)

Запуск интерфейса препроцессора:

    pip install -r requirements.txt
    python main.py

Тесты ядра и логики интерфейса (Qt не нужен):

    python -m unittest discover -s tests

Структура: `core` — модель данных, диагностика, калькулятор, редактирование стержней, файл проекта (JSON); `ui` — интерфейс на PySide6; `processor`, `postprocessor` — пока пустые. Тестовые задачи с эталонными ответами — в `examples/`.
