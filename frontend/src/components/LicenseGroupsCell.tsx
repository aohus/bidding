import type { BidItem } from '@/types/bid';
import { formatLicenseGroups, groupLabel } from '@/lib/licenseGroups';

interface LicenseGroupsCellProps {
  bid: Pick<BidItem, 'lcnsLmtGrps' | 'permsnIndstrytyListNms' | 'indstrytyMfrcFldListNms'>;
}

/**
 * 허용업종: 면허제한 그룹을 줄마다 하나씩 보여준다.
 * 그룹끼리는 하나만 충족하면 되고(①, ②), 같은 그룹 안 면허는 모두 필요하다(+).
 */
export function LicenseGroupsCell({ bid }: LicenseGroupsCellProps) {
  const groups = bid.lcnsLmtGrps;

  if (!groups || groups.length === 0) {
    // 그룹 정보가 없는 응답(이전 캐시 등)은 기존 평면 목록으로 표시
    if (!bid.permsnIndstrytyListNms) return <span className="text-muted-foreground">-</span>;
    return (
      <div className="min-w-0">
        <p className="truncate" title={bid.permsnIndstrytyListNms}>{bid.permsnIndstrytyListNms}</p>
        {bid.indstrytyMfrcFldListNms && (
          <p className="truncate text-xs text-orange-600 mt-0.5" title={bid.indstrytyMfrcFldListNms}>
            {bid.indstrytyMfrcFldListNms}
          </p>
        )}
      </div>
    );
  }

  const isMulti = groups.length > 1;
  return (
    <ul className="min-w-0 space-y-0.5" title={formatLicenseGroups(groups)}>
      {groups.map((group, i) => (
        <li key={group.grpNo || i} className="flex min-w-0 gap-1">
          {isMulti && <span className="shrink-0 text-muted-foreground">{groupLabel(i)}</span>}
          <span className="min-w-0 truncate">
            {group.lcnss.map((lic, j) => (
              <span key={`${lic.nm}-${j}`}>
                {j > 0 && <span className="text-muted-foreground"> + </span>}
                {lic.nm}
                {lic.mfrcFlds.length > 0 && (
                  <span className="text-xs text-orange-600"> ({lic.mfrcFlds.join('·')})</span>
                )}
              </span>
            ))}
          </span>
        </li>
      ))}
    </ul>
  );
}
