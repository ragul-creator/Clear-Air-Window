import { describe, expect, it } from 'vitest';
import { escapeCsvCell } from './csv';

describe('CSV export', () => {
  it('escapes spreadsheet formulas and preserves signed numeric coordinates', () => {
    expect(escapeCsvCell('=1+1')).toBe("'=1+1");
    expect(escapeCsvCell('  @SUM(1)')).toBe("'  @SUM(1)");
    expect(escapeCsvCell(-12.34)).toBe('-12.34');
    expect(escapeCsvCell('A, B')).toBe('"A, B"');
    expect(escapeCsvCell(null)).toBe('');
  });
});
