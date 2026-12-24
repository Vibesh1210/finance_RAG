-- R1: several chunk sets side by side, sparse vectors, parent passages, a small graph.
-- Additive only: no existing row changes and no existing column changes meaning.
-- Design: docs/implementation/completed/R1_lld.md §7.

-- ---------- larger passages that small "child" chunks point to ----------

CREATE TABLE parent_passages (
    parent_id      BIGSERIAL PRIMARY KEY,
    chunk_table    TEXT NOT NULL,             -- the chunk table whose children point here
    accession      TEXT NOT NULL REFERENCES documents,
    company_id     INT NOT NULL REFERENCES companies,
    doc_type       TEXT NOT NULL,
    section        TEXT NOT NULL,
    fiscal_context TEXT,
    knowledge_time TIMESTAMPTZ NOT NULL,      -- inherited from the filing, like chunks
    text           TEXT NOT NULL,
    token_count    INT NOT NULL
);
CREATE INDEX parent_passages_filing_idx ON parent_passages (chunk_table, accession);

-- ---------- chunks: three new optional columns ----------
-- NULL means "not computed" for the 7,037 existing rows; every current query ignores them.

ALTER TABLE chunks ADD COLUMN token_count INT;               -- bge-m3 tokenizer, exact
ALTER TABLE chunks ADD COLUMN sparse sparsevec(250002);      -- learned keyword weights
ALTER TABLE chunks ADD COLUMN parent_id BIGINT REFERENCES parent_passages;

-- No index on `sparse`: it is searched exactly. At this size that is fast, and it avoids
-- HNSW's limit of 1,000 non-zero entries (our longest chunk has 598).

-- ---------- the register of chunk sets ----------
-- One row per (set name, embedder). Each row owns one table with the same columns as
-- `chunks`, so each set has its own vector index (HLD §10.2).

CREATE TABLE chunk_sets (
    name              TEXT NOT NULL CHECK (name ~ '^[a-z][a-z0-9_]*$'),
    embedder_identity TEXT NOT NULL,          -- vectors compare only within one identity
    table_name        TEXT NOT NULL UNIQUE CHECK (table_name ~ '^chunks(_[a-z0-9_]+)?$'),
    chunking_rule     JSONB NOT NULL,
    has_sparse        BOOLEAN NOT NULL DEFAULT FALSE,  -- TRUE once EVERY chunk has a sparse vector
    status            TEXT NOT NULL DEFAULT 'building' CHECK (status IN ('building', 'complete')),
    chunk_count       INT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at      TIMESTAMPTZ,
    PRIMARY KEY (name, embedder_identity)
);

-- Creates an empty table shaped like `chunks`, with its own indexes. chunk_id keeps drawing
-- from the one shared sequence, so an ID is unique across all chunk sets.
CREATE FUNCTION create_chunk_table(new_table TEXT) RETURNS void AS $$
BEGIN
    IF new_table !~ '^chunks_[a-z0-9_]+$' THEN
        RAISE EXCEPTION 'chunk table name % must look like chunks_<name>', new_table;
    END IF;
    EXECUTE format('CREATE TABLE %I (LIKE chunks INCLUDING DEFAULTS INCLUDING GENERATED'
                   ' INCLUDING CONSTRAINTS INCLUDING INDEXES)', new_table);
    EXECUTE format('ALTER TABLE %I ADD FOREIGN KEY (accession) REFERENCES documents', new_table);
    EXECUTE format('ALTER TABLE %I ADD FOREIGN KEY (company_id) REFERENCES companies', new_table);
    EXECUTE format('ALTER TABLE %I ADD FOREIGN KEY (parent_id) REFERENCES parent_passages', new_table);
END $$ LANGUAGE plpgsql;

-- The existing chunks become the set `standard`, exactly as they are.
INSERT INTO chunk_sets (name, embedder_identity, table_name, chunking_rule, status,
                        chunk_count, completed_at)
SELECT 'standard', 'BAAI/bge-m3/in-process/2048/normalized', 'chunks',
       '{"target_tokens": 800, "overlap_tokens": 100, "token_counter": "characters/4"}',
       'complete', (SELECT count(*) FROM chunks), now();

-- ---------- GraphRAG example (HLD §8.7) ----------
-- Names and links only. No financial figures are stored here.

CREATE TABLE graph_nodes (
    node_id         BIGSERIAL PRIMARY KEY,
    name            TEXT NOT NULL,            -- as written in the filing
    normalized_name TEXT NOT NULL UNIQUE,     -- lower case, no punctuation or company suffix
    company_id      INT REFERENCES companies  -- set when the node is one of our ten companies
);

CREATE TABLE graph_links (
    link_id        BIGSERIAL PRIMARY KEY,
    source_node    BIGINT NOT NULL REFERENCES graph_nodes,
    relation       TEXT NOT NULL CHECK (relation IN ('supplier_of', 'customer_of', 'competitor_of')),
    target_node    BIGINT NOT NULL REFERENCES graph_nodes,
    quote          TEXT NOT NULL,             -- the sentence that states the link
    accession      TEXT NOT NULL REFERENCES documents,
    section        TEXT NOT NULL,
    knowledge_time TIMESTAMPTZ NOT NULL,      -- as-of filter, as everywhere else
    extracted_by   TEXT NOT NULL,             -- model name and prompt version
    CHECK (source_node <> target_node),
    UNIQUE (source_node, relation, target_node, accession, section)
);
CREATE INDEX graph_links_source_idx ON graph_links (source_node, relation, knowledge_time);
CREATE INDEX graph_links_target_idx ON graph_links (target_node, relation, knowledge_time);
