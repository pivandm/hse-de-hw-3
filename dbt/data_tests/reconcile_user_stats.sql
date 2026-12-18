WITH expected AS (
    SELECT user_id, count(*) AS post_count, sum(word_count) AS total_words
    FROM {{ ref('post_details') }}
    GROUP BY user_id
),
actual AS (
    SELECT user_id, post_count, total_words
    FROM {{ ref('user_post_stats') }}
)
SELECT *
FROM (
    SELECT * FROM expected
    EXCEPT
    SELECT * FROM actual
    UNION ALL
    SELECT * FROM actual
    EXCEPT
    SELECT * FROM expected
) AS differences
