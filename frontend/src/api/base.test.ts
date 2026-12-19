import { describe, expect, it } from 'vitest';
import { resolveApiBase } from './base';
describe('API deployment URL', () => {
  it('accepts both an API host and the versioned stack output', () => {
    expect(resolveApiBase('')).toBe('/api/v1');
    const origin='https://example.invalid';
    expect(resolveApiBase(origin)).toBe(origin+'/api/v1');
    expect(resolveApiBase(origin+'/api/v1/')).toBe(origin+'/api/v1');
    expect(resolveApiBase(' '+origin+'/stage/ ')).toBe(origin+'/stage/api/v1');
  });
});
