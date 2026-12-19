/** Accept the AWS stack's full API URL, or its origin; avoid doubling the API prefix. */
export function resolveApiBase(value: string): string {
  const root = value.trim().replace(/\/+$/, '');
  if (!root) return '/api/v1';
  return root.endsWith('/api/v1') ? root : root + '/api/v1';
}
