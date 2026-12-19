/**
 * 보유 업종 태그: '업종' 또는 '업종(주력1/주력2)'.
 * 백엔드(app/services/license_groups.py parse_held_licenses)와 같은 규칙으로 해석한다.
 * 업종명 자체에 괄호가 흔하므로(나무병원(1종)) 목록에 있는 이름이면 그대로 이름으로 본다.
 */
import type { LicenseCatalogEntry } from '@/types/bid';

export interface LicenseTag {
  name: string;
  mfrc: string[]; // 빈 배열 = 주력 무관
}

const INLINE_MFRC = /^(.+?)\s*\(([^()]+)\)\s*$/;
const MFRC_SEP = '/'; // '·' 는 주력명 자체에 쓰인다 (금속구조물·창호·온실공사)
const IGNORED = /[\sㆍ·.]/g;

const normalizeMfrc = (term: string): string => {
  const t = term.trim();
  return t.endsWith('공사업') ? t.slice(0, -1) : t;
};

const isCatalogName = (name: string, catalog: LicenseCatalogEntry[]): boolean =>
  catalog.some((e) => e.nm === name);

export function parseLicenseTag(tag: string, catalog: LicenseCatalogEntry[]): LicenseTag {
  const trimmed = tag.trim();
  if (isCatalogName(trimmed, catalog)) return { name: trimmed, mfrc: [] };
  const m = INLINE_MFRC.exec(trimmed);
  if (!m) return { name: trimmed, mfrc: [] };
  const parts = m[2].split(MFRC_SEP).map((p) => p.trim()).filter(Boolean);
  if (parts.length === 0 || !parts.every((p) => p.endsWith('공사') || p.endsWith('공사업'))) {
    return { name: trimmed, mfrc: [] };
  }
  return { name: m[1].trim(), mfrc: parts.map(normalizeMfrc) };
}

export function formatLicenseTag(name: string, mfrc: string[]): string {
  return mfrc.length > 0 ? `${name}(${mfrc.join(MFRC_SEP)})` : name;
}

export function catalogEntry(tag: string, catalog: LicenseCatalogEntry[]): LicenseCatalogEntry | undefined {
  const { name } = parseLicenseTag(tag, catalog);
  return catalog.find((e) => e.nm === name);
}

/** 부분 입력 → 목록 제안. 앞부분 일치 우선, 그다음 많이 쓰인 순. 가운뎃점·공백은 무시. */
export function suggestLicenses(
  catalog: LicenseCatalogEntry[],
  query: string,
  excludeNames: string[] = [],
  limit = 10,
): LicenseCatalogEntry[] {
  const q = query.replace(IGNORED, '');
  if (!q) return [];
  const excluded = new Set(excludeNames);
  return catalog
    .filter((e) => !excluded.has(e.nm))
    .map((e) => ({ e, key: e.nm.replace(IGNORED, '') }))
    .filter(({ key }) => key.includes(q))
    .sort((a, b) => Number(b.key.startsWith(q)) - Number(a.key.startsWith(q)) || b.e.cnt - a.e.cnt)
    .slice(0, limit)
    .map(({ e }) => e);
}

/** 예전 '주력분야' 칸 값을, 그 주력이 쓰이는 업종 태그에 괄호 주력으로 옮긴다. */
export function attachLegacyMfrc(
  tags: string[],
  mfrcFlds: string[],
  catalog: LicenseCatalogEntry[],
): { tags: string[]; leftover: string[] } {
  const leftover: string[] = [];
  let parsed = tags.map((t) => parseLicenseTag(t, catalog));
  for (const raw of mfrcFlds) {
    const mfrc = normalizeMfrc(raw);
    const idx = parsed.findIndex((p) => catalog.find((e) => e.nm === p.name)?.mfrcFlds.includes(mfrc));
    if (idx < 0) {
      leftover.push(raw);
    } else if (!parsed[idx].mfrc.includes(mfrc)) {
      parsed = parsed.map((p, i) => (i === idx ? { ...p, mfrc: [...p.mfrc, mfrc] } : p));
    }
  }
  return { tags: parsed.map((p) => formatLicenseTag(p.name, p.mfrc)), leftover };
}
