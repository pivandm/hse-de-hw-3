\set ON_ERROR_STOP on
\pset pager off

DROP TABLE IF EXISTS pg_temp.benchmark_posts;
CREATE TEMP TABLE benchmark_posts AS
SELECT post_id, user_id, body, copy_id
FROM ods.posts_current
CROSS JOIN generate_series(1, 100) AS copies(copy_id);

SELECT count(*) AS benchmark_rows FROM benchmark_posts;

\echo 'До: разворачивание текста в строки'
EXPLAIN (ANALYZE, BUFFERS)
SELECT post_id, copy_id, count(*) AS word_count
FROM benchmark_posts
CROSS JOIN LATERAL regexp_split_to_table(body, '\s+')
GROUP BY post_id, copy_id;

\echo 'После: подсчёт элементов массива без разворачивания'
EXPLAIN (ANALYZE, BUFFERS)
SELECT
    post_id,
    copy_id,
    array_length(regexp_split_to_array(trim(body), '\s+'), 1) AS word_count
FROM benchmark_posts;

\echo 'Различия между вариантами; ожидается 0'
WITH original AS (
    SELECT post_id, copy_id, count(*) AS word_count
    FROM benchmark_posts
    CROSS JOIN LATERAL regexp_split_to_table(body, '\s+')
    GROUP BY post_id, copy_id
),
optimized AS (
    SELECT
        post_id,
        copy_id,
        array_length(regexp_split_to_array(trim(body), '\s+'), 1) AS word_count
    FROM benchmark_posts
)
SELECT count(*) AS different_rows
FROM (
    (SELECT * FROM original EXCEPT SELECT * FROM optimized)
    UNION ALL
    (SELECT * FROM optimized EXCEPT SELECT * FROM original)
) AS differences;
