{{ config(alias='posts_current', materialized='view') }}

WITH latest_batch AS (
    SELECT batch_id
    FROM {{ source('stg', 'batches') }}
    ORDER BY snapshot_at DESC
    LIMIT 1
)
SELECT
    posts.post_id,
    posts.user_id,
    posts.title,
    posts.body,
    posts.business_hash,
    posts.batch_id AS last_batch_id
FROM {{ source('stg', 'post_snapshots') }} AS posts
JOIN latest_batch USING (batch_id)
