import type { AiStatus, AiSummary, AnalysisSummary } from '../api/ai'

/** Testovací analýza – tak, jak ji vrací backend. */
export function makeAnalysis(overrides: Partial<AnalysisSummary> = {}): AnalysisSummary {
  return {
    id: 'cccccccc-cccc-cccc-cccc-cccccccccccc',
    status: 'succeeded',
    commit_sha: '3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90',
    model: 'falesna-ai',
    error: null,
    created_at: '2026-12-20T10:00:00Z',
    started_at: '2026-12-20T10:00:01Z',
    finished_at: '2026-12-20T10:00:30Z',
    ...overrides,
  }
}

export function makeAiStatus(used = 1, overrides: Partial<AiStatus> = {}): AiStatus {
  return {
    available: true,
    quota: { used, limit: 5, remaining: 5 - used, resets_at: '2027-01-01T12:00:00Z' },
    ...overrides,
  }
}

export const AI_SUMMARY: AiSummary = {
  project_type: 'python',
  description: 'Knihovna pro příkazovou řádku.',
  technologies: ['Python', 'Click'],
  commit_sha: '3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90',
  created_at: '2026-12-20T10:00:30Z',
  is_outdated: false,
  newer_analysis: null,
}
