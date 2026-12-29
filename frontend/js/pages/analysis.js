import { requireLogin, showAllSources } from '../ui.js';

if (requireLogin('analysis.html')) showAllSources();
