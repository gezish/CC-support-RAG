import psycopg2
from psycopg2.extras import RealDictCursor
from config import Config

# DDL provided by the user
INIT_DDL = """
CREATE TABLE IF NOT EXISTS tickets (
    -- Primary Key or Unique Identifiers
    ticketid VARCHAR(50) PRIMARY KEY,
    masterticket VARCHAR(50),

    -- Audit & System Timestamps
    generatedtime TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    createdate TIMESTAMP WITH TIME ZONE,
    updateddate TIMESTAMP WITH TIME ZONE,
    createuser VARCHAR(100),

    -- Core Ticket Dimensions
    subject VARCHAR(255),
    status VARCHAR(50),
    priority VARCHAR(50),
    casecategory VARCHAR(100),
    casetype VARCHAR(100),
    producttype VARCHAR(100),

    -- SLA & Processing Metrics
    issuestartdate TIMESTAMP WITH TIME ZONE,
    issueenddate TIMESTAMP WITH TIME ZONE,
    maxprocessingtime INT, -- represented in minutes or seconds
    percentage NUMERIC(5, 2), -- e.g., 99.99%
    sladescription TEXT,
    escalationmailsent BOOLEAN DEFAULT FALSE,

    -- Assignment Data
    assigneeteam VARCHAR(100),
    assignee VARCHAR(100),

    -- Customer & Entity Identifiers
    customername VARCHAR(255),
    customercontactnumber VARCHAR(50),
    accountid VARCHAR(50),
    profileid VARCHAR(50),
    serviceid VARCHAR(50),

    -- Geographic & Address Data (Ethiopian Context)
    region VARCHAR(100),
    subcity VARCHAR(100),
    zone VARCHAR(100),
    woreda VARCHAR(100),
    kebele VARCHAR(100),
    poboxnumber VARCHAR(50),

    -- System Integration Logs / CDR Metadata
    cdrname VARCHAR(255),
    operation VARCHAR(100),
    resultcode VARCHAR(50),
    result_desc TEXT
);

-- Indexing for frequently searched columns
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_tickets_createdate ON tickets(createdate);
CREATE INDEX IF NOT EXISTS idx_tickets_accountid ON tickets(accountid);
"""

def get_connection():
    return psycopg2.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        dbname=Config.DB_NAME,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD
    )

def init_db():
    conn = None
    try:
        conn = get_connection()
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(INIT_DDL)
        print("Database initialized successfully.")
    except Exception as e:
        print(f"Error initializing database: {e}")
    finally:
        if conn:
            conn.close()

def query_tickets(filters: dict) -> list:
    """
    Query tickets based on filters (e.g., ticketid, accountid, customercontactnumber, customername).
    Returns a list of dictionaries.
    """
    if not filters:
        return []

    query = "SELECT * FROM tickets WHERE "
    where_clauses = []
    params = []

    for key, value in filters.items():
        if value:
            # Clean key to prevent SQL injection (since we control inputs, but it's best practice)
            cleaned_key = "".join([c for c in key if c.isalnum() or c == "_"])
            where_clauses.append(f"{cleaned_key} = %s")
            params.append(value)

    if not where_clauses:
        return []

    query += " OR ".join(where_clauses)
    
    conn = None
    try:
        conn = get_connection()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, tuple(params))
            results = cur.fetchall()
            return [dict(row) for row in results]
    except Exception as e:
        print(f"Error querying tickets: {e}")
        return []
    finally:
        if conn:
            conn.close()

def upsert_ticket(ticket: dict):
    """
    Upserts a single ticket record.
    """
    columns = list(ticket.keys())
    values = [ticket[col] for col in columns]
    
    # Generate query
    placeholders = ", ".join(["%s"] * len(columns))
    col_str = ", ".join(columns)
    
    # Conflict updates
    update_parts = [f"{col} = EXCLUDED.{col}" for col in columns if col != "ticketid"]
    update_str = ", ".join(update_parts)
    
    query = f"""
    INSERT INTO tickets ({col_str})
    VALUES ({placeholders})
    ON CONFLICT (ticketid)
    DO UPDATE SET {update_str};
    """
    
    conn = None
    try:
        conn = get_connection()
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(query, tuple(values))
    except Exception as e:
        print(f"Error upserting ticket {ticket.get('ticketid')}: {e}")
        raise e
    finally:
        if conn:
            conn.close()
