// Add to command-api/server.ts after running: npm install express-rate-limit
import rateLimit from 'express-rate-limit';

// Ensure reverse proxy hop count is configured near `const app = express();`
// app.set('trust proxy', 1);

export const operatorWriteLimiter = rateLimit({
  windowMs: 60 * 1000, // 1 minute window
  max: 30,             // limit each IP to 30 write/delete requests per minute
  standardHeaders: true,
  legacyHeaders: false,
});

// Usage on routes flagged by CodeQL alerts #22 and #23:
// app.patch('/api/agent-runs/:runId', operatorWriteLimiter, requireVerifiedOperator, handler);
// app.delete('/api/agent-runs/:runId', operatorWriteLimiter, requireVerifiedOperator, handler);
