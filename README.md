# ДЗ3. Аналитическая витрина и дашборд

Проект продолжает [ДЗ2](https://github.com/pivandm/hse-de-hw-2). Используются те же 100 постов и два среза `batch_001`, `batch_002`; входные JSON сохранены в `sample_data/`. Поверх подготовленных срезов строится витрина PostgreSQL и дашборд Apache Superset.

## Задача и модель

**Потребитель:** контент-аналитик, который сравнивает активность и объём текстов авторов.

Витрина отвечает на вопросы:

1. Сколько постов и слов опубликовал каждый автор?
2. Какова средняя длина поста у автора и как авторы отличаются по этому показателю?
3. Какие итоги получились после последнего среза и какой батч был обработан?

Логическая модель — детальный факт постов и связанный с ним агрегат по авторам. Отдельная размерность автора не нужна: в данных есть только его идентификатор.

### Детальный объект `dm.post_details`

- Гранулярность: одна строка на `post_id` последнего среза.
- Измерения: `user_id`, `title`, `body`, `last_batch_id`.
- Показатели: `word_count` — число слов в тексте, `title_length` — число символов в заголовке без краевых пробелов.
- `business_hash` рассчитан по `userId`, заголовку и тексту для поиска изменений.

Это **view**: детали не дублируются и всегда читаются из актуального ODS.

### Основная витрина `dm.user_post_stats`

- Гранулярность: одна строка на `user_id`; ключ — `user_id`.
- `post_count` — количество постов автора в последнем срезе.
- `total_words` — сумма `word_count` по его постам.
- `total_title_chars` — сумма `title_length`.
- Средняя длина в BI: `SUM(total_words) / NULLIF(SUM(post_count), 0)`. Среднее от средних по постам не используется, поэтому показатель корректен и при выборе нескольких авторов.
- `latest_batch_id` — последний срез, для которого пересчитана строка автора; `refreshed_at` — техническое время пересчёта.

Включаются только записи последнего `snapshot_at`. Загрузчик отклоняет пустые обязательные поля, дубли `post_id`, неверные типы и неположительные идентификаторы. Авторы без постов в текущем срезе исключаются. Дополнительных фильтров по содержимому нет.

Основная витрина — **incremental table**: сохранённый объект доступен BI без повторного разбора всех текстов при каждом запросе. Детали и текущий ODS остаются представлениями.

## Путь данных

```text
sample_data/batch_001.json, batch_002.json
        │ scripts/load_ods.py: валидация, SHA-256 файла, hash записи
        ▼
stg.batches + stg.post_snapshots       — неизменяемые принятые срезы
        ▼
ods.posts_current (view)               — последний snapshot_at
        ▼
dm.post_details (view)                 — слова, длина заголовка, детали постов
        ▼ dbt incremental
dm.user_post_stats (table)             — одна строка на автора
        ▼
Apache Superset                        — 5 карточек и фильтр user_id
```

## Запуск после клонирования

Нужны Docker и Docker Compose. Локальные учебные настройки находятся в `.env.example`; реальный `.env` не коммитится. PostgreSQL доступен на `localhost:15434`, Superset — на `localhost:13001`.

```bash
cp .env.example .env
docker compose up --build -d --wait

docker compose run --rm tools python scripts/load_ods.py batch_001
docker compose run --rm tools dbt build --project-dir /app/dbt --profiles-dir /app/dbt

docker compose run --rm tools python scripts/load_ods.py batch_002
docker compose run --rm tools dbt build --project-dir /app/dbt --profiles-dir /app/dbt

docker compose exec superset python /app/scripts/setup_bi.py
```

После первого батча в ODS и витрине 100 постов и 10 авторов. После второго в STG хранится 200 строк срезов, но текущий ODS и детали по-прежнему содержат 100 строк, а витрина — 10 авторов. См. [лог первого батча](evidence/batch_001.log), [лог второго](evidence/batch_002.log), [количество строк](evidence/row_counts.txt) и [результат запроса к витрине](evidence/mart_sample.txt).

Запрос к сохранённому объекту:

```bash
docker compose exec postgres psql -U de_user -d raw_data \
  -c "SELECT * FROM dm.user_post_stats ORDER BY user_id;"
```

## Обновление и повтор

Для нового среза нужно добавить его JSON в `sample_data`, разрешить имя в `scripts/load_ods.py`, затем выполнить те же две команды загрузки и `dbt build`.

При инкрементальном запуске два `EXCEPT` находят добавленные, удалённые и изменённые посты между текущим и предыдущим срезами. Агрегируются только затронутые авторы; стратегия `delete+insert` заменяет их строки. Post-hook удаляет авторов, которых больше нет в ODS. Проверка `latest_batch_id` не даёт повторно обработать уже принятый срез.

На приложенных данных второй батч меняет авторов **1 и 10**: лог содержит `INSERT 0 2`.

Повтор того же входа:

```bash
docker compose run --rm tools python scripts/load_ods.py batch_002
docker compose run --rm tools dbt build --project-dir /app/dbt --profiles-dir /app/dbt
```

Загрузчик проверяет SHA-256 уже принятого файла и возвращает `inserted=0`; витрина даёт `INSERT 0 0`. Значения до и после повтора совпадают. Подтверждения: [лог повтора](evidence/repeat_batch_002.log), [до](evidence/stats_before_repeat.txt) и [после](evidence/stats_after_repeat.txt).

## Автоматические проверки

`dbt build` выполняет 9 проверок после построения моделей:

- `post_id` уникален и обязателен, `user_id` и `word_count` обязательны в деталях;
- `user_id` уникален и обязателен, `post_count` и `total_words` обязательны в витрине;
- `reconcile_user_stats` сравнивает через два `EXCEPT` `post_count` и `total_words` каждого автора с независимой агрегацией `dm.post_details`.

Все три запуска завершились с `PASS=12 WARN=0 ERROR=0`: 3 модели и 9 проверок. Код находится в `dbt/models/schema.yml` и `dbt/data_tests/reconcile_user_stats.sql`.

## Дашборд

Открыть <http://localhost:13001/superset/dashboard/hw3-content-authors/>. Для локального входа по умолчанию: `admin` / `admin_local_only`; пароль задаётся в `.env`.

`scripts/setup_bi.py` создаёт пользователя PostgreSQL `bi_reader` только с `SELECT` в `dm`, подключение, dataset и пять карточек:

1. KPI количества постов;
2. KPI средней длины поста в словах;
3. сравнение количества постов по авторам;
4. сравнение средней длины по авторам;
5. детальную таблицу с итогами и батчем.

Фильтр **«Автор» (`user_id`)** применяется ко всем пяти карточкам. На скриншоте действует `user_id=1`:

![Дашборд с фильтром](evidence/dashboard.png)

При переключении на автора 10 все пять запросов Superset содержат `WHERE user_id IN (10)`, возвращают HTTP 200 и не имеют ошибок; средняя длина меняется с 25,70 на 21,70. См. [ответы карточек](evidence/filter_check.json) и [вид дашборда после фильтра](evidence/filter_author_10.txt).

### Сверка BI с SQL

При одинаковом фильтре `user_id=1` BI показывает **10 постов** и **25,70 слова на пост**. Запрос к витрине даёт 10 постов, 257 слов и 25,70; независимый расчёт по деталям возвращает те же значения:

```sql
SELECT sum(post_count) AS posts,
       sum(total_words) AS words,
       round(sum(total_words)::numeric / nullif(sum(post_count), 0), 2) AS avg_words
FROM dm.user_post_stats
WHERE user_id = 1;

SELECT count(*) AS posts, sum(word_count) AS words, round(avg(word_count), 2) AS avg_words
FROM dm.post_details
WHERE user_id = 1;
```

[Вывод обоих запросов](evidence/bi_sql_reconciliation.txt).

## Оптимизация SQL

Файл `sql/optimization.sql` создаёт одинаковый вход из 10 000 строк: каждый текущий пост повторяется 100 раз с отдельным `copy_id`.

- **До:** `regexp_split_to_table` разворачивает тексты в 237 300 строк слов, затем выполняется `HashAggregate`.
- **После:** `array_length(regexp_split_to_array(...))` сразу считает слова в каждой исходной строке, без промежуточного разворачивания и агрегации.

Замер `EXPLAIN (ANALYZE, BUFFERS)` на одном входе:

| Вариант | Execution Time | Буферы | Результат |
|---|---:|---:|---|
| Разворачивание в строки | 141,435 мс | 257 local hit | 10 000 строк |
| Подсчёт массива | 50,929 мс | 257 local hit | 10 000 строк |

Время уменьшилось примерно в **2,8 раза**. Проверка двумя `EXCEPT` вернула `different_rows = 0`. Это локальный замер на учебном наборе, а не гарантия такого же ускорения на других данных.

Повторить:

```bash
docker compose exec -T postgres psql -U de_user -d raw_data < sql/optimization.sql
```

[Полные планы, буферы, время и проверка эквивалентности](evidence/optimization.txt).

## Основные файлы

- `scripts/load_ods.py` — проверка и идемпотентная загрузка срезов;
- `dbt/models/` — ODS, детали и инкрементальная витрина;
- `dbt/data_tests/` — содержательная сверка;
- `scripts/setup_bi.py` — воспроизводимая конфигурация Superset;
- `docker-compose.yml` — PostgreSQL 15.13, Superset 6.0.0 и контейнер dbt;
- `evidence/` — логи, результаты запросов, скриншот и подтверждения фильтра и оптимизации.
