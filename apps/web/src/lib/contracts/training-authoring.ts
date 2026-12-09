import type { TrainingStateType } from "@/lib/state-machine/types";

export type TrainingImportStatus = "processing" | "draft" | "invalid" | "published" | "failed";

export interface TrainingImportIssueDTO {
  code: string;
  severity: "error" | "warning";
  message: string;
  fileName?: string | null;
}

export interface TrainingImportTemplateDraftDTO {
  id?: string | null;
  title: string;
  description: string;
  category: string;
  estimatedDurationMin: number;
  skillTags: string[];
  version: string;
}

export interface TrainingImportModuleDraftDTO {
  id?: string | null;
  title: string;
  description: string;
  durationMin: number;
}

export interface TrainingImportMediaAssetDTO {
  assetKey: string;
  fileName: string;
  contentType: string;
  byteSize: number;
  sha256: string;
  storagePath?: string | null;
  uploadStatus: "pending" | "uploaded" | "failed";
}

export interface TrainingImportTransitionDTO {
  targetDraftKey: string;
  when: Record<string, unknown>;
}

export interface TrainingImportInteractionConfigDTO extends Record<string, unknown> {
  kind?: string | null;
  question?: string | null;
  prompt?: string | null;
  options?: Array<{ value: string; label: string }>;
  pauseMedia?: boolean;
  saveAs?: string | null;
  minTurns?: number | null;
  maxTurns?: number | null;
}

export interface TrainingImportConversationConfigDTO {
  minTurns: number;
  maxTurns: number;
  persona: string;
  scenario: string;
  objective: string;
  conversationInstructions: string;
  allowedTopics: string[];
  completionGuidance: string;
  allowCoaching: boolean;
  greetLearner?: boolean;
}

export interface TrainingImportStateDraftDTO {
  draftKey: string;
  order: number;
  title: string;
  type: TrainingStateType;
  estimatedMin: number;
  avatarEnabled: boolean;
  avatarBudgetSec: number;
  prompt: string;
  rubric: string;
  skillTags: string[];
  completionRule: "viewed" | "answered" | "manual";
  mediaAssetKey?: string | null;
  conversationConfig?: TrainingImportConversationConfigDTO | null;
  interactionConfig: TrainingImportInteractionConfigDTO;
  transitions: TrainingImportTransitionDTO[];
}

export interface TrainingImportDTO {
  importId: string;
  status: TrainingImportStatus;
  template: TrainingImportTemplateDraftDTO;
  module: TrainingImportModuleDraftDTO;
  states: TrainingImportStateDraftDTO[];
  mediaAssets: TrainingImportMediaAssetDTO[];
  issues: TrainingImportIssueDTO[];
  canPublish: boolean;
  processingStage?: string | null;
  totalMediaCount: number;
  uploadedMediaCount: number;
}

export interface TrainingImportDraftUpdateDTO {
  template: TrainingImportTemplateDraftDTO;
  module: TrainingImportModuleDraftDTO;
  states: TrainingImportStateDraftDTO[];
}
