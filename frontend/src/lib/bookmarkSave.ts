/**
 * 공고 상세(계산기)에서 관심공고/투찰완료 저장.
 *
 * 이미 북마크된 공고는 새로 만들지 않고 상태·투찰가를 갱신한다.
 * (POST 는 같은 공고가 있으면 'Bookmark already exists' 로 거절한다.)
 * 투찰완료 공고는 여기서 관심으로 되돌리지 않는다 — 되돌리면 투찰완료 시각(개찰결과 알림
 * 커서)이 지워지므로, 상태 되돌리기는 목록의 명시적 토글에서만 한다.
 */

export type BookmarkStatus = 'interested' | 'bid_completed';

export interface ExistingBookmark {
  bookmarkId: string;
  status: string;
}

export interface BookmarkSaveTarget {
  bidNtceNo: string;
  bidNtceNm: string;
  bidNtceOrd?: string;
}

interface SavedBookmark {
  bookmark_id: string;
  status: string;
}

export interface BookmarkSaveApi {
  createBookmark(
    bidNoticeNo: string,
    bidNoticeName: string,
    options?: { status?: string; bid_price?: number; bid_notice_ord?: string },
  ): Promise<SavedBookmark>;
  updateBookmark(bookmarkId: string, data: { status?: string; bid_price?: number }): Promise<SavedBookmark>;
}

export type BookmarkSaveOutcome = 'created' | 'updated' | 'unchanged';

export interface BookmarkSaveResult {
  outcome: BookmarkSaveOutcome;
  bookmark: ExistingBookmark;
}

function toExisting(saved: SavedBookmark): ExistingBookmark {
  return { bookmarkId: saved.bookmark_id, status: saved.status };
}

export async function saveBookmark(
  api: BookmarkSaveApi,
  bid: BookmarkSaveTarget,
  existing: ExistingBookmark | null | undefined,
  status: BookmarkStatus,
  bidPrice?: number,
): Promise<BookmarkSaveResult> {
  const priceChange = bidPrice != null ? { bid_price: bidPrice } : {};

  if (!existing) {
    const created = await api.createBookmark(bid.bidNtceNo, bid.bidNtceNm, {
      status,
      ...priceChange,
      bid_notice_ord: bid.bidNtceOrd,
    });
    return { outcome: 'created', bookmark: toExisting(created) };
  }

  const isDowngrade = existing.status === 'bid_completed' && status === 'interested';
  const isSameWithoutPrice = existing.status === status && bidPrice == null;
  if (isDowngrade || isSameWithoutPrice) {
    return { outcome: 'unchanged', bookmark: existing };
  }

  const updated = await api.updateBookmark(existing.bookmarkId, { status, ...priceChange });
  return { outcome: 'updated', bookmark: toExisting(updated) };
}

const STATUS_LABEL: Record<BookmarkStatus, string> = {
  interested: '관심공고',
  bid_completed: '투찰완료',
};

/**
 * 저장 결과 토스트 문구 (저장 후 상태 기준).
 * 투찰완료는 새로 만들든 바꾸든(투찰가 수정 포함) '저장'으로 안내한다.
 */
export function bookmarkSaveMessage({ outcome, bookmark }: BookmarkSaveResult): string {
  const status: BookmarkStatus = bookmark.status === 'bid_completed' ? 'bid_completed' : 'interested';
  const label = STATUS_LABEL[status];
  if (outcome === 'unchanged') return `이미 ${label}로 저장되어 있습니다`;
  if (outcome === 'updated' && status === 'interested') return `${label}로 변경했습니다`;
  return `${label}로 저장했습니다`;
}
