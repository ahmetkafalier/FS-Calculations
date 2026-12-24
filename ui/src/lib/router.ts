import { useEffect, useState } from 'react';

export type Page =
  | 'projects'
  | 'overview'
  | 'gates'
  | 'requirements'
  | 'parameters'
  | 'mechanism'
  | 'results'
  | 'compare'
  | 'revisions';
export interface Route {
  page: Page;
  q: URLSearchParams;
}

const PAGES: Page[] = [
  'projects',
  'overview',
  'gates',
  'requirements',
  'parameters',
  'mechanism',
  'results',
  'compare',
  'revisions',
];

function parse(): Route {
  const h = window.location.hash.replace(/^#\/?/, '');
  const [p, qs] = h.split('?');
  const page = (PAGES as string[]).includes(p) ? (p as Page) : 'overview';
  return { page, q: new URLSearchParams(qs ?? '') };
}

export function useRoute(): Route {
  const [r, setR] = useState(parse);
  useEffect(() => {
    const f = () => setR(parse());
    window.addEventListener('hashchange', f);
    return () => window.removeEventListener('hashchange', f);
  }, []);
  return r;
}

export function go(page: Page, q: Record<string, string> = {}) {
  const s = new URLSearchParams(q).toString();
  window.location.hash = `/${page}${s ? `?${s}` : ''}`;
}
