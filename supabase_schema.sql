-- PSC AI-Agent — Supabase Schema
-- Run this in: Supabase Dashboard → SQL Editor → New Query

-- ── 1. Profiles table ────────────────────────────────
CREATE TABLE IF NOT EXISTS profiles (
  id          BIGSERIAL PRIMARY KEY,
  user_id     TEXT UNIQUE NOT NULL,
  profile_data JSONB NOT NULL DEFAULT '{}',
  updated_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Index for fast user lookup
CREATE INDEX IF NOT EXISTS idx_profiles_user_id ON profiles(user_id);

-- ── 2. Chat logs table ───────────────────────────────
CREATE TABLE IF NOT EXISTS chat_logs (
  id           BIGSERIAL PRIMARY KEY,
  user_id      TEXT NOT NULL,
  user_message TEXT,
  ai_reply     TEXT,
  created_at   TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_logs_user_id ON chat_logs(user_id);

-- ── 3. Row Level Security (RLS) ──────────────────────
ALTER TABLE profiles  ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_logs ENABLE ROW LEVEL SECURITY;

-- Allow anon key full access (backend uses anon key with server-side auth)
CREATE POLICY "anon_profiles"  ON profiles  FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "anon_chat_logs" ON chat_logs FOR ALL USING (true) WITH CHECK (true);

-- ── 4. Auto-update timestamp ─────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_profiles_updated
  BEFORE UPDATE ON profiles
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();
