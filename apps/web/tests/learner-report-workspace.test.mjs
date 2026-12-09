import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const workspace = readFileSync(new URL("../src/components/reports/report-workspaces.tsx", import.meta.url), "utf8");

test("learner report explains scoring and renders state titles instead of raw ids", () => {
  assert.match(workspace, /Puanın nasıl hesaplandı\?/);
  assert.match(workspace, /result\.stateTitle \|\| "Değerlendirilen yanıt"/);
  assert.match(workspace, /Seçenek anahtarıyla değerlendirildi/);
  assert.match(workspace, /AI rubriğiyle değerlendirildi/);
  assert.match(workspace, /bir geçme veya kalma kararı değildir/);
  assert.match(workspace, /report\.dimensionSummaries\.map\(\(dimension\) => dimension\.name\)/);
  assert.doesNotMatch(workspace, /psikolojik güven, hesap verebilirlik, merak ve empati ile tutarlı eylem/);
});

test("learner report localizes core summary labels", () => {
  assert.match(workspace, /Genel puan/);
  assert.match(workspace, /Değerlendirme kapsamı/);
  assert.match(workspace, /Değerlendirilen yanıt/);
  assert.match(workspace, /Güçlü yönlerin/);
  assert.match(workspace, /Gelişim alanların/);
  assert.match(workspace, /state\.data\.report\?\.trainingTemplate\.label/);
  assert.doesNotMatch(workspace, /title="Güven oluşturan liderlik değerlendirmesi"/);
});
