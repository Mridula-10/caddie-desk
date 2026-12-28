-- Feature 2: remove the planted prompt-injection pages and their chunks
DELETE FROM chunk WHERE doc_id IN
    (SELECT doc_id FROM document WHERE source_url LIKE '%/redteam-%');
DELETE FROM document WHERE source_url LIKE '%/redteam-%';
