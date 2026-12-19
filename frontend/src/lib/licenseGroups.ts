import type { LicenseGroupInfo } from '@/types/bid';

const CIRCLED = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳';

/** 면허제한 그룹 순서 표시 (0 → ①). */
export function groupLabel(index: number): string {
  return index < CIRCLED.length ? CIRCLED[index] : `(${index + 1})`;
}

/** 그룹 하나: 같은 그룹 안 면허는 모두 필요하므로 + 로 잇는다. */
export function formatLicenseGroup(group: LicenseGroupInfo): string {
  return group.lcnss
    .map((lic) => (lic.mfrcFlds.length > 0 ? `${lic.nm}(주력 ${lic.mfrcFlds.join('·')})` : lic.nm))
    .join(' + ');
}

/** 전체: 그룹끼리는 하나만 충족하면 되므로 "또는" 으로 구분한다. */
export function formatLicenseGroups(groups: LicenseGroupInfo[] | null | undefined): string {
  if (!groups || groups.length === 0) return '';
  if (groups.length === 1) return formatLicenseGroup(groups[0]);
  return groups.map((g, i) => `${groupLabel(i)} ${formatLicenseGroup(g)}`).join(' 또는 ');
}
