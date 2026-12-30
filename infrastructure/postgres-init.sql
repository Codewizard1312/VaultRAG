-- Optional PostgreSQL + pgvector production schema & Row-Level Security (RLS) reference.
CREATE EXTENSION IF NOT EXISTS vector;

-- Enforce tenant isolation at the database row level so even buggy queries cannot cross tenants.
ALTER TABLE IF EXISTS documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS document_chunks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tenant_isolation_documents ON documents;
CREATE POLICY tenant_isolation_documents ON documents
  USING (tenant_id = current_setting('app.current_tenant_id', true));

DROP POLICY IF EXISTS tenant_isolation_chunks ON document_chunks;
CREATE POLICY tenant_isolation_chunks ON document_chunks
  USING (tenant_id = current_setting('app.current_tenant_id', true));

-- Example non-superuser application role (does NOT bypass RLS).
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vaultrag_app') THEN
    CREATE ROLE vaultrag_app LOGIN PASSWORD 'change_me_in_prod' NOSUPERUSER NOBYPASSRLS;
  END IF;
END $$;

-- Authorized vector retrieval function enforcing ACL filters BEFORE similarity ranking.
-- Usage: SELECT * FROM search_authorized_chunks($1, $2, $3, $4, $5);
CREATE OR REPLACE FUNCTION search_authorized_chunks(
  p_tenant_id TEXT,
  p_user_id TEXT,
  p_user_roles TEXT[],
  p_user_groups TEXT[],
  p_clearance INT,
  p_query_embedding VECTOR(384),
  p_top_k INT DEFAULT 10
)
RETURNS TABLE (
  chunk_id TEXT,
  document_id TEXT,
  similarity FLOAT
)
LANGUAGE SQL STABLE AS $$
  WITH authorized_docs AS (
    SELECT d.id
    FROM documents d
    JOIN document_permissions dp ON dp.document_id = d.id
    WHERE d.tenant_id = p_tenant_id
      AND d.is_deleted = FALSE
      AND d.is_quarantined = FALSE
      AND (
        CASE d.classification_level
          WHEN 'public' THEN 0
          WHEN 'internal' THEN 1
          WHEN 'confidential' THEN 2
          ELSE 3
        END
      ) <= p_clearance
      AND NOT (p_user_id = ANY(COALESCE(ARRAY(SELECT jsonb_array_elements_text(dp.denied_principals_json::jsonb)), '{}')))
      AND (
        d.classification_level = 'public'
        OR d.owner_id = p_user_id
        OR p_user_id = ANY(COALESCE(ARRAY(SELECT jsonb_array_elements_text(dp.allowed_user_ids_json::jsonb)), '{}'))
        OR p_user_roles && COALESCE(ARRAY(SELECT jsonb_array_elements_text(dp.allowed_roles_json::jsonb)), '{}')
        OR p_user_groups && COALESCE(ARRAY(SELECT jsonb_array_elements_text(dp.allowed_group_ids_json::jsonb)), '{}')
      )
  )
  SELECT c.id, c.document_id, (1 - (e.embedding <=> p_query_embedding))::FLOAT AS similarity
  FROM document_chunks c
  JOIN authorized_docs ad ON ad.id = c.document_id
  JOIN pg_embeddings e ON e.chunk_id = c.id
  ORDER BY e.embedding <=> p_query_embedding
  LIMIT p_top_k;
$$;
