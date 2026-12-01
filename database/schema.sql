-- Database schema of the Smart Lockers project (PostgreSQL / Neon)
-- Run once on an empty database (e.g. Neon SQL Editor)

CREATE TABLE lockers (
    id SERIAL PRIMARY KEY,
    occupied BOOLEAN NOT NULL DEFAULT FALSE,       -- assigned to a request
    door_open BOOLEAN NOT NULL DEFAULT FALSE,
    locked BOOLEAN NOT NULL DEFAULT TRUE,
    has_item BOOLEAN NOT NULL DEFAULT FALSE,       -- item detected inside
    alert BOOLEAN NOT NULL DEFAULT FALSE,
    dev_eui VARCHAR(16) UNIQUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,          -- false = deactivated (hidden, history kept)
    last_communication TIMESTAMPTZ NULL
);

-- Students: registered automatically by the form (POST /api/requests),
-- identified by the student number; the name is updated on each new request
CREATE TABLE students (
    id SERIAL PRIMARY KEY,
    student_number VARCHAR(20) NOT NULL UNIQUE
        CHECK (student_number ~ '^[0-9]{10}$'),     -- YYYYXXXXXX, e.g. 2026100001
    name VARCHAR(100),
    nfc_uid VARCHAR(50) UNIQUE                      -- identifies who opens the locker
);

CREATE TABLE requests (
    id SERIAL PRIMARY KEY,
    student VARCHAR(100) NOT NULL,                  -- name as typed in this request
    student_number VARCHAR(20)                      -- link to the student (NULL in old requests)
        REFERENCES students(student_number) ON UPDATE CASCADE,
    material TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'Pending'
        CONSTRAINT requests_status_check
        CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Deposited', 'Collected')),
    locker_id INTEGER REFERENCES lockers(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    pin_hash TEXT,                                  -- pbkdf2 hash of the PIN emailed at Deposited
    pin_created_at TIMESTAMPTZ                      -- (never the PIN itself; cleared at Collected)
);
CREATE INDEX requests_student_number_idx ON requests (student_number);
CREATE INDEX requests_locker_id_idx ON requests (locker_id);
-- A locker can only have one active request (Approved or Deposited)
CREATE UNIQUE INDEX requests_active_locker_idx ON requests (locker_id)
    WHERE status IN ('Approved', 'Deposited');

-- History of requests and lockers (written by the API on every action / sensor change)
CREATE TABLE events (
    id          SERIAL PRIMARY KEY,
    event_date  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    event_type  VARCHAR(30) NOT NULL,  -- request_created, status_changed, locker_assigned,
                                       -- locker_unassigned, door_opened, door_closed, alert,
                                       -- unlock_requested, lock_requested,
                                       -- locker_activated, locker_deactivated, request_deleted,
                                       -- pin_sent, pin_email_failed
    source      VARCHAR(20) NOT NULL,  -- student_form, manager, sensor
    request_id  INTEGER,               -- no foreign key on purpose: when a request is
                                       -- deleted, its events stay with the old id
    locker_id   INTEGER REFERENCES lockers(id)  ON DELETE SET NULL,
    old_status  VARCHAR(20),           -- only in status_changed
    new_status  VARCHAR(20),
    description TEXT                   -- optional readable text
);
CREATE INDEX events_request_id_idx ON events (request_id);
CREATE INDEX events_locker_id_idx  ON events (locker_id);

-- History of the uplinks: one row per message received (GET /api/readings).
-- rssi/snr/sf come from the TTN or ChirpStack; NULL in Wi-Fi mode.
CREATE TABLE readings (
    id          SERIAL PRIMARY KEY,
    locker_id   INTEGER REFERENCES lockers(id) ON DELETE SET NULL,
    dev_eui     VARCHAR(16) NOT NULL,
    door_open   BOOLEAN NOT NULL,
    locked      BOOLEAN NOT NULL,
    has_item    BOOLEAN NOT NULL,
    alert       BOOLEAN NOT NULL,
    rssi        INTEGER,
    snr         REAL,
    sf          SMALLINT,
    received_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (dev_eui, received_at)      -- the same message received twice is stored once
);
CREATE INDEX readings_locker_id_idx ON readings (locker_id, received_at DESC);

-- Dates are TIMESTAMPTZ: stored as an absolute instant and returned by the API
-- with the offset (e.g. "2026-07-15T10:00:00+00:00"), so the app converts them
-- to Portugal time correctly in winter (UTC+0) and summer (UTC+1).

-- Example lockers (locker 1 is the XIAO in ABP)
INSERT INTO lockers (dev_eui) VALUES ('70B3D57ED0079EC6');
INSERT INTO lockers (dev_eui) VALUES (NULL), (NULL);

-- A test request
INSERT INTO students (student_number, name) VALUES ('2026100001', 'Test Student');
INSERT INTO requests (student, student_number, material) VALUES ('Test Student', '2026100001', 'Laptop');

-- Migration from the old Portuguese schema (already applied on Neon):
-- ALTER TABLE pedidos RENAME TO requests;  ALTER TABLE cacifos RENAME TO lockers;
-- ALTER TABLE alunos RENAME TO students;   ALTER TABLE eventos RENAME TO events;
-- ... plus the column renames and status values (Pendente->Pending, etc.)

-- Migration TIMESTAMP -> TIMESTAMPTZ (already applied on Neon, 2026-12-01).
-- The old values were UTC (Neon timezone = GMT), so they keep the same instant:
-- ALTER TABLE events   ALTER COLUMN event_date TYPE TIMESTAMPTZ USING event_date AT TIME ZONE 'UTC';
-- ALTER TABLE requests ALTER COLUMN created_at TYPE TIMESTAMPTZ USING created_at AT TIME ZONE 'UTC';
-- ALTER TABLE lockers  ALTER COLUMN last_communication TYPE TIMESTAMPTZ USING last_communication AT TIME ZONE 'UTC';

-- Integrity rules (already applied on Neon, 2026-12-01):
-- CREATE UNIQUE INDEX requests_active_locker_idx ON requests (locker_id) WHERE status IN ('Approved', 'Deposited');
-- ALTER TABLE requests ADD CONSTRAINT requests_status_check
--     CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Deposited', 'Collected'));
-- ALTER TABLE requests ALTER COLUMN created_at SET NOT NULL;
-- CREATE INDEX requests_locker_id_idx ON requests (locker_id);
-- ALTER TABLE students ALTER COLUMN student_number SET NOT NULL;
-- ALTER TABLE students ADD CONSTRAINT students_nfc_uid_key UNIQUE (nfc_uid);

-- Deactivate lockers instead of deleting them (already applied on Neon, 2026-12-01):
-- ALTER TABLE lockers ADD COLUMN active BOOLEAN NOT NULL DEFAULT TRUE;

-- Keep the events of deleted requests (already applied on Neon, 2026-12-01):
-- ALTER TABLE events DROP CONSTRAINT events_request_id_fkey;

-- PIN emailed when the request is Deposited (already applied on Neon, 2026-12-30):
-- ALTER TABLE requests ADD COLUMN pin_hash TEXT, ADD COLUMN pin_created_at TIMESTAMPTZ;

-- Readings history (already applied on Neon, 2027-01-02): CREATE TABLE readings (see above)
