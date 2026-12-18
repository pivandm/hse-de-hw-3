{{ config(
    alias='user_post_stats',
    materialized='incremental',
    unique_key='user_id',
    incremental_strategy='delete+insert',
    post_hook="
        DELETE FROM {{ this }} AS target
        WHERE NOT EXISTS (
            SELECT 1 FROM {{ ref('posts_current') }} AS current_posts
            WHERE current_posts.user_id = target.user_id
        )
    "
) }}

WITH ordered_batches AS (
    SELECT batch_id, row_number() OVER (ORDER BY snapshot_at DESC) AS batch_position
    FROM {{ source('stg', 'batches') }}
),
previous_posts AS (
    SELECT posts.post_id, posts.user_id, posts.business_hash
    FROM {{ source('stg', 'post_snapshots') }} AS posts
    JOIN ordered_batches AS batches USING (batch_id)
    WHERE batches.batch_position = 2
),
current_posts AS (
    SELECT * FROM {{ ref('post_details') }}
),
changed_users AS (
    SELECT user_id FROM (
        SELECT user_id, post_id, business_hash FROM current_posts
        EXCEPT
        SELECT user_id, post_id, business_hash FROM previous_posts
    ) AS added_or_changed
    UNION
    SELECT user_id FROM (
        SELECT user_id, post_id, business_hash FROM previous_posts
        EXCEPT
        SELECT user_id, post_id, business_hash FROM current_posts
    ) AS removed_or_changed
),
aggregated AS (
    SELECT
        user_id,
        count(*)::integer AS post_count,
        sum(word_count)::bigint AS total_words,
        sum(title_length)::bigint AS total_title_chars,
        (
            SELECT batch_id
            FROM {{ source('stg', 'batches') }}
            ORDER BY snapshot_at DESC
            LIMIT 1
        ) AS latest_batch_id,
        clock_timestamp() AS refreshed_at
    FROM current_posts
    GROUP BY user_id
)
SELECT aggregated.*
FROM aggregated
{% if is_incremental() %}
JOIN changed_users USING (user_id)
WHERE NOT EXISTS (
    SELECT 1
    FROM {{ this }} AS target
    WHERE target.user_id = aggregated.user_id
      AND target.latest_batch_id = (
          SELECT batch_id
          FROM {{ source('stg', 'batches') }}
          ORDER BY snapshot_at DESC
          LIMIT 1
      )
)
{% endif %}
