CREATE TABLE IF NOT EXISTS retention_policies(
    workspace text PRIMARY KEY CHECK(workspace IN ('workspace-east','workspace-west')),
    terminal_request_days integer NOT NULL CHECK(terminal_request_days BETWEEN 30 AND 3650),
    enabled boolean NOT NULL DEFAULT false,
    updated_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO retention_policies(workspace,terminal_request_days,enabled)
VALUES('workspace-east',365,false),('workspace-west',365,false)
ON CONFLICT(workspace) DO NOTHING;
CREATE TABLE IF NOT EXISTS legal_holds(
    request_id text PRIMARY KEY REFERENCES requests(id) ON DELETE RESTRICT,
    reason text NOT NULL CHECK(length(reason) BETWEEN 8 AND 500),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);