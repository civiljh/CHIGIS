-- `uv run python -m chigis.graph`를 CHIGIS_DATABASE_URL과 함께 실행한 뒤 쓰는 질의.
-- 공간 관계(spatial_relation)와 글의 관계(mention)를 함께 쓴다. psql이나 QGIS에서 그대로 실행한다.
-- PostGIS 확장이 public이 아닌 스키마에 있으면 search_path에 그 스키마를 넣는다.

-- 1. 같은 왕이 설명문에 나오는 두 유산이 500m 안에 있거나 겹치는 경우
SELECT e.name AS king, ha.name AS heritage_a, hb.name AS heritage_b, r.kind, r.value
FROM chigis_graph.spatial_relation AS r
JOIN chigis_graph.mention AS ma ON ma.heritage_code = r.a AND ma.via = 'text'
JOIN chigis_graph.mention AS mb
    ON mb.heritage_code = r.b AND mb.via = 'text' AND mb.entity_id = ma.entity_id
JOIN chigis_graph.entity AS e ON e.id = ma.entity_id AND e.role = '왕'
JOIN chigis_graph.heritage AS ha ON ha.code = r.a
JOIN chigis_graph.heritage AS hb ON hb.code = r.b
WHERE r.kind IN ('near', 'overlap')
GROUP BY e.name, ha.name, hb.name, r.kind, r.value
ORDER BY e.name, r.value, ha.name, hb.name;

-- 2. 이름에 분황사가 나오는 유산의 둘레(500m 안·겹침) 유산의 설명문에 나오는 인물
WITH named AS (
    SELECT DISTINCT heritage_code FROM chigis_graph.mention
    WHERE entity_id = 'temple:분황사' AND via = 'name'
), around AS (
    SELECT r.b AS code FROM chigis_graph.spatial_relation AS r
    JOIN named AS n ON n.heritage_code = r.a
    UNION
    SELECT r.a FROM chigis_graph.spatial_relation AS r
    JOIN named AS n ON n.heritage_code = r.b
)
SELECT e.name AS person, count(DISTINCT m.heritage_code) AS heritage_count
FROM around
JOIN chigis_graph.mention AS m ON m.heritage_code = around.code AND m.via = 'text'
JOIN chigis_graph.entity AS e ON e.id = m.entity_id AND e.kind = 'person'
WHERE around.code NOT IN (SELECT heritage_code FROM named)
GROUP BY e.name
ORDER BY heritage_count DESC, e.name;

-- 3. 다른 유산의 지정구역 안에 있는 유산과, 두 유산에 함께 나오는 인물·절·문헌
SELECT inner_heritage.name AS inside, outer_heritage.name AS outside, e.kind, e.name
FROM chigis_graph.spatial_relation AS r
JOIN chigis_graph.heritage AS inner_heritage ON inner_heritage.code = r.a
JOIN chigis_graph.heritage AS outer_heritage ON outer_heritage.code = r.b
JOIN chigis_graph.mention AS ma ON ma.heritage_code = r.a
JOIN chigis_graph.mention AS mb ON mb.heritage_code = r.b AND mb.entity_id = ma.entity_id
JOIN chigis_graph.entity AS e ON e.id = ma.entity_id
WHERE r.kind = 'inside'
GROUP BY inner_heritage.name, outer_heritage.name, e.kind, e.name
ORDER BY outside, inside, e.name;

-- 4. 삼국유사가 나오는 유산마다 둘레 유산의 수와, 그 가운데 삼국유사가 나오는 유산의 수
WITH told AS (
    SELECT DISTINCT heritage_code FROM chigis_graph.mention WHERE entity_id = 'text:삼국유사'
), neighbours AS (
    SELECT a AS code, b AS other FROM chigis_graph.spatial_relation
    UNION
    SELECT b, a FROM chigis_graph.spatial_relation
)
SELECT h.name, count(n.other) AS neighbour_count, count(t.heritage_code) AS told_neighbour_count
FROM told
JOIN chigis_graph.heritage AS h ON h.code = told.heritage_code
LEFT JOIN neighbours AS n ON n.code = told.heritage_code
LEFT JOIN told AS t ON t.heritage_code = n.other
GROUP BY h.code, h.name
ORDER BY told_neighbour_count DESC, neighbour_count DESC, h.name;

-- 5. 서로 다른 절의 이름이 나오는 두 유산이 겹치지 않고 500m 안에 있는 경우
SELECT DISTINCT ea.name AS temple_a, ha.name AS heritage_a, eb.name AS temple_b,
    hb.name AS heritage_b, r.value AS distance_m
FROM chigis_graph.spatial_relation AS r
JOIN chigis_graph.mention AS ma ON ma.heritage_code = r.a AND ma.via = 'name'
JOIN chigis_graph.entity AS ea ON ea.id = ma.entity_id AND ea.kind = 'temple'
JOIN chigis_graph.mention AS mb ON mb.heritage_code = r.b AND mb.via = 'name'
JOIN chigis_graph.entity AS eb ON eb.id = mb.entity_id AND eb.kind = 'temple' AND eb.id <> ea.id
JOIN chigis_graph.heritage AS ha ON ha.code = r.a
JOIN chigis_graph.heritage AS hb ON hb.code = r.b
WHERE r.kind = 'near'
ORDER BY distance_m, heritage_a, heritage_b;
