SELECT count(*) AS "TotalJobs", COALESCE(sum(CASE
    WHEN c0.status = 'pending' THEN 1
    ELSE 0
END), 0.0)::bigint AS "PendingJobs", COALESCE(sum(CASE
    WHEN c0.status = 'processing' THEN 1
    ELSE 0
END), 0.0)::bigint AS "ProcessingJobs", COALESCE(sum(CASE
    WHEN c0.status = 'completed' THEN 1
    ELSE 0
END), 0.0)::bigint AS "CompletedJobs", COALESCE(sum(CASE
    WHEN c0.status = 'failed' THEN 1
    ELSE 0
END), 0.0)::bigint AS "FailedJobs", COALESCE(sum(CASE
    WHEN c0.status IN ('pending', 'processing') AND c0.updated_at < @cutoff THEN 1
    ELSE 0
END), 0.0)::bigint AS "StaleJobs", COALESCE(sum(CASE
    WHEN c0.manual_retry_count > 0 THEN 1
    ELSE 0
END), 0.0)::bigint AS "JobsWithManualRetries", COALESCE(sum(c0.manual_retry_count::bigint), 0.0)::bigint AS "ManualRetryRequestsTotal"
FROM (
    SELECT c.manual_retry_count, c.status, c.updated_at, 1 AS "Key"
    FROM public.careplans_careplan AS c
    WHERE c.created_at >= @request_From AND c.created_at < @request_To
) AS c0
GROUP BY c0."Key"
LIMIT 2