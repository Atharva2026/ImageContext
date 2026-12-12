import { handwrittenNotes } from './analysis.handwritten-notes';
import { networkDiagram } from './analysis.network-diagram';
import { travelDashboard } from './analysis.travel-dashboard';
import { loginScreen, revenueChart } from './analysis.extra';

export { apiTokens, projects, usage } from './projects';

export const seedAnalyses = [travelDashboard, revenueChart, handwrittenNotes, networkDiagram, loginScreen];

/** Samples offered on the empty workspace, and the template a mocked upload replays per mode. */
export const samples = { ui: travelDashboard, diagram: networkDiagram, document: handwrittenNotes, chart: revenueChart };
