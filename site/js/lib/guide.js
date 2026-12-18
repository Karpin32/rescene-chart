// 메뉴 찾기: 질문 속 낱말로 어느 메뉴를 보면 되는지 찾는다.
// 브라우저 안에서만 돌고 아무 데도 보내지 않는다.
// strong: 그 메뉴를 거의 확정하는 낱말(가중치 10), words: 보통 낱말(글자 수만큼).

export const GUIDE = [
  {
    id: "main", route: "#/", title: "메인",
    desc: "사이트 첫 화면입니다.",
    strong: ["메인", "홈", "첫화면"],
    words: ["처음"],
  },
  {
    id: "rescene", route: "#/rescene", title: "리센느",
    desc: "리센느 곡들의 플랫폼별 순위(지니·벅스·플로·바이브·스포티파이 등), 플랫폼 진입 현황, HOT100 5분 점수를 봅니다. 곡을 누르면 순위 추이, 다음 순위 예측, 최고 순위, 연속 차트인, 어제 일간 순위가 나옵니다.",
    strong: ["리센느", "rescene", "지니", "벅스", "플로", "바이브", "스포티파이", "spotify", "genie", "bugs", "flo", "vibe"],
    words: ["곡", "노래", "진입", "플랫폼", "순위추이", "추이", "최고순위", "차트인", "연속", "일간순위", "어제", "상세", "러브어택", "loveattack"],
  },
  {
    id: "melon", route: "#/melon", title: "멜론차트",
    desc: "멜론 TOP100 전체 순위표와 곡별 감상자 수를 봅니다. 지난 시각의 순위도 다시 볼 수 있고, TOP100·HOT100 5분 그래프가 있습니다.",
    strong: ["멜론", "멜차", "melon", "탑백", "top100", "탑100"],
    words: ["실시간", "실차", "차트", "전체순위", "1위", "감상자", "지난", "과거", "hot100", "핫백", "5분그래프"],
  },
  {
    id: "predict", route: "#/predict", title: "예측(30분·40분·50분)",
    desc: "다음 정각 멜론 TOP100 순위를 매시 30분·40분·50분에 예측해 3개 표로 보여 줍니다. 매시 20분에 지워지고 30분에 새 예측이 나옵니다.",
    strong: ["예측", "예상"],
    words: ["몇위", "다음", "정각", "30분", "40분", "50분", "할까", "될까", "오를까", "떨어질까"],
  },
  {
    id: "users", route: "#/users", title: "이용자",
    desc: "멜론 일간 이용자수를 시간별로 보고, 순위 간 이용자수 격차와 최고 이용자수를 확인합니다.",
    strong: ["이용자", "이용자수", "유저"],
    words: ["격차", "차이", "몇명", "최고이용자"],
  },
  {
    id: "overseas", route: "#/overseas", title: "해외차트",
    desc: "일본·대만·홍콩·태국·베트남·인도네시아·필리핀·말레이시아·싱가포르·중국의 애플뮤직·아이튠즈 순위를 봅니다. 매시 20분에 확인합니다.",
    strong: ["해외", "외국", "글로벌", "아이튠즈", "itunes", "애플뮤직", "애플", "applemusic", "apple"],
    words: ["나라", "국가", "일본", "대만", "홍콩", "태국", "베트남", "인도네시아", "필리핀", "말레이시아", "싱가포르", "중국"],
  },
  {
    id: "news", route: "#/news", title: "리센느 뉴스",
    desc: "한국·일본·대만·중국·미국·동남아 언론의 리센느 기사를 나라별로 모아 봅니다. 원문 링크와 번역 버튼이 있습니다.",
    strong: ["뉴스", "기사", "언론", "news"],
    words: ["소식", "보도", "번역"],
  },
  {
    id: "update", route: null, title: "언제 새로 바뀌나요?",
    desc: "멜론 순위는 매시 정각이 지나면 바로, 5분 그래프는 5분마다, 예측은 매시 30·40·50분, 해외차트는 매시 20분에 바뀝니다. 화면을 켜 두면 새로고침하지 않아도 저절로 바뀝니다.",
    strong: ["업데이트", "갱신", "새로고침"],
    words: ["언제", "반영", "몇시", "몇분", "바뀌", "자동"],
  },
  {
    id: "status", route: null, title: "자료가 안 나와요",
    desc: "화면 오른쪽 위의 동그라미를 누르면 플랫폼별 수집 상태를 볼 수 있습니다. 초록이면 정상입니다.",
    strong: ["수집상태", "오류", "에러", "고장"],
    words: ["상태", "안나와", "안떠", "멈춤", "멈췄", "안바뀌", "빈칸"],
  },
  {
    id: "theme", route: null, title: "어두운 화면으로 보기",
    desc: "컴퓨터에서는 왼쪽 메뉴 맨 아래, 휴대폰에서는 아래 막대의 '더보기' 안에 있는 테마 버튼으로 밝은 화면과 어두운 화면을 바꿉니다.",
    strong: ["다크", "다크모드", "테마", "라이트모드"],
    words: ["어두운", "밝은", "검은", "눈부"],
  },
];

export const MENUS = GUIDE.filter((g) => g.route);

export const EXAMPLES = ["실시간 차트", "다음 순위 예측", "대만 아이튠즈", "언제 바뀌어요?"];

export function normalize(q) {
  return String(q ?? "").toLowerCase().replace(/[\s\p{P}\p{S}]+/gu, "");
}

// 결과: { matched: true, items: [가장 잘 맞는 것부터 최대 3개] } 또는 { matched: false, items: 메뉴 전체 }
export function findGuide(q, limit = 3) {
  const s = normalize(q);
  if (!s) return { matched: false, items: MENUS };
  const scored = [];
  for (const g of GUIDE) {
    let score = 0;
    for (const w of g.strong) if (s.includes(normalize(w))) score += 10;
    for (const w of g.words) {
      const n = normalize(w);
      if (s.includes(n)) score += n.length;
    }
    if (score > 0) scored.push({ g, score });
  }
  if (!scored.length) return { matched: false, items: MENUS };
  scored.sort((a, b) => b.score - a.score || GUIDE.indexOf(a.g) - GUIDE.indexOf(b.g));
  return { matched: true, items: scored.slice(0, limit).map((x) => x.g) };
}
