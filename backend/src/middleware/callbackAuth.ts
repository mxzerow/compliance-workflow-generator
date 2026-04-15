import type { Request, Response, NextFunction } from 'express';
import { config } from '../config.js';

export function callbackAuth(req: Request, res: Response, next: NextFunction): void {
  const secret = req.headers['x-callback-secret'];
  if (secret !== config.internalCallbackSecret) {
    res.status(403).json({ error: 'Forbidden' });
    return;
  }
  next();
}
