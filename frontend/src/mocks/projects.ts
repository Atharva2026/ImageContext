import type { ApiToken, Project, Usage } from '@/types';
import { minutesAgo } from './helpers';

export const projects: Project[] = [
  { id: 'p_wayfare', name: 'Wayfare redesign', description: 'Screens from the travel app, for the coding agent to rebuild.', createdAt: minutesAgo(60 * 24 * 20), updatedAt: minutesAgo(2) },
  { id: 'p_cn', name: 'CN · Semester 5', description: 'Computer networks lecture notes and whiteboard diagrams.', createdAt: minutesAgo(60 * 24 * 40), updatedAt: minutesAgo(60 * 26) },
  { id: 'p_q4', name: 'Q4 review', description: 'Charts from the quarterly business review deck.', createdAt: minutesAgo(60 * 24 * 9), updatedAt: minutesAgo(60 * 24 * 4) },
  { id: 'p_thesis', name: 'Thesis figures', description: 'Figures to check before submission.', createdAt: minutesAgo(60 * 24 * 1), updatedAt: minutesAgo(60 * 24 * 1) },
];

export const usage: Usage = {
  analysesToday: 14,
  dailyQuota: 50,
  tokensToday: 41_870,
  costTodayUsd: 0.038,
  resetsAt: new Date(new Date().setHours(24, 0, 0, 0)).toISOString(),
};

export const apiTokens: ApiToken[] = [
  { id: 'tok_1', label: 'Claude Code · laptop', prefix: 'ick_7f3a29', createdAt: minutesAgo(60 * 24 * 12), lastUsedAt: minutesAgo(35) },
  { id: 'tok_2', label: 'Cursor', prefix: 'ick_c091be', createdAt: minutesAgo(60 * 24 * 30), lastUsedAt: null },
];
