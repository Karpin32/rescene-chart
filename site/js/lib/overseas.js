// 해외차트 탭용 순수 함수. 화면(DOM)을 만지지 않는다.
// 데이터: overseas/summary.json(리센느 곡 순위만), overseas/<출처>/<나라>.json(나라별 순위표).

export const SOURCES = [
  { key: "apple", name: "애플뮤직" },
  { key: "itunes", name: "아이튠즈" },
];

// "2026-12-12T10:24+09:00" -> "12.12 10:24"
export function stamp(iso) {
  const m = /^\d{4}-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(typeof iso === "string" ? iso : "");
  return m ? `${m[1]}.${m[2]} ${m[3]}:${m[4]}` : "";
}

// 그 나라에 서비스가 없는 출처인지 (예: 중국 아이튠즈)
export function unavailable(summary, source, code) {
  const u = summary && summary.unavailable && summary.unavailable[source];
  return Array.isArray(u) && u.includes(code);
}

// 나라별 한 줄: 출처마다 {state: "na"(서비스 없음)|"none"(아직 못 받음)|"out"(차트 밖)|"in", items: [{title, rank}]}
export function summaryRows(summary) {
  const countries = summary && Array.isArray(summary.countries) ? summary.countries : [];
  const sources = (summary && summary.sources) || {};
  return countries.map((c) => {
    const cells = {};
    for (const s of SOURCES) {
      const rec = sources[s.key] && sources[s.key][c.code];
      if (unavailable(summary, s.key, c.code)) cells[s.key] = { state: "na", items: [] };
      else if (!rec) cells[s.key] = { state: "none", items: [] };
      else {
        const items = (Array.isArray(rec.rescene) ? rec.rescene : [])
          .filter((r) => r && typeof r.rank === "number")
          .sort((a, b) => a.rank - b.rank)
          .map((r) => ({ title: String(r.title || ""), rank: r.rank }));
        cells[s.key] = { state: items.length ? "in" : "out", items, size: rec.size || null };
      }
    }
    return { code: c.code, name: c.name, cells };
  });
}

// 리센느 곡이 하나라도 차트에 있는 나라 수 (출처별)
export function chartedCount(rows, key) {
  return rows.filter((r) => r.cells[key] && r.cells[key].state === "in").length;
}

export function chartRows(doc) {
  const list = doc && Array.isArray(doc.entries) ? doc.entries : [];
  return list.map((e) => ({
    key: `${e.rank}-${e.title}`,
    rank: typeof e.rank === "number" ? String(e.rank) : "-",
    title: String(e.title || ""),
    artist: String(e.artist || ""),
    art: e.art || null,
    rescene: !!e.rescene,
  }));
}

export const chartPath = (source, code) => `overseas/${source}/${code}.json`;
