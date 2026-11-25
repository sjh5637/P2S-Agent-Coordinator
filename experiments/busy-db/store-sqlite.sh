# 저장: .p2s/busy.db (SQLite). 표 하나, 한 행이 파일 하나. 잠금과 중간에 죽은 것은 SQLite 가 맡는다
# sqlite3 나 파이썬이나 노드 가운데 있는 것으로 돌린다(P2S_SQL 로 고를 수 있다)
B=$s/busy.db
EACH=
TAB=$(printf '\t')
sql() {
  r=$P2S_SQL
  if [ -z "$r" ]; then r=$(cat "$s/dbrun" 2>/dev/null || true); fi
  if [ -z "$r" ]; then
    for r in sqlite3 python3 python py node none; do
      case $r in
        sqlite3) x=$(sqlite3 -version 2>/dev/null < /dev/null || true) ;;
        node) x=$(node -e "require('node:sqlite');console.log(1)" 2>/dev/null < /dev/null || true) ;;
        none) x=1 ;;
        *) x=$($r -c 'import sqlite3;print(1)' 2>/dev/null < /dev/null || true) ;;
      esac
      if [ -n "$x" ]; then break; fi
    done
    echo "$r" > "$s/dbrun"
  fi
  case $r in
    sqlite3) sqlite3 -batch -noheader -list -separator "$TAB" -cmd '.timeout 20000' "$B" | tr -d '\r' ;;
    node) node --no-warnings -e "$js" "$B" ;;
    none) echo "SQLite 를 쓸 프로그램(sqlite3, 파이썬, 노드)이 없다. 작업 중 표시를 쓸 수 없다" >&2; return 1 ;;
    *) $r -X utf8 -c "$py" "$B" ;;
  esac
}
py='
import sqlite3, sys
c = sqlite3.connect(sys.argv[1], timeout=20, isolation_level=None)
for q in sys.stdin.buffer.read().decode("utf-8").split(";\n"):
    if q.strip():
        for r in c.execute(q):
            sys.stdout.buffer.write(("\t".join(str(x) for x in r) + "\n").encode("utf-8"))
'
js='
const { DatabaseSync } = require("node:sqlite");
const c = new DatabaseSync(process.argv[1]);
c.exec("PRAGMA busy_timeout=20000");
let out = "";
for (const q of require("fs").readFileSync(0, "utf8").split(";\n")) if (q.trim())
  for (const r of c.prepare(q).all()) out += Object.values(r).join("\t") + "\n";
process.stdout.write(out);
'
q() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/''/g")"; }
values() { sed "s/'/''/g; s/.*/('&')/" "$T.want" | tr '\n' ',' | sed 's/,$//'; }
made="CREATE TABLE IF NOT EXISTS busy(path TEXT, me TEXT, who TEXT, task TEXT, at INT, state TEXT, PRIMARY KEY(path, me))"
dump() { if [ -f "$B" ]; then printf '%s;\n' "SELECT path, me, who, task, at, state FROM busy ORDER BY rowid" | sql; fi; }
# $T.want 의 파일 가운데 남과 안 겹치는 것을 쓰고($T.got), 겹치는 것을 $T.hit·$T.hitby 에 적는다. 바뀐 표는 $T.db
claim() {
  cat > "$T.sql" <<EOF
$made;
CREATE TEMP TABLE want(path TEXT PRIMARY KEY);
INSERT OR IGNORE INTO want VALUES $(values);
BEGIN IMMEDIATE;
CREATE TEMP TABLE hit AS SELECT w.path AS path, max(b.me) AS me FROM want w JOIN busy b ON b.state = 'work' AND b.me <> '$mf' AND (
  b.path = w.path OR substr(b.path, 1, length(w.path) + 1) = w.path || '/' OR substr(w.path, 1, length(b.path) + 1) = b.path || '/'
  OR (instr(b.path, '*') AND w.path GLOB replace(b.path, '[', '[[]')) OR (instr(w.path, '*') AND b.path GLOB replace(w.path, '[', '[[]'))) GROUP BY w.path;
INSERT INTO busy SELECT path, '$mf', $(q "$who"), coalesce(nullif($(q "$1"), ''), (SELECT task FROM busy WHERE me = '$mf' AND state = 'work' LIMIT 1), ''), $(date +%s), 'work'
  FROM want WHERE path NOT IN (SELECT path FROM hit) ORDER BY want.rowid ON CONFLICT(path, me) DO UPDATE SET at = CASE state WHEN 'work' THEN at ELSE excluded.at END, task = excluded.task, state = 'work';
UPDATE busy SET task = $(q "$1") WHERE me = '$mf' AND state = 'work' AND $(q "$1") <> '';
COMMIT;
SELECT 'got', path FROM want WHERE path NOT IN (SELECT path FROM hit) ORDER BY rowid;
SELECT 'hit', path FROM hit;
SELECT 'by', me FROM hit;
SELECT 'row', path, me, who, task, at, state FROM busy ORDER BY rowid;
EOF
  sql < "$T.sql" > "$T.ans"
  for x in got:got hit:hit by:hitby row:db; do sed -n "s/^${x%:*}$TAB//p" "$T.ans" > "$T.${x#*:}"; done
}
# del mine|all|some [done]: 지운다(some 은 $T.want 의 파일만). done 이면 done 으로 바꿔 남긴다. 두 시간 지난 done 은 지운다
del() {
  if [ ! -f "$B" ]; then return 0; fi
  x="state = 'work'"
  if [ "$1" != all ]; then x="$x AND me = '$mf'"; fi
  if [ "$1" = some ]; then x="$x AND path IN (VALUES $(values))"; fi
  if [ -n "$2" ]; then x="UPDATE busy SET state = 'done', at = $(date +%s) WHERE $x"; else x="DELETE FROM busy WHERE $x"; fi
  printf '%s;\n' "$x" "DELETE FROM busy WHERE state = 'done' AND at < $(date +%s) - 7200" | sql
}
tidy() { if [ -f "$B" ]; then printf '%s;\n' "DELETE FROM busy WHERE state = 'done'" | sql; fi; }
