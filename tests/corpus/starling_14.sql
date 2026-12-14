-- starling_14: the file ends on a write (autocommit) to a table with a UNIQUE and a two-column index.
-- After the last line the reopened file must hold the new row AND find it through both indexes. Checked on SQLite 3.46.1.
CREATE TABLE item (id INTEGER PRIMARY KEY, sku TEXT NOT NULL, tag TEXT, qty INTEGER);
CREATE UNIQUE INDEX item_sku ON item(sku);
CREATE INDEX item_tag_qty ON item(tag, qty);
INSERT INTO item (sku, tag, qty) VALUES ('a1', 'red', 5), ('b2', 'blue', 3), ('c3', 'red', 9), ('d4', NULL, 1);
SELECT id, sku FROM item WHERE tag = 'red' ORDER BY qty;
SELECT id FROM item WHERE sku = 'b2';
INSERT INTO item (sku, tag, qty) VALUES ('b2', 'green', 7);
UPDATE item SET sku = 'b2' WHERE sku = 'a1';
SELECT count(*) FROM item;
UPDATE item SET tag = 'blue', qty = qty + 10 WHERE sku = 'c3';
SELECT sku, qty FROM item WHERE tag = 'blue' ORDER BY qty;
DELETE FROM item WHERE sku = 'd4';
SELECT sku FROM item WHERE tag IS NULL;
BEGIN;
INSERT INTO item (sku, tag, qty) VALUES ('e5', 'red', 2);
COMMIT;
SELECT sku, tag, qty FROM item ORDER BY sku;
INSERT OR REPLACE INTO item (id, sku, tag, qty) VALUES (10, 'a1', 'red', 4);
