import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const adapter = readFileSync(new URL("../src/lib/adapters/learnerAdapter.ts", import.meta.url), "utf8");
const page = readFileSync(new URL("../src/app/learner/trainings/page.tsx", import.meta.url), "utf8");
const dashboard = readFileSync(new URL("../src/app/learner/dashboard/dashboard-client.tsx", import.meta.url), "utf8");
const navigation = readFileSync(new URL("../src/components/layout/navigation-items.ts", import.meta.url), "utf8");
const sessionsPage = readFileSync(new URL("../src/app/learner/sessions/page.tsx", import.meta.url), "utf8");

test("selected enrollment is sent when starting a learner session", () => {
  assert.match(adapter, /createLearnerSession\(enrollmentId: string\)/);
  assert.match(adapter, /apiPost<TrainingSessionDTO>\("\/api\/learner\/sessions", \{ enrollmentId \}\)/);
  assert.match(page, /createLearnerSession\(enrollmentId\)/);
  assert.match(page, /router\.push\(`\/learner\/session\/\$\{session\.id\}`\)/);
  assert.doesNotMatch(page, /learner\/session\/active/);
});

test("learner report links resolve the latest completed report instead of an active attempt", () => {
  assert.match(adapter, /reportSessionId: "latest-report"/);
  assert.match(dashboard, /getLearnerStructuredReport\(reportId\)/);
  assert.match(dashboard, /reportSessionId \?\? "latest-report"/);
  assert.match(navigation, /href: "\/learner\/sessions\/latest-report\/report"/);
  assert.match(sessionsPage, /redirect\("\/learner\/sessions\/latest-report\/report"\)/);
});
