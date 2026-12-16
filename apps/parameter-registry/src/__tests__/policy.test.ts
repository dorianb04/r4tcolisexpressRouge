import { describe, expect, it } from 'vitest';
import initialPolicy from '../initial-policy.json';
import { nextRevision, parsePolicy, requireReason, requireRole } from '../../rayfin/functions/src/policy';
import type { Policy } from '../../rayfin/functions/src/policy';

const policy = (): Policy => structuredClone(initialPolicy) as Policy;
describe('registry policy validation', () => {
  it('accepts approved thresholds without inventing tariffs or calendar', () => {
    expect(parsePolicy(JSON.stringify(policy())).thresholds.automatic).toBe(0.85);
  });
  it.each([
    { automatic: 0.6, human_validates: 0.6, guard_block: 0.3 },
    { automatic: 1.01, human_validates: 0.6, guard_block: 0.3 },
    { automatic: 0.85, human_validates: -0.1, guard_block: 0.3 },
    { automatic: 0.85, human_validates: 0.6, guard_block: 1.1 },
    { automatic: '0.85', human_validates: 0.6, guard_block: 0.3 },
  ])('rejects invalid threshold ordering/range/types %o', (thresholds) => {
    expect(() => parsePolicy(JSON.stringify({ ...policy(), thresholds }))).toThrow('INVALID_POLICY');
  });
  it('accepts boundary thresholds and rejects executable/unknown properties', () => {
    const value = policy();
    value.thresholds = { automatic: 1, human_validates: 0, guard_block: 0 };
    expect(parsePolicy(JSON.stringify(value)).thresholds).toEqual(value.thresholds);
    expect(() => parsePolicy(JSON.stringify({ ...value, script: 'eval(input)' }))).toThrow('INVALID_POLICY');
  });
  it.each(['', '   ', ' x ', 'x'.repeat(101)])('rejects invalid version %s', (version) => {
    expect(() => parsePolicy(JSON.stringify({ ...policy(), policy_version: version }))).toThrow('INVALID_POLICY');
  });
  it('refuses to mislabel the local fallback as a production registry record', () => {
    expect(() => parsePolicy(JSON.stringify({ ...policy(), registry: 'local-json-fallback' }))).toThrow('INVALID_POLICY');
  });
  it('validates tariffs with unique codes and cent precision', () => {
    const value = policy();
    value.tariff_grid = { status: 'configured', currency: 'EUR', entries: [{ code: 'SMALL', price_eur: 1.25 }] };
    expect(parsePolicy(JSON.stringify(value)).tariff_grid.entries).toHaveLength(1);
    value.tariff_grid.entries.push({ code: 'SMALL', price_eur: 2 });
    expect(() => parsePolicy(JSON.stringify(value))).toThrow('INVALID_POLICY');
    value.tariff_grid.entries = [{ code: 'SMALL', price_eur: 0.001 }];
    expect(() => parsePolicy(JSON.stringify(value))).toThrow('INVALID_POLICY');
  });
  it('rejects impossible dates, duplicate weekdays and unknown timezones', () => {
    const value = policy();
    value.calendar = { status: 'configured', timezone: 'Europe/Paris', working_weekdays: [1, 2, 3], holidays: ['2027-02-29'] };
    expect(() => parsePolicy(JSON.stringify(value))).toThrow('INVALID_POLICY');
    value.calendar.holidays = ['2028-02-29'];
    expect(parsePolicy(JSON.stringify(value)).calendar.holidays).toEqual(['2028-02-29']);
    value.calendar.working_weekdays = [1, 1];
    expect(() => parsePolicy(JSON.stringify(value))).toThrow('INVALID_POLICY');
    value.calendar.working_weekdays = [1];
    value.calendar.timezone = 'Not/A/Timezone';
    expect(() => parsePolicy(JSON.stringify(value))).toThrow('INVALID_POLICY');
  });
  it('fails closed for unassigned authors and never accepts an empty audit reason', () => {
    expect(() => requireRole('reader', ['nora'])).toThrow('FORBIDDEN');
    expect(() => requireRole('', [''])).toThrow('FORBIDDEN');
    expect(() => requireRole('nora', ['nora'])).not.toThrow();
    expect(() => requireReason(' ')).toThrow();
  });
  it.each([-1, 1.5, 2_147_483_647, Number.NaN])('rejects unsafe expected revision %s', (revision) => {
    expect(() => nextRevision(revision)).toThrow('INVALID_REVISION');
  });
});
