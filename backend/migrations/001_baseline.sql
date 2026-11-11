CREATE TABLE IF NOT EXISTS records(id text PRIMARY KEY, workspace text NOT NULL, data jsonb NOT NULL);
                CREATE TABLE IF NOT EXISTS capabilities(workspace text NOT NULL,name text NOT NULL,enabled boolean NOT NULL DEFAULT true,PRIMARY KEY(workspace,name));
                CREATE TABLE IF NOT EXISTS requests(id text PRIMARY KEY,actor text NOT NULL,workspace text NOT NULL,record_id text NOT NULL,
                    key text NOT NULL,payload_hash text NOT NULL,status text NOT NULL,data jsonb NOT NULL,trace_id text NOT NULL,
                    created_at timestamptz NOT NULL DEFAULT now(),expires_at timestamptz NOT NULL DEFAULT now()+interval '15 minutes',checker text,
                    UNIQUE(actor,workspace,key));
                CREATE TABLE IF NOT EXISTS evidence(id bigserial PRIMARY KEY,body jsonb NOT NULL,previous_hash text NOT NULL,entry_hash text NOT NULL);
                CREATE TABLE IF NOT EXISTS feedback(request_id text NOT NULL REFERENCES requests(id),actor text NOT NULL,data jsonb NOT NULL,PRIMARY KEY(request_id,actor));
                CREATE TABLE IF NOT EXISTS quotas(actor text NOT NULL,bucket text NOT NULL,count int NOT NULL,PRIMARY KEY(actor,bucket));
