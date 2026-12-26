-- 겹치지 않고 u끼리 500m 안인 쌍. 값은 거리(m). overlap.sql을 먼저 실행해야 한다.
INSERT INTO chigis_graph.spatial_relation (a, b, kind, value)
SELECT x.code, y.code, 'near', ST_Distance(x.u, y.u)
FROM chigis_graph.heritage AS x
JOIN chigis_graph.heritage AS y ON x.code < y.code AND ST_DWithin(x.u, y.u, %(near)s)
WHERE NOT EXISTS (
    SELECT 1 FROM chigis_graph.spatial_relation AS r
    WHERE r.a = x.code AND r.b = y.code AND r.kind = 'overlap'
)
