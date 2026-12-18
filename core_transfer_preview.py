"""Read-only sample for Prichal Core 1.7.37. Never creates or exports a document."""
import json
import re

# Address candidates from Saby company 259; only receiver 460 checked against XML.
MAP = {
    1: ("10 Пятилетки 4",37464), 2: ("Батумская 5",476),
    3: ("Белинского 6б",466), 4: ("Вольская 62",470),
    5: ("Воронежская 13",474), 6: ("Макаренко 48",468),
    7: ("Маршала Рыбалко 99",462), 8: ("Шоссе космонавтов 115а",261),
    9: ("Серебристая 7",472), 10: ("Камская 2/1",33448),
    11: ("Парковый 8",460), 12: ("Яблокова 14",464)
}
def key(s):
    return re.sub(r"[,\s]+","",s.casefold())

SQL = """
WITH codes AS (
 SELECT i.product_id,i.external_id AS pid,i.nom_number AS code,i.source_name AS product,
        i.source_unit AS unit,i.confirmed_unit,i.step,l.supplier_id,l.external_id AS price_id
 FROM imported_price_items i JOIN imported_price_lists l ON l.id=i.price_list_id
 WHERE i.present AND l.status<>'deleted' AND l.connection='prichal-ai'
   AND l.base_url='https://prichal-ai.bothost.tech' AND l.point_id='23109'
), valid AS (
 SELECT x.* FROM codes x
 WHERE x.price_id IN ('74','80','81','82','83','84','85','86','87','88')
   AND TRIM(x.code)<>'' AND TRIM(x.pid)<>'' AND TRIM(x.product)<>''
   AND x.unit=x.confirmed_unit AND x.step>0
   AND NOT EXISTS (SELECT 1 FROM codes y WHERE
     (y.code=x.code AND y.pid<>x.pid) OR (y.pid=x.pid AND y.code<>x.code))
), pairs AS (
 SELECT o.id AS order_id,o.accepted_at,v.name AS supplier,x.price_id,x.pid,x.code,x.product,x.unit,
        SUM(t.quantity) AS quantity
 FROM orders o JOIN suppliers v ON v.id=o.supplier_id AND v.active
 JOIN order_items t ON t.order_id=o.id
 JOIN products p ON p.id=t.product_id AND p.active AND p.supplier_id=v.id
 JOIN valid x ON x.product_id=p.id AND x.supplier_id=v.id
 WHERE o.store_id=11 AND o.status='accepted' AND o.accepted_at IS NOT NULL
 GROUP BY o.id,o.accepted_at,v.name,x.price_id,x.pid,x.code,x.product,x.unit
 HAVING MIN(CASE WHEN t.quantity>0 AND MOD(t.quantity,NULLIF(x.step,0))=0
       AND t.snapshot_unit=x.unit AND p.unit=x.unit THEN 1 ELSE 0 END)=1
), pick AS (
 SELECT order_id,price_id,accepted_at FROM pairs
 GROUP BY order_id,price_id,accepted_at HAVING COUNT(DISTINCT code)>=2
 ORDER BY accepted_at DESC,order_id DESC,price_id LIMIT 1
)
SELECT p.* FROM pairs p JOIN pick q ON p.order_id=q.order_id AND p.price_id=q.price_id
ORDER BY p.code LIMIT 2
"""
def preview(stores,fetch):
    matched={i:MAP[i][1] for i,n in stores if i in MAP and key(n)==key(MAP[i][0])}
    out=dict(remote_write=False, mapping_confirmed=False,company_id=259,
             sender_candidate=478,receiver=460,core_store_id=11,
             address_matches=matched,unmatched=sorted(set(MAP)-set(matched)),
             unexpected_ids=[i for i,n in stores if i not in MAP])
    if matched.get(11)!=460:
        return dict(out,status="STORE_MISMATCH")
    items=fetch()
    if len(items)!=2 or len({r["code"] for r in items})!=2:
        return dict(out,status="NO_VALID_PAIR")
    return dict(out,status="SAMPLE_ONLY",items=items)

if __name__=="__main__":
    from app.db.database import get_engine
    with get_engine().connect() as c:
        if c.dialect.name=="postgresql":
            c.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        stores=c.exec_driver_sql("SELECT id,name FROM stores WHERE active ORDER BY id").all()
        result=preview(stores,lambda:[dict(r) for r in c.exec_driver_sql(SQL).mappings()])
    print(json.dumps(result,ensure_ascii=False,indent=2,default=str))
