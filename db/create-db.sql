-- Create the database and the app's user on mk-web01.
-- Run as MySQL root, after replacing CHANGE_ME with the password you put in /opt/mokoena/.env:
--
--   sudo mysql < db/create-db.sql
--
-- The app user gets only what the app needs: read, insert and update on its own database.
-- No DELETE, no schema changes, and it can only connect from this machine.

CREATE DATABASE IF NOT EXISTS mokoena CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS 'mokoena_app'@'localhost' IDENTIFIED BY 'CHANGE_ME';
CREATE USER IF NOT EXISTS 'mokoena_app'@'127.0.0.1' IDENTIFIED BY 'CHANGE_ME';

GRANT SELECT, INSERT, UPDATE ON mokoena.* TO 'mokoena_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON mokoena.* TO 'mokoena_app'@'127.0.0.1';

FLUSH PRIVILEGES;
