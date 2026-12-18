-- PostgreSQL, только чтение. В итогах считаются строки прайсов, включая повторения между прайсами.
WITH live AS (
 SELECT l.connection,l.base_url,l.point_id,l.external_id AS price_id,l.name,i.external_id AS product_id,i.nom_number
 FROM imported_price_lists l JOIN imported_price_items i ON i.price_list_id=l.id
 WHERE i.present AND l.status <> 'deleted'
), conflicts AS (
 SELECT connection,base_url,point_id,nom_number FROM live WHERE nom_number IS NOT NULL
 GROUP BY connection,base_url,point_id,nom_number HAVING COUNT(DISTINCT product_id)>1
), changed AS (
 SELECT connection,base_url,point_id,product_id FROM live
 GROUP BY connection,base_url,point_id,product_id HAVING COUNT(DISTINCT nom_number)>1
)
SELECT l.connection,l.point_id,l.price_id,l.name,COUNT(*) AS total,
 COUNT(l.nom_number) AS with_code, COUNT(*)-COUNT(l.nom_number) AS missing,
 COUNT(c.nom_number) AS ambiguous_code, COUNT(d.product_id) AS conflicting_codes
FROM live l LEFT JOIN conflicts c USING(connection,base_url,point_id,nom_number)
LEFT JOIN changed d ON (d.connection,d.base_url,d.point_id,d.product_id)=(l.connection,l.base_url,l.point_id,l.product_id)
GROUP BY l.connection,l.base_url,l.point_id,l.price_id,l.name ORDER BY l.point_id,l.price_id;
