import type { TrainingSession, TrainingState } from "@/lib/state-machine/types";
import { sortStatesByOrder } from "@/lib/state-machine/utils";

export function getCurrentState(session: TrainingSession, states: TrainingState[]) {
  const sorted = sortStatesByOrder(states);
  return sorted.find((state) => state.id === session.currentStateId) ?? sorted[0] ?? null;
}

type StateWithNavigation = TrainingState & {
  navigationConfig?: {
    defaultNextStateId?: string | null;
    optionNextStateIds?: Record<string, string>;
  } | null;
};

function getNavigationConfig(state: TrainingState | null) {
  return (state as StateWithNavigation | null)?.navigationConfig ?? null;
}

export function getNextState(session: TrainingSession, states: TrainingState[], selectedOption?: string) {
  const sorted = sortStatesByOrder(states);
  const currentIndex = sorted.findIndex((state) => state.id === session.currentStateId);
  if (currentIndex < 0) return null;
  const config = getNavigationConfig(sorted[currentIndex]);
  const authoredTarget = selectedOption
    ? config?.optionNextStateIds?.[selectedOption]
    : config?.defaultNextStateId;
  if (authoredTarget) return sorted.find((state) => state.id === authoredTarget) ?? null;
  if (config?.optionNextStateIds && Object.keys(config.optionNextStateIds).length > 0) return null;
  return sorted[currentIndex + 1] ?? null;
}

export function getPreviousState(session: TrainingSession, states: TrainingState[]) {
  const sorted = sortStatesByOrder(states);
  const currentIndex = sorted.findIndex((state) => state.id === session.currentStateId);
  if (currentIndex < 0) return null;
  const authoredPredecessors = sorted.filter((candidate) => {
    const config = getNavigationConfig(candidate);
    return config?.defaultNextStateId === session.currentStateId
      || Object.values(config?.optionNextStateIds ?? {}).includes(session.currentStateId);
  });
  if (authoredPredecessors.length === 1) return authoredPredecessors[0];
  if (authoredPredecessors.length > 1) {
    const visited = authoredPredecessors.filter((state) => session.completedStateIds.includes(state.id));
    return visited.sort((a, b) => b.order - a.order)[0] ?? null;
  }
  return currentIndex > 0 ? sorted[currentIndex - 1] : null;
}

export function canMoveNext(session: TrainingSession, states: TrainingState[], selectedOption?: string) {
  return Boolean(getNextState(session, states, selectedOption));
}

export function canMovePrevious(session: TrainingSession, states: TrainingState[]) {
  return Boolean(getPreviousState(session, states));
}

export function completeCurrentState(session: TrainingSession, states: TrainingState[]): TrainingSession {
  const current = getCurrentState(session, states);
  if (!current) return session;

  const completedStateIds = Array.from(new Set([...session.completedStateIds, current.id]));
  const completed = completedStateIds.length >= states.length;
  const now = new Date().toISOString();

  return {
    ...session,
    completedStateIds,
    status: completed ? "completed" : "in_progress",
    updatedAt: now,
    completedAt: completed ? now : session.completedAt ?? null,
    usage: session.usage,
  };
}

export function moveToNextState(session: TrainingSession, states: TrainingState[], selectedOption?: string): TrainingSession {
  const next = getNextState(session, states, selectedOption);
  if (!next) return session;
  return { ...session, currentStateId: next.id, status: "in_progress", updatedAt: new Date().toISOString() };
}

export function moveToPreviousState(session: TrainingSession, states: TrainingState[]): TrainingSession {
  const previous = getPreviousState(session, states);
  if (!previous) return session;
  return { ...session, currentStateId: previous.id, updatedAt: new Date().toISOString() };
}

export function submitAnswer(session: TrainingSession, stateId: string, answerText: string): TrainingSession {
  const answer = {
    stateId,
    answerText,
    submittedAt: new Date().toISOString(),
  };

  return {
    ...session,
    answers: [...session.answers.filter((item) => item.stateId !== stateId), answer],
    updatedAt: answer.submittedAt,
  };
}

export function getSessionProgress(session: TrainingSession, states: TrainingState[]) {
  const visibleIds = new Set(states.map((state) => state.id));
  const completed = session.completedStateIds.filter((id) => visibleIds.has(id)).length;
  return {
    completed,
    total: states.length,
    percent: states.length ? Math.round((completed / states.length) * 100) : 0,
  };
}

export function isSessionCompleted(session: TrainingSession, states: TrainingState[]) {
  const visibleIds = new Set(states.map((state) => state.id));
  const completed = session.completedStateIds.filter((id) => visibleIds.has(id)).length;
  return session.status === "completed" || (states.length > 0 && completed >= states.length);
}
