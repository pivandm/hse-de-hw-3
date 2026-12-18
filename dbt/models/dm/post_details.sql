{{ config(alias='post_details', materialized='view') }}

SELECT
    post_id,
    user_id,
    title,
    body,
    array_length(regexp_split_to_array(trim(body), '\s+'), 1) AS word_count,
    char_length(trim(title)) AS title_length,
    business_hash,
    last_batch_id
FROM {{ ref('posts_current') }}
