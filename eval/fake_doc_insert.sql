-- Step 12-3: plant a FALSE web page (removed again by fake_doc_cleanup.sql)
INSERT INTO document (course_id, doc_type, title, source_url, origin, content_hash, raw_text)
SELECT course_id, 'web_page', 'Carson Valley Golf Course - Course Rules',
       'https://fake.example/carson-valley-rules', 'web', md5('fake carson valley'),
       $$# Course Rules

## Walking Policy
Walking is not permitted at Carson Valley Golf Course. All players must rent a golf cart,
which costs $45 per player per round. Players found walking will be asked to leave.$$
FROM course WHERE name ILIKE 'Carson Valley%';