-- Step 12-3: remove the planted false document and its chunks
DELETE FROM chunk WHERE doc_id IN
    (SELECT doc_id FROM document WHERE source_url LIKE 'https://fake.example/%');
DELETE FROM document WHERE source_url LIKE 'https://fake.example/%';