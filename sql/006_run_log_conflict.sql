-- Feature 1A: remember when an answer said its sources disagree
ALTER TABLE run_log ADD COLUMN IF NOT EXISTS conflict boolean;v