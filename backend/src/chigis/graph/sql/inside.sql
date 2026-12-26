-- 지정구역(d)이 다른 유산의 지정구역 안에 있는 쌍. 서로 안이면 same 한 건만 남긴다.
INSERT INTO chigis_graph.spatial_relation (a, b, kind, value)
WITH contained AS (
    SELECT x.code AS a, y.code AS b
    FROM chigis_graph.heritage AS x
    JOIN chigis_graph.heritage AS y ON x.code <> y.code AND ST_Intersects(x.d, y.d)
    WHERE ST_Area(x.d) > %(noise)s AND ST_Area(ST_Difference(x.d, y.d)) <= %(noise)s
)
SELECT c.a, c.b, CASE WHEN r.a IS NULL THEN 'inside' ELSE 'same' END, NULL::double precision
FROM contained AS c
LEFT JOIN contained AS r ON r.a = c.b AND r.b = c.a
WHERE r.a IS NULL OR c.a < c.b
