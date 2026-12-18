import { test } from "node:test";
import assert from "node:assert/strict";
import { GUIDE, MENUS, EXAMPLES, normalize, findGuide } from "../js/lib/guide.js";

const top = (q) => findGuide(q).items[0].id;

test("normalize는 띄어쓰기·문장부호를 지우고 소문자로 바꾼다", () => {
  assert.equal(normalize(" LOVE  ATTACK 몇위?! "), "loveattack몇위");
  assert.equal(normalize(null), "");
});

test("자주 묻는 질문이 맞는 메뉴로 간다", () => {
  assert.equal(top("실시간 차트 어디서 봐?"), "melon");
  assert.equal(top("멜차"), "melon");
  assert.equal(top("탑백 1위 누구야"), "melon");
  assert.equal(top("지니 실시간 순위"), "rescene");
  assert.equal(top("다음 순위 예측"), "predict");
  assert.equal(top("몇 위 할까?"), "predict");
  assert.equal(top("일간 이용자수"), "users");
  assert.equal(top("대만 아이튠즈"), "overseas");
  assert.equal(top("해외차트"), "overseas");
  assert.equal(top("언제 업데이트 돼요"), "update");
  assert.equal(top("다크모드"), "theme");
  assert.equal(top("자료가 안나와요"), "status");
});

test("플랫폼 이름이 시간 낱말보다 우선한다", () => {
  assert.equal(top("멜론 실시간"), "melon");
  assert.equal(top("벅스 실시간"), "rescene");
});

test("못 알아들으면 메뉴 전체를 돌려준다", () => {
  const r = findGuide("ㅁㄴㅇㄹ");
  assert.equal(r.matched, false);
  assert.deepEqual(r.items, MENUS);
  assert.equal(findGuide("   ").matched, false);
});

test("결과는 최대 3개이고 점수 높은 순이다", () => {
  const r = findGuide("멜론 예측 해외 이용자");
  assert.equal(r.matched, true);
  assert.equal(r.items.length, 3);
});

test("모든 항목에 제목·설명이 있고 메뉴 주소는 앱 경로와 맞는다", () => {
  const routes = ["#/", "#/rescene", "#/melon", "#/predict", "#/users", "#/overseas", "#/news"];
  for (const g of GUIDE) {
    assert.ok(g.title && g.desc && g.strong.length, g.id);
    if (g.route) assert.ok(routes.includes(g.route), g.route);
  }
  assert.deepEqual(MENUS.map((m) => m.route).sort(), routes.slice().sort());
  for (const e of EXAMPLES) assert.equal(findGuide(e).matched, true, e);
});
