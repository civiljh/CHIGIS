-- chigis_graph 스키마의 테이블만 지우고 새로 만든다.
-- CASCADE를 쓰지 않으므로 다른 스키마의 뷰가 이 테이블을 참조하면 함께 지우지 않고 오류가 난다.
DROP TABLE IF EXISTS chigis_graph.spatial_relation, chigis_graph.mention,
    chigis_graph.entity, chigis_graph.heritage;
DROP SCHEMA IF EXISTS chigis_graph;
CREATE SCHEMA chigis_graph;

-- 도형은 EPSG:5179. d는 지정구역, p는 보호구역(없으면 NULL), u는 둘을 합친 것.
CREATE TABLE chigis_graph.heritage (
    code text PRIMARY KEY,
    name text NOT NULL,
    designation text NOT NULL,
    type text,
    era text,
    d geometry(Geometry, 5179),
    p geometry(Geometry, 5179),
    u geometry(Geometry, 5179) NOT NULL
);
CREATE INDEX heritage_u ON chigis_graph.heritage USING gist (u);
CREATE INDEX heritage_d ON chigis_graph.heritage USING gist (d);
CREATE INDEX heritage_p ON chigis_graph.heritage USING gist (p);

-- 인물(person)·절(temple)·문헌(text)
CREATE TABLE chigis_graph.entity (
    id text PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('person', 'temple', 'text')),
    name text NOT NULL,
    role text,
    dynasty text,
    reign_start integer,
    in_gyeongju boolean,
    place text,
    category text
);

-- 유산의 이름(name)이나 설명문(text)에 대상이 나온 곳. 설명문은 근거 문장과 그 안의 자리를 함께 둔다.
CREATE TABLE chigis_graph.mention (
    heritage_code text NOT NULL REFERENCES chigis_graph.heritage (code),
    entity_id text NOT NULL REFERENCES chigis_graph.entity (id),
    via text NOT NULL CHECK (via IN ('name', 'text')),
    sentence text,
    start_pos integer,
    end_pos integer,
    regnal_year integer,
    year integer,
    ok boolean
);
CREATE INDEX mention_heritage ON chigis_graph.mention (heritage_code);
CREATE INDEX mention_entity ON chigis_graph.mention (entity_id);

-- 두 유산의 도형 관계. inside는 a가 b 안. value는 overlap의 겹친 넓이(㎡)나 near의 거리(m).
CREATE TABLE chigis_graph.spatial_relation (
    a text NOT NULL REFERENCES chigis_graph.heritage (code),
    b text NOT NULL REFERENCES chigis_graph.heritage (code),
    kind text NOT NULL CHECK (kind IN ('overlap', 'inside', 'same', 'near')),
    value double precision,
    PRIMARY KEY (a, b, kind)
);
