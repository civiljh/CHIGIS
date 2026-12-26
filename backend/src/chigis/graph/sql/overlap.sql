-- 지정·보호구역을 합친 도형(u)끼리 겹친 넓이가 잡음 이상인 쌍. 값은 겹친 넓이(㎡).
INSERT INTO chigis_graph.spatial_relation (a, b, kind, value)
SELECT x.code, y.code, 'overlap', ST_Area(ST_Intersection(x.u, y.u))
FROM chigis_graph.heritage AS x
JOIN chigis_graph.heritage AS y ON x.code < y.code AND ST_Intersects(x.u, y.u)
WHERE ST_Area(ST_Intersection(x.u, y.u)) >= %(noise)s
