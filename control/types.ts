export type Lane = "Answer" | "FTD" | "ASDD";

export interface RouteDecision {
  lane: Lane;
  allowWrites: boolean;
  requiresApproval: boolean;
  reason: string;
}

export interface HookRequest {
  lane: Lane;
  tool: string;
  input: Record<string, unknown>;
  currentBranch?: string;
}

export interface HookDecision {
  allowed: boolean;
  reason: string;
}

export interface ApprovalItem {
  id: string;
  area: string;
  description: string;
  status: "pending" | "approved" | "rejected";
  createdAt: string;
  decidedAt?: string;
}

export type RiskTier = 0 | 1 | 2;

export interface RiskRequest {
  task: string;
  lane: Lane;
  changedPaths?: string[];
  diffLines?: number;
}

export interface RiskAssessment {
  tier: RiskTier;
  reasons: string[];
  reviewersRequired: string[];
  requiresFindingVerifier: boolean;
}
